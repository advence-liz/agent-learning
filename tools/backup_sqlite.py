"""将 SQLite 数据库一致性备份或恢复到一个不存在的新文件。"""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time


def backup(source, destination):
    source = Path(source).expanduser().resolve()
    destination = Path(destination).expanduser().absolute()
    if source == destination.resolve():
        raise ValueError('源数据库和目标数据库不能相同')
    deadline = time.monotonic() + 60

    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError('备份超过 60 秒，请检查源库写锁或数据库大小')

    def require_empty_destination():
        for suffix in ('', '-journal', '-wal', '-shm'):
            if os.path.lexists(str(destination) + suffix):
                raise FileExistsError('目标数据库或其日志文件已存在，请使用全新且未被应用使用的路径')

    require_empty_destination()
    parent_descriptor = os.open(destination.parent, os.O_RDONLY)
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
            with tempfile.TemporaryDirectory(prefix='.sqlite-backup-', dir=destination.parent) as directory:
                os.chmod(directory, 0o700)
                temporary = Path(directory) / 'backup.db'
                descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    os.fchmod(descriptor, 0o600)
                finally:
                    os.close(descriptor)
                with closing(sqlite3.connect(temporary.as_uri() + '?mode=rw', uri=True)) as copy:
                    original.backup(copy, pages=256, progress=progress, sleep=0.1)
                    if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                        raise sqlite3.DatabaseError('目标数据库完整性检查失败')
                with temporary.open('rb') as completed:
                    os.fsync(completed.fileno())
                require_empty_destination()
                # 发布和刷盘绑定同一目录；硬链接原子拒绝覆盖已有目标。
                os.link(temporary, destination.name, dst_dir_fd=parent_descriptor)
        try:
            os.fsync(parent_descriptor)
        except OSError as error:
            raise OSError('备份已生成并通过完整性检查，但目录持久化未确认；请核验现有目标，不要覆盖：' + str(error)) from error
    finally:
        os.close(parent_descriptor)
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', help='已有 SQLite 数据库或备份，只读打开')
    parser.add_argument('destination', help='父目录已存在、文件尚不存在的新目标路径')
    args = parser.parse_args(argv)
    try:
        destination = backup(args.source, args.destination)
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f'FAIL {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    print(f'OK SQLite 完整性检查通过：{destination}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
