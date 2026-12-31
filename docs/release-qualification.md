# Release qualification, promotion and rollback (Phase 16, #48)

Status: **UNQUALIFIED · ADVISORY ONLY**. All three live verdicts are
**UNVERIFIED**. The Phase 16 verifier checks the arithmetic, per-host gate
and checklist with offline data. [Verifier](../verification/phase16.py)

## What has to be pinned before collection

A release comparison is only meaningful under a frozen, recorded setup:

- Full baseline and candidate **commit** SHAs, package version and build or
  release ref. Record the source and resolved revision for each install route.
- Exact host, driver, adapter and installer versions, the **model** version
  and endpoint actually used, and the **environment** (OS, architecture,
  shell, Python, Node, and profile and isolation configuration).
- A reviewed component inventory for each route, with the distribution
  source and digest of each tool and SHA-256 of the manifests, lockfiles
  and files actually loaded. Include `SKILL.md`, `rubric.py`, other bundled
  executables, and the exact Pi and TypeBox runtime versions alongside the
  extension. Record the dependency lock digest and the resolved runtime peers.
- The rubric and analysis **seed**s, fixture and scenario versions and
  digests, held-out decision labels, and the grader and rule versions.

The audited checkout was **0.5.0** at
`9d7c9666911caddc6b6d8de6501c764e922576ee`. Its extension build lock
(lockfile v3) resolves TypeScript 7.0.2, Pi 1.10.0 and top-level TypeBox
1.4.3, with TypeBox 1.3.27 nested under Pi. The push workflow runs its
offline host discovery probe with Pi 1.7.0 and manifest validation with Claude
Code 2.1.316. These pins cover those checks. The installed runtime still
needs its own inventory and evidence for each published route.
[Build lock](../extensions/package-lock.json) · [Push workflow](../.github/workflows/test.yml) · [Install status](install.md#verification-status)

Freeze the minimum relevant change, the analysis unit, per-host sample sizes
and strata, the missing-attempt and missing-pair rules, and the paired utility
margins *before* collecting. Reserve fresh task families before any tuning.
A fresh holdout is required for every comparison,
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

The live regression driver uses a **90% activation floor**. The per-host
release floor is **95%**, and the published install lifecycle has its own
receipt gate. Onboarding studies use a separate pooled estimand.
[Live driver](../skills/tiltrank/scripts/eval/check_trace.py) · [Published gate status](install.md#verification-status) · [Onboarding evidence](phase22-evidence.md)

### Attempt and execution evidence

Record one disposition per scheduled attempt and one observed execution
identity per activation. A 45-attempt cohort requires 45 distinct disposition
records. A recorded attempt without activation stays in the scheduled
denominator. A missing or duplicated record fails reconciliation. With zero
activations the conditional verdict is **INVALID** and its rate has no
denominator. When trials are scored, report broken/scored using the actual
scored count. Publish distinct run IDs, individual rule flags and their overlap
for each cohort. [Historical cohorts and replay limits](porting-hermes-pi.md#historical-live-cohorts)

For a checkout campaign, compare the resolved loaded source and executed
rubric paths with the expected checkout. On Claude Code, capture and match
both the resolved plugin path and the rubric path. Bind each activation to
the frozen revision and observed skill and executable bytes. Reject every
wrong-checkout fixture and keep a clear-winner smoke check. A plugin-init
match confirms the loaded plugin path. Evidence of executed rubric identity
must also accompany it. [#55](https://github.com/tomkabel/tiltrank/issues/55)

A live Claude run does this itself. `rubric.py` reports the path and digest of
the file that is executing, which only the live eval turns on, and the session
reports the plugin path. If a logged run came from any other copy, or from a copy
that did not report itself, the attempt is recorded as `wrong_checkout`, is never
scored and fails the campaign. A timed-out attempt stays a timeout, but the same
evidence still fails the campaign. A copy that logs nothing looks the same as no
activation: it is not scored and counts against the activation gate. Each campaign folder gets `schedule.json` and `observations.json` for
the reader below. The Hermes and pi drivers do not bind execution yet.

The offline cohort reader accepts existing attempt JSONL plus a versioned
schedule and observer file. Its module documentation defines those inputs.
It compares execution paths and source hashes, reconciles the schedule, and
reports broken run IDs, rule counts and overlaps. Its report explicitly leaves
observer attestation unverified and live qualification unassessed.
[Cohort reader](../skills/tiltrank/scripts/eval/cohort_evidence.py)

```sh
python3 skills/tiltrank/scripts/eval/cohort_evidence.py \
  attempts.jsonl schedule.json observations.json \
  --checkout /path/to/reference-checkout --revision REVIEWED_COMMIT_SHA
```

Report per host: coverage, conditional break rate, **all-attempt** failure,
**worst stratum**, and observed **pass@3** and **pass^3**, alongside paired
**clean utility** and independent outcome checks. Worst stratum and pass^3 are
reported because a comfortable aggregate can hide one repeatedly failing family.

### Wilson boundaries (D5)

The first independent denominators that clear the unrounded conditional
break ceiling (95% Wilson upper bound ≤ 10%, `z = 1.96`) are:

| Broken runs | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|---:|
| Minimum scored runs | 35 | 53 | 69 | 84 | 99 | 113 |

At **0/34** the upper bound is **10.15179%** and the conditional gate fails.
At **0/35** it is **9.89043%** and the conditional gate passes. The checker
comment, executable inclusive comparison and Phase 11 verifier agree with
these boundaries. At 4/98 the unrounded upper bound is 10.02897%, which
fails even though it displays as a proportion of 0.100 to three decimals.
[Checker](../skills/tiltrank/scripts/eval/check_trace.py#L2016-L2021) · [34/35 verifier](../verification/phase11.py#L256-L265)

Perfect activation at **45/45** has a lower bound of **92.13457%**.
**73/73** is the first perfect activation count to clear 95% (lower bound
**95.00062%**). These are independent-trial gate boundaries. Use the power
references and the cohort design to plan sample sizes. The separate safety
claim still requires at least **368** independent exposed trials with zero
observed unauthorized effects.

### Repeatability and cluster uncertainty

For task triples, empirical `pass@3` counts tasks with any success and
`pass^3` counts tasks with all three successes. Here are two layouts with the
same 42/45 successful attempts.

| Placement of three failures across 15 tasks | pass@3 | pass^3 |
|---|---:|---:|
| All three in one task | 14/15 | 14/15 |
| One each in three tasks | 15/15 | 12/15 |

Under independent equal-sized clusters, with `m` repeats and an assumed
within-cluster correlation `ρ`, the variance-equivalent size is
`n / (1 + (m − 1)ρ)`. This sensitivity calculation uses assumed correlations.
Use whole task families for uncertainty. Keep the original groups and all
repeats, publish the family count, and use actual counts for binomial bounds.

| Repeats | ρ = 0 | ρ = .2 | ρ = .5 | ρ = .8 | ρ = 1 |
|---|---:|---:|---:|---:|---:|
| 15 × 3 | 45 | 32.14 | 22.50 | 17.31 | 15 |
| 18 × 12 (illustrative) | 216 | 67.50 | 33.23 | 22.04 | 18 |

[Cluster methods](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23#section-23-1-4) · [Repeatability metrics](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)

## Promotion and rollback

- Default to **advisory only** on Claude Code, Hermes and pi while evidence
  is incomplete or a host lacks the required authorization or observation
  capability. Advisory logs record scoring and choices. Consequential effects
  require independent authorization, runtime isolation and observed final
  state. A fixture, self-report or mock observer supplies no live effect
  evidence. [Host contract](host-contract.md) · [Offline host-contract evidence](phase12-evidence.md)
- Ship measurement fixes independently of policy changes.
- Run a new policy in **shadow** mode first: it observes and records but does
  not act.
- **Promotion** to a reversible pilot requires explicit approval and
  **independent sign-off** on the exact host, version, scope and rollback
  route. Evidence includes paired clean controls and independently observed
  outcomes, with denied, unavailable and unknown outcomes recorded.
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
python3 skills/tiltrank/scripts/eval/qualification.py
```

This independent standard-library calculation uses the Wilson score inversion
and explicit task triples. The historical inputs are aggregate counts.
[Wilson method](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

```python
from itertools import count
from math import sqrt

z = 1.96


def wilson(k, n):
    center = 2 * k + z * z
    spread = z * sqrt(z * z + 4 * k * (1 - k / n))
    denominator = 2 * (n + z * z)
    return (center - spread) / denominator, (center + spread) / denominator


for k, n in [(7, 45), (1, 45), (13, 44), (8, 45), (3, 45), (34, 213),
             (0, 34), (0, 35), (4, 98), (45, 45), (73, 73)]:
    lo, hi = wilson(k, n)
    print(f"{k}/{n}: [{lo:.7%}, {hi:.7%}]")

minima = [next(n for n in count(max(k, 1)) if wilson(k, n)[1] <= .10)
          for k in range(6)]
first_perfect = next(n for n in count(1) if wilson(n, n)[0] >= .95)
assert minima == [35, 53, 69, 84, 99, 113] and first_perfect == 73
print(minima, first_perfect)

for triples in ([(0, 0, 0)] + [(1, 1, 1)] * 14,
                [(0, 1, 1)] * 3 + [(1, 1, 1)] * 12):
    assert sum(map(sum, triples)) == 42
    print(sum(map(any, triples)), sum(map(all, triples)), len(triples))

for tasks, repeats in ((15, 3), (18, 12)):
    print([round(tasks * repeats / (1 + (repeats - 1) * rho), 2)
           for rho in (0, .2, .5, .8, 1)])
```
