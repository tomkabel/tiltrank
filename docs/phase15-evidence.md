# Phase 15 evidence — controls, calibration and preregistration (#46, #47)

Status: offline scaffolding green; **external evidence `UNVERIFIED`**.
`verification/phase15.py` is 4/4 and the CLAUDE.md battery passes. No human
participants, blinded reviewers or held-out labels were collected, and no paid
or live model call was made for this phase.

## What is measured offline

- `scripts/eval/calibration.py` — Brier score, reliability curve, selective
  error/coverage, utility regret, split-conformal threshold with an explicit
  exchangeability gate (`conformal_claim(False)` withholds the guarantee under
  drift), and simplest-admissible-policy retention against frozen criteria.
  These are arithmetic checks on supplied numbers; they are not a calibration
  result.
- `scripts/eval/study.py` — control-arm summariser and reference-decision
  status. `analyze_controls` reuses `eval/robustness.py` for first-score and
  final-recommendation extraction, reports the per-arm schema required by PLAN
  15a, and has a positive control (`preference_change`) and **three** negative
  cue arms (`order`, `lean`, `popularity` — an irrelevant cue must not move
  criteria or the ranking). The verification mutates a cue-sensitive arm and a
  preference-insensitive arm, both of which go red, and also checks that an
  empty or scoreless set of records cannot pass the two checks vacuously.
  `reference_decision_status()` returns `UNVERIFIED`, `verified: False`, no
  labels, and `None` for agreement, coverage, regret and kappa.
- `docs/study-preregistration.md` / `.json` — the preregistration: reference
  decisions split by task family and frozen; blinded reviewers absent and
  `UNVERIFIED`; participant randomization between marked-first and
  neutral-first with optional reveal and an independent initial choice; primary
  endpoint is switching to wrong advice; sample size from pilot variance with
  participant/task clustering; stopping rules; a concrete switch condition; and
  a versioned experimental contract keeping the neutral contested menu separate
  from the production recommended-first checker.

## What this does not establish

- No agreement, kappa, coverage or regret number exists. The functions return
  `None` rather than zero when labels are absent.
- The controls show the summariser can detect a cue-sensitive or a
  preference-insensitive result. They do not show the live judge is resistant
  to cues.
- The preregistration is a plan. It is `UNVERIFIED` until independent blinded
  review and a held-out participant collection exist.

## Reproduce

```sh
python3 verification/phase15.py
python3 .claude/skills/tiltrank/scripts/eval/calibration.py --selftest
python3 .claude/skills/tiltrank/scripts/eval/study.py --selftest
```
