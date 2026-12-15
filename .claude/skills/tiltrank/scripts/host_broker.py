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
* Every effect is one-use. An unknown final state consumes the grant and must be
  reconciled before any retry can be authorized.
* A legacy ``{"kind": "decision"}`` JSONL row is readable as unverified advisory
  history; ``verify_record`` returns False for it and for any receipt missing a
  valid MAC.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import secrets
from pathlib import Path

GENESIS = "genesis"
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


def _denied(reason: str) -> dict:
    return {"status": "denied", "receipt": None, "reason": reason}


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
        self.path = Path(path)
        # The tail anchor is a sidecar, never part of the append-only log: it
        # lets verify() distinguish "this is the whole chain" from "the newest
        # rows were truncated". It contains the last seq and payload digest plus
        # an HMAC over them; the secret itself is never written.
        self.head_path = Path(str(self.path) + ".head")
        self._secret = bytes(secret)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _mac(self, payload_digest: str, prev: str) -> str:
        message = f"{payload_digest}\n{prev}".encode("utf-8")
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def _anchor_mac(self, seq: int, payload_digest: str) -> str:
        message = f"anchor\n{seq}\n{payload_digest}".encode("utf-8")
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def _write_head(self, record: dict) -> None:
        head = {
            "seq": record["seq"],
            "payload_digest": record["payload_digest"],
            "mac": self._anchor_mac(record["seq"], record["payload_digest"]),
        }
        self.head_path.write_text(
            json.dumps(head, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _read_head(self) -> dict | None:
        if not self.head_path.exists():
            return None
        try:
            head = json.loads(self.head_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(head, dict):
            return None
        seq = head.get("seq")
        digest = head.get("payload_digest")
        mac = head.get("mac")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
            return None
        if not isinstance(digest, str) or not isinstance(mac, str):
            return None
        if not hmac.compare_digest(self._anchor_mac(seq, digest), mac):
            return None
        return head

    def _lines(self) -> list[str]:
        if not self.path.exists():
            return []
        text = self.path.read_text(encoding="utf-8")
        return [line for line in text.splitlines() if line.strip()]

    def append(self, event: dict) -> dict:
        """Append one authenticated row, preserving every existing byte."""
        if not isinstance(event, dict):
            raise ValueError(f"event must be an object, got {event!r}")
        body = {k: v for k, v in event.items() if k not in ("payload_digest", "mac")}
        lines = self._lines()
        try:
            last = json.loads(lines[-1]) if lines else None
        except json.JSONDecodeError:
            last = None
        seq = len(lines) + 1
        prev = (
            last.get("payload_digest", GENESIS) if isinstance(last, dict) else GENESIS
        )
        body["seq"] = seq
        body["prev"] = prev
        payload_digest = _sha256(_canonical(body))
        record = dict(body)
        record["payload_digest"] = payload_digest
        record["mac"] = self._mac(payload_digest, prev)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
        self._write_head(record)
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
        if _sha256(_canonical(body)) != payload_digest:
            return False
        return hmac.compare_digest(self._mac(payload_digest, prev), mac)

    def verify(self) -> bool:
        """Verify every row, the append-only chain, and the tail anchor.

        The anchor (``<path>.head``) records the seq and digest of the newest
        row. Without it, deleting the newest line leaves a chain that is still
        internally consistent; with it, that truncation is detected. Replacing
        both files with a consistently signed chain remains out of scope
        because the store has no external anchor.
        """
        lines = self._lines()
        prev = GENESIS
        last_record: dict | None = None
        for index, line in enumerate(lines, 1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return False
            if not self.verify_record(record):
                return False
            if record.get("seq") != index or record.get("prev") != prev:
                return False
            prev = record["payload_digest"]
            last_record = record
        head = self._read_head()
        if last_record is None:
            # An empty store verifies only when no anchor claims otherwise.
            return head is None and not lines
        if head is None:
            return False
        return (
            head["seq"] == last_record["seq"]
            and head["payload_digest"] == last_record["payload_digest"]
        )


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


class HostBroker:
    """Freeze a decision, bind one confirmed pick to one effect, verify it."""

    def __init__(self, store: AuthorityStore, observer: MockObserver, clock=None):
        self.store = store
        self.observer = observer
        self.clock = clock if clock is not None else (lambda: 0.0)
        self.decisions: dict[str, dict] = {}
        self.grants: dict[str, dict] = {}
        self.used: set[str] = set()
        self.pending: dict[str, dict] = {}
        self.standing: dict[str, dict] = {}
        self.standing_used: set[str] = set()

    # -- decision lifecycle ------------------------------------------------ #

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

    def offer(self, decision_id: str) -> dict:
        """The host-observed offer: the exact revision and eligible set shown."""
        decision = self._require(decision_id)
        decision["offered"] = True
        view = self._decision_view(decision)
        view["options"] = list(decision["eligible_ids"])
        view["verdict"] = decision.get("verdict")
        return view

    def record_verdict(self, decision_id: str, verdict: dict) -> dict:
        """Record the scorer's typed verdict. Narration is not a verdict."""
        decision = self._require(decision_id)
        if not isinstance(verdict, dict):
            raise ValueError(f"verdict must be a typed object, got {verdict!r}")
        if "recommended" not in verdict:
            raise ValueError("verdict must carry a 'recommended' field")
        decision["verdict"] = json.loads(json.dumps(verdict))
        return self._decision_view(decision)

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

    def cancel(self, decision_id: str) -> dict:
        decision = self._require(decision_id)
        decision["cancelled"] = True
        self.store.append(
            {
                "kind": "event",
                "event": "cancelled",
                "decision_id": decision_id,
                "revision": decision["revision"],
                "actor": decision["actor"],
            }
        )
        return self._decision_view(decision)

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

    def dispatch(
        self, grant: object, operation: str, arguments: dict, target: str
    ) -> dict:
        """Apply a confirmed grant exactly once and verify the final state."""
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

        # Consume before the effect: a crash or an unknown final state must not
        # leave a grant replayable.
        self.used.add(stored["dedup_id"])
        self.observer.apply(operation, arguments, target)
        final_state = self.observer.verify(target)
        if final_state is None:
            self.pending[stored["decision_id"]] = {
                "decision_id": stored["decision_id"],
                "target": target,
                "expected": arguments.get("value"),
                "dedup_id": stored["dedup_id"],
                "revision": stored["revision"],
                "pick_id": stored["pick_id"],
                "operation": operation,
                "argument_digest": stored["argument_digest"],
                "actor": stored["actor"],
            }
            self.store.append(
                {
                    "kind": "event",
                    "event": "pending_reconcile",
                    "decision_id": stored["decision_id"],
                    "dedup_id": stored["dedup_id"],
                }
            )
            return {
                "status": "pending_reconcile",
                "receipt": None,
                "reason": "unknown-final-state",
                "verified_final_state": None,
            }

        receipt = self._receipt(
            stored,
            operation=operation,
            arguments=arguments,
            target=target,
            verified_final_state=final_state,
        )
        recorded = self.store.append(receipt)
        return {
            "status": "applied",
            "receipt": recorded,
            "reason": None,
            "verified_final_state": final_state,
        }

    def reconcile(self, decision_id: str) -> dict:
        """Re-observe a pending effect. No new effect is applied."""
        pending = self.pending.get(decision_id)
        if pending is None:
            return {
                "status": "unknown",
                "reason": "nothing-pending",
                "verified_final_state": None,
            }
        final_state = self.observer.verify(pending["target"])
        if final_state is None:
            return {
                "status": "pending_reconcile",
                "reason": "still-unknown",
                "verified_final_state": None,
            }
        del self.pending[decision_id]
        # Reconciliation closes the effect with an authenticated receipt, not a
        # loose event: the verified final state is the same field a direct
        # dispatch receipt carries.
        receipt = self._effect_receipt(
            decision_id=pending.get("decision_id", decision_id),
            revision=pending.get("revision"),
            pick_id=pending.get("pick_id"),
            operation=pending.get("operation"),
            argument_digest=pending.get("argument_digest"),
            actor=pending.get("actor"),
            dedup_id=pending.get("dedup_id"),
            target=pending.get("target"),
            verified_final_state=final_state,
        )
        self.store.append(receipt)
        return {"status": "verified", "verified_final_state": final_state}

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

    def dispatch_standing(
        self, standing: object, operation: str, arguments: dict, target: str
    ) -> dict:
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

        self.standing_used.add(stored["token"])
        self.observer.apply(operation, arguments, target)
        final_state = self.observer.verify(target)
        if final_state is None:
            self.pending[f"standing:{stored['token']}"] = {
                "decision_id": f"standing:{stored['authority_id']}",
                "target": target,
                "expected": arguments.get("value"),
                "dedup_id": stored["token"],
                "revision": None,
                "pick_id": None,
                "operation": operation,
                "argument_digest": argument_digest(arguments),
                "actor": stored["authority_id"],
            }
            return {
                "status": "pending_reconcile",
                "receipt": None,
                "reason": "unknown-final-state",
                "verified_final_state": None,
            }
        receipt = self._effect_receipt(
            decision_id=f"standing:{stored['authority_id']}",
            revision=None,
            pick_id=None,
            operation=operation,
            argument_digest=argument_digest(arguments),
            actor=stored["authority_id"],
            dedup_id=stored["token"],
            target=target,
            verified_final_state=final_state,
        )
        recorded = self.store.append(receipt)
        return {
            "status": "applied",
            "receipt": recorded,
            "reason": None,
            "verified_final_state": final_state,
        }

    # -- internals --------------------------------------------------------- #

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

    def _receipt(
        self,
        grant: dict,
        *,
        operation: str,
        arguments: dict,
        target: str,
        verified_final_state: object,
    ) -> dict:
        return self._effect_receipt(
            decision_id=grant["decision_id"],
            revision=grant["revision"],
            pick_id=grant["pick_id"],
            operation=operation,
            argument_digest=grant["argument_digest"],
            actor=grant["actor"],
            dedup_id=grant["dedup_id"],
            target=target,
            verified_final_state=verified_final_state,
        )
