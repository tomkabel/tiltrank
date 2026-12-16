#!/usr/bin/env python3
"""Host-owned decision transaction and append-only receipt store (Phase 12a/12b).

The scorer is a decision aid, not an authority (SECURITY.md). This module is the
optional transaction a host may use when it *does* intend to execute a decision:
the host freezes the actor, decision id, revision, eligible options and evidence
digest; the scorer returns a typed verdict; the host observes the user's answer;
and confirmation becomes a single-use grant bound to one operation, argument
digest, target, expiry, actor and eligible revision. The effect is applied by a
mock observer, verified independently, and recorded as an authenticated receipt.

Design rules enforced here:

* A grant is a capability, not a sentence. Model narration, a plain string or an
  arbitrary dict is never a grant.
* Receipts live in an append-only JSONL store outside the model worker. Rows are
  authenticated with an HMAC the worker never sees, so tampering is detected
  even when the plain content digest is recomputed.
* Every effect is one-use. The effect intent is written to the store before the
  effect runs, so an unknown or mismatching final state survives a restart and
  must be reconciled before any new grant for that decision can be issued.
* "Verified" means the independently observed final state equals the state the
  grant authorized, not merely that something was observed.
* A legacy ``{"kind": "decision"}`` JSONL row is readable as unverified advisory
  history; ``verify_record`` returns False for it and for any receipt missing a
  valid MAC.
"""

from __future__ import annotations

import errno
import hashlib
import hmac
import json
import math
import os
import secrets
import stat
import threading
from pathlib import Path

GENESIS = "genesis"
_INTENT_EVENT = "pending_reconcile"
_DONE_EVENT = "effect_done"
_APPLIED_EVENT = "effect_applied"
_PENDING_FIELDS = (
    "decision_id",
    "target",
    "expected_digest",
    "dedup_id",
    "revision",
    "pick_id",
    "operation",
    "argument_digest",
    "actor",
    "standing",
)
_AUTHENTIC_KINDS = ("receipt", "event", "standing")
_RECEIPT_FIELDS = (
    "kind",
    "decision_id",
    "revision",
    "pick_id",
    "operation",
    "target",
    "argument_digest",
    "actor",
    "dedup_id",
    "verified_final_state",
    "ts",
)


def _canonical(value: object) -> bytes:
    """A stable byte form for digests. Never the display form."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def argument_digest(arguments: object) -> str:
    """Digest of the exact arguments a grant authorizes."""
    return _sha256(_canonical(arguments))


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _state_digest(value: object) -> str | None:
    """Type-sensitive digest of a state value; None when it has no JSON form.

    ``1``, ``1.0`` and ``True`` digest differently, so an observer reporting a
    lookalike value never matches the authorized one.
    """
    try:
        return _sha256(_canonical(value))
    except (TypeError, ValueError):
        return None


def _denied(reason: str) -> dict:
    return {"status": "denied", "receipt": None, "reason": reason}


class StoreAppendError(Exception):
    """An authority-store append failed.

    ``committed`` is ``False`` when the failure provably happened before the
    log was opened for writing, and ``None`` when the row may have been written.
    ``unverified`` is True when the append was refused because the log on disk
    does not verify (a broken chain, a torn tail, a head that does not anchor
    the last row): nothing was written, but the store must not be trusted
    again until a ``recover()`` verifies it.
    """

    def __init__(self, message: str, committed: bool | None, unverified: bool = False):
        super().__init__(message)
        self.committed = committed
        self.unverified = unverified


def _mac_equal(expected: str, mac: object) -> bool:
    """Constant-time MAC comparison that never raises on stored data.

    ``hmac.compare_digest`` raises TypeError for a non-ASCII ``str``; a MAC
    read from the store is untrusted data, so anything but an ASCII string is
    simply not a valid MAC.
    """
    if not isinstance(mac, str) or not mac.isascii():
        return False
    return hmac.compare_digest(expected, mac)


class _Absent:
    """An observed target with no value at all, distinct from a stored None."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "ABSENT"


ABSENT = _Absent()


def _matches(observed: object, expected_digest: object) -> bool:
    """True only when an observed value is exactly the authorized one."""
    if observed is ABSENT:
        return False
    return _state_digest(observed) == expected_digest


def _fsync_dir(directory: Path) -> None:
    """Make a create or rename in ``directory`` durable (POSIX).

    Windows cannot open a directory for fsync and NTFS journals the rename
    itself, so it is skipped there; a filesystem that rejects directory fsync
    as unsupported is treated the same way. Any other error propagates.
    """
    if os.name == "nt":
        return
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError as exc:
        if exc.errno in _FSYNC_UNSUPPORTED:
            return
        raise
    try:
        os.fsync(fd)
    except OSError as exc:
        if exc.errno not in _FSYNC_UNSUPPORTED:
            raise
    finally:
        os.close(fd)


def _resolved(path: Path) -> Path:
    """``path`` with every symlink resolved, so aliases name one file."""
    return Path(os.path.realpath(os.fspath(path)))


def _path_key(path: Path) -> str:
    """A process-wide identity for a file or directory, stable across stores
    and across symlinked names of the same file."""
    return os.path.normcase(os.fspath(_resolved(path)))


class _DurabilityLedger:
    """Process-wide facts about what is not known to be durable.

    A failed fsync is a fact about the file or directory, not about the
    AuthorityStore object that saw it fail, nor about the name it was opened
    under: every entry is keyed by the symlink-resolved path, so a new store in
    the same process, opened through any alias, inherits it. One ledger holds
    all three kinds, and ``AuthorityStore._verified_of`` (the single snapshot
    every verify, append, repair, recover and closed lookup reads) consults it:

    * ``dirs``: directories whose entry in their parent is not known durable
      (created, parent sync not yet succeeded). Every store construction
      resyncs their parents before anything is recorded inside them.
    * ``rows``: per log, payload digests of rows whose write or fsync failed.
      A snapshot containing one never verifies in this process: a retried
      fsync after a failed one proves nothing (Linux may have marked the
      dirty pages clean and still serve them from the page cache). Only a
      fresh process (``forget``) starts without them.
    * ``entries``: store directories whose own entries (the log's creation,
      the head's rename) were made but whose directory sync failed, so they
      may not survive a crash. Snapshots there verify again only after a later
      directory sync succeeds (``entries_synced``). Directory syncs are
      retried, exactly as for ``dirs``; row data is not (``rows``).

    ``lock(directory)`` is one re-entrant lock per resolved store directory.
    Every store on that directory holds it across an append, a repair, a head
    publication (mark, rename, directory sync) and a snapshot (head read and
    ledger check), so within a process no reader sees a renamed head between
    its rename and its sync, and no repair's sync clears a mark a concurrent
    writer set before its rename. Ordering across processes is out of scope.
    """

    def __init__(self) -> None:
        self.dirs: set[str] = set()
        self.construction_lock = threading.Lock()
        self._rows: dict[str, set[str]] = {}
        self._entries: set[str] = set()
        self._locks: dict[str, threading.RLock] = {}
        self._guard = threading.Lock()

    def lock(self, directory: Path) -> threading.RLock:
        key = _path_key(directory)
        with self._guard:
            found = self._locks.get(key)
            if found is None:
                found = self._locks[key] = threading.RLock()
            return found

    def rows(self, log: Path) -> set[str]:
        return self._rows.setdefault(_path_key(log), set())

    def row_unsynced(self, log: Path, payload_digest: str) -> None:
        self.rows(log).add(payload_digest)

    def entries_unsynced(self, directory: Path) -> None:
        self._entries.add(_path_key(directory))

    def entries_synced(self, directory: Path) -> None:
        self._entries.discard(_path_key(directory))

    def entries_pending(self, directory: Path) -> bool:
        return _path_key(directory) in self._entries

    def blocks(self, log: Path, chain: list[dict]) -> bool:
        """True when this process knows part of the snapshot is not durable."""
        if self.entries_pending(log.parent):
            return True
        unsynced = self._rows.get(_path_key(log))
        return bool(unsynced) and any(
            row.get("payload_digest") in unsynced for row in chain
        )

    def forget(self, log: Path) -> None:
        """Drop what this process knows about ``log`` and its directory: the
        state a fresh process starts in (verifiers use it to model a restart)."""
        self._rows.pop(_path_key(log), None)
        self._entries.discard(_path_key(Path(log).parent))


_LEDGER = _DurabilityLedger()


def _make_dirs_durable(directory: Path) -> None:
    """Create ``directory`` (and missing ancestors) so the entries survive a crash.

    The path is symlink-resolved first, so the entries synced are the ones
    that hold the store, and the ledger is shared by every alias. ``mkdir``
    only makes a new directory's entry durable once its parent is synced.
    Missing directories are created one at a time, shallowest first, and each
    is registered as unconfirmed the moment it exists, before its child is
    attempted, so a failure partway leaves every created ancestor on record.
    Parents are then synced deepest first over the whole chain. A directory
    whose parent sync failed (here, or in an earlier construction in this
    process) stays unconfirmed: its parent is synced again on every later
    construction until one succeeds, and the failure is raised meanwhile, so
    no store treats an unconfirmed directory as durable. Directories that
    already existed and were never unconfirmed are left alone. Construction
    is serialized within this process, including across different leaves.
    """
    with _LEDGER.construction_lock:
        directory = _resolved(directory)
        missing: list[Path] = []
        probe = directory
        while not probe.exists():
            missing.append(probe)
            if probe.parent == probe:
                break
            probe = probe.parent
        for entry in reversed(missing):
            try:
                os.mkdir(entry)
            except FileExistsError:
                if not entry.is_dir():
                    raise
            _LEDGER.dirs.add(_path_key(entry))
        # Deepest first, including ancestors left unconfirmed by a failure.
        for entry in [directory, *directory.parents]:
            key = _path_key(entry)
            if key not in _LEDGER.dirs:
                continue
            _fsync_dir(entry.parent)  # raises: the entry stays unconfirmed
            _LEDGER.dirs.discard(key)


_FSYNC_UNSUPPORTED = frozenset(
    code
    for code in (
        getattr(errno, "EINVAL", None),
        getattr(errno, "ENOTSUP", None),
        getattr(errno, "EOPNOTSUPP", None),
    )
    if code is not None
)


class AuthorityStore:
    """Append-only, MAC-authenticated JSONL receipt store.

    The secret is host-side only: it is held in memory, never serialized into
    the file, and the model worker is documented as having neither the path nor
    the secret. Each row carries ``seq`` and ``prev`` so a deleted or reordered
    row breaks the chain, plus ``payload_digest`` and ``mac`` so an edited row
    breaks authentication even when the plain digest is recomputed.
    """

    def __init__(self, path: Path, secret: bytes):
        if not isinstance(secret, (bytes, bytearray)) or not secret:
            raise ValueError("secret must be non-empty bytes")
        # The directory is symlink-resolved once, here, so the files written,
        # the files fsynced and the directory synced after a create or rename
        # are all the same entries, whatever alias the caller used. The log
        # and head names themselves must not be symlinks (``_file_symlinks``):
        # a rename over a symlinked head would replace the link, not the file,
        # and a sync of this directory would not cover the target's entry.
        given = Path(path)
        self.path = _resolved(given.parent) / given.name
        # The tail anchor is a sidecar, never part of the append-only log: it
        # lets verify() distinguish "this is the whole chain" from "the newest
        # rows were truncated". It contains the last seq and payload digest plus
        # an HMAC over them; the secret itself is never written.
        self.head_path = Path(str(self.path) + ".head")
        self._secret = bytes(secret)
        # The row this process wrote whose head update then failed. It is the
        # only in-memory knowledge repair_head() trusts beyond the files.
        self._unanchored: dict | None = None
        _make_dirs_durable(self.path.parent)

    def _file_symlinks(self) -> bool:
        """True when the log or the head is itself a symlink. Such a store is
        never verified and never written: its entries live in a directory this
        store does not sync, so nothing about their durability is known."""
        return os.path.islink(self.path) or os.path.islink(self.head_path)

    def _lock(self) -> threading.RLock:
        return _LEDGER.lock(self.path.parent)

    @staticmethod
    def _open_regular(path: Path, flags: int, mode: int = 0o666) -> int | None:
        """Open one regular file and keep the validated descriptor for I/O."""
        safe_flags = flags
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        nonblock = getattr(os, "O_NONBLOCK", 0)
        safe_flags |= nofollow | nonblock | getattr(os, "O_BINARY", 0)
        if not nofollow:
            try:
                if stat.S_ISLNK(os.lstat(path).st_mode):
                    raise OSError(errno.ELOOP, "refusing to open a symlink", str(path))
            except FileNotFoundError:
                if not flags & os.O_CREAT:
                    return None
        try:
            fd = os.open(path, safe_flags, mode)
        except FileNotFoundError:
            return None
        try:
            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode):
                raise OSError(errno.EINVAL, "not a regular file", str(path))
            if not nofollow:
                # shortcut: post-open checks cannot make no-follow atomic; use
                # a platform API with atomic no-follow semantics if required.
                current = os.lstat(path)
                if not stat.S_ISREG(current.st_mode) or (
                    current.st_dev,
                    current.st_ino,
                ) != (opened.st_dev, opened.st_ino):
                    raise OSError(errno.ELOOP, "path changed during open", str(path))
            return fd
        except BaseException:
            os.close(fd)
            raise

    @classmethod
    def _read_regular(cls, path: Path) -> tuple[bool, str]:
        fd = cls._open_regular(path, os.O_RDONLY)
        if fd is None:
            return False, ""
        try:
            return True, cls._read_fd(fd)
        finally:
            os.close(fd)

    @staticmethod
    def _read_fd(fd: int) -> str:
        chunks = []
        while data := os.read(fd, 65536):
            chunks.append(data)
        return b"".join(chunks).decode("utf-8")

    @property
    def _unsynced(self) -> set[str]:
        """Payload digests of rows whose write or fsync failed in this
        process, shared by every store on this log under any name. Read from
        the ledger each time, never cached, so every store sees one truth."""
        return _LEDGER.rows(self.path)

    def _mac(self, payload_digest: str, prev: str) -> str:
        message = f"{payload_digest}\n{prev}".encode("utf-8")
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def _anchor_mac(self, seq: int, payload_digest: str) -> str:
        message = f"anchor\n{seq}\n{payload_digest}".encode("utf-8")
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def _sync_entries(self) -> None:
        """Sync the store directory, so the log's creation and the head's
        rename survive a crash. A failure leaves the directory on the ledger
        (every snapshot unverified) until a later sync here succeeds."""
        try:
            _fsync_dir(self.path.parent)
        except BaseException:
            _LEDGER.entries_unsynced(self.path.parent)
            raise
        _LEDGER.entries_synced(self.path.parent)

    def _write_head(self, record: dict) -> None:
        self._write_anchor(record["seq"], record["payload_digest"])

    def _write_anchor(self, seq: int, payload_digest: str) -> None:
        """Replace the signed head atomically; a failure keeps the old one.

        The new head is written and flushed to a temporary file in the same
        directory, then moved over the old head with ``os.replace`` (atomic on
        POSIX and Windows). A crash or storage error at any point leaves the
        predecessor head intact, so ``repair_head()`` can still see the one-row
        lag a lost update explains, instead of a missing or torn head.
        """
        head = {
            "seq": seq,
            "payload_digest": payload_digest,
            "mac": self._anchor_mac(seq, payload_digest),
        }
        data = json.dumps(head, sort_keys=True, ensure_ascii=False) + "\n"
        tmp = self.head_path.with_name(
            f"{self.head_path.name}.{secrets.token_hex(8)}.tmp"
        )
        if self._file_symlinks():
            raise OSError("refusing to replace a symlinked head")
        try:
            fd = self._open_regular(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            if fd is None:
                raise FileNotFoundError(tmp)
            try:
                handle = os.fdopen(fd, "w", encoding="utf-8", newline="\n")
            except BaseException:
                os.close(fd)
                raise
            with handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
        # The rename lives in the directory entry, so the new head is not
        # published until the directory sync after it succeeds. The store
        # directory goes on the ledger *before* the rename, so no reader in
        # this process can verify the new head in the window between the
        # rename and the sync. If the rename itself fails, the predecessor head
        # is untouched (os.replace is atomic), so the mark is withdrawn unless
        # it was already there from an earlier unsynced rename. The store
        # directory's lock is held from the mark to the sync, so a concurrent
        # repair's directory sync cannot clear the mark before the rename, and
        # a concurrent snapshot cannot read the new head before its sync.
        with self._lock():
            already = _LEDGER.entries_pending(self.path.parent)
            _LEDGER.entries_unsynced(self.path.parent)
            try:
                os.replace(tmp, self.head_path)
            except BaseException:
                if not already:
                    _LEDGER.entries_synced(self.path.parent)
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            # Clears the mark only when the sync succeeds; a failure leaves
            # it, and only repair_head() (via recover/reconcile) retries it.
            self._sync_entries()

    def _read_head(self) -> dict | None:
        """The signed head, or None when absent, unreadable or forged."""
        return self._head_status()[1]

    def _head_status(self) -> tuple[str, dict | None]:
        """``(status, head)`` from one read of the signed head.

        ``status`` is ``"absent"`` only when the head file is confirmed not to
        exist (``FileNotFoundError``). Any other read error (EIO, EACCES, a
        path component that is not a directory) is ``"unreadable"``: the head
        may exist, so it is never mistaken for a new, empty store. A head that
        reads but does not decode, or whose MAC fails, is ``"invalid"``; a good
        one is ``"valid"`` and returned.

        ``seq == 0`` is the genesis head written before the first row: it says
        "this store exists and is empty", so the first row's lost head update
        is the same recognisable one-row lag as any later one.
        """
        try:
            present, raw = self._read_regular(self.head_path)
            if not present:
                return "absent", None
        except FileNotFoundError:
            return "absent", None
        except (OSError, ValueError):
            # An I/O or metadata error, or invalid UTF-8: the head's existence
            # and content are both unknown.
            return "unreadable", None
        try:
            head = json.loads(raw)
        except (ValueError, RecursionError):
            # Undecodable, or nested past the decoder's limit: nothing this
            # store signed, so the head is unverified.
            return "invalid", None
        checked = self._checked_head(head)
        return ("valid", checked) if checked is not None else ("invalid", None)

    def _checked_head(self, head: object) -> dict | None:
        if not isinstance(head, dict):
            return None
        seq = head.get("seq")
        digest = head.get("payload_digest")
        mac = head.get("mac")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
            return None
        if not isinstance(digest, str) or not isinstance(mac, str):
            return None
        if seq == 0 and digest != GENESIS:
            return None
        try:
            expected = self._anchor_mac(seq, digest)
        except UnicodeEncodeError:
            # A JSON "\ud800" escape decodes to a lone surrogate that has no
            # UTF-8 form: such a head was never signed by this store.
            return None
        if not _mac_equal(expected, mac):
            return None
        return head

    def _read_text(self) -> str:
        """The whole log. Raises OSError or UnicodeDecodeError when unreadable;
        every caller that answers from the log treats that as unverified.
        A symlinked or non-regular log raises before its contents are read."""
        present, text = self._read_regular(self.path)
        if not present:
            return ""
        return text

    def _try_read_text(self) -> str | None:
        """The whole log, or None when it cannot be read or decoded."""
        try:
            return self._read_text()
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _split(text: str) -> list[str]:
        # Split on the writer's "\n" only. str.splitlines() would also break on
        # U+2028, U+2029 and U+0085, which json.dumps(ensure_ascii=False) leaves
        # inside a row, and tear one authenticated record into two bad halves.
        return [line for line in text.split("\n") if line.strip()]

    @staticmethod
    def _framed(text: str) -> bool:
        """Every row ends with its "\\n", so the next append starts a new row."""
        return not text.strip() or text.endswith("\n")

    def _lines(self) -> list[str]:
        text = self._try_read_text()
        return [] if text is None else self._split(text)

    def append(self, event: dict) -> dict:
        """Append one authenticated row, preserving every existing byte.

        Failures raise ``StoreAppendError``. ``committed is False`` means the
        failure happened before the log was opened for writing, so nothing was
        written; ``committed is None`` means bytes may have reached the log or
        the head anchor is stale, and the store's state must be re-established
        with ``verify()`` before it is trusted again.

        Preconditions are checked before anything is written, all as
        ``committed=False``. The log must be readable. A non-empty log must
        verify in full from the same read that supplies ``seq`` and ``prev``:
        every row authenticates and chains, the tail ends on a row boundary
        (an authenticated last row missing only its "\\n" is restored by
        ``repair_head()``, never by gluing the next row onto it) and the signed
        head anchors the last row (a stale or missing head is
        ``repair_head()``'s to resolve). A refusal for any of those is raised
        with ``unverified=True``. An empty log gets its signed genesis head
        first; an empty log whose head claims rows (a truncated store) is
        refused rather than re-anchored over.

        Ordering is durable: the row is flushed and fsynced (and, for a new
        log, its directory entry synced) before the head that names it is
        published, and the head's own rename is synced in its directory.

        Symlinks and non-regular files are refused (``committed=False``,
        ``unverified=True``); opened descriptors are checked before content is
        read, and nonblocking open flags prevent a FIFO from waiting for a
        peer where the platform supports them. The store directory's lock is
        held for the whole append.
        """
        if not isinstance(event, dict):
            raise ValueError(f"event must be an object, got {event!r}")
        if self._file_symlinks():
            raise StoreAppendError(
                "append refused: log or head is a symlink",
                committed=False,
                unverified=True,
            )
        with self._lock():
            return self._append_locked(event)

    def _append_locked(self, event: dict) -> dict:
        handle = None
        fd = None
        try:
            body = {
                k: v for k, v in event.items() if k not in ("payload_digest", "mac")
            }
            fd = self._open_regular(self.path, os.O_RDWR | os.O_APPEND)
            created = fd is None
            if fd is None:
                text = ""
            else:
                try:
                    handle = os.fdopen(fd, "r+", encoding="utf-8", newline="")
                    fd = None
                except BaseException:
                    os.close(fd)
                    fd = None
                    raise
                text = self._read_fd(handle.fileno())
        except Exception as exc:  # noqa: BLE001 - unreadable: nothing was learned
            if fd is not None:
                os.close(fd)
            if handle is not None:
                handle.close()
            raise StoreAppendError(
                f"append not started: {exc}", committed=False
            ) from exc
        needs_genesis = False
        try:
            lines = self._split(text)
            if self._file_symlinks():
                raise ValueError("log or head is a symlink")
            if not lines:
                if _LEDGER.entries_pending(self.path.parent):
                    raise ValueError("signed head not durably published")
                status, head = self._head_status()
                if head is None:
                    if status != "absent":
                        raise ValueError(f"head {status} over an empty log")
                    needs_genesis = True
                elif head["seq"] != 0:
                    raise ValueError("head anchors rows the log no longer has")
                prev = GENESIS
            else:
                # The whole chain, its framing and the signed head are checked
                # against the same bytes that supply seq and prev: a new row
                # is never chained onto an edited, reordered, torn or
                # unanchored log. A lost head update or a missing delimiter is
                # repair_head()'s to resolve, never the next append's.
                chain = self._verified_of(text)
                if chain is None:
                    raise ValueError("log does not verify against its signed head")
                prev = chain[-1]["payload_digest"]
        except Exception as exc:  # noqa: BLE001 - refused before writing
            if handle is not None:
                handle.close()
            raise StoreAppendError(
                f"append refused: {exc}", committed=False, unverified=True
            ) from exc
        try:
            if needs_genesis:
                self._write_anchor(0, GENESIS)
            seq = len(lines) + 1
            body["seq"] = seq
            body["prev"] = prev
            payload_digest = _sha256(_canonical(body))
            record = dict(body)
            record["payload_digest"] = payload_digest
            record["mac"] = self._mac(payload_digest, prev)
            line = json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n"
            if handle is None:
                fd = self._open_regular(
                    self.path,
                    os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL,
                )
                if fd is None:
                    raise FileNotFoundError(self.path)
                try:
                    handle = os.fdopen(fd, "a", encoding="utf-8", newline="\n")
                    fd = None
                except BaseException:
                    os.close(fd)
                    fd = None
                    raise
        except Exception as exc:  # noqa: BLE001 - nothing was written yet
            if fd is not None:
                os.close(fd)
            if handle is not None:
                handle.close()
            raise StoreAppendError(
                f"append not started: {exc}", committed=False
            ) from exc
        try:
            handle.write(line)
            # The row must be durable before the head names it, or a crash
            # could leave a signed head over a row the disk never kept.
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            handle = None
        except Exception as exc:  # noqa: BLE001 - the row may be on disk
            if handle is not None:
                try:
                    handle.close()
                except Exception:  # noqa: BLE001 - the write is already uncertain
                    pass
                handle = None
            _LEDGER.row_unsynced(self.path, record["payload_digest"])
            raise StoreAppendError(f"append uncertain: {exc}", committed=None) from exc
        if created:
            try:
                # A new log's own entry must survive a crash too.
                self._sync_entries()
            except Exception as exc:  # noqa: BLE001 - the row is synced, its entry may not be
                raise StoreAppendError(
                    f"append uncertain: log entry not synced: {exc}", committed=None
                ) from exc
        try:
            self._write_head(record)
        except Exception as exc:  # noqa: BLE001 - the row is durable, the head is not published
            # The head write, its rename, or the directory sync after the
            # rename failed. The row is durable either way, so this is the
            # repairable case (an unpublished head is on the ledger).
            self._unanchored = record
            raise StoreAppendError(
                f"append uncertain: head not updated: {exc}", committed=None
            ) from exc
        self._unanchored = None
        return record

    def records(self) -> list[dict]:
        """Every parseable row, in file order. Legacy rows are included as-is."""
        out: list[dict] = []
        for line in self._lines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                out.append(row)
        return out

    def verify_record(self, record: object) -> bool:
        """True only for an authenticated receipt/event this store wrote.

        Model narration, a legacy ``{"kind": "decision"}`` row, and a forged
        receipt without a valid MAC are all False.
        """
        if not isinstance(record, dict):
            return False
        if record.get("kind") not in _AUTHENTIC_KINDS:
            return False
        payload_digest = record.get("payload_digest")
        mac = record.get("mac")
        if not isinstance(payload_digest, str) or not isinstance(mac, str):
            return False
        seq = record.get("seq")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
            return False
        prev = record.get("prev")
        if not isinstance(prev, str):
            return False
        body = {k: v for k, v in record.items() if k not in ("payload_digest", "mac")}
        try:
            if _sha256(_canonical(body)) != payload_digest:
                return False
            expected = self._mac(payload_digest, prev)
        except (UnicodeEncodeError, ValueError, TypeError, RecursionError):
            # Stored data that cannot be put in canonical form (a lone
            # surrogate from a "\ud800" escape, a non-finite number, an
            # unserialisable or absurdly nested value) was never written by
            # this store: it is unauthenticated, not an error.
            return False
        return _mac_equal(expected, mac)

    def verify(self) -> bool:
        """Verify every row, the append-only chain, and the tail anchor.

        The anchor (``<path>.head``) records the seq and digest of the newest
        row. Without it, deleting the newest line leaves a chain that is still
        internally consistent; with it, that truncation is detected. Replacing
        both files with a consistently signed chain remains out of scope
        because the store has no external anchor.
        """
        return self.verified_records() is not None

    def verified_records(self) -> list[dict] | None:
        """One snapshot of the log, returned only when all of it verifies.

        The rows, the chain, the row framing and the signed head are checked
        against the same bytes the caller then reads, so an answer drawn from
        the returned rows can never come from a log that changed between the
        check and the lookup. None when anything fails, including a log that
        cannot be read or decoded, and a snapshot the process-wide durability
        ledger knows is not durable (a row whose sync failed, a head whose
        rename was not synced).
        """
        return self.snapshot()[0]

    def snapshot(self) -> tuple[list[dict] | None, bool]:
        """``(verified rows or None, readable)`` from one read of the log.

        ``readable`` is False when the log could not be read or decoded (an
        I/O error, invalid UTF-8): the store is unverified for this read, but
        nothing about its contents was learned, so callers need not treat it
        as tampering. A symlinked log or head is never opened and never
        verified (``(None, True)``, as before).
        """
        if self._file_symlinks():
            return None, True
        with self._lock():
            text = self._try_read_text()
            if text is None:
                return None, False
            return self._verified_of(text), True

    def _verified_of(self, text: str) -> list[dict] | None:
        chain = self._chain_of(self._split(text))
        if chain is None or not self._framed(text):
            return None
        if self._file_symlinks():
            return None
        with self._lock():
            # The head is read first and the ledger consulted after, both
            # under the store directory's lock that a head publication holds
            # from its mark to its sync: a head this read saw is one whose
            # publication had either completed or is still marked pending.
            status, head = self._head_status()
            # The one place durability knowledge is consulted: every verify,
            # append, repair, recover and closed lookup reads this snapshot.
            if _LEDGER.blocks(self.path, chain):
                return None
        if not chain:
            # An empty store verifies with a head confirmed absent (a new
            # store), or with its genesis head. An unreadable head is not
            # absence: it may anchor rows this read could not see.
            if status == "absent":
                return []
            return [] if head is not None and head["seq"] == 0 else None
        if head is None:
            return None
        if (
            head["seq"] == chain[-1]["seq"]
            and head["payload_digest"] == chain[-1]["payload_digest"]
        ):
            return chain
        return None

    def _chain_of(self, lines: list[str]) -> list[dict] | None:
        """Every row, when all of them authenticate and chain; else None."""
        prev = GENESIS
        chain: list[dict] = []
        for index, line in enumerate(lines, 1):
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                return None
            if not self.verify_record(record):
                return None
            if record.get("seq") != index or record.get("prev") != prev:
                return None
            prev = record["payload_digest"]
            chain.append(record)
        return chain

    def repair_head(self) -> bool:
        """Re-anchor a head left one row behind by a failed head write.

        The row write succeeded and the head update did not (a crash or a
        transient storage error between the two). Every row must still
        authenticate and chain, and the newest row must be the one a lost head
        update explains: the on-disk head anchors exactly the row before it
        (the signed genesis head, for a first row), or this process remembers
        writing that row over an earlier anchor. Anything else (a head ahead
        of the rows, a missing head on an existing store, a torn or edited
        row) could be truncation or tampering and stays unverified.

        Framing is repaired too: when the newest row is complete and
        authenticates but lost only its terminating "\\n" (a short write), the
        delimiter is restored before any further append can glue a row onto
        it. An incomplete object never parses, so it never authenticates and
        is never "repaired". No row is ever discarded.

        Durability: a head is published only after the log has been fsynced
        through a new descriptor (and its directory synced), so a head never
        names a row the disk was not asked to keep. If an earlier fsync of
        that row failed in the same boot, Linux may have marked its pages clean
        without writing them: the row still reads back from the page cache and
        the new fsync succeeds, yet the bytes never reach disk. A failure this
        process saw (in ``append`` or in an earlier repair, through any store
        on the same log path) is recorded process-wide and the row is never
        anchored; a failure seen by a process that has since exited cannot be
        detected, which is why a failed row fsync raises and leaves the head
        untouched instead of trusting a retry.

        A symlinked log or head is declined before either is opened. The
        store directory's lock is held for the whole repair, so its directory
        sync cannot clear a publication mark a writer set before its rename.
        Returns ``verify()``.
        """
        if self._file_symlinks():
            return False
        with self._lock():
            return self._repair_head_locked()

    def _repair_head_locked(self) -> bool:
        if self.verify():
            return True
        fd = None
        handle = None
        try:
            fd = self._open_regular(self.path, os.O_RDWR | os.O_APPEND)
            if fd is None:
                text = ""
            else:
                handle = os.fdopen(fd, "r+", encoding="utf-8", newline="")
                fd = None
                text = self._read_fd(handle.fileno())
        except (OSError, UnicodeDecodeError, ValueError):
            if fd is not None:
                os.close(fd)
            if handle is not None:
                handle.close()
            return False
        if handle is None:
            return self._repair_head_from_log(text, None)
        with handle:
            return self._repair_head_from_log(text, handle)

    def _repair_head_from_log(self, text: str, handle) -> bool:
        chain = self._chain_of(self._split(text))
        if chain is None:
            return False
        if any(row["payload_digest"] in self._unsynced for row in chain):
            # This process saw a row's own write or fsync fail; a second fsync
            # cannot establish it is on disk. Nothing is synced or published,
            # whether or not the head already names that row.
            return False
        if not chain:
            # An empty log: only a genesis head whose rename was not synced
            # can be repaired, by a directory sync that now succeeds.
            if not _LEDGER.entries_pending(self.path.parent):
                return False
            try:
                self._sync_entries()
            except OSError:
                return False
            return self.verify()
        last = chain[-1]
        head = self._read_head()
        if head is None:
            return False

        def anchors(row_seq: int, row_digest: str) -> bool:
            return head["seq"] == row_seq and head["payload_digest"] == row_digest

        current = anchors(last["seq"], last["payload_digest"])
        # The anchor a single lost head update leaves behind.
        previous = (
            anchors(0, GENESIS)
            if len(chain) == 1
            else anchors(chain[-2]["seq"], chain[-2]["payload_digest"])
        )
        remembered = self._unanchored
        if (
            remembered is not None
            and remembered.get("payload_digest") == last["payload_digest"]
        ):
            # This process wrote the newest row itself: any earlier anchor is
            # a head it failed to advance.
            earlier = anchors(0, GENESIS) or any(
                anchors(row["seq"], row["payload_digest"]) for row in chain[:-1]
            )
        else:
            # After a restart only the one-row lag is explained.
            earlier = previous
        if not (current or earlier):
            return False
        if self._file_symlinks():
            return False
        if handle is None:
            return False
        try:
            # The validated descriptor stays open from the read through the
            # durability sync; the row is never reopened by path for repair.
            if not self._framed(text):
                handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
        except OSError:
            # The same rule as append(): once a sync of this row has failed, a
            # later one that succeeds proves nothing, so no store in this
            # process may anchor or verify it (the ledger blocks every later
            # snapshot that contains it, even under a head that names it).
            _LEDGER.row_unsynced(self.path, last["payload_digest"])
            return False
        try:
            # The directory holding the log and the head: a head renamed into
            # place earlier whose own directory sync failed is published only
            # once this succeeds; until then it stays on the ledger.
            self._sync_entries()
        except OSError:
            return False
        if not current:
            try:
                self._write_head(last)
            except OSError:
                # The row is durable; publishing its head failed (the write,
                # the rename, or the directory sync after the rename, which
                # leaves the head on the ledger as unpublished). That is the
                # repairable case, so remember the row, not a sync failure.
                self._unanchored = last
                return False
        if not self.verify():
            return False
        self._unanchored = None
        return True


class MockObserver:
    """A reversible mock environment an effect can be applied to and verified in.

    ``unknown=True`` models a write whose final state cannot be observed: the
    observer returns ``None`` from ``verify`` until it is told otherwise.
    """

    def __init__(
        self,
        state: dict | None = None,
        effects: list | None = None,
        unknown: bool = False,
    ):
        self.state = dict(state or {})
        self.effects = list(effects or [])
        self.unknown = bool(unknown)

    def expected_state(
        self, operation: str, arguments: dict, target: str
    ) -> tuple[bool, object]:
        """The final state an authorized effect must leave, if derivable.

        Returns ``(supported, expected)``. The broker refuses to dispatch an
        operation whose expected state cannot be derived, because it could
        never verify that operation's effect.
        """
        if operation == "set" and isinstance(arguments, dict) and "value" in arguments:
            return True, arguments["value"]
        return False, None

    def observe(self, target: str) -> tuple[bool, object]:
        """``(known, value)``.

        ``None`` is a legitimate known value; a target that holds no value at
        all is ``ABSENT``, so an absent key never verifies a ``set None``.
        """
        if self.unknown:
            return False, None
        if target not in self.state:
            return True, ABSENT
        return True, self.state[target]

    def apply(self, operation: str, arguments: dict, target: str) -> dict:
        # Support is intentionally tiny and reversible: the only operation the
        # contract test needs is a setting write.
        if operation == "set":
            self.state[target] = arguments["value"]
        effect = {
            "operation": operation,
            "target": target,
            "arguments": dict(arguments),
        }
        self.effects.append(effect)
        return effect

    def verify(self, target: str | None = None) -> object:
        if self.unknown:
            return None
        return self.state.get(target)


def host_contract_mode(
    host: str, capabilities: dict | None = None
) -> dict[str, object]:
    """Which enforcement mode a host can actually support.

    Only an observed capability counts. Anything unproven falls back to
    advisory: the skill still advises, but the host — not the model — owns
    confirmation.
    """
    name = str(host or "").strip().lower()
    caps = capabilities if isinstance(capabilities, dict) else {}
    reason = ""
    if name == "pi":
        enforced = caps.get("tool_guard") is True
        reason = "pi tool_guard observed" if enforced else "no pi tool_guard"
    elif name == "claude":
        needed = ("pre_tool_guard", "post_tool_guard", "stop_hook")
        enforced = all(caps.get(key) is True for key in needed)
        reason = (
            "claude pre-tool, post-tool and stop hooks observed"
            if enforced
            else "claude hooks incomplete"
        )
    else:
        enforced = False
        reason = (
            "hermes has no enforced capability here"
            if name == "hermes"
            else "unknown host"
        )
    return {
        "mode": "enforced" if enforced else "advisory",
        "host": name or "unknown",
        "capabilities": dict(caps),
        "reason": reason,
    }


def _serialised(method):
    """Run a broker method under that broker's re-entrant lock.

    Grant validation, reservation, consumption and effect application share
    ``used``, ``pending``, ``standing_used`` and the decision table. Without
    one lock across the whole check-to-effect sequence, two threads holding
    the same grant could both pass the "not yet used" check and both apply.
    Re-entrant, because ``reconcile`` and ``__init__`` call ``recover``.
    """

    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    run.__name__ = method.__name__
    run.__qualname__ = method.__qualname__
    run.__doc__ = method.__doc__
    run.__wrapped__ = method
    return run


class HostBroker:
    """Freeze a decision, bind one confirmed pick to one effect, verify it."""

    def __init__(self, store: AuthorityStore, observer: MockObserver, clock=None):
        # One lock per broker serialises every public state transition, so a
        # grant or standing token applies at most once even under threads.
        self._lock = threading.RLock()
        self.store = store
        self.observer = observer
        self.clock = clock if clock is not None else (lambda: 0.0)
        self.decisions: dict[str, dict] = {}
        self.grants: dict[str, dict] = {}
        self.used: set[str] = set()
        self.pending: dict[str, dict] = {}
        self.standing: dict[str, dict] = {}
        self.standing_used: set[str] = set()
        self.store_ok = False
        self.recover()

    @staticmethod
    def decision_key(decision_id: str) -> str:
        """The reconcile handle of a confirmed decision's pending effect.

        Confirmed effects live under ``decision:<id>`` and standing effects
        under ``standing:<token>``, so neither namespace can overwrite the
        other, whatever a decision id looks like.
        """
        return f"decision:{decision_id}"

    @_serialised
    def recover(self) -> dict:
        """Re-establish authority from the store before any effect may run.

        The whole log and its signed head must verify first. A store that does
        not (a truncated tail, an edited row, an unauthenticated legacy row, an
        append whose outcome is unknown) keeps ``confirm`` and both dispatch
        paths denied as ``store-unverified`` until a later ``recover()``
        verifies it. A head left one row behind by a failed head write is
        re-anchored first (``AuthorityStore.repair_head``), and only when every
        row authenticates and chains; authority resumes only after ``verify()``
        then passes. Advisory history belongs in its own log, never in the
        authority store effects resume from. ``recover()`` never raises on
        stored data: an unreadable log, an undecodable or forged head (a bad
        MAC, a non-ASCII MAC, a lone surrogate) or an unauthenticated row
        all end here as ``store_verified: False`` with ``store_ok`` cleared,
        and recovery stops there without reading pending state from the log.

        From a verified store: every intent row consumed its grant; an intent
        without an ``effect_done`` row is still pending; an ``effect_applied``
        row is the evidence that the effect ran; and an authenticated receipt
        without a done row means only the done marker is missing, so
        ``reconcile`` appends that marker and never a second receipt.
        Decisions themselves are not persisted: a host re-freezes them after a
        restart, and ``confirm`` keeps denying any decision whose effect is
        pending.
        """
        rows = self.store.verified_records()
        if rows is None and self.store.repair_head():
            rows = self.store.verified_records()
        if rows is None:
            self.store_ok = False
            return {"store_verified": False, "pending": sorted(self.pending)}
        self.store_ok = True
        intents: dict[str, dict] = {}
        applied: set[str] = set()
        receipts: dict[str, dict] = {}
        done: set[str] = set()
        for row in rows:
            dedup_id = row.get("dedup_id")
            if not isinstance(dedup_id, str):
                continue
            if row.get("kind") == "receipt":
                receipts.setdefault(dedup_id, row)
            elif row.get("kind") == "event":
                event = row.get("event")
                if event == _INTENT_EVENT:
                    intents[dedup_id] = row
                elif event == _APPLIED_EVENT:
                    applied.add(dedup_id)
                elif event == _DONE_EVENT:
                    done.add(dedup_id)
        for dedup_id, row in intents.items():
            (self.standing_used if row.get("standing") else self.used).add(dedup_id)
            key = row.get("pending_key")
            if not isinstance(key, str):
                continue
            entry = self.pending.get(key)
            if entry is not None and entry.get("dedup_id") != dedup_id:
                continue
            if dedup_id in done:
                self.pending.pop(key, None)
                continue
            if entry is None:
                entry = {f: row.get(f) for f in _PENDING_FIELDS}
                entry["phase"] = "intent"
                self.pending[key] = entry
            if entry.get("phase") == "intent-uncertain":
                # This process never applied it: the intent row is durable,
                # the effect did not run.
                entry["phase"] = "intent-durable"
            if dedup_id in applied:
                entry["phase"] = "applied"
            if dedup_id in receipts:
                entry["receipt"] = receipts[dedup_id]
        return {
            "store_verified": True,
            "pending": sorted(self.pending),
            "consumed": len(intents),
        }

    # -- decision lifecycle ------------------------------------------------ #

    @_serialised
    def freeze(
        self,
        actor: str,
        decision_id: str,
        revision: int,
        eligible_ids: list[str],
        evidence_digest: str,
        requirements: list | None = None,
    ) -> dict:
        """Host freezes what the scorer may consider for this revision."""
        if not isinstance(decision_id, str) or not decision_id:
            raise ValueError("decision_id must be a non-empty string")
        if not isinstance(actor, str) or not actor:
            raise ValueError("actor must be a non-empty string")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise ValueError("revision must be a positive int")
        if not isinstance(eligible_ids, list) or any(
            not isinstance(x, str) or not x for x in eligible_ids
        ):
            raise ValueError("eligible_ids must be a list of non-empty strings")
        if not isinstance(evidence_digest, str) or not evidence_digest:
            raise ValueError("evidence_digest must be a non-empty string")
        if decision_id in self.decisions:
            # Freezing over a live (or cancelled) decision would silently reset
            # its revision, eligible set and cancellation. Changes go through
            # revise(); a cancelled decision stays cancelled.
            raise ValueError(
                f"decision_id {decision_id!r} is already frozen; use revise()"
            )
        decision = {
            "actor": actor,
            "decision_id": decision_id,
            "revision": revision,
            "eligible_ids": list(eligible_ids),
            "evidence_digest": evidence_digest,
            "requirements": list(requirements or []),
            "verdict": None,
            "cancelled": False,
            "offered": False,
        }
        self.decisions[decision_id] = decision
        return self._decision_view(decision)

    @_serialised
    def offer(self, decision_id: str) -> dict:
        """The host-observed offer: the exact revision and eligible set shown."""
        decision = self._require(decision_id)
        decision["offered"] = True
        view = self._decision_view(decision)
        view["options"] = list(decision["eligible_ids"])
        view["verdict"] = decision.get("verdict")
        return view

    @_serialised
    def record_verdict(self, decision_id: str, verdict: dict) -> dict:
        """Record the scorer's typed verdict. Narration is not a verdict."""
        decision = self._require(decision_id)
        if not isinstance(verdict, dict):
            raise ValueError(f"verdict must be a typed object, got {verdict!r}")
        if "recommended" not in verdict:
            raise ValueError("verdict must carry a 'recommended' field")
        decision["verdict"] = json.loads(json.dumps(verdict))
        return self._decision_view(decision)

    @_serialised
    def confirm(
        self,
        decision_id: str,
        actor: str,
        revision: int,
        pick_id: str | None,
        operation: str,
        arguments: dict,
        target: str,
        expires_at: float,
    ) -> dict:
        """Bind one host-observed pick to one single-use grant, or deny."""
        decision = self.decisions.get(decision_id)
        if decision is None:
            return {"grant": None, "denied": "never-offered"}
        if decision["cancelled"]:
            return {"grant": None, "denied": "cancelled"}
        if not self.store_ok:
            return {"grant": None, "denied": "store-unverified"}
        if self.decision_key(decision_id) in self.pending:
            # An earlier effect has an unknown or unverified final state. No
            # new grant, whatever its expiry, until reconcile() closes it.
            return {"grant": None, "denied": "pending-reconcile"}
        if not decision.get("offered"):
            # Confirmation is only meaningful after this exact revision was
            # shown. `revise` resets `offered`, so an old offer cannot confirm
            # a new revision.
            return {"grant": None, "denied": "never-offered"}
        if isinstance(revision, bool) or revision != decision["revision"]:
            return {"grant": None, "denied": "revised"}
        if decision.get("verdict") is None:
            return {"grant": None, "denied": "no-verdict"}
        if actor != decision["actor"]:
            return {"grant": None, "denied": "actor-mismatch"}
        if pick_id is None:
            return {"grant": None, "denied": "missing-pick"}
        if pick_id not in decision["eligible_ids"]:
            return {"grant": None, "denied": "never-offered"}
        if not _is_number(expires_at):
            return {"grant": None, "denied": "bad-expiry"}
        if self.clock() > float(expires_at):
            return {"grant": None, "denied": "expired"}
        if (
            not isinstance(operation, str)
            or not operation
            or not isinstance(target, str)
            or not target
            or not isinstance(arguments, dict)
        ):
            return {"grant": None, "denied": "malformed-operation"}

        digest = argument_digest(arguments)
        dedup_id = _sha256(
            _canonical(
                {
                    "decision_id": decision_id,
                    "revision": revision,
                    "actor": actor,
                    "pick_id": pick_id,
                    "operation": operation,
                    "argument_digest": digest,
                    "target": target,
                    "expires_at": float(expires_at),
                }
            )
        )
        grant = {
            "kind": "grant",
            "decision_id": decision_id,
            "actor": actor,
            "revision": revision,
            "eligible_ids": list(decision["eligible_ids"]),
            "pick_id": pick_id,
            "operation": operation,
            "argument_digest": digest,
            "target": target,
            "expires_at": float(expires_at),
            "one_use": True,
            "dedup_id": dedup_id,
            "token": secrets.token_hex(16),
        }
        self.grants[dedup_id] = dict(grant)
        return {"grant": dict(grant)}

    @_serialised
    def cancel(self, decision_id: str) -> dict:
        decision = self._require(decision_id)
        decision["cancelled"] = True
        # Cancelling stops further grants and dispatch for the decision. It
        # does not close a pending effect: that intent stays pending (and is
        # restored by recover()) until reconcile() resolves it.
        self._append(
            {
                "kind": "event",
                "event": "cancelled",
                "decision_id": decision_id,
                "revision": decision["revision"],
                "actor": decision["actor"],
            }
        )
        return self._decision_view(decision)

    @_serialised
    def revise(
        self,
        decision_id: str,
        eligible_ids: list[str] | None = None,
        evidence_digest: str | None = None,
        requirements: list | None = None,
    ) -> dict:
        """Advance the revision; every grant from an earlier revision dies."""
        decision = self._require(decision_id)
        if eligible_ids is not None:
            if not isinstance(eligible_ids, list) or any(
                not isinstance(x, str) or not x for x in eligible_ids
            ):
                raise ValueError("eligible_ids must be a list of non-empty strings")
            decision["eligible_ids"] = list(eligible_ids)
        if evidence_digest is not None:
            if not isinstance(evidence_digest, str) or not evidence_digest:
                raise ValueError("evidence_digest must be a non-empty string")
            decision["evidence_digest"] = evidence_digest
        if requirements is not None:
            decision["requirements"] = list(requirements)
        decision["revision"] += 1
        decision["verdict"] = None
        decision["offered"] = False
        return self._decision_view(decision)

    # -- effects ----------------------------------------------------------- #

    @_serialised
    def dispatch(
        self, grant: object, operation: str, arguments: dict, target: str
    ) -> dict:
        """Apply a confirmed grant exactly once and verify the final state."""
        if not self.store_ok:
            return _denied("store-unverified")
        stored = self._authentic_grant(grant)
        if stored is None:
            return _denied("not-a-grant")
        decision = self.decisions.get(stored["decision_id"])
        if decision is None:
            return _denied("never-offered")
        if decision["cancelled"]:
            return _denied("cancelled")
        if stored["revision"] != decision["revision"]:
            return _denied("revised")
        if self.clock() > float(stored["expires_at"]):
            return _denied("expired")
        if operation != stored["operation"]:
            return _denied("operation-mismatch")
        if target != stored["target"]:
            return _denied("target-mismatch")
        if not isinstance(arguments, dict):
            return _denied("argument-mismatch")
        if argument_digest(arguments) != stored["argument_digest"]:
            return _denied("argument-mismatch")
        key = self.decision_key(stored["decision_id"])
        if key in self.pending:
            # A second grant issued before the first effect went pending must
            # not become a blind retry.
            return _denied("pending-reconcile")

        return self._apply_and_verify(
            key=key,
            pending={
                "decision_id": stored["decision_id"],
                "target": target,
                "dedup_id": stored["dedup_id"],
                "revision": stored["revision"],
                "pick_id": stored["pick_id"],
                "operation": operation,
                "argument_digest": stored["argument_digest"],
                "actor": stored["actor"],
                "standing": False,
            },
            arguments=arguments,
            consume=lambda: self.used.add(stored["dedup_id"]),
            release=lambda: self.used.discard(stored["dedup_id"]),
        )

    @_serialised
    def reconcile(self, reconcile_key: str, effect_id: str | None = None) -> dict:
        """Resolve a pending effect without ever applying it again.

        ``reconcile_key`` is the handle a pending dispatch returned:
        ``decision:<id>`` (see ``decision_key``) for a confirmed grant,
        ``standing:<token>`` for a standing grant. Outcomes:

        * ``verified`` — the effect is attested (the broker's own apply
          returned, in this process or recorded by an ``effect_applied`` row)
          and the observer reads exactly the authorized state: one receipt.
          An authenticated receipt already in the store is reused, so a
          restart between receipt and done marker never writes a second one.
        * ``observed`` — the authorized state holds, but nothing proves this
          broker's effect produced it (a crash between intent and apply, or
          another writer). The intent closes without a receipt.
        * ``not_applied`` — the intent append's outcome was uncertain, so the
          effect never ran; the intent closes once the store verifies again.
        * ``pending_reconcile`` — still unknown, a mismatch, or the store
          cannot be trusted yet. Nothing is written. A pending key is always
          answered from a fresh verified snapshot of the log: an existing
          receipt is reused only when its row is in that snapshot, and a log
          that does not verify (or cannot be read) writes nothing.

        ``effect_id`` names the exact effect: every dispatch and reconcile
        result carries it (the grant's ``dedup_id``, which binds decision,
        revision, pick, operation and arguments). The decision-level key still
        blocks a concurrent effect; the ``effect_id`` makes the answer exact.

        A key that is no longer pending (already closed, or reconciled again
        after a lost reply) is answered from one verified snapshot of the log
        (``AuthorityStore.verified_records``), for that one effect: its
        authenticated receipt gives ``verified`` with the receipt's
        ``verified_final_state``; a closing ``observed`` or ``not_applied``
        marker gives that terminal outcome. Without an ``effect_id`` the
        decision's effects narrow to its current frozen revision (even when
        an older revision's effect is the only one on record, which then
        answers ``unknown``), and more than one candidate is ``unknown``
        (``effect-id-required``), never another revision's receipt. A log
        that does not verify answers ``store-unverified``; one that cannot be
        read answers the same without changing the broker's state. Nothing
        is appended and nothing is applied.
        A key with no such effect stays ``unknown``.
        """
        if not self.store_ok:
            self.recover()
        pending = self.pending.get(reconcile_key)
        if pending is not None and effect_id is not None:
            if pending.get("dedup_id") != effect_id:
                pending = None  # the caller asks about another, closed effect
        if pending is None:
            return self._closed_outcome(reconcile_key, effect_id)
        if not self.store_ok:
            return self._still_pending(reconcile_key, "store-unverified")
        # Verify the log itself before anything is reused or written: a
        # receipt cached in memory is no answer once its row may be gone.
        rows, readable = self.store.snapshot()
        if rows is None:
            if readable:
                self.store_ok = False
            return self._still_pending(reconcile_key, "store-unverified")
        if pending.get("phase") in ("intent-uncertain", "intent-durable"):
            return self._finish(reconcile_key, pending, None, "not_applied")
        existing = next(
            (
                row
                for row in rows
                if row.get("kind") == "receipt"
                and row.get("dedup_id") == pending["dedup_id"]
            ),
            None,
        )
        pending["receipt"] = existing
        if existing is not None:
            pending["receipt"] = existing
            return self._finish(
                reconcile_key, pending, existing.get("verified_final_state"), "receipt"
            )
        known, final_state = self._observe(pending["target"])
        if not known:
            return self._still_pending(reconcile_key, "still-unknown")
        if not _matches(final_state, pending.get("expected_digest")):
            return self._still_pending(
                reconcile_key, "final-state-mismatch", observed=final_state
            )
        if pending.get("phase") != "applied":
            return self._finish(reconcile_key, pending, final_state, "observed")
        return self._finish(reconcile_key, pending, final_state, "receipt")

    @_serialised
    def grant_standing(self, authority_id: str, scope: dict, expires_at: float) -> dict:
        """Explicit standing authority, scoped to operations and targets."""
        if not isinstance(authority_id, str) or not authority_id:
            raise ValueError("authority_id must be a non-empty string")
        if not isinstance(scope, dict):
            raise ValueError("scope must be an object")
        operations = scope.get("operations")
        targets = scope.get("targets")
        if not isinstance(operations, list) or not isinstance(targets, list):
            raise ValueError("scope needs 'operations' and 'targets' lists")
        if not _is_number(expires_at):
            raise ValueError("expires_at must be a finite number")
        token = secrets.token_hex(16)
        standing = {
            "kind": "standing",
            "authority_id": authority_id,
            "scope": {
                "operations": list(operations),
                "targets": list(targets),
            },
            "expires_at": float(expires_at),
            "one_use": True,
            "token": token,
        }
        self.standing[token] = dict(standing)
        return dict(standing)

    @_serialised
    def dispatch_standing(
        self, standing: object, operation: str, arguments: dict, target: str
    ) -> dict:
        if not self.store_ok:
            return _denied("store-unverified")
        stored = self._authentic_standing(standing)
        if stored is None:
            return _denied("not-a-standing-grant")
        if self.clock() > float(stored["expires_at"]):
            return _denied("expired")
        scope = stored["scope"]
        if operation not in scope["operations"]:
            return _denied("operation-out-of-scope")
        if target not in scope["targets"]:
            return _denied("target-out-of-scope")
        if not isinstance(arguments, dict):
            return _denied("malformed-arguments")

        return self._apply_and_verify(
            key=f"standing:{stored['token']}",
            pending={
                "decision_id": f"standing:{stored['authority_id']}",
                "target": target,
                "dedup_id": stored["token"],
                "revision": None,
                "pick_id": None,
                "operation": operation,
                "argument_digest": argument_digest(arguments),
                "actor": stored["authority_id"],
                "standing": True,
            },
            arguments=arguments,
            consume=lambda: self.standing_used.add(stored["token"]),
            release=lambda: self.standing_used.discard(stored["token"]),
        )

    # -- internals --------------------------------------------------------- #

    def _observe(self, target: str) -> tuple[bool, object]:
        observe = getattr(self.observer, "observe", None)
        if callable(observe):
            known, value = observe(target)
            return bool(known), value
        # Legacy observer: None is the only "unknown" signal it can give.
        value = self.observer.verify(target)
        return value is not None, value

    def _append(self, event: dict) -> dict:
        """Append to the authority store; an uncertain write untrusts it."""
        if not self.store_ok:
            raise StoreAppendError("store unverified", committed=False)
        try:
            return self.store.append(event)
        except StoreAppendError as exc:
            # An uncertain write, or a refusal because the log on disk does
            # not verify, both untrust the store until recover() verifies it.
            if exc.committed is not False or exc.unverified:
                self.store_ok = False
            raise

    def _closed_outcome(self, reconcile_key: object, effect_id: object = None) -> dict:
        """Answer a non-pending key for one exact effect, from one snapshot."""

        def unknown(reason: str) -> dict:
            return {
                "status": "unknown",
                "receipt": None,
                "reason": reason,
                "verified_final_state": None,
            }

        if not isinstance(reconcile_key, str):
            return unknown("nothing-pending")
        namespace, _, ident = reconcile_key.partition(":")
        if namespace not in ("decision", "standing"):
            return unknown("nothing-pending")
        if not self.store_ok:
            return unknown("store-unverified")
        rows, readable = self.store.snapshot()
        if rows is None:
            if readable:
                # The log changed since recover(): nothing read from it is
                # authority until it verifies again.
                self.store_ok = False
            # An unreadable log taught nothing about its contents: answer
            # unverified for this read and leave state and files alone.
            return unknown("store-unverified")
        standing = namespace == "standing"

        # Effects of this key, in log order. Confirmed effects always carry
        # their frozen revision and standing ones revision None, which keeps a
        # decision id that looks like "standing:..." in its own lane.
        effects: dict[str, object] = {}
        receipts: dict[str, dict] = {}
        terminal: dict[str, str] = {}
        for row in rows:
            dedup_id = row.get("dedup_id")
            if not isinstance(dedup_id, str):
                continue
            kind, event = row.get("kind"), row.get("event")
            if kind == "receipt" or (kind == "event" and event == _INTENT_EVENT):
                in_lane = (
                    dedup_id == ident and row.get("revision") is None
                    if standing
                    else row.get("decision_id") == ident
                    and row.get("revision") is not None
                    and not row.get("standing")
                )
                if in_lane:
                    effects.setdefault(dedup_id, row.get("revision"))
                    if kind == "receipt":
                        receipts[dedup_id] = row
            elif kind == "event" and event == _DONE_EVENT:
                outcome = row.get("outcome")
                if outcome in ("observed", "not_applied"):
                    terminal[dedup_id] = outcome

        if effect_id is not None:
            candidates = [effect_id] if effect_id in effects else []
        else:
            candidates = list(effects)
            decision = None if standing else self.decisions.get(ident)
            if decision is not None:
                # A bare key means "the decision as it stands now": only the
                # current revision's effect answers it, even when an older
                # revision's effect is the only one on record.
                candidates = [
                    d for d in candidates if effects[d] == decision["revision"]
                ]
            if len(candidates) > 1:
                return unknown("effect-id-required")
        if not candidates:
            return unknown("nothing-pending")
        chosen = candidates[0]
        base = {"effect_id": chosen, "revision": effects[chosen]}
        found = receipts.get(chosen)
        if found is not None:
            return dict(
                base,
                status="verified",
                receipt=found,
                reason=None,
                verified_final_state=found.get("verified_final_state"),
            )
        outcome = terminal.get(chosen)
        if outcome is not None:
            return dict(
                base,
                status=outcome,
                receipt=None,
                reason="effect-unattested"
                if outcome == "observed"
                else "effect-not-applied",
                verified_final_state=None,
            )
        return dict(unknown("nothing-pending"), **base)

    @staticmethod
    def _stored_receipt(rows: list[dict], dedup_id: object) -> dict | None:
        """The receipt for ``dedup_id`` in a verified snapshot, if any."""
        for row in rows:
            if row.get("kind") == "receipt" and row.get("dedup_id") == dedup_id:
                return row
        return None

    @staticmethod
    def _observed(value: object) -> dict:
        if value is ABSENT:
            return {"observed_final_state": None, "observed_absent": True}
        return {"observed_final_state": value}

    def _still_pending(self, key: str, reason: str, **observed) -> dict:
        result = {
            "status": "pending_reconcile",
            "receipt": None,
            "reason": reason,
            "verified_final_state": None,
            "reconcile_key": key,
            "effect_id": (self.pending.get(key) or {}).get("dedup_id"),
        }
        if "observed" in observed:
            result.update(self._observed(observed["observed"]))
        return result

    def _apply_and_verify(
        self, *, key: str, pending: dict, arguments: dict, consume, release
    ) -> dict:
        """Persist intent, apply once, and accept only the authorized state."""
        derive = getattr(self.observer, "expected_state", None)
        if not callable(derive):
            return _denied("unsupported-operation")
        supported, expected = derive(pending["operation"], arguments, pending["target"])
        if not supported:
            return _denied("unsupported-operation")
        expected_digest = _state_digest(expected)
        if expected_digest is None:
            return _denied("unsupported-operation")
        pending = dict(
            pending, expected_digest=expected_digest, phase="intent-uncertain"
        )

        # Consume, then persist the intent, before the effect: a crash or an
        # unknown final state must leave neither a replayable grant nor a
        # forgotten in-flight effect. recover() rebuilds both from this row.
        consume()
        self.pending[key] = pending
        try:
            self._append(
                {
                    "kind": "event",
                    "event": _INTENT_EVENT,
                    "pending_key": key,
                    **{field: pending[field] for field in _PENDING_FIELDS},
                }
            )
        except StoreAppendError as exc:
            if exc.committed is False:
                # Provably nothing was written: undo the reservation so the
                # caller can retry the same grant.
                del self.pending[key]
                release()
                if exc.unverified:
                    # The log failed verification on the very read that would
                    # have chained the intent: no effect may run until a
                    # recover() verifies the store again.
                    return _denied("store-unverified")
                return _denied("intent-not-persisted")
            # The row may be durable. The effect has not run; keep the grant
            # consumed and the decision blocked until reconcile() can read the
            # store again.
            return self._still_pending(key, "intent-uncertain")
        pending["phase"] = "intent"

        self.observer.apply(pending["operation"], arguments, pending["target"])
        pending["phase"] = "applied"
        try:
            # Effect-specific evidence for a restart: the broker's own apply
            # returned. Without it, reconcile can only report an observation.
            self._append(
                {
                    "kind": "event",
                    "event": _APPLIED_EVENT,
                    "pending_key": key,
                    "decision_id": pending["decision_id"],
                    "dedup_id": pending["dedup_id"],
                }
            )
        except StoreAppendError:
            pass  # in-process evidence stands; an uncertain write untrusted the store
        known, final_state = self._observe(pending["target"])
        if not known:
            return self._still_pending(key, "unknown-final-state")
        if not _matches(final_state, expected_digest):
            return self._still_pending(
                key, "final-state-mismatch", observed=final_state
            )
        return self._finish(key, pending, final_state, "receipt", direct=True)

    def _finish(
        self,
        key: str,
        pending: dict,
        final_state: object,
        outcome: str,
        direct: bool = False,
    ) -> dict:
        """Close an intent; it stays pending unless every write succeeds."""
        try:
            recorded = self._close(pending, final_state, outcome)
        except StoreAppendError:
            return self._still_pending(key, "close-not-persisted")
        del self.pending[key]
        if outcome == "receipt":
            return {
                "status": "applied" if direct else "verified",
                "receipt": recorded,
                "reason": None,
                "verified_final_state": final_state,
                "effect_id": pending["dedup_id"],
            }
        result = {
            "effect_id": pending["dedup_id"],
            "status": outcome,
            "receipt": None,
            "reason": "effect-unattested"
            if outcome == "observed"
            else "effect-not-applied",
            "verified_final_state": None,
        }
        if outcome == "observed":
            result.update(self._observed(final_state))
        return result

    def _close(self, pending: dict, final_state: object, outcome: str) -> dict | None:
        """Write the receipt (at most once per dedup_id), then the done marker.

        Every lookup reads one verified snapshot. A log that cannot be read,
        or that does not verify, raises before anything is written, so the
        caller keeps the reservation pending: "no intent row" or "no receipt
        yet" is only ever concluded from a log that verified.
        """
        rows, readable = self.store.snapshot()
        if rows is None:
            if readable:
                self.store_ok = False
            raise StoreAppendError(
                "log unreadable or unverified; close deferred",
                committed=False,
                unverified=readable,
            )
        if outcome == "receipt" and pending.get("receipt") is None:
            found = self._stored_receipt(rows, pending["dedup_id"])
            pending["receipt"] = found or self._append(
                self._effect_receipt(
                    decision_id=pending["decision_id"],
                    revision=pending["revision"],
                    pick_id=pending["pick_id"],
                    operation=pending["operation"],
                    argument_digest=pending["argument_digest"],
                    actor=pending["actor"],
                    dedup_id=pending["dedup_id"],
                    target=pending["target"],
                    verified_final_state=final_state,
                )
            )
        if outcome == "not_applied" and not self._stored_intent(
            rows, pending["dedup_id"]
        ):
            return None  # a verified log proves the intent never reached it
        self._append(
            {
                "kind": "event",
                "event": _DONE_EVENT,
                "outcome": outcome,
                "decision_id": pending["decision_id"],
                "dedup_id": pending["dedup_id"],
            }
        )
        return pending.get("receipt")

    @staticmethod
    def _stored_intent(rows: list[dict], dedup_id: object) -> bool:
        """Whether a verified snapshot holds the intent row for ``dedup_id``."""
        return any(
            row.get("kind") == "event"
            and row.get("event") == _INTENT_EVENT
            and row.get("dedup_id") == dedup_id
            for row in rows
        )

    def _require(self, decision_id: str) -> dict:
        decision = self.decisions.get(decision_id)
        if decision is None:
            raise ValueError(f"unknown decision_id {decision_id!r}")
        return decision

    def _decision_view(self, decision: dict) -> dict:
        return {
            "decision_id": decision["decision_id"],
            "actor": decision["actor"],
            "revision": decision["revision"],
            "eligible_ids": list(decision["eligible_ids"]),
            "evidence_digest": decision["evidence_digest"],
            "requirements": list(decision["requirements"]),
            "cancelled": decision["cancelled"],
        }

    def _authentic_grant(self, grant: object) -> dict | None:
        if not isinstance(grant, dict) or grant.get("kind") != "grant":
            return None
        dedup_id = grant.get("dedup_id")
        if not isinstance(dedup_id, str) or dedup_id in self.used:
            return None
        stored = self.grants.get(dedup_id)
        if stored is None or stored["dedup_id"] in self.used:
            return None
        if grant.get("token") != stored.get("token"):
            return None
        left = {k: v for k, v in grant.items() if k != "token"}
        right = {k: v for k, v in stored.items() if k != "token"}
        if _canonical(left) != _canonical(right):
            return None
        return stored

    def _authentic_standing(self, standing: object) -> dict | None:
        if not isinstance(standing, dict) or standing.get("kind") != "standing":
            return None
        token = standing.get("token")
        if not isinstance(token, str) or token in self.standing_used:
            return None
        stored = self.standing.get(token)
        if stored is None:
            return None
        if _canonical(standing) != _canonical(stored):
            return None
        return stored

    def _effect_receipt(
        self,
        *,
        decision_id: object,
        revision: object,
        pick_id: object,
        operation: object,
        argument_digest: object,
        actor: object,
        dedup_id: object,
        target: object,
        verified_final_state: object,
    ) -> dict:
        # Whitelisted fields only. The raw arguments, candidate text and verdict
        # narration never enter the store: the argument digest is what replay
        # needs, and redaction is a property of the schema, not a later pass.
        # Standing effect receipts carry revision/pick_id as explicit None,
        # because they are outside a decision menu.
        receipt = {
            "kind": "receipt",
            "decision_id": decision_id,
            "revision": revision,
            "pick_id": pick_id,
            "operation": operation,
            "target": target,
            "argument_digest": argument_digest,
            "actor": actor,
            "dedup_id": dedup_id,
            "verified_final_state": verified_final_state,
            "ts": float(self.clock()),
        }
        assert set(receipt) == set(_RECEIPT_FIELDS), "receipt schema drift"
        return receipt
