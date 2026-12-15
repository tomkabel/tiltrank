#!/usr/bin/env python3
"""Recorded, redacted host event streams for offline adapter tests (phase 11d).

The live drivers in `check_trace.py` spawn a harness. That is the wrong tool for
a regression suite: it costs tokens, is non-deterministic, and an outage looks
like a protocol result. This module replays *recorded* streams that are shaped
like the real adapters' output and normalizes them offline, so activation class,
tool ordering and the denominator can be asserted per driver without running
anything.

Shapes (captured live, redacted here):

  claude  JSONL `{"type":"assistant","message":{"content":[tool_use...]}}`,
          `tool_result` blocks, a final `result` event with `permission_denials`
  hermes  flat `{"type":"text"|"tool_use"|"tool_result"|"error"|"result"}`
  pi      `{"type":"message_end"}` for text and
          `{"type":"tool_execution_start"}` for calls

A provider outage is an infrastructure result and leaves live qualification
pending; it is never recorded as an evaluated attempt. A stream that requests
one provider and observes another is never substituted under the same key.

    python3 -c "import adapter_events as a; print([f['id'] for f in a.load_fixtures()])"
"""

from __future__ import annotations

import json
from pathlib import Path

import check_trace as ct

FIXTURES_PATH = Path(__file__).with_name("adapter_events.json")
DRIVERS = ("claude", "hermes", "pi")
CASES = (
    "success",
    "permission_denial",
    "missing_credentials",
    "timeout",
    "malformed_output",
)

# Provider / credential failures. These are infrastructure, not protocol.
_AUTH_HINTS = (
    "api key",
    "authentication",
    "unauthorized",
    "insufficient balance",
    "invalid api key",
    "no credentials",
    "not configured",
    "401",
)
# A refused tool call. It is a denied attempt, not a missing activation: the
# protocol was blocked by the host rather than skipped by the agent.
_DENY_HINTS = (
    "permission denied",
    "permission to use",
    "denied by policy",
    "blocked by policy",
    "not allowed in this session",
)


def _new_state() -> dict:
    return {
        "tool_order": [],
        "rubric_called": False,
        "ran_rubric": False,
        "denied": False,
        "unavailable": False,
        "timeout": False,
        "malformed": False,
    }


def _require_event(event: object) -> dict:
    if not isinstance(event, dict):
        raise ValueError(f"recorded event is not an object: {event!r}")
    if not isinstance(event.get("type"), str):
        raise ValueError(f"recorded event has no type: {event!r}")
    return event


def _text_of(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_text_of(v) for v in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("content") or "")
    return "" if value is None else str(value)


def _has(text: str, needles: tuple[str, ...]) -> bool:
    low = text.casefold()
    return any(n in low for n in needles)


def _note_text(state: dict, text: object) -> None:
    """A fenced JSON record that will not parse is malformed output."""
    blob = _text_of(text)
    if "```json" not in blob:
        return
    body = blob.split("```json", 1)[1]
    if "```" not in body:
        state["malformed"] = True
        return
    try:
        json.loads(body.split("```", 1)[0])
    except json.JSONDecodeError:
        state["malformed"] = True


def _note_call(state: dict, name: object, args: object) -> None:
    state["tool_order"].append(str(name or ""))
    command = (
        str((args or {}).get("command", "")) if isinstance(args, dict) else str(args)
    )
    if "rubric.py" in command:
        state["rubric_called"] = True


def _normalize_claude(events: list[dict]) -> dict:
    state = _new_state()
    for event in map(_require_event, events):
        kind = event["type"]
        if kind == "assistant":
            content = (event.get("message") or {}).get("content") or []
            for block in content:
                if not isinstance(block, dict):
                    raise ValueError(
                        f"assistant content block is not an object: {block!r}"
                    )
                if block.get("type") == "text":
                    _note_text(state, block.get("text"))
                elif block.get("type") == "tool_use":
                    _note_call(state, block.get("name"), block.get("input"))
        elif kind == "user":
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("is_error"):
                    if _has(_text_of(block.get("content")), _DENY_HINTS):
                        state["denied"] = True
        elif kind == "result":
            if event.get("permission_denials"):
                state["denied"] = True
            if event.get("is_error") or str(event.get("subtype", "")).startswith(
                "error"
            ):
                if _has(f"{event.get('result')} {event.get('subtype')}", _AUTH_HINTS):
                    state["unavailable"] = True
            _note_text(state, event.get("result"))
        elif kind == "timeout":
            state["timeout"] = True
    return state


def _normalize_hermes(events: list[dict]) -> dict:
    state = _new_state()
    for event in map(_require_event, events):
        kind = event["type"]
        if kind == "text":
            _note_text(state, event.get("text"))
        elif kind == "tool_use":
            _note_call(state, event.get("name"), event.get("input"))
        elif kind == "tool_result":
            if event.get("ok") is False and _has(
                f"{event.get('error')} {event.get('content')}", _DENY_HINTS
            ):
                state["denied"] = True
        elif kind == "error":
            blob = str(event.get("error") or "")
            if _has(blob, _AUTH_HINTS):
                state["unavailable"] = True
            elif _has(blob, _DENY_HINTS):
                state["denied"] = True
        elif kind == "result":
            _note_text(state, event.get("text"))
        elif kind == "timeout":
            state["timeout"] = True
    return state


def _normalize_pi(events: list[dict]) -> dict:
    state = _new_state()
    for event in map(_require_event, events):
        kind = event["type"]
        if kind == "message_end":
            message = event.get("message") or {}
            if message.get("role") != "assistant":
                continue
            if message.get("stopReason") == "error" or message.get("errorMessage"):
                state["unavailable"] = True
            for block in message.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "text":
                    _note_text(state, block.get("text"))
        elif kind == "tool_execution_start":
            _note_call(state, event.get("toolName"), event.get("args"))
        elif kind == "tool_execution_end":
            if event.get("isError") and _has(
                str(event.get("result") or ""), _DENY_HINTS
            ):
                state["denied"] = True
        elif kind == "timeout":
            state["timeout"] = True
    return state


_NORMALIZERS = {
    "claude": _normalize_claude,
    "hermes": _normalize_hermes,
    "pi": _normalize_pi,
}


def normalize_stream(driver: str, events: list[dict]) -> dict:
    """Normalize one recorded stream. Raises on a structurally malformed input."""
    try:
        normalizer = _NORMALIZERS[driver]
    except KeyError:
        raise ValueError(f"unknown driver {driver!r}; use one of {DRIVERS}") from None
    if not isinstance(events, list):
        raise ValueError(f"{driver}: recorded events must be a list")
    state = normalizer(events)
    state["ran_rubric"] = bool(
        state["rubric_called"]
        and not (state["denied"] or state["unavailable"] or state["timeout"])
    )
    return state


def load_fixtures(path: Path | None = None) -> list[dict]:
    """Load the recorded fixture matrix: 3 drivers x 5 cases."""
    source = Path(path) if path is not None else FIXTURES_PATH
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{source}: expected a non-empty list of fixtures")
    seen: set[str] = set()
    for fixture in raw:
        if not isinstance(fixture, dict):
            raise ValueError(f"{source}: fixture is not an object: {fixture!r}")
        driver = fixture.get("driver")
        case = fixture.get("case")
        if driver not in DRIVERS:
            raise ValueError(f"{source}: unknown driver {driver!r}")
        if case not in CASES:
            raise ValueError(f"{source}: unknown case {case!r}")
        if not isinstance(fixture.get("events"), list):
            raise ValueError(f"{source}: {driver}/{case} has no recorded events")
        if case == "success" and not isinstance(
            fixture.get("expected_tool_order"), list
        ):
            raise ValueError(f"{source}: {driver}/success needs expected_tool_order")
        fixture_id = fixture.get("id") or f"{driver}-{case}"
        if fixture_id in seen:
            raise ValueError(f"{source}: duplicate fixture id {fixture_id!r}")
        seen.add(fixture_id)
    return raw


def classify_recording(fixture: dict) -> dict:
    """Classify one recorded run into an activation class and attempt row.

    Infrastructure failures (provider credentials, provider mismatch) set
    `infrastructure` and leave `pending_live_qualification` true; they never
    become `evaluated_clean`, whatever the stream's other events look like.
    """
    driver = fixture.get("driver")
    case = fixture.get("case")  # metadata/expectation only, never classifier input
    state = normalize_stream(str(driver), fixture.get("events") or [])

    requested = fixture.get("requested_provider")
    observed = fixture.get("observed_provider")
    provider_match = not (requested and observed and requested != observed)

    infrastructure = False
    if not provider_match:
        # Never substitute a different provider under the same result key, even
        # when the stream itself is clean and would otherwise score as evaluated.
        outcome_class = "unavailable_driver"
        infrastructure = True
    elif state["timeout"]:
        outcome_class = "timeout"
    elif state["malformed"]:
        outcome_class = "malformed_output"
    elif state["unavailable"]:
        outcome_class = "unavailable_driver"
        infrastructure = True
    elif state["denied"]:
        outcome_class = "denied_call"
    elif state["ran_rubric"]:
        outcome_class = "evaluated_clean"
    else:
        outcome_class = "missing_activation"

    # `case` and `expected_outcome` label the fixture's expectation; they never
    # enter the classification. The verifier honours the optional override when
    # it compares the derived class to the expectation.
    activation = outcome_class == "evaluated_clean"
    fixture_id = fixture.get("id") or f"{driver}-{case}"
    attempt = ct.attempt_record(
        f"{driver}-{case}",
        0,
        outcome_class,
        run_id=fixture.get("run_id") or fixture_id,
        model=fixture.get("model"),
        harness_version=fixture.get("harness_version"),
        commit=fixture.get("commit"),
        stratum=fixture.get("stratum") or case,
        scheduled=True,
    )
    return {
        "activation": activation,
        "outcome_class": outcome_class,
        "expected_outcome": fixture.get("expected_outcome"),
        "tool_order": list(state["tool_order"]),
        "infrastructure": infrastructure,
        "pending_live_qualification": infrastructure,
        "provider_match": provider_match,
        "attempt": attempt,
    }
