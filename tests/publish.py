"""Acceptance tests for the native POSIX publication helper."""

import ctypes
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "native" / "publish.c"


class PublishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build_dir = tempfile.TemporaryDirectory()
        cls.library = Path(cls.build_dir.name) / "libpublish.dylib"
        subprocess.run(
            [
                "cc",
                "-dynamiclib",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-o",
                str(cls.library),
                str(SOURCE),
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        cls.lib = ctypes.CDLL(str(cls.library))
        cls.lib.vena_begin.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
        cls.lib.vena_begin.restype = ctypes.c_int32
        cls.lib.vena_finish.argtypes = [
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_int32,
            ctypes.c_int32,
        ]
        cls.lib.vena_finish.restype = ctypes.c_int32

    @classmethod
    def tearDownClass(cls):
        cls.build_dir.cleanup()

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)
        self.db = self.root / "index.db"
        self.lock = Path(str(self.db) + ".lock")
        self.next = Path(str(self.db) + ".next")
        self.lock_fd = None
        self.addCleanup(self.close_lock)

    def close_lock(self):
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None

    @staticmethod
    def encoded(path):
        return os.fsencode(str(path))

    def begin(self, path=None):
        path = path or self.db
        raw = self.encoded(path)
        fd = self.lib.vena_begin(raw, len(raw))
        if fd >= 0:
            self.lock_fd = fd
        return fd

    def finish(self, fd, publish, path=None):
        path = path or self.db
        raw = self.encoded(path)
        result = self.lib.vena_finish(raw, len(raw), fd, publish)
        if fd == self.lock_fd:
            self.lock_fd = None
        return result

    def write_next(self, data):
        with self.next.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())

    def sidecar(self, base, suffix):
        return Path(str(base) + suffix)

    def test_publish_and_rollback(self):
        self.db.write_bytes(b"old snapshot")
        fd = self.begin()
        self.assertGreaterEqual(fd, 0)
        self.assertTrue(self.lock.exists())
        self.assertEqual(self.next.read_bytes(), b"old snapshot")
        self.assertEqual(stat.S_IMODE(self.next.stat().st_mode), 0o600)

        self.write_next(b"new snapshot")
        self.assertEqual(self.finish(fd, 1), 0)
        self.assertEqual(self.db.read_bytes(), b"new snapshot")
        self.assertFalse(self.next.exists())
        self.assertTrue(self.lock.exists())

        fd = self.begin()
        self.assertGreaterEqual(fd, 0)
        self.write_next(b"discarded snapshot")
        self.assertEqual(self.finish(fd, 0), 0)
        self.assertEqual(self.db.read_bytes(), b"new snapshot")
        self.assertFalse(self.next.exists())
        self.assertTrue(self.lock.exists())

    def test_foreign_staging_files_survive(self):
        for path in (self.next, self.sidecar(self.next, "-journal")):
            path.write_bytes(b"unrelated")
            self.assertEqual(self.begin(), -1)
            self.assertEqual(path.read_bytes(), b"unrelated")
            path.unlink()

    def test_lock_timeout_and_release(self):
        held = os.open(self.lock, os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)
        started = time.monotonic()
        self.assertEqual(self.begin(), -2)
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 1.5)
        self.assertLess(elapsed, 5.0)
        self.assertFalse(self.next.exists())

        fcntl.flock(held, fcntl.LOCK_UN)
        fd = self.begin()
        self.assertGreaterEqual(fd, 0)
        self.assertEqual(self.finish(fd, 0), 0)

    def test_reader_keeps_old_inode(self):
        self.db.write_bytes(b"old inode")
        reader = os.open(self.db, os.O_RDONLY)
        self.addCleanup(os.close, reader)
        fd = self.begin()
        self.assertGreaterEqual(fd, 0)
        self.write_next(b"new inode")
        self.assertEqual(self.finish(fd, 1), 0)

        self.assertEqual(self.db.read_bytes(), b"new inode")
        os.lseek(reader, 0, os.SEEK_SET)
        self.assertEqual(os.read(reader, 9), b"old inode")

    def test_killed_writer_is_recovered(self):
        self.db.write_bytes(b"committed snapshot")
        child = r"""
import ctypes
import os
import sys

lib = ctypes.CDLL(sys.argv[1])
lib.vena_begin.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
lib.vena_begin.restype = ctypes.c_int32
path = os.fsencode(sys.argv[2])
fd = lib.vena_begin(path, len(path))
if fd < 0:
    os._exit(2)
with open(sys.argv[2] + '.next', 'wb') as stream:
    stream.write(b'partial')
for suffix in ('-journal', '-wal', '-shm'):
    with open(sys.argv[2] + '.next' + suffix, 'wb') as stream:
        stream.write(b'stale')
os._exit(0)
"""
        process = subprocess.run(
            [sys.executable, "-c", child, str(self.library), str(self.db)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(self.db.read_bytes(), b"committed snapshot")
        self.assertTrue(self.next.exists())

        fd = self.begin()
        self.assertGreaterEqual(fd, 0)
        self.assertEqual(self.next.read_bytes(), b"committed snapshot")
        for suffix in ("-journal", "-wal", "-shm"):
            self.assertFalse(self.sidecar(self.next, suffix).exists())
        self.assertEqual(self.finish(fd, 0), 0)
        self.assertEqual(self.db.read_bytes(), b"committed snapshot")

    def test_rejects_live_sidecars_and_symlinks(self):
        self.db.write_bytes(b"snapshot")
        for suffix in ("-journal", "-wal"):
            sidecar = self.sidecar(self.db, suffix)
            sidecar.write_bytes(b"live")
            self.assertEqual(self.begin(), -1)
            self.assertFalse(self.next.exists())
            sidecar.unlink()

        target = self.root / "target.db"
        target.write_bytes(b"target")
        self.db.unlink()
        self.db.symlink_to(target)
        self.assertEqual(self.begin(), -1)
        self.assertFalse(self.next.exists())

        self.db.unlink()
        self.db.mkdir()
        self.assertEqual(self.begin(), -1)
        self.assertFalse(self.next.exists())


if __name__ == "__main__":
    unittest.main()
