from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

import backup_sqlite


class SQLiteBackupTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'source.db'
        self.destination = self.root / 'backup.db'
        with sqlite3.connect(self.source) as database:
            database.execute('CREATE TABLE evidence (value TEXT)')
            database.execute("INSERT INTO evidence VALUES ('migration-check')")

    def rows(self, path):
        with sqlite3.connect(path) as database:
            return database.execute('SELECT value FROM evidence ORDER BY value').fetchall()

    def test_backup_and_restore_round_trip(self):
        backup_sqlite.backup(self.source, self.destination)
        restored = self.root / 'restored.db'
        backup_sqlite.backup(self.destination, restored)
        self.assertEqual(self.rows(self.source), self.rows(restored))
        with sqlite3.connect(restored) as database:
            self.assertEqual(database.execute('PRAGMA integrity_check').fetchall(), [('ok',)])

    def test_open_wal_is_included_without_changing_source(self):
        with sqlite3.connect(self.source) as writer:
            writer.execute('PRAGMA journal_mode=WAL')
            writer.execute('PRAGMA wal_autocheckpoint=0')
            writer.execute("INSERT INTO evidence VALUES ('still-in-wal')")
            writer.commit()
            self.assertTrue(Path(str(self.source) + '-wal').is_file())
            backup_sqlite.backup(self.source, self.destination)
            self.assertEqual(self.rows(self.destination), [('migration-check',), ('still-in-wal',)])
            self.assertEqual(self.rows(self.source), self.rows(self.destination))

    def test_missing_source_does_not_create_source_or_destination(self):
        missing = self.root / 'missing.db'
        with self.assertRaises((OSError, sqlite3.Error)):
            backup_sqlite.backup(missing, self.destination)
        self.assertFalse(missing.exists())
        self.assertFalse(self.destination.exists())

    def test_corrupt_source_removes_only_created_destination(self):
        self.source.write_bytes(b'not a sqlite database')
        unrelated = self.root / 'keep.txt'
        unrelated.write_text('preserve')
        with self.assertRaises(sqlite3.Error):
            backup_sqlite.backup(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(unrelated.read_text(), 'preserve')
        self.assertEqual(self.source.read_bytes(), b'not a sqlite database')

    def test_existing_destination_is_not_overwritten(self):
        self.destination.write_bytes(b'keep existing destination')
        with self.assertRaises(FileExistsError):
            backup_sqlite.backup(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b'keep existing destination')

    def test_same_source_and_destination_is_rejected(self):
        original = self.source.read_bytes()
        with self.assertRaises(ValueError):
            backup_sqlite.backup(self.source, self.source)
        self.assertEqual(self.source.read_bytes(), original)

    def test_parent_directory_must_already_exist(self):
        destination = self.root / 'missing-directory' / 'backup.db'
        with self.assertRaises(FileNotFoundError):
            backup_sqlite.backup(self.source, destination)
        self.assertFalse(destination.parent.exists())

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes')
    def test_destination_is_owner_read_write_only(self):
        previous_umask = os.umask(0)
        try:
            backup_sqlite.backup(self.source, self.destination)
        finally:
            os.umask(previous_umask)
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o600)

    def test_destination_open_failure_removes_new_empty_file(self):
        connect = sqlite3.connect
        calls = []

        def fail_destination(*args, **kwargs):
            calls.append((args, kwargs))
            if len(calls) == 2:
                raise sqlite3.OperationalError('simulated destination failure')
            return connect(*args, **kwargs)

        with patch.object(backup_sqlite.sqlite3, 'connect', side_effect=fail_destination):
            with self.assertRaises(sqlite3.OperationalError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertIn('mode=ro', calls[0][0][0])
        self.assertTrue(calls[0][1]['uri'])

    def test_timeout_removes_created_destination(self):
        with patch.object(backup_sqlite.time, 'monotonic', side_effect=[0, 61]):
            with self.assertRaises(TimeoutError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.rows(self.source), [('migration-check',)])

    def test_failure_does_not_delete_a_replaced_destination(self):
        connect = sqlite3.connect
        replacement = self.root / 'replacement.db'
        replacement.write_bytes(b'preserve replacement')
        calls = 0

        def replace_destination(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                os.replace(replacement, self.destination)
                raise sqlite3.OperationalError('simulated replacement')
            return connect(*args, **kwargs)

        with patch.object(backup_sqlite.sqlite3, 'connect', side_effect=replace_destination):
            with self.assertRaises(sqlite3.OperationalError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b'preserve replacement')

    def test_final_path_is_absent_until_copy_is_validated(self):
        connect = sqlite3.connect
        calls = 0

        def inspect_destination(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.assertFalse(self.destination.exists())
            return connect(*args, **kwargs)

        with patch.object(backup_sqlite.sqlite3, 'connect', side_effect=inspect_destination):
            backup_sqlite.backup(self.source, self.destination)
        self.assertEqual(self.rows(self.destination), [('migration-check',)])

    def test_concurrent_destination_creation_is_not_overwritten(self):
        connect = sqlite3.connect
        calls = 0

        def create_destination(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.destination.write_bytes(b'concurrent backup')
            return connect(*args, **kwargs)

        with patch.object(backup_sqlite.sqlite3, 'connect', side_effect=create_destination):
            with self.assertRaises(FileExistsError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b'concurrent backup')

    def test_maximum_length_destination_name(self):
        destination = self.root / ('a' * 252 + '.db')
        backup_sqlite.backup(self.source, destination)
        self.assertEqual(self.rows(destination), [('migration-check',)])

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes')
    def test_restrictive_umask_still_creates_readable_private_backup(self):
        previous_umask = os.umask(0o777)
        try:
            backup_sqlite.backup(self.source, self.destination)
        finally:
            os.umask(previous_umask)
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o600)
        self.assertEqual(self.rows(self.destination), [('migration-check',)])

    def test_publication_syncs_parent_directory(self):
        sync = os.fsync
        modes = []

        def record_sync(descriptor):
            modes.append(os.fstat(descriptor).st_mode)
            return sync(descriptor)

        with patch.object(backup_sqlite.os, 'fsync', side_effect=record_sync):
            backup_sqlite.backup(self.source, self.destination)
        self.assertTrue(any(stat.S_ISDIR(mode) for mode in modes))

    def test_existing_destination_sidecars_are_preserved_and_rejected(self):
        for suffix in ('-journal', '-wal', '-shm'):
            with self.subTest(suffix=suffix):
                destination = self.root / ('backup' + suffix + '.db')
                sidecar = Path(str(destination) + suffix)
                sidecar.write_bytes(b'preserve old journal')
                try:
                    with self.assertRaises(FileExistsError):
                        backup_sqlite.backup(self.source, destination)
                    self.assertFalse(destination.exists())
                    self.assertEqual(sidecar.read_bytes(), b'preserve old journal')
                finally:
                    sidecar.unlink()

    def test_sidecar_created_during_copy_prevents_publication(self):
        connect = sqlite3.connect
        calls = 0
        sidecar = Path(str(self.destination) + '-journal')

        def create_sidecar(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                sidecar.write_bytes(b'concurrent journal')
            return connect(*args, **kwargs)

        with patch.object(backup_sqlite.sqlite3, 'connect', side_effect=create_sidecar):
            with self.assertRaises(FileExistsError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(sidecar.read_bytes(), b'concurrent journal')

    def test_parent_open_failure_does_not_publish_backup(self):
        original_open = os.open

        def fail_parent(path, *args, **kwargs):
            if path == self.destination.parent:
                raise PermissionError('simulated unreadable directory')
            return original_open(path, *args, **kwargs)

        with patch.object(backup_sqlite.os, 'open', side_effect=fail_parent):
            with self.assertRaises(PermissionError):
                backup_sqlite.backup(self.source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_sync_failure_reports_valid_published_backup_without_claiming_durability(self):
        sync = os.fsync

        def fail_directory(descriptor):
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                raise OSError('simulated directory sync failure')
            return sync(descriptor)

        with patch.object(backup_sqlite.os, 'fsync', side_effect=fail_directory):
            with redirect_stderr(io.StringIO()) as output:
                self.assertEqual(backup_sqlite.main([str(self.source), str(self.destination)]), 1)
        self.assertIn('备份已生成', output.getvalue())
        self.assertIn('持久化未确认', output.getvalue())
        self.assertNotIn('Traceback', output.getvalue())
        self.assertEqual(self.rows(self.destination), [('migration-check',)])

    def test_publication_and_sync_use_the_same_parent_descriptor(self):
        link = os.link
        sync = os.fsync
        directories = []

        def record_link(source, destination, *, dst_dir_fd):
            self.assertEqual(destination, self.destination.name)
            directories.append(os.fstat(dst_dir_fd).st_ino)
            return link(source, destination, dst_dir_fd=dst_dir_fd)

        def record_sync(descriptor):
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                self.assertEqual(os.fstat(descriptor).st_ino, directories[0])
            return sync(descriptor)

        with patch.object(backup_sqlite.os, 'link', side_effect=record_link):
            with patch.object(backup_sqlite.os, 'fsync', side_effect=record_sync):
                backup_sqlite.backup(self.source, self.destination)
        self.assertEqual(len(directories), 1)

    def test_cli_reports_failure_without_traceback(self):
        self.destination.write_text('keep')
        with redirect_stderr(io.StringIO()) as output:
            self.assertEqual(backup_sqlite.main([str(self.source), str(self.destination)]), 1)
        self.assertIn('FAIL', output.getvalue())
        self.assertNotIn('Traceback', output.getvalue())
        self.assertEqual(self.destination.read_text(), 'keep')


if __name__ == '__main__':
    unittest.main()
