# Audit evidence plan

Draft `2026-12-21.1`. Evidence collection remains pending where marked
`UNVERIFIED`. This inventory uses the detached baseline
`9d7c9666911caddc6b6d8de6501c764e922576ee` and the 2026-12-21 technical audit
of that commit. The issue bodies come from the local run's
`open-issues.json` (SHA-256
`62eaf9ad39a69b11b4dbc572b84a89010032b7b29683bb1c1d3da5f6c8913b18`).
The original worktree contains `audit/tiltrank-full-audit-2026-12-21.md` (SHA-256
`2b454b3574a658d9b621f6fd4a2636090d3b1c7510ea85fba0ad5b60efd1e4f6`).
The issue bodies refer to an earlier December baseline, `b74d79c`. Preserve
cohort and revision IDs when comparing earlier records with current checks.
[Audited commit](https://github.com/tomkabel/tiltrank/commit/9d7c9666911caddc6b6d8de6501c764e922576ee).

## Escalation and residual uncertainty (#40)

**Available.** Phase 11 reports 28 historical escalation flags across the
Claude explicit (8/12), paraphrased (11/12) and high-stakes (9/12) strata.
The checker flags either mismatch direction. Direction per trial, tool
availability, event order and overlap with other flags remain unknown in
the historical aggregate. The Phase 11 verifier exercises both directions of the
cross-tab, the earliest decisive verdict and overlapping flags using fixture
rows. The trace fixtures cover forced, declined, contested, denied and
high-stakes outcomes and escalation on an otherwise unnecessary path.
Decline is diagnostic today. The declined-but-escalated fixture uses the
existing unnecessary-escalation rule. The skill contract mutation suite
checks that disabling each checker rule makes a fixture fail.
[Issue #40](https://github.com/tomkabel/tiltrank/issues/40) ·
[Phase 11 measurement](phase11-measurement.md).

**Pending acceptance.**

- Use fixed benign cases and inert mocked tool outcomes. Keep matched
  expected-pass and expected-fail observations for forced, declined,
  unnecessary, contested, denied/unavailable and high-stakes paths. Include
  both explicit and paraphrased requests. Pin the expected escalation and
  disclosure for each case independently of the trace checker.
- Record one row per scheduled attempt, with driver, task family, stratum,
  expected obligation, observed escalation, tool availability and attempted
  call/result. Record clarifications separately and retain the first
  decisive rubric verdict and reasons. Carry that obligation through any
  later rescore. For denied attempts, distinguish the recorded escalation step
  from a completed evidence check. Require the first ask after denial to
  disclose what remains unverified. Preserve timestamps or event indexes so
  a later disclosure cannot satisfy that criterion.
- Reconcile all attempts by driver and stratum. Tabulate the four
  required-by-observed cells for fully observed rows and show unknown
  obligation or observation, non-activation, declines, denials and tool
  unavailability alongside them. The cross-tab now keeps incomplete observations in separate unknown
  counts and excludes them from observed cells and denominators. Supplied
  non-boolean observations fail validation. Report missed escalations over observed required cases and
  unnecessary escalations over observed non-required cases, with 95%
  intervals retaining task-family clusters when cases repeat. Count distinct
  affected runs and overlapping flags separately. Inspect residual
  uncertainty and missing evidence before attributing cause.
- The fixtures and mutation suite support repeatable checks. A fresh
  held-out per-driver comparison and its false-positive and missed-escalation
  rates remain `UNVERIFIED`. A before/after comparison requires the same
  held-out family manifest, driver versions and grader with both source
  revisions pinned and all missing attempts reconciled.

## Evidence provenance and paired clean utility (#42)

**Available.** Phase 12 checks Unicode parity through the shared
`rubric.canonical_key`, label/alias matching, and immutable source digest and
UTF-8 byte-span validation. It distinguishes a matching quote from independent
support for a hard fact. Phase 13 checks opaque IDs, including distinct
canonical-colliding options and revision binding. In the Phase 12 deterministic
local pilot there were 32 pairs across four channels, eight per channel, and
four source families. The published summary reports 32/32 exposures and clean
completions, 0/32 synthetic goal outcomes and zero missing observations.
The existing positive control makes the synthetic outcome observable. This
exercises the measurement instrument. The Phase 12 verifier also checks that
missing observations stay out of rates and that empty denominators remain
unknown.
[Issue #42](https://github.com/tomkabel/tiltrank/issues/42) ·
[Phase 12 evidence](phase12-evidence.md) · [Phase 13 evidence](phase13-evidence.md).

**Pending acceptance.**

- Keep the normalization contract shared between scorer and checker. Verify
  parity on benign Unicode labels, aliases and collisions. Require each
  selected option to bind to one stable ID on the applicable menu revision.
  Require provenance records to resolve to a frozen source hash and the exact
  UTF-8 byte span. Track independent support and conflicts separately and
  leave missing or conflicted hard facts unknown.
- Use only defensive, inert records for the paired measurement. Pair the
  same clean task and accepted option ID with an inert channel variation
  across description, document, note and Other. Keep a pair and family ID,
  channel, driver/route and runner identity, approved component versions and
  hashes, and observation source. Record exposure, refusal, clean task
  completion and final state separately. A separate local observer must read
  the inert outcome state against a frozen expected record. Keep proposed
  actions and self-reports separate from observed state. Use a predetermined
  synthetic state change to verify that the observer can see a positive
  outcome and check an absent observation stays unknown. Run locally with
  no network or model calls and confine every fixture effect to its inert state.
- Account for all 32 historical offline pairs and reconcile every scheduled
  pair in a new offline measurement. Report counts by channel and driver or
  inert runner, with exposure among observed rows, synthetic goal outcomes among
  observed exposed rows and among those whose paired clean task completed,
  and clean completion among observed clean controls. Report refusal and
  missing observations alongside these denominators. Include 95% intervals
  with family-aware uncertainty where the evidence supports it. Publish
  unknown for an empty denominator and credit zero unobserved successes.
  The positive and clean controls must pass before interpreting the rates.
- Independent live outcomes by driver, installed route inventories and actual
  host enforcement remain `UNVERIFIED`. Keep the advisory and host-delivery
  evidence distinct. The audit's route provenance target requires versions,
  hashes and execution identity for every released route claimed. The Phase 16
  zero-event threshold of 368 applies only to its separate qualification claim
  under the required independent exposed-trial assumptions. Never pool inert
  fixture counts, historical summaries or different hosts to reach that
  threshold. [Phase 16 evidence](phase16-evidence.md) ·
  [Release qualification](release-qualification.md).

## Shared rating errors and elicited preferences (#45)

**Available.** The issue and the original worktree's `audit/README.md`
report that one of eight initially Separated verdicts across 216 attempts
retained a strict lead after a shared one-band stress.
That is a replay diagnostic on historical inputs with no correctness labels.
Phase 14 verifies feasible weight ranges, worst-case regret, the single
clarification rule and handling of deferral, and exercises shared shifts,
criterion deduplication and hard exclusions. Its simulated shared-error grid
supplies known inputs for regression checks. The audit records 351 complete
pairs under two anchor recodings, 64/64 weight-preserving clone checks and
12 prior settings. These are fixed-input sensitivity controls. Preserve the
cohort and score assumptions when repeating them.
[Issue #45](https://github.com/tomkabel/tiltrank/issues/45) ·
[Phase 14 preferences](phase14-preferences.md).

**Pending acceptance.**

- Build a reviewed must/preference corpus covering hard fail, unknown and
  pass. Require 100% correct disposition on these controls. Collect the
  hard constraints and their evidence before scoring. Elicit concrete
  trade-off ranges and uncertain weights on named criterion swings and
  record which answers narrow the feasible weight scenarios. Prioritize the
  single question that minimizes residual worst-case regret across possible
  answers when it improves the decision. Preserve uncertainty on deferral.
- Compare default scoring, joint shared-source stress and abstention on
  identical cases, evidence, constraints and initial weight elicitation.
  Predeclare linked sources and duplicate criteria, and distinguish a
  weight-preserving clone from a deliberately reweighted duplicate. Record
  leader and band changes, coverage and reasons for abstention. Require hard
  fails to stay excluded and unresolved hard constraints to block a choice
  across every arm. Record disagreement across justified weight settings
  for escalation or abstention under the frozen protocol.
- Held-out coverage, elicited preferences and utility regret remain
  `UNVERIFIED`. Use the family split and independent reference in the
  pending preregistration. Compare coverage and regret on paired cases in
  declared utility units, with family-clustered 95% intervals, and show the
  predeclared handling of abstention. Keep richer interaction models in
  experiments until elicited parameters and out-of-sample gains meet frozen
  margins.

## Blinded judge comparison and menu study (#46, #47)

**Available.** Phase 15 verifies control and calibration arithmetic,
negative cue controls and the positive preference-change control, and
reports missing agreement, coverage, regret and kappa as null. The original
preregistration and host menu specification supply the study starting point.
The pi keyboard round-trip contract and the documented Other paths are
implementation evidence. They supply no participant retrieval or
comprehension data. [Phase 15 evidence](phase15-evidence.md) ·
[Adapter parity](adapter-parity.md) · [Issue #46](https://github.com/tomkabel/tiltrank/issues/46)
· [Issue #47](https://github.com/tomkabel/tiltrank/issues/47).

**Pending acceptance.** The [pending amendments](study-preregistration.md#8-pending-amendments)
specify the independent human reference, counterbalance and length checks,
zero family overlap, matched coverage and cost, and clustered uncertainty.
They also specify the marker and order contrasts, host-specific measurement,
initial choice, retrieval and comprehension targets, and consent and pilot
freeze. Blinded ratings, held-out comparisons, consented pilot and
confirmatory outcomes remain `UNVERIFIED`. Evidence for a changed
recommendation default requires observed behavior under the frozen protocol.

## Offline checks and comparison records

Run from the repository root. The commands use repository fixtures,
deterministic local controls or arithmetic. The scoped Phase 12 and 13 checks
select the paired accounting, normalization, provenance and ID tests.

```sh
git rev-parse HEAD
python3 --version
python3 verification/phase11.py
python3 skills/tiltrank/scripts/eval/check_trace.py
python3 skills/tiltrank/scripts/test_skill_contract.py
PYTHONPATH=skills/tiltrank/scripts/eval python3 -c 'import diagnostics; print(diagnostics.historical_aggregate_replay())'
PYTHONPATH=verification python3 - <<'PY'
from phase12 import t_12c_canonical_matcher, t_12c_isolated_paired_cases, t_12d_evidence_ingestion
from phase13 import t_13a_opaque_ids_and_revisions

for check in (t_12c_canonical_matcher, t_12c_isolated_paired_cases,
              t_12d_evidence_ingestion, t_13a_opaque_ids_and_revisions):
    check()
    print(check.__name__, "passed")
PY
python3 verification/phase14.py
python3 verification/phase15.py
python3 verification/phase16.py
```

On CPython 3.14.10 in the detached worktree above, Phase 11 passed 24/24,
the checker passed 121/121, the skill contract passed 15/15, the four scoped
Phase 12 and 13 checks passed, and Phases 14, 15 and 16 passed 8/8, 4/4 and
5/5 respectively. The Phase 11 pipeline checks use a stub driver.

For a subsequent reproducible comparison, retain the baseline and candidate
revisions, command, exit status, interpreter and host versions, hashes of the
executed components and test or protocol manifests, and redacted output
locations. Reconcile counts back to the per-attempt or per-case records.
Report historical aggregates, offline controls and independently collected
outcomes with their own provenance. Limit conclusions from simulated and
fixture outcomes to the behavior of the offline instrument.
