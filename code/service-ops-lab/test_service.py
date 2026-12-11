import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from service import Application, backup, slo


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.db = Path(self.temporary.name) / 'tasks.db'
        self.app = Application(self.db, capacity=2)
        self.app.start()

    def tearDown(self):
        self.app.close()
        self.temporary.cleanup()

    def request(self, path, payload=None, raw=None, headers=None):
        data = json.dumps(payload).encode() if payload is not None else raw
        request = Request(self.app.url + path, data=data,
                          headers=headers or {'Content-Type': 'application/json'})
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            body = response.read().decode()
            return response.status, json.loads(body) if body.startswith('{') else body

    def wait_task(self, identifier):
        until = time.monotonic() + 3
        while time.monotonic() < until:
            code, task = self.request(f'/tasks/{identifier}')
            if task['state'] == 'completed':
                return task
            time.sleep(0.01)
        self.fail('worker did not complete within three seconds')

    def test_version_health_and_unknown_path(self):
        self.assertEqual(self.request('/version'), (200, {'version': 'lab-v1'}))
        self.assertEqual(self.request('/health/live')[0], 200)
        self.assertEqual(self.request('/health/ready')[0], 200)
        self.app.ready = False
        self.assertEqual(self.request('/health/ready')[0], 503)
        self.assertEqual(self.request('/health/live')[0], 200)
        self.assertEqual(self.request('/missing')[0], 404)

    def test_task_result_and_persistent_idempotency(self):
        payload = {'key': 'order-1', 'payload': {'text': 'hello'}}
        code, task = self.request('/tasks', payload)
        self.assertEqual(code, 202)
        completed = self.wait_task(task['id'])
        self.assertEqual(completed['result'], 'HELLO')
        self.assertEqual(self.request('/tasks', payload)[1]['id'], task['id'])
        self.assertEqual(self.request('/tasks', {'key': 'order-1', 'payload': {'text': 'other'}})[0], 409)
        self.app.close()
        self.app = Application(self.db, capacity=2)
        self.app.start()
        self.assertEqual(self.request('/tasks', payload)[1]['id'], task['id'])

    def test_queue_full_is_rejected_without_accepting_task(self):
        gate = threading.Event()
        self.app.before_work = lambda: gate.wait(2)
        try:
            self.assertEqual(self.request('/tasks', {'key': 'one', 'payload': {'text': '1'}})[0], 202)
            self.assertEqual(self.request('/tasks', {'key': 'two', 'payload': {'text': '2'}})[0], 202)
            code, response = self.request('/tasks', {'key': 'three', 'payload': {'text': '3'}})
            self.assertEqual(code, 503)
            self.assertFalse(response['accepted'])
            with sqlite3.connect(self.db) as connection:
                self.assertEqual(connection.execute('SELECT count(*) FROM tasks').fetchone()[0], 2)
        finally:
            gate.set()

    def test_invalid_payload_body_and_size(self):
        for payload in ([], {}, {'key': '', 'payload': {'text': 'x'}},
                        {'key': 'x', 'payload': {'text': 2}},
                        {'key': 'x', 'payload': {'text': 'x', 'delay_ms': 1001}},
                        {'key': 'x', 'payload': {'text': 'x'}, 'unknown': True}):
            with self.subTest(payload=payload):
                self.assertEqual(self.request('/tasks', payload)[0], 400)
        self.assertEqual(self.request('/tasks', raw=b'{broken')[0], 400)
        self.assertEqual(self.request('/tasks', raw=b'x' * 65537)[0], 413)
        self.assertEqual(self.request('/tasks', raw=b'{}', headers={'Content-Type': 'text/plain'})[0], 415)

    def test_metrics_and_slo_are_not_user_labelled(self):
        self.request('/missing')
        self.request('/tasks', {'key': 'secret-user-key', 'payload': {'text': 'private-payload'}})
        code, metrics = self.request('/metrics')
        self.assertEqual(code, 200)
        self.assertIn('task_api_requests_total{result="client_error"}', metrics)
        self.assertIn('task_api_request_duration_seconds_bucket{le="0.5"}', metrics)
        self.assertIn('task_api_request_duration_seconds_count', metrics)
        self.assertNotIn('secret-user-key', metrics)
        self.assertNotIn('private-payload', metrics)
        self.assertIsNone(slo(0, 0)['sli'])
        self.assertAlmostEqual(slo(990, 1000, 0.99)['burn_rate'], 1)
        self.assertEqual(slo(1000, 1000, 0.99)['remaining_bad_events'], 10)
        with self.assertRaises(ValueError):
            slo(3, 2)

    def test_shutdown_rejects_new_work_and_stops_threads(self):
        self.app.accepting = False
        self.assertEqual(self.request('/health/ready')[0], 503)
        code, response = self.request('/tasks', {'key': 'closed', 'payload': {'text': 'x'}})
        self.assertEqual(code, 503)
        self.assertFalse(response['accepted'])
        self.app.close()
        self.assertFalse(self.app.worker.is_alive())
        self.assertFalse(self.app.listener.is_alive())
        self.app.close()

    def test_restart_recovers_running_and_pending_records(self):
        self.app.close()
        with sqlite3.connect(self.db) as connection:
            for index, state in enumerate(('running', 'pending', 'pending')):
                connection.execute('INSERT INTO tasks(key,payload,state) VALUES(?,?,?)',
                                   (f'recover-{index}', json.dumps({'text': str(index), 'delay_ms': 0}, sort_keys=True), state))
        self.app = Application(self.db, capacity=1)
        self.app.start()
        for identifier in (1, 2, 3):
            self.assertEqual(self.wait_task(identifier)['result'], str(identifier - 1))

    def test_backup_restores_record_and_refuses_overwrite(self):
        _, task = self.request('/tasks', {'key': 'backup', 'payload': {'text': 'record'}})
        self.wait_task(task['id'])
        target = Path(self.temporary.name) / 'restored.db'
        backup(self.db, target)
        with sqlite3.connect(target) as connection:
            self.assertEqual(connection.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            self.assertEqual(connection.execute('SELECT result FROM tasks').fetchone(), ('RECORD',))
        before = target.read_bytes()
        with self.assertRaises(FileExistsError):
            backup(self.db, target)
        self.assertEqual(target.read_bytes(), before)

    def test_http_capacity_rejects_without_starting_a_task(self):
        for _ in range(8):
            self.app.server.slots.acquire()
        try:
            code, response = self.request('/tasks', {'key': 'overload', 'payload': {'text': 'x'}})
            self.assertEqual(code, 503)
            self.assertFalse(response['accepted'])
        finally:
            for _ in range(8):
                self.app.server.slots.release()

    def test_invalid_content_length_and_transfer_encoding_are_rejected(self):
        port = self.app.server.server_port
        for headers in ('Content-Length: nope\r\n',
                        'Content-Length: 2\r\nContent-Length: 2\r\n',
                        'Transfer-Encoding: chunked\r\n'):
            with self.subTest(headers=headers), socket.create_connection(('127.0.0.1', port), timeout=3) as connection:
                request = f'POST /tasks HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n{headers}\r\n{{}}'
                connection.sendall(request.encode())
                response = connection.recv(4096)
                self.assertIn(b' 400 ', response.split(b'\r\n')[0])

    def test_close_does_not_wait_for_a_slow_request_body(self):
        connection = socket.create_connection(('127.0.0.1', self.app.server.server_port), timeout=3)
        connection.sendall(b'POST /tasks HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{')
        stopping = threading.Thread(target=self.app.close)
        try:
            time.sleep(0.1)
            stopping.start()
            stopping.join(timeout=1)
            self.assertFalse(stopping.is_alive(), 'shutdown waited for an incomplete request')
        finally:
            connection.close()
            if stopping.ident is not None:
                stopping.join(timeout=4)

    def test_recovery_queries_only_a_bounded_page(self):
        from contextlib import closing
        from unittest.mock import patch

        self.app.close()
        with sqlite3.connect(self.db) as db:
            db.executemany('INSERT INTO tasks(key,payload,state) VALUES(?,?,?)', [
                (f'pending-{i}', json.dumps({'text': 'x'}), 'pending') for i in range(1000)
            ])
        self.app = Application(self.db, capacity=2)
        queries = []
        real_connect = self.app.connect
        def traced_connect():
            db = real_connect()
            db.set_trace_callback(queries.append)
            return db
        with patch.object(self.app, 'connect', side_effect=traced_connect):
            self.app.fill_queue()
        reads = [q for q in queries if q.startswith('SELECT id FROM tasks')]
        self.assertTrue(reads)
        self.assertTrue(all('LIMIT' in q for q in reads), reads)
        self.assertEqual(self.app.queue.qsize(), 2)
        self.assertEqual(len(self.app.scheduled), 2)
        with sqlite3.connect(self.db) as db:
            plan = db.execute("EXPLAIN QUERY PLAN SELECT id FROM tasks WHERE state='pending' ORDER BY id LIMIT 2").fetchall()
        self.assertTrue(any('SEARCH' in row[3] and 'tasks_state_id' in row[3] for row in plan), plan)

    def test_second_process_instance_on_same_database_is_rejected(self):
        with self.assertRaises(RuntimeError):
            Application(self.db)


if __name__ == '__main__':
    unittest.main()
