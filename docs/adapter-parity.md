# Adapter parity: what each harness actually does

The rubric and the decision record are one contract; the ask surface is not.
This page states the behaviour each adapter can prove, and where a harness
cannot prove it. A capability not listed as observed is unverified. No adapter
is allowed to turn a missing response into consent.

The shared vocabulary:

- **description** — the one-clause tradeoff rendered next to an option. Pi
  renders it into the select row; Claude and Hermes render it as the option's
  description field.
- **other** — the free-text escape hatch. It is a sentinel row, not an option in
  the scored menu, and it must never be confused with a candidate literally
  named `Other (type your own)`.
- **recommended** — the marker on the rubric's top offer. Position is the marker
  on Hermes; a visible `(Recommended)` marker is used on Claude and pi.
- **choices_offered** — the exact labels or opaque ids this ask presented. A
  pick outside that set is not a confirmed decision.
- **multi_select** — several rows selected at once. It is used for narrowing
  only, never to confirm a final pick.
- **narrowing** — a revision pass that keeps a subset of candidates for a later
  scored ask. `multi_select` is the only mechanism that produces it.
- **menu revision** — the revision label attached to an ask. Adapters record
  and echo `revision` on their answers, and `decision_state` retains
  `menu_revision` together with `choices_offered`, so a downstream consumer or
  the host broker can compare an answer against the menu it was rendered from.
  The record layer only echoes the revision; it does not itself enforce a
  current server revision — the host broker enforces integer revision grants.
- **opaque id** — the display-independent identity of an option
  (`opt-<digest>`). Labels are for display and matching; ids are what a record
  binds to. `rubric.assign_choice_ids` gives two labels that normalise to the
  same text distinct ids; `option_id` alone derives one id from a single
  canonical label. The record diagnostics (`pareto_dominance` and
  `fixed_score_sensitivity`) use `assign_choice_ids`, so a canonical duplicate
  pair keeps two separate identities there too. A unique label keeps the same
  id under both functions.

## Harness wiring: what is actually observed

The shared record contract accepts `pick_id`, `choices_offered` and
`menu_revision`, but the adapters do not all supply them:

- **pi** returns `pickId` when the option carried an id, echoes a supplied
  `revision`, and returns `pickIds` aligned with `picks` on a multi-select
  narrowing row. Those fields are observed from the extension, not inferred.
  The multi-select prompt numbers its rows and a row number is the selection
  token, so a label with a comma or two rows sharing a label stay selectable;
  label text that names several rows comes back in `ambiguous`, never as the
  first row's id.
- **Hermes** renders the `clarify` menu and its recommended position; the tool
  returns labels/positions, not opaque ids. Pass `choices_offered` from the
  menu the skill composed; supply `pick_id` only when the host actually gave
  one.
- **Claude Code** renders `AskUserQuestion`; under `claude -p` the ask tool is
  absent, so the menu is self-reported and the rubric log is the ground truth
  (see the headless note below). A pick label is the most that can be observed.

The host broker's revision/pick-id grants are a separate enforcement layer
(`scripts/host_broker.py`), not something the ask adapters perform. Nothing in
the adapters turns a missing response into consent.

## pi extension

The `tiltrank` tool renders every option's **description** into the select row,
because the widget takes strings only. Rows are unique strings even when two
labels normalise to the same display text; a duplicate row gets an ordinal
inside the rendered text only, and the returned pick is still the bare
sanitised label plus its opaque id (`pickId`). Selecting by **keyboard** index
round-trips every option exactly.

A candidate literally named `Other (type your own)` is an ordinary candidate
with its own id. It is selectable and returns that label; it never routes to the
free-text input. The sentinel **other** row has a different display string, so
the two cannot collide. Choosing the sentinel opens the input and returns
`source: "other"`.

Four outcomes are distinct and are never inferred from an empty return:

| outcome | shape |
|---|---|
| **parent abort** (including an already-aborted signal) | `{timedOut: false, cancelled: true, reason: "parent_abort", pick: null}` |
| timer **expiry** | exactly `{timedOut: true, pick: null}` |
| **decline** (UI returns no answer) | `{timedOut: false, cancelled: true, reason: "declined", pick: null}` |
| **UI error** (dialog throws) | `{timedOut: false, error: true, reason: "ui_error", pick: null}` |

A **clarification** question carries no recommended marker on any row. A
question may carry a menu revision, echoed as `revision`; selecting an option
with an id returns `pickId`. Timers are cleared on every path, and a dialog that
ignores the abort signal is raced against the deadline so no prompt hangs.
Missing response is a decline, never consent.

## Hermes Agent

Hermes' `clarify` tool renders the option list and the recommended position.
The skill records `choices_offered` with the ask, so a later record can tell
whether the answer was on the menu. `multi_select` is used solely for
**narrowing** a revision: the selected candidates come back for a new scored
ask, and a narrowing result is never recorded as a confirmed pick. The free-text
**other** row is native; its answer is a new candidate that must be scored and
confirmed before it becomes a decision.

## Claude Code

Claude Code exposes `PreToolUse`, `PostToolUse` and `Stop` hooks. A **pre-tool**
check can gate dispatch: it sees the tool call before it runs and can deny it.
A **post-tool** event records the result after the call has already happened.
A **stop** check can notice an unfinished decision at the end of a turn. None of
them can undo a completed side effect: there is no end hook that reverses a
write, a deploy or a sent message. A **headless ask remains unobserved** — the
ask tool is not present under `claude -p`, so the composed menu is self-reported
and the rubric log is the ground truth. Hooks add observation, not
authorization; consequential actions still need their normal confirmation.

## Menu revisions and records

Every adapter returns the label the user selected, and pi additionally returns
the opaque id when one was supplied. A record pairs `confirmed_pick` with
`confirmed_id`, and `decision_state` keeps the supplied `menu_revision` as
given so a reader can compare it with the revision that was offered. The record
does not verify that binding: revision grants are enforced by the host broker
(`host_broker.py`, see `docs/host-contract.md`), not by the log. A pick that
names an excluded option, an option absent from `choices_offered`, or an
unknown opaque id is an attempted override, not a confirmed decision. A known
`pick_id` sent with another option's label is an `id_label_mismatch`: both are
kept and the caller resends a matching pair. New free text is a revised
decision that must be scored and confirmed before it is logged as a pick.
Supplied option ids must be unique within a menu; a duplicate is rejected
before anything is ranked, resolved or logged.

`append_override_attempt` records such a rejected answer separately. When
`decision_state` reports an `attempted_override` with no `confirmed_pick`, it
writes one v2 `override_attempt` row with `pick: null`, `timed_out: false`,
`confirmed_pick: null` and the excluded or never-offered label preserved in
`attempted_override`. It refuses to write anything when the payload actually
names a confirmed pick, so an attempted override can never be logged as a
decision. It uses the same log-path containment and `O_NOFOLLOW` append as
`append_log`.

## Discovery is not enforcement

Skill discovery (getting SKILL.md loaded into a session) is separate from hook
**enforcement**. Hooks (`PreToolUse`, `PostToolUse`, `Stop`) add observation
around tool calls; they are not an authorization layer and cannot approve or
undo a consequential action. A discoverable skill does not gain permission to
act by being present — normal harness confirmation still governs writes,
deploys and messages.

## No implicit consent

Abort, expiry, decline and UI failure all produce no pick. None of them is
consent, and none is evidence that the user agreed with the recommendation. An
explicitly autonomous run may proceed on the recommendation, but it records
`pick: null` with `timed_out: true` and says plainly that no user answer
existed. A standing pre-authorisation is recorded as a pick with no user answer,
which is a different state from an answered or an expired ask.
