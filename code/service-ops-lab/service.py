import argparse
from contextlib import closing
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import signal
import socket
import sqlite3
import threading
import time
from urllib.parse import quote


VERSION = 'lab-v1'


def slo(good, valid, objective=0.99):
    if (not 0 < objective < 1 or not 0 <= good <= valid
            or not isinstance(good, int) or not isinstance(valid, int)):
        raise ValueError('expected integer good/valid counts and 0 < objective < 1')
    allowance = valid * (1 - objective)
    return {'sli': good / valid if valid else None,
            'burn_rate': (valid - good) / allowance if valid else None,
            'remaining_bad_events': max(0, round(allowance - (valid - good), 8))}


def backup(source, target):
    source, target = Path(source).resolve(), Path(target).absolute()
    if source == target:
        raise ValueError('backup must use a new target')
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    identity = os.fstat(fd)
    os.close(fd)
    deadline = time.monotonic() + 10
    def progress(*args):
        if time.monotonic() > deadline:
            raise TimeoutError('backup exceeded ten seconds')
    try:
        with closing(sqlite3.connect(f'file:{quote(str(source))}?mode=ro', uri=True, timeout=2)) as origin:
            with closing(sqlite3.connect(target, timeout=2)) as destination:
                origin.backup(destination, pages=128, progress=progress, sleep=0.05)
                if destination.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                    raise RuntimeError('backup integrity check failed')
        with target.open('rb') as stream:
            os.fsync(stream.fileno())
    except BaseException:
        if target.exists() and target.stat().st_ino == identity.st_ino:
            target.unlink()
        raise


class BoundedServer(ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = False
    request_queue_size = 8

    def __init__(self, address, handler, application):
        self.application = application
        self.slots = threading.BoundedSemaphore(8)
        self.connections = set()
        self.connection_lock = threading.Lock()
        super().__init__(address, handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            try:
                request.settimeout(1)
                body = b'{"error":"http_capacity","accepted":false}'
                request.sendall(b'HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: '
                                + str(len(body)).encode() + b'\r\n\r\n' + body)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        with self.connection_lock:
            self.connections.add(request)
        try:
            super().process_request(request, address)
        except BaseException:
            with self.connection_lock:
                self.connections.discard(request)
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            with self.connection_lock:
                self.connections.discard(request)
            self.slots.release()

    def close_connections(self):
        with self.connection_lock:
            for connection in tuple(self.connections):
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                connection.close()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, *args):
        pass

    def reply(self, code, payload, metric=True):
        body = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; version=0.0.4' if isinstance(payload, str) else 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(body)
        except OSError:
            pass
        if metric:
            self.server.application.observe(code, time.monotonic() - self.started)

    def do_GET(self):
        self.started = time.monotonic()
        app = self.server.application
        if self.path == '/version':
            self.reply(200, {'version': VERSION})
        elif self.path == '/health/live':
            self.reply(200, {'live': True})
        elif self.path == '/health/ready':
            ready = app.ready and app.accepting and app.worker.is_alive()
            self.reply(200 if ready else 503, {'ready': ready})
        elif self.path == '/metrics':
            self.reply(200, app.metrics(), metric=False)
        elif self.path.startswith('/tasks/') and self.path[7:].isdigit() and len(self.path) <= 26:
            task = app.task(int(self.path[7:]))
            self.reply(200 if task else 404, task or {'error': 'not_found'})
        else:
            self.reply(404, {'error': 'not_found'})

    def do_POST(self):
        self.started = time.monotonic()
        if self.path != '/tasks':
            self.reply(404, {'error': 'not_found', 'accepted': False})
            return
        lengths = self.headers.get_all('Content-Length', [])
        if self.headers.get('Transfer-Encoding') or len(lengths) != 1 or not lengths[0].isdigit():
            self.reply(400, {'error': 'content_length', 'accepted': False})
            return
        if len(lengths[0]) > 10:
            self.reply(413, {'error': 'body_too_large', 'accepted': False})
            return
        length = int(lengths[0])
        if length > 65536:
            self.reply(413, {'error': 'body_too_large', 'accepted': False})
            return
        if self.headers.get_content_type() != 'application/json':
            self.reply(415, {'error': 'content_type', 'accepted': False})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError('incomplete body')
            data = json.loads(raw)
            code, result = self.server.application.submit(data)
        except (ValueError, UnicodeError, TimeoutError, OSError):
            code, result = 400, {'error': 'invalid_payload', 'accepted': False}
        self.reply(code, result)


class Application:
    def __init__(self, database, capacity=8, port=0):
        if capacity < 1:
            raise ValueError('capacity must be positive')
        self.database = Path(database).resolve()
        self.file_lock = open(str(self.database) + '.lock', 'a+b')
        try:
            fcntl.flock(self.file_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.file_lock.close()
            raise RuntimeError('this database already has a service process') from None
        self.lock = threading.RLock()
        self.capacity = capacity
        self.queue = queue.Queue(maxsize=capacity)
        self.scheduled = set()
        self.ready = True
        self.accepting = True
        self.stopping = threading.Event()
        self.before_work = lambda: None
        self.counters = {'success': 0, 'client_error': 0, 'server_error': 0}
        self.elapsed = 0.0
        self.buckets = {0.1: 0, 0.5: 0, 1.0: 0, float('inf'): 0}
        self.closed = False
        self.started = False
        try:
            with closing(self.connect()) as db:
                db.execute('CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL, result TEXT)')
                db.execute('CREATE INDEX IF NOT EXISTS tasks_state_id ON tasks(state,id)')
                db.execute("UPDATE tasks SET state='pending' WHERE state='running'")
                db.commit()
            self.server = BoundedServer(('127.0.0.1', port), Handler, self)
            self.worker = threading.Thread(target=self.work, name='ops-lab-worker')
            self.listener = threading.Thread(target=self.server.serve_forever,
                                             kwargs={'poll_interval': 0.05}, name='ops-lab-http')
        except BaseException:
            self.file_lock.close()
            raise

    def connect(self):
        return sqlite3.connect(self.database, timeout=2)

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server.server_port}'

    def start(self):
        with self.lock:
            if self.started or self.closed:
                raise RuntimeError('application cannot be started twice')
            self.fill_queue()
            self.started = True
            self.worker.start()
            self.listener.start()

    def fill_queue(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id FROM tasks WHERE state='pending' ORDER BY id LIMIT ?", (self.capacity,)).fetchall()
        for (identifier,) in rows:
            if identifier not in self.scheduled:
                try:
                    self.queue.put_nowait(identifier)
                except queue.Full:
                    break
                self.scheduled.add(identifier)

    def task(self, identifier):
        if identifier > 9223372036854775807:
            return None
        with self.lock, closing(self.connect()) as db:
            row = db.execute('SELECT id,state,result FROM tasks WHERE id=?', (identifier,)).fetchone()
        return dict(zip(('id', 'state', 'result'), row)) if row else None

    def submit(self, data):
        if not isinstance(data, dict) or set(data) != {'key', 'payload'}:
            raise ValueError('expected key and payload')
        key, payload = data['key'], data['payload']
        if not isinstance(key, str) or not 1 <= len(key) <= 128 or not isinstance(payload, dict):
            raise ValueError('invalid key or payload')
        if set(payload) - {'text', 'delay_ms'} or not isinstance(payload.get('text'), str) or len(payload['text']) > 4096:
            raise ValueError('expected text and optional delay_ms')
        delay = payload.get('delay_ms', 0)
        if type(delay) is not int or not 0 <= delay <= 1000:
            raise ValueError('invalid delay')
        encoded = json.dumps({'text': payload['text'], 'delay_ms': delay}, sort_keys=True)
        with self.lock, closing(self.connect()) as db:
            if not self.accepting:
                return 503, {'error': 'draining', 'accepted': False}
            existing = db.execute('SELECT id,payload FROM tasks WHERE key=?', (key,)).fetchone()
            if existing:
                if existing[1] != encoded:
                    return 409, {'error': 'key_conflict', 'accepted': False}
                return 200, {**self.task(existing[0]), 'accepted': True}
            count = db.execute("SELECT count(*) FROM tasks WHERE state!='completed'").fetchone()[0]
            if count >= self.capacity:
                return 503, {'error': 'queue_full', 'accepted': False}
            identifier = db.execute("INSERT INTO tasks(key,payload,state) VALUES(?,?,'pending')", (key, encoded)).lastrowid
            db.commit()
            self.fill_queue()
            return 202, {**self.task(identifier), 'accepted': True}

    def work(self):
        while not self.stopping.is_set():
            try:
                identifier = self.queue.get(timeout=0.05)
            except queue.Empty:
                continue
            try:
                with self.lock, closing(self.connect()) as db:
                    payload = json.loads(db.execute('SELECT payload FROM tasks WHERE id=?', (identifier,)).fetchone()[0])
                    db.execute("UPDATE tasks SET state='running' WHERE id=?", (identifier,))
                    db.commit()
                self.before_work()
                cancelled = self.stopping.wait(payload.get('delay_ms', 0) / 1000)
                with self.lock, closing(self.connect()) as db:
                    if cancelled:
                        db.execute("UPDATE tasks SET state='pending' WHERE id=?", (identifier,))
                    else:
                        db.execute("UPDATE tasks SET state='completed',result=? WHERE id=?", (payload['text'].upper(), identifier))
                    db.commit()
            finally:
                with self.lock:
                    self.scheduled.discard(identifier)
                    self.queue.task_done()
                    if not self.stopping.is_set():
                        self.fill_queue()

    def observe(self, code, elapsed):
        result = 'success' if code < 400 else 'client_error' if code < 500 else 'server_error'
        with self.lock:
            self.counters[result] += 1
            self.elapsed += elapsed
            for bound in self.buckets:
                self.buckets[bound] += int(elapsed <= bound)

    def metrics(self):
        with self.lock:
            lines = ['# TYPE task_api_requests_total counter']
            lines.extend(f'task_api_requests_total{{result="{key}"}} {value}' for key, value in self.counters.items())
            lines.append('# TYPE task_api_request_duration_seconds histogram')
            lines.extend(f'task_api_request_duration_seconds_bucket{{le="{bound if bound != float("inf") else "+Inf"}"}} {value}'
                         for bound, value in self.buckets.items())
            lines.extend([f'task_api_request_duration_seconds_count {sum(self.counters.values())}',
                          f'task_api_request_duration_seconds_sum {self.elapsed}'])
            return '\n'.join(lines) + '\n'

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.accepting = False
            self.closed = True
        if self.started:
            self.server.shutdown()
            self.server.close_connections()
            self.stopping.set()
            self.worker.join(timeout=4)
            self.listener.join(timeout=3)
        self.server.server_close()
        if self.started and (self.worker.is_alive() or self.listener.is_alive()):
            raise TimeoutError('application did not stop; database lock retained')
        self.file_lock.close()


def main():
    parser = argparse.ArgumentParser(description='Local, single-process service operations lab')
    commands = parser.add_subparsers(dest='command', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--db', type=Path, required=True)
    serve.add_argument('--port', type=int, default=8080)
    serve.add_argument('--capacity', type=int, default=8)
    item = commands.add_parser('backup')
    item.add_argument('source', type=Path)
    item.add_argument('new_target', type=Path)
    inspect = commands.add_parser('inspect')
    inspect.add_argument('database', type=Path)
    args = parser.parse_args()
    if args.command == 'backup':
        backup(args.source, args.new_target)
        print('PASS backup: integrity checked; new target only')
    elif args.command == 'inspect':
        with closing(sqlite3.connect(f'file:{quote(str(args.database.resolve()))}?mode=ro', uri=True)) as db:
            print(json.dumps(db.execute('SELECT id,state,result FROM tasks ORDER BY id').fetchall()))
    else:
        event = threading.Event()
        for signum in (signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, lambda *args: event.set())
        app = Application(args.db, args.capacity, args.port)
        try:
            app.start()
            print(f'LISTEN {app.url} version={VERSION}', flush=True)
            event.wait()
        finally:
            app.close()
            print('STOPPED: pending tasks remain recoverable')


if __name__ == '__main__':
    main()
