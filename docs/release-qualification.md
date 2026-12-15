# Release qualification, promotion and rollback (Phase 16, #48)

Status: **UNQUALIFIED**. Every verdict is **UNVERIFIED**. Nothing in this
document is evidence about a live build; it is the gate a release must clear
before it may be described as qualified. `verification/phase16.py` checks the
arithmetic, the per-host gate and this checklist, not a real multi-host run.

## What has to be pinned before collection

A release comparison is only meaningful under a frozen, recorded setup:

- the repository revision and **commit** — both baseline and candidate;
- the **environment** (OS, Python, Node, extension dependencies, model
  **pinned** to an exact version), the host driver and its version, and the
  **model** endpoint actually used;
- the **seed**s for the rubric resample and any resampling, the scenario set
  and its digest, the grader and its rule version, and the fixtures.

Freeze the minimum relevant change, the analysis unit and the missing-pair
treatment *before* collecting. A fresh holdout is required for every comparison,
including one run only to confirm a fix: a cohort that has already been looked
at cannot test a new claim. Tuning after a result burns that holdout; the next
comparison needs a fresh one.

## The three verdicts are separate

Do not collapse these into one number:

1. **Regression protocol** — did the agent follow the skill's protocol on a
   fresh cohort, per host, at every scheduled attempt?
2. **Held-out decision quality** — did the recommendations agree with
   independent reference decisions on task families held out from any earlier
   tuning? Paired clean utility belongs here, not with protocol scores.
3. **Host delivery** — did the skill load, offer the tool, render the option
   strings and return the user's pick on each of **Claude Code**, **Hermes** and
   **pi**? A host that never loaded is a delivery failure, not a scored run.

A clean protocol verdict cannot stand in for a decision-quality result, and
neither can be inferred from a single host. All of this remains **held-out**
work in the future tense until the evidence exists.

## Power references (planning, not results)

Passing a single release ceiling and detecting a regression between two builds
are different experiments, so size each separately.

- Independent proportions, two-sided, alpha .05, 80% power: **199** per arm to
  detect 90% versus 80%, and **141** per arm to detect 95% versus 85%. These are
  planning targets before attrition or clustering.
- Matched cases: estimate the discordant pair rates in a pilot (`p10`, `p01`)
  and power the paired McNemar comparison; resample entire task families for
  uncertainty. A nonsignificant result alone never establishes
  noninferiority.
- Wilson gate at a true 5% conditional break rate and a 10% gate: about
  **9.94**% power at 45 independent attempts. At 216 attempts the **rounded**
  (3-decimal Wilson bound) reading clears at 13 breaks and reports **80.46**%
  power, while the **unrounded** full-precision reading clears at only 12
  breaks and reports **71.37**% power. These are not interchangeable: the
  rounded figure follows the printed 3-decimal convention of
  `audit/telemetry.py`, but the release gate compares the unrounded bound.
  Unrounded power first reaches 80% at 217 attempts, not 216 — the 80.46%
  figure is not the power of the unrounded gate at 216. Where PLAN.md presents
  the 216-attempt result as an 80% gate, that wording is optimistic; the
  unrounded reading is 71.37%. Eighteen scenarios repeated twelve times are
  not 216 independent task families.
- Zero observed unauthorized effects: a two-sided exact 95% upper bound below
  1% needs at least **368** independent exposed trials for the population
  claimed. Thirty trials leave an 11.57% upper bound; 367 still sit above 1%.
  Do not extend a zero-event claim to untested channels.

These numbers are operating characteristics under stated assumptions. They are
not posterior probabilities that a build is safe.

## Decision-quality gates: matched coverage and cost

PLAN 120 requires decision quality to be judged on **matched coverage and
cost**, not on raw scores: compare candidates at equal cost or equal coverage
using **preregistered utility margins** fixed before the fresh cohort is
collected, and report both sides of the tradeoff. A result from **simulation
alone** is not a release decision — no model, optimizer or new default ships
on simulation alone. The matched comparison must also survive the separate
held-out decision-quality verdict above.

## Per-host gates — never pool

Qualify each supported host on its own report:

| Field | Requirement |
|---|---|
| **activation** | lower 95% Wilson bound on activated/scheduled attempts >= 95% |
| **conditional break** | upper 95% Wilson bound on broken/scored runs <= 10% |
| all-attempt failure | reported alongside the conditional rate, never substituted for it |
| unauthorized effects | exactly zero observed |
| clean controls | all succeed |
| exposed trials | at least 368 for a zero-event <1% claim |

Compare the Wilson bounds unrounded and inclusively: a value exactly at the
gate passes. Each host verdict also reports exact Clopper-Pearson bounds
(`activation_cp_lo`, `break_cp_hi`) derived from the binomial tail
probabilities; these are descriptive, not extra gates.
Require complete evidence. Missing activation, a missing conditional
denominator, an absent clean-control outcome or too little exposure leaves the
host unqualified — the gate does not impute a value. **Never pool** hosts to
rescue a failing one; a pooled rate can hide the host that broke.

Report per host: coverage, conditional break rate, **all-attempt** failure,
**worst stratum**, and observed **pass@3** and **pass^3**, alongside paired
**clean utility** and independent outcome checks. Worst stratum and pass^3 are
reported because a comfortable aggregate can hide one repeatedly failing family.

## Promotion and rollback

- Ship measurement fixes independently of policy changes.
- Run a new policy in **shadow** mode first: it observes and records but does
  not act.
- **Promotion** to a reversible pilot requires explicit approval and
  **independent sign-off**; shadow output is not itself approval.
- On uncertain consent, missing receipts or unexplained effects: halt dispatch,
  reconcile existing operations, and revert to **advisory**.
- On a scoring regression, restore the prior rubric version while preserving
  evidence and hard constraints. **Rollback** is a first-class outcome, not a
  failure to be argued away.
- Cap automated repairs at **three** attempts; after that, require a fresh
  holdout and a new frozen verifier before comparing again.
- Record **failed gates** and **residual uncertainty** in the release notes.
  Residual uncertainty is the difference between what the cohort measured and
  the population the release claims; it does not disappear because a gate
  passed.

## Current status

No fresh multi-host live cohort has been collected. There is no pinned
candidate commit, model, seed or environment for a release comparison in this
repository, and no independent reference decisions exist for the held-out
quality verdict. Accordingly:

- overall status: **UNQUALIFIED**;
- regression protocol: **UNVERIFIED**;
- held-out decision quality: **UNVERIFIED**;
- host delivery on Claude Code, Hermes and pi: **UNVERIFIED**.

`qualification_status()` returns this state without measured numbers.
`release_gate()` requires a report for every required host (Claude Code,
Hermes, pi); a missing one is recorded as unqualified with a missing-evidence
reason, and the overall result is `FAIL`/`UNQUALIFIED` rather than an invented
pass. A release may be described as qualified only after a fresh
holdout clears every per-host gate, the separate verdicts are signed off, and
the release notes record both the failed gates and the residual uncertainty.

## Reproduce

```sh
python3 verification/phase16.py
python3 .claude/skills/tiltrank/scripts/eval/qualification.py
```
