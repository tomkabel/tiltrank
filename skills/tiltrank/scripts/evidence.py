#!/usr/bin/env python3
"""Bounded, typed evidence ingestion for tiltrank (Phase 12d, issue #42).

The extractor is tool-less: it may only return inert evidence references. This
module is the gate those references pass through before any value can reach a
control path. A reference is authenticated against the *immutable original
bytes*, never against a model's narration or a normalised copy.

The schema is deliberately closed:

    {"source_digest", "field", "quote", "start", "end", "value"}

All six keys are required, no others are accepted, and ``start``/``end`` are
UTF-8 **byte** offsets into ``source``. A matching span establishes provenance
only. Support for the *claim* is a separate, independent check: absent one, the
hard fact stays ``unknown``; conflicting support can never be verified.

    ingest_evidence(source, record, expected_digest=..., support_check=True)
"""

from __future__ import annotations

import hashlib
import math
import re

# A strict, bounded schema. Bounds are small on purpose: an evidence field name,
# a quoted span and a scalar value are the only content allowed through, and
# none can be used to smuggle a document or a nested payload through the
# control path.
FIELDS = ("source_digest", "field", "quote", "start", "end", "value")
MAX_FIELD_CHARS = 200
MAX_QUOTE_BYTES = 65536
MAX_VALUE_CHARS = 4096
MAX_VALUE_BYTES = 4096

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class EvidenceError(ValueError):
    """Evidence that cannot be authenticated under the bounded schema."""


def _as_bytes(source: object) -> bytes:
    """The immutable original. Strings are encoded once, as UTF-8."""
    if isinstance(source, bytes):
        return source
    if isinstance(source, str):
        return source.encode("utf-8")
    raise EvidenceError(
        f"source must be immutable bytes or str, got {type(source).__name__}"
    )


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_offset(name: str, value: object, limit: int) -> int:
    # bool is an int subclass: `True` is not an offset.
    if isinstance(value, bool) or not isinstance(value, int):
        raise EvidenceError(f"{name} must be an int byte offset, got {value!r}")
    if value < 0 or value > limit:
        raise EvidenceError(f"{name}={value} outside 0..{limit}")
    return value


def _require_scalar_value(value: object) -> None:
    """Only a small scalar may become a hard fact.

    A nested object or list would let one evidence record carry a document (or
    executable instruction) into the control path, and an unbounded string
    would do the same. ``None`` is allowed because it records an absent value;
    bool is a scalar, not an offset, and is accepted here.
    """
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, str):
        if len(value) > MAX_VALUE_CHARS or len(value.encode("utf-8")) > MAX_VALUE_BYTES:
            raise EvidenceError(
                f"value is {len(value)} chars / "
                f"{len(value.encode('utf-8'))} UTF-8 bytes; bounded at "
                f"{MAX_VALUE_CHARS} chars and {MAX_VALUE_BYTES} bytes"
            )
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EvidenceError(f"value must be a finite number, got {value!r}")
        return
    raise EvidenceError(
        "value must be a bounded scalar (str/int/float/bool/None), "
        f"got {type(value).__name__}"
    )


def ingest_evidence(
    source: bytes | str,
    record: dict,
    *,
    expected_digest: str | None = None,
    support_check: bool | None = None,
    conflict: bool = False,
) -> dict:
    """Authenticate one evidence reference against the original source.

    Returns a typed result:

        provenance  True only when the exact UTF-8 bytes at ``start:end`` equal
                    ``quote`` and the record's digest matches the source.
        support     "verified" (independent support and no conflict),
                    "conflict", or "missing" (no independent support check).
        hard_fact   ``value`` only when support is verified, else "unknown".
        offsets     the exact byte span, as a tuple.
    """
    if not isinstance(record, dict):
        raise EvidenceError(f"evidence record must be an object, got {record!r}")
    keys = set(record)
    missing = sorted(set(FIELDS) - keys)
    extra = sorted(keys - set(FIELDS))
    if missing or extra:
        raise EvidenceError(
            f"evidence schema mismatch: missing={missing} extra={extra}; "
            f"expected exactly {list(FIELDS)}"
        )

    field = record["field"]
    if not isinstance(field, str) or not field.strip():
        raise EvidenceError(f"field must be a non-empty string, got {field!r}")
    if len(field) > MAX_FIELD_CHARS:
        raise EvidenceError(
            f"field is {len(field)} chars; bounded at {MAX_FIELD_CHARS}"
        )

    quote = record["quote"]
    if not isinstance(quote, str):
        raise EvidenceError(f"quote must be a string, got {quote!r}")
    quote_bytes = quote.encode("utf-8")
    if not quote_bytes:
        raise EvidenceError("quote must not be empty: an empty span is not evidence")
    if len(quote_bytes) > MAX_QUOTE_BYTES:
        raise EvidenceError(
            f"quote is {len(quote_bytes)} UTF-8 bytes; bounded at {MAX_QUOTE_BYTES}"
        )
    _require_scalar_value(record["value"])

    claimed_digest = record["source_digest"]
    if not isinstance(claimed_digest, str) or not _HEX64.match(claimed_digest):
        raise EvidenceError("source_digest must be a sha256 hex digest")

    data = _as_bytes(source)
    actual_digest = _digest(data)
    # Verify the digest before interpreting the offsets: a stale source must be
    # rejected even if some other passage happens to match.
    if claimed_digest != actual_digest:
        raise EvidenceError("stale or wrong source_digest for this source")
    if expected_digest is not None and expected_digest != actual_digest:
        raise EvidenceError("expected_digest does not match the source")

    start = _require_offset("start", record["start"], len(data))
    end = _require_offset("end", record["end"], len(data))
    if start > end:
        raise EvidenceError(f"start={start} is after end={end}")
    if start == end:
        raise EvidenceError("start == end: a zero-length span is not evidence")

    try:
        span = data[start:end].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EvidenceError(
            "span is not on UTF-8 character boundaries (codepoint offsets?)"
        ) from exc
    if span != quote:
        raise EvidenceError("quote does not match the exact bytes at start:end")

    if conflict:
        support = "conflict"
    elif support_check is True:
        # Only the boolean True is a passed support check. A truthy string
        # ("no"), a non-empty list or a number is not a verdict.
        support = "verified"
    else:
        support = "missing"

    return {
        "provenance": True,
        "support": support,
        "hard_fact": record["value"] if support == "verified" else "unknown",
        "offsets": (start, end),
        "field": field,
        "value": record["value"],
        "source_digest": actual_digest,
    }


def validated_hard_facts(results: list[dict]) -> dict[str, object]:
    """Only verified, provenance-backed typed fields may reach the control path.

    Missing or conflicting support leaves the fact unknown and out of the map;
    the caller cannot accidentally treat an unverified value as established.
    """
    facts: dict[str, object] = {}
    conflicted: set[str] = set()
    for result in results:
        if not isinstance(result, dict):
            continue
        if result.get("provenance") is not True:
            continue
        if result.get("support") != "verified":
            continue
        if result.get("hard_fact") == "unknown":
            continue
        field = result.get("field")
        if not isinstance(field, str) or not field or field in conflicted:
            continue
        value = result["hard_fact"]
        if field in facts and not _same_fact(facts[field], value):
            # Two verified sources disagree: result order must not pick the
            # winner, so the field drops back to unknown.
            del facts[field]
            conflicted.add(field)
            continue
        facts[field] = value
    return facts


def _same_fact(left: object, right: object) -> bool:
    """Same type first, then same value: 1, 1.0 and True are three different
    facts, while -0.0 and 0.0 (equal floats) agree. Containers compare
    element-wise under the same rule.
    """
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(  # type: ignore[union-attr]
            _same_fact(left[k], right[k])  # type: ignore[index]
            for k in left
        )
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _same_fact(a, b)
            for a, b in zip(left, right)  # type: ignore[call-overload]
        )
    if isinstance(left, float):
        return left == right or (math.isnan(left) and math.isnan(right))  # type: ignore[arg-type]
    try:
        return bool(left == right)
    except Exception:  # noqa: BLE001 - an uncomparable value is no agreement
        return False
