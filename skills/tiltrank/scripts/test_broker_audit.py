"""Offline receipt-store regression checks using temporary stores."""

import errno
import json
import os
import stat
import tempfile
import threading
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

import host_broker
from host_broker import (
    GENESIS,
    AuthorityStore,
    HostBroker,
    MockObserver,
    StoreAppendError,
)

TIMEOUT = 10
NOTE = {"kind": "event", "event": "note"}


class ContendedLock:
    """Signal after a contender actually tries and fails to acquire the lock."""

    def __init__(self, lock, blocked):
        self.lock = lock
        self.blocked = blocked

    def __enter__(self):
        if self.lock.acquire(blocking=False):
            return
        self.blocked[threading.current_thread().name].set()
        if not self.lock.acquire(timeout=TIMEOUT):
            raise AssertionError("lock was not released")

    def __exit__(self, *exc):
        self.lock.release()


def start_thread(name, call):
    result = Future()

    def run():
        try:
            result.set_result(call())
        except BaseException as exc:
            result.set_exception(exc)

    threading.Thread(name=name, target=run, daemon=True).start()
    return result


class BrokerAuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def store(self, path):
        return AuthorityStore(path / "receipts.log", secret=b"test-key")

    def test_constructors_sync_shared_ancestor_before_writing(self):
        shared = self.root / "shared"
        created, release, sibling_blocked = (threading.Event() for _ in range(3))
        ancestor_synced = threading.Event()
        root_syncs = []
        mkdir, sync = os.mkdir, host_broker._fsync_dir

        def pause_after_mkdir(path, *args, **kwargs):
            mkdir(path, *args, **kwargs)
            if Path(path) == shared:
                created.set()
                self.assertTrue(release.wait(TIMEOUT), "mkdir was not released")

        def sync_parent(path):
            if path == self.root:
                root_syncs.append(path)
                if len(root_syncs) == 1:
                    raise OSError(errno.EIO, "shared ancestor sync failed")
            sync(path)
            if path == self.root:
                ancestor_synced.set()

        def construct_and_append(leaf):
            store = self.store(shared / leaf)
            self.assertTrue(ancestor_synced.is_set())
            store.append(NOTE)
            return store.verify()

        lock = ContendedLock(
            host_broker._LEDGER.construction_lock, {"sibling": sibling_blocked}
        )
        with (
            patch.object(os, "mkdir", side_effect=pause_after_mkdir),
            patch.object(host_broker, "_fsync_dir", side_effect=sync_parent),
            patch.object(host_broker._LEDGER, "construction_lock", lock),
        ):
            first = start_thread("first", lambda: construct_and_append("first"))
            try:
                self.assertTrue(created.wait(TIMEOUT), "first mkdir did not run")
                sibling = start_thread(
                    "sibling", lambda: construct_and_append("sibling")
                )
                self.assertTrue(
                    sibling_blocked.wait(TIMEOUT), "sibling did not contend"
                )
            finally:
                release.set()
                with self.assertRaisesRegex(OSError, "shared ancestor sync failed"):
                    first.result(TIMEOUT)
            self.assertTrue(sibling.result(TIMEOUT))
        self.assertEqual(root_syncs, [self.root, self.root])
        self.assertFalse((shared / "first" / "receipts.log").exists())

    def test_read_and_repair_wait_for_head_publication(self):
        writer, reader, repairer = (self.store(self.root) for _ in range(3))
        writer.append(NOTE)
        syncing, release = threading.Event(), threading.Event()
        blocked = {name: threading.Event() for name in ("reader", "repairer")}
        sync, lock_for = host_broker._fsync_dir, host_broker._LEDGER.lock

        def pause_before_sync(path):
            syncing.set()
            self.assertTrue(release.wait(TIMEOUT), "directory sync was not released")
            sync(path)

        def lock(directory):
            return ContendedLock(lock_for(directory), blocked)

        jobs = []
        with (
            patch.object(host_broker, "_fsync_dir", side_effect=pause_before_sync),
            patch.object(host_broker._LEDGER, "lock", side_effect=lock),
        ):
            publication = start_thread("writer", lambda: writer.append(NOTE))
            try:
                self.assertTrue(
                    syncing.wait(TIMEOUT), "writer did not reach directory sync"
                )
                self.assertEqual(json.loads(writer.head_path.read_bytes())["seq"], 2)
                self.assertTrue(host_broker._LEDGER.entries_pending(self.root))
                jobs.append(start_thread("reader", reader.verified_records))
                jobs.append(start_thread("repairer", repairer.repair_head))
                for name, blocked_event in blocked.items():
                    self.assertTrue(
                        blocked_event.wait(TIMEOUT), f"{name} did not contend"
                    )
            finally:
                release.set()
                newest = publication.result(TIMEOUT)
                results = [job.result(TIMEOUT) for job in jobs]
        rows, repaired = results
        self.assertTrue(repaired)
        self.assertEqual(rows[-1], newest)
        self.assertFalse(host_broker._LEDGER.entries_pending(self.root))

    def test_head_metadata_error(self):
        self.check_head_failure("fstat")

    def test_head_read_error(self):
        self.check_head_failure("read")

    def check_head_failure(self, operation):
        # Use an empty store with a valid head so treating a fault as absence
        # would otherwise let verification succeed and append write a new head.
        store = self.store(self.root)
        self.assertEqual(store._head_status(), ("absent", None))
        store._write_anchor(0, GENESIS)
        before = store.head_path.read_bytes()
        head_fd = None
        real_open, real_operation = os.open, getattr(os, operation)

        def open_file(path, *args, **kwargs):
            nonlocal head_fd
            fd = real_open(path, *args, **kwargs)
            if Path(path) == store.head_path:
                head_fd = fd
            elif fd == head_fd:
                head_fd = None
            return fd

        for code in (errno.EIO, errno.ENOENT):
            with self.subTest(errno=code):
                hits = []

                def fail(fd, *args):
                    if fd == head_fd:
                        hits.append(fd)
                        raise OSError(code, "injected head descriptor failure")
                    return real_operation(fd, *args)

                with (
                    patch.object(os, "open", side_effect=open_file),
                    patch.object(os, operation, side_effect=fail),
                ):
                    self.assertEqual(store._head_status(), ("unreadable", None))
                    self.assertFalse(store.verify())
                    self.assertFalse(HostBroker(store, MockObserver()).store_ok)
                    with self.assertRaises(StoreAppendError) as refused:
                        store.append(NOTE)
                    self.assertIs(refused.exception.committed, False)
                    self.assertTrue(refused.exception.unverified)
                self.assertTrue(hits)
                self.assertEqual(store.head_path.read_bytes(), before)
                self.assertFalse(store.path.exists())
                self.assertTrue(store.verify())

    def test_failed_new_log_validation_leaves_entry_pending(self):
        writer, reader = self.store(self.root), self.store(self.root)
        open_file, fstat = os.open, os.fstat
        created_fd = None

        def observe_open(path, flags, *args, **kwargs):
            nonlocal created_fd
            fd = open_file(path, flags, *args, **kwargs)
            if Path(path) == writer.path and flags & os.O_CREAT:
                created_fd = fd
            return fd

        def fail_metadata(fd):
            if fd == created_fd:
                raise OSError(errno.EIO, "new log descriptor metadata failed")
            return fstat(fd)

        with (
            patch.object(os, "open", side_effect=observe_open),
            patch.object(os, "fstat", side_effect=fail_metadata),
        ):
            with self.assertRaisesRegex(
                StoreAppendError, "new log descriptor"
            ) as failed:
                writer.append(NOTE)
        self.assertIs(failed.exception.committed, False)
        self.assertEqual(writer.path.read_bytes(), b"")
        self.assertFalse(reader.verify())
        self.assertTrue(failed.exception.unverified)
        with self.assertRaises(StoreAppendError):
            reader.append(NOTE)
        with patch.object(
            host_broker, "_fsync_dir", wraps=host_broker._fsync_dir
        ) as sync:
            self.assertTrue(reader.repair_head())
            sync.assert_called_once_with(self.root)
        self.assertEqual(reader.verified_records(), [])
        self.assertEqual(writer.append(NOTE)["seq"], 1)
        self.assertTrue(reader.verify())

    def test_append_reads_and_syncs_the_validated_regular_descriptor(self):
        store = self.store(self.root)
        store.append(NOTE)
        real_open, real_fstat, real_read, real_fsync = (
            os.open,
            os.fstat,
            os.read,
            os.fsync,
        )
        trace = []
        log_fd = None

        def open_file(path, flags, *args, **kwargs):
            nonlocal log_fd
            fd = real_open(path, flags, *args, **kwargs)
            if fd == log_fd:
                log_fd = None
            if Path(path) == store.path:
                log_fd = fd
                trace.append("open")
                for name in ("O_NOFOLLOW", "O_NONBLOCK"):
                    flag = getattr(os, name, 0)
                    self.assertEqual(flags & flag, flag)
            return fd

        def fstat(fd):
            metadata = real_fstat(fd)
            if fd == log_fd:
                self.assertTrue(stat.S_ISREG(metadata.st_mode))
                trace.append("validate")
            return metadata

        def read(fd, size):
            data = real_read(fd, size)
            if fd == log_fd and data:
                trace.append("read")
            return data

        def sync(fd):
            if fd == log_fd:
                trace.append("sync")
            real_fsync(fd)

        with (
            patch.object(os, "open", side_effect=open_file),
            patch.object(os, "fstat", side_effect=fstat),
            patch.object(os, "read", side_effect=read),
            patch.object(os, "fsync", side_effect=sync),
        ):
            newest = store.append(NOTE)
        self.assertEqual(trace, ["open", "validate", "read", "sync"])
        self.assertEqual(store.verified_records()[-1], newest)

    def test_nonregular_descriptor_is_rejected_before_read(self):
        store = self.store(self.root)
        store.append(NOTE)
        before = store.path.read_bytes()
        metadata = os.stat(store.path)
        nonregular = os.stat_result((stat.S_IFDIR, *metadata[1:]))
        with (
            patch.object(os, "fstat", return_value=nonregular) as fstat,
            patch.object(os, "read", wraps=os.read) as read,
        ):
            with self.assertRaisesRegex(OSError, "not a regular file"):
                store._read_text()
            fstat.assert_called_once()
            read.assert_not_called()
        self.assertEqual(store.path.read_bytes(), before)
        self.assertTrue(store.verify())


if __name__ == "__main__":
    unittest.main()
