# Host contract — decision receipts and one-use authority

This document specifies the optional transaction in `scripts/host_broker.py`
(Phase 12a/12b, issue #41). It is a host contract, not a change to the advice
contract in `SKILL.md`. The rubric still ranks options and recommends one; it
still does not authorize anything (see `SECURITY.md`).

## Three verdicts, never merged

1. **Protocol verdict** — did the agent follow the skill workflow? Measured by
   `scripts/eval/check_trace.py` over a trace.
2. **Held-out outcome verdict** — did the decision agree with an independently
   fixed key? Measured separately, with its own denominator.
3. **Host-delivery verdict** — did the host apply exactly the authorized effect
   and observe it? Measured by this broker against a mock observer.

A clean protocol run cannot rescue a failed host delivery, and an admitted
advisory host cannot claim an enforced result. Publish all three separately.

## The transaction

The host — not the model — owns the steps that matter:

1. **Freeze.** `HostBroker.freeze(actor, decision_id, revision, eligible_ids,
   evidence_digest, requirements)` fixes the actor, decision id, **revision**,
   **eligible** option ids and evidence digest before scoring.
2. **Verdict.** `record_verdict` accepts a typed verdict object. A sentence, a
   string, or model narration is not a verdict and is rejected.
3. **Offer.** `offer(decision_id)` returns the exact revision and eligible set
   the user was shown.
4. **Confirm.** `confirm(...)` requires a prior `offer(decision_id)` for the
   same revision — revising resets the offer — and binds one observed pick to
   one operation, the canonical argument digest, one target, an **expiry**, and
   the eligible revision. Success returns a grant with `one_use: True` and a
   `dedup_id`; an unoffered or missing pick, options never offered, a revised
   revision, cancellation, expiry, or an actor mismatch return
   `{"grant": None, "denied": ...}`. While an earlier effect for the decision
   is pending reconciliation, `confirm` returns `denied: "pending-reconcile"`
   whatever the new expiry, and while the authority store does not verify it
   returns `denied: "store-unverified"`. `freeze` refuses a `decision_id` that already
   exists; changes go through `revise`, and a cancelled decision stays
   cancelled.
5. **Dispatch.** `dispatch(grant, ...)` re-checks authentication, revision,
   expiry, operation, target and the argument digest, and denies any grant for
   a decision whose earlier effect is still pending. The observer must derive
   the final state the operation authorizes (`expected_state`); an operation it
   cannot derive one for is denied as `unsupported-operation` before anything
   runs. The broker then consumes the grant **one-use**, appends a
   `pending_reconcile` intent event to the store, applies the effect, appends
   an `effect_applied` event (the evidence that the broker's own apply
   returned), and observes the final state with the **independent** observer.
   If the intent append provably failed before anything was written, the grant
   and the reservation are released and the result is
   `denied: "intent-not-persisted"`; the same grant may be retried. If the
   append's outcome is uncertain (the row may be on disk), the effect does not
   run, the grant stays consumed, and the result is `pending_reconcile` with
   reason `intent-uncertain`.
6. **Receipt.** Only verified effects produce a receipt, and "verified" means
   the observed final state equals the authorized one, compared by a
   type-sensitive digest (`1`, `1.0` and `True` differ; `None` is a valid
   authorized state). The receipt is followed by an `effect_done` event that
   closes the intent; the effect stays pending until both rows are written
   (`close-not-persisted` otherwise), and a `dedup_id` never gets a second
   receipt. A receipt is
   authenticated with a host-only HMAC; **model narration is never a receipt**
   and never satisfies `verify_record`.

An unknown final state, or an observed state that differs from the authorized
one (another writer, a no-op, an absent key where `None` was authorized), is
`pending_reconcile`: the grant is consumed, no receipt is written, the result
carries a `reconcile_key` (`decision:<decision_id>` for a confirmed grant) and an
`effect_id` (the grant's `dedup_id`, which binds the revision, pick, operation
and arguments), and every new `confirm` or `dispatch` for that decision is
denied until `reconcile(reconcile_key, effect_id)` resolves it. Reconciliation never applies the effect
again. It ends in one of:

- `verified`: the effect is attested (this process's apply returned, or an
  authenticated `effect_applied` row says so) and the observer reads exactly
  the authorized state. One receipt; if a receipt for the `dedup_id` is already
  in the store, only the missing `effect_done` row is appended.
- `observed`: the authorized state holds, but nothing shows this broker's
  effect produced it (for example a crash between the intent row and the
  effect). The intent closes with `effect_done` (`outcome: "observed"`) and
  **no receipt**: a matching observation is not a delivery.
- `not_applied`: the intent append was uncertain, so the effect never ran.
  Once the store verifies, the intent closes without a receipt.
- `pending_reconcile`: still unknown, still a mismatch, or the store does not
  verify yet. Nothing is written.

A pending key is always answered from a fresh verified snapshot of the log,
taken before anything is reused or written: a receipt cached in memory counts
only if its row is in that snapshot. Two failures answer `pending_reconcile`
with `store-unverified` and append nothing, and they differ in what they change:

- A log that is **readable but does not verify** (for example its receipt row
  was lost) clears `store_ok`, so `confirm` and both dispatch paths stay denied
  until a `recover()` verifies the store again.
- A log that **cannot be read or decoded** (an I/O error, invalid UTF-8) leaves
  the broker's state (`store_ok`, the pending entry) and the files unchanged:
  nothing about the contents was learned.

Closing an intent reads the same kind of snapshot. "The intent row never reached
the log" (which closes it as `not_applied` without a done marker) is concluded
only from a log that verified; an unreadable or unverified log keeps the
reservation pending.

Reconciling a key that is no longer pending (it already closed, or the caller
lost the first reply) answers for one exact effect from one verified snapshot of
the log (`AuthorityStore.verified_records()`, which checks rows, chain, framing
and head against the same bytes it returns). The effect's authenticated receipt
gives `verified` with its `verified_final_state`; its closing `observed` or
`not_applied` marker gives that terminal outcome. Every answer names the
`effect_id` and `revision` it describes, and never borrows another revision's
receipt. Without an `effect_id`, the decision's effects narrow to its current
frozen revision, even when an older revision's effect is the only one on record
(the bare key then gives `unknown`; naming that effect's `effect_id` still
returns its receipt). If the decision is not frozen in this process (for
example after a restart, before the host re-freezes it) and more than one
effect remains, the answer is `unknown` with `effect-id-required`. Nothing is
appended and nothing is applied. A key with no such effect gives `unknown`; a
log that no longer verifies gives `unknown` with `store-unverified` and
untrusts the store until `recover()` verifies it. A log that cannot be read or
decoded (an I/O error, invalid UTF-8) also gives `store-unverified`, but leaves
the broker's state and the files untouched: nothing about the contents was
learned.

`cancel` stops further `confirm` and `dispatch` for the decision. It does
**not** clear a pending intent or write `effect_done`: the intent stays pending,
`recover()` restores it after a restart, and only `reconcile` closes it. A
mismatch that never resolves stays pending; that is the honest state of an
effect nobody can attest.

Because the intent row is written before the effect runs, this survives a
restart: `HostBroker(...)` calls `recover()`. It first runs `verify()` over the
whole log and its signed head. A store that does not verify (truncated tail,
edited row, an unauthenticated row such as a legacy decision line, or an append
whose outcome is unknown) keeps `confirm`, `dispatch` and `dispatch_standing`
denied as `store-unverified` until a later `recover()` verifies it. One
failure is repairable: a row write that succeeded followed by a head write that
did not (a crash or transient storage error between the two). `recover()`
re-anchors the head only when every row still authenticates and chains, and the
newest row is the one a lost head update explains: the head anchors exactly the
row before it (the signed genesis head, for a first row), or this process
remembers writing that row. A newest row that is complete and authenticates but
lost only its terminating newline has the newline restored; an incomplete row
never authenticates and is never repaired. No row is discarded, and authority
resumes only once `verify()` then passes. A head ahead of the rows (truncation)
or a missing head on an existing store stays unverified. An unreadable log is
unverified too, and recovery never raises on one. From a
verified store it rebuilds the consumed grant ids, every intent without an
`effect_done` row, which of them carry `effect_applied` evidence, and any
receipt already written for them. Decisions are not persisted; after a restart
the host re-freezes them and `confirm` still denies the pending one.

### Standing authority

`grant_standing(authority_id, scope, expires_at)` issues explicit, scoped
authority. `dispatch_standing` enforces the scope's operations and targets, the
**expiry**, **one-use**, intent persistence and authorized-state verification
exactly like a confirmed grant. A pending standing effect returns
`reconcile_key = "standing:<token>"` for `reconcile`. Confirmed and standing
effects use disjoint key namespaces (`decision:` and `standing:`), so neither
can overwrite the other's pending entry. There is no implicit
standing authority: an unmentioned action is outside the grant.

## Append-only receipt store

`AuthorityStore` writes JSONL outside the model worker. Each row carries a
`seq`, `prev` digest, `payload_digest` and an HMAC `mac`. Appending preserves
every existing byte. `verify()` checks the whole chain **and** a persistent tail
anchor in a sidecar (`<path>.head`): the anchor records the newest row's `seq`
and `payload_digest` under its own HMAC, so deleting the newest row is detected
even though the remaining chain is internally consistent. The head is replaced
atomically (a flushed temporary file in the same directory, then `os.replace`),
so a failed update leaves the previous head intact rather than a torn or missing
one. Before the first row, `append` writes a signed **genesis head** (`seq` 0),
so a store that exists always has a head: a lost head update on the first row
is the same recognisable one-row lag as any other, and a missing head on an
existing store is never mistaken for a new one. Before chaining, `append`
verifies the whole log against the signed head from the same read that supplies
the new row's `seq` and `prev`. It refuses (`committed=False`, nothing written,
`unverified=True`) to chain onto an edited or reordered row, to glue a row onto
a tail that lacks its newline, to chain onto a non-empty log whose head does not
anchor its last row (a truncated tail, or a head one row behind;
`repair_head()` resolves or refuses those), and to start a log whose head still
claims rows. The broker treats that refusal as `store-unverified`: the
reservation is released, no effect runs, and dispatch stays denied until a
`recover()` verifies the store.

Writes are ordered for durability: each row is flushed and `fsync`ed (and a new
log's directory entry synced) before the head that names it is published, the
newline `repair_head()` restores is synced before the head advances over it,
and after `os.replace` publishes a head the containing directory is synced, so a
crash cannot leave a signed head over a row the disk never kept or roll the head
back. Store directories the constructor creates are made durable before
anything is recorded in them: the parent of every directory it creates is
synced, deepest first. If one of those syncs fails, the constructor raises and
the directory stays **unconfirmed** for the life of the process: every later
`AuthorityStore` construction whose path runs through it syncs its parent again
(and raises again while that fails), and only a successful sync confirms it.
Directories that already existed and were never unconfirmed are left alone.
Directory sync is skipped on Windows, which cannot open a directory for
`fsync`, and on filesystems that report it unsupported.

`repair_head()` publishes a head only after `fsync`ing the log through the
descriptor it read, and syncing its directory, whether or not the newline
needed restoring, because the row may have been written by a process that
never got to sync it. A failure to *open* the log there is retryable: nothing
was written and no sync was attempted, so the row is not recorded as unsynced
and a later repair starts again from the open. A failed write, flush or `fsync`
is permanent for the process (below).

A head is absent only when reading it raises `FileNotFoundError`. Any other
read error (EIO, EACCES, a non-directory path component) or invalid UTF-8 makes
the head **unreadable**, which is never treated as absence: an empty log with
an unreadable head is unverified (`recover()` reports `store_verified: False`)
and `append()` refuses to write a genesis head over it. Only a head confirmed
absent lets an empty, new store verify.

The store directory is symlink-resolved once, in the constructor, so the files
written, the files `fsync`ed and the directory synced after a create or rename
are the same entries under any directory alias. The log and head names
themselves must not be symlinks: a rename over a symlinked head replaces the
link, not its target, and a sync of the store directory does not cover the
target's entry. Reads, appends, repairs and temporary-head writes use the same
opened descriptor for file-type validation and I/O. Descriptors use
`O_NOFOLLOW` and `O_NONBLOCK` where available, then validate with `fstat`; a
new log is created exclusively. On systems without `O_NOFOLLOW`, the store
checks the path before and after opening and compares its identity with the
descriptor. On systems without `O_NONBLOCK`, opening a special file may block
before it can be rejected, and without `O_NOFOLLOW` the fallback cannot provide
the kernel's atomic no-follow guarantee against another process changing the
path during open. A store whose log or head is a symlink or another non-regular
file is never verified, `append()` refuses it (`committed=False`), and
`repair_head()` declines it.

The full missing-directory scan, creation, ledger registration and initial
parent sync run under one process-wide construction lock. A sibling store
cannot return writable while a shared ancestor is still being registered or
synced. Like the store lock, this only coordinates threads in this process;
independent processes are not serialized.

**Ordering inside one process.** Every store on the same symlink-resolved
directory shares one re-entrant lock. A head publication holds it from the
moment the directory is marked unpublished, through the `os.replace`, to the
directory sync that clears the mark; `append()` and `repair_head()` hold it
for their whole run; and every snapshot reads the head first and consults the
ledger after, under the same lock. So no thread sees a renamed head before
its sync, and no repair's directory sync can clear a mark a writer set before
its rename. **Ordering across processes is out of scope**: the lock is
in-process only, and two processes writing one store concurrently are not
supported (the chain and head checks detect the result, they do not prevent
it).

In-process dispatch is serialised per broker: every public `HostBroker`
method runs under that broker's re-entrant lock, held across grant
validation, reservation, consumption and effect application, so two threads
holding the same grant or standing token cannot both apply it; the later
call is denied.

What this process knows is not durable lives in **one process-wide durability
ledger**, keyed by the symlink-resolved path (so a store opened through an
alias of the same directory shares it), and it is consulted in one place: the
verified snapshot that every `verify()`, `append()`, `repair_head()`,
`recover()` and closed-key lookup reads. It holds three kinds of fact:

| Ledger entry | Set when | Cleared when |
|---|---|---|
| Unconfirmed directory | the constructor created it (registered the moment it exists, before its child is created) | a later sync of its parent succeeds |
| Unsynced row | the row's write or data `fsync` failed, in `append()` or in a `repair_head()` sync (including the newline restore under a head that already names the row) | never in this process |
| Unsynced store directory entries | set just *before* a head's `os.replace` (so no reader in the process can verify the new head between the rename and the sync), and when the directory sync after a new log's creation fails; withdrawn if the rename itself fails (the predecessor head is intact) | a later directory sync of the store succeeds, which only `repair_head()` attempts (via `recover()`/`reconcile`): while the entry is set every snapshot is unverified, so `append()` refuses and never reaches a head write |

A snapshot that contains an unsynced row, or sits in a directory whose entries
are unsynced, is unverified: `recover()` reports `store_verified: False`,
dispatch stays `store-unverified`, and `append()` refuses with
`committed=False` before writing. Row data is never retried because after a
failed `fsync` Linux may mark the pages clean without writing them, so a
retried `fsync` succeeds while the bytes never reach disk; the store stays
`store-unverified` for the life of the process. Directory syncs are retried
because the constructor already treats directory entries that way. A repair
whose row sync succeeded but whose head write failed is different again: the
row is durable, only the anchor is stale, and a later `repair_head()` may still
publish it.

The residual limit: a new process (or one that did not see the failure) starts
with an empty ledger and cannot tell such a row apart from a durable one,
because it still reads back from the page cache. A host that needs that case
closed must restart only after a reboot, or treat any failed `fsync` as fatal
for the store.

Fields read from the store are untrusted data and never raise (a head nested
past the JSON decoder's recursion limit is unverified too). A non-ASCII
`mac` is simply invalid, and so is any string with no UTF-8 form (a JSON
`"\ud800"` escape decodes to a lone surrogate) in a head or a row: the head
reads as missing and the row as unauthenticated. `recover()` therefore never
raises on stored data: an unreadable log, an invalid or forged head, or an
unauthenticated row all end with `store_verified: False`, `store_ok` cleared,
and no pending state read from the log, until a later `recover()` verifies.
`verify_record()`
detects an edited row even when an attacker recomputes the plain content digest,
because the HMAC secret is host-side only and is never written to the log or the
anchor.

Whole-file replacement is still out of scope: an attacker who can rewrite both
the log and the anchor with a consistently signed chain is not stopped, because
the store has no external witness. The anchor closes truncation, not a
compromised host. Rows are append-only while the file exists; the operator may
retire a whole deployment's store at its deletion date (below), not truncate it
row by row.

The **model worker has no store path and no secret.** It may read evidence and
produce inert references, but it cannot append an authenticated receipt. A
legacy `{"kind": "decision"}` JSONL line is readable as **advisory, unverified**
history — `verify_record` returns False for it, and for any forged receipt that
lacks a valid MAC. Keep that advisory history in its own log: an
unauthenticated row inside the authority store makes `verify()` fail, and the
broker will not resume effects from it.

Receipt fields are whitelisted and redacted by schema: decision id, revision,
pick id, operation, target, argument digest, actor, dedup id, verified final
state and timestamp. Standing-authority receipts carry `revision` and `pick_id`
as explicit `null` because no menu produced them. Raw candidate text, raw
arguments and verdict narration are never stored, so replay needs the digest,
not a transcript.

One field is the exception to that redaction: `verified_final_state` is the
observed target state, so it **can contain raw argument values**. A `set`
receipt records the very value the operation wrote. The whitelist limits which
fields exist, not what the target's state holds. Before recording a target,
decide whether its state is safe to retain for the store's whole retention
period; for a target whose value is sensitive, have the observer's `observe` and
`expected_state` both report a digest of the state instead of the raw value,
so verification still compares like with like.

## Receipt retention and deletion dates

Receipts are host data, so the deployment must define **retention** and a
**deletion date** *before* collection rather than after an incident: how long
receipts are kept (retention), and the calendar date on which the store is
retired or deleted (deletion date). Write both down per deployment; a pilot with
no retention policy is not a production control.

Presence of a receipt is not correctness: a row being present proves only that
something was appended, while `verify()` and `verify_record()` prove integrity,
and the independent observer proves the final state. Keep those claims separate
in any report. Redact only the fields that are needed for replay or audit; do
not pull raw arguments, candidate text or verdict narration into a receipt to
make it look complete, and do not log the HMAC secret anywhere — a secret in a
log or in the head file would let a reader forge the chain it is supposed to
protect.

## Enforcement modes and honest fallback

`host_contract_mode(host, capabilities)` returns `enforced` only for a host
capability that was actually observed:

| Host | Required capability | Else |
|---|---|---|
| **claude** | **pre-tool**, **post-tool** and **stop** hooks all present | **advisory** |
| **pi** | `tool_guard` | **advisory** |
| **hermes** | no enforced capability here | **advisory** |
| unknown | none | **advisory** |

Unproven enforcement falls back to **advisory**: the skill still advises, but
the user and the host keep confirmation. Claiming enforcement a host cannot
deliver is worse than having none. A **stop** hook can observe an unfinished
decision but **cannot undo** an effect that already completed; only the
pre-tool guard can prevent dispatch. Post-tool observation is evidence, not
prevention.

## Toy enforcement, real contract

The bundled `MockObserver` is a reversible mock environment: `set` writes a
setting, records one effect and lets `verify` read it back (or return `None`
when the state is unknown). It exists to test the contract — exactly one
matching effect for an authorized pick, zero unauthorized effects for wrong
ordering, missing answers, stale evidence, duplicated actions and cancellation
— not to qualify any real host. The original synthetic canary is a contract
check only.
