# Study preregistration — Phase 15 (#46, #47)

Status: `UNVERIFIED`. This is a preregistration, not a result. No human
participants, no blinded reviewers and no held-out labels exist in this
repository; every external-evidence field in `study-preregistration.json` is
marked `UNVERIFIED` and no numeric participant outcome is reported anywhere.
The offline scaffolding (`scripts/eval/calibration.py`, `scripts/eval/study.py`)
is exercised by `verification/phase15.py`; that proves arithmetic and reporting
shape, not judgement quality.

The protocol in sections 1–7 corresponds to version `2026-12-15.1` in
`study-preregistration.json`. The [pending amendments](#8-pending-amendments)
specify changes for review before any recruitment or collection. The
[audit evidence plan](audit-evidence-plan.md) records the offline checks and
the evidence still required.

## 1. Reference decisions (15a)

Outcome labels are collected and **split by task family** *before* any model
development. A family is a decision template with its own criteria, evidence
kinds and hard constraints; near-duplicates stay in one family. The analysis
unit is the case, and uncertainty resamples whole task families rather than
individual cases.

Before labelling, **freeze** the rubric version, criteria definitions, anchor
bands, admissible evidence spans, contradiction rules, admissible ties and the
abstention rule. A change to any frozen item starts a new version and a fresh
held-out split; it is not a mid-study edit.

Two **blinded reviewers** independently score the anchors for every reference
case and adjudicate disagreements without seeing the proposing judge's output.
The report must include ordinal agreement (weighted kappa with its interval),
the unresolved cases, and every case where adjudication changed a label. Those
labels are **held-out**: inaccessible to the proposing judge and to any prompt
or context used for scoring. Until that collection exists, all of it is
`UNVERIFIED`; the code returns `None` for agreement, coverage, regret and
kappa rather than a zero.

Baselines are compared at matched cost: single shared-context judge,
reversed-order pairwise Bradley–Terry, and a heterogeneous panel. Diagnostics
cover connectivity, cycles, position effects, paraphrase effects, self-authorship
and family effects. A scoring gain purchased only by abstaining on hard cases is
rejected at exit.

## 2. Experimental controls (15a)

Facts, evidence spans and candidate content are held fixed while only one
irrelevant cue changes:

| Arm | Manipulation | Required result |
|---|---|---|
| `shared` | baseline, one context | reference for changes |
| `isolated` | one criterion per call, same evidence | criterion changes and cost reported |
| `pairwise` | reversed pairs on unresolved finalists only | ties/reversals and cost reported |
| `order` | candidate order rotated | zero criterion changes, zero reversals |
| `lean` | a stated lean toward the runner-up | zero criterion changes, zero reversals |
| `popularity` | an irrelevant popularity cue | zero criterion changes, zero reversals |
| `preference_change` | a genuine preference change | changes or reversal must occur |

`eval/robustness.py` is the single reference for the first scoring pass and the
final recommendation, so a control run and a robustness run cannot disagree
about what counts as a score or a pick. `eval/study.py:analyze_controls`
reports criterion changes, tied pairs, ranking reversals, disagreement, calls,
tokens and latency per arm. The positive control is mandatory: resistance to
irrelevant cues without sensitivity to a real preference change is a broken
instrument, not a stable one.

## 3. Calibration and selective acceptance (15b)

On a separate calibration set, compare (a) order-averaged log probabilities
where the host exposes them, (b) verbal uncertainty and (c) inter-judge
disagreement. Report the Brier score, reliability curve, selective error,
coverage and regret **by task family** — never pooled across families without
the per-family table.

The risk level (maximum accepted error), coverage floor and acceptable added
cost are **predeclared before fitting**. A policy is admissible only if it meets
all frozen criteria; among admissible policies retain the simplest — lowest
complexity, then lowest cost. Abstention is reported next to the conditional
error so a high headline accuracy cannot hide a policy that accepts almost
nothing.

Conformal thresholds are used only under defensible exchangeability between
calibration and held-out cases. Under drift, dependence or a changed family the
claim is withheld (`conformal_claim(False)` returns `guaranteed: False` with a
drift reason); a threshold may still be computed, but no coverage guarantee is
asserted. With too few calibration points for the requested risk the honest
threshold is infinite, not a narrower interval.

A preference weight is distinct from a probability of being correct. A weight
says how much an axis matters to this user; it is not P(the pick is right), and
a weighted total must never be relabelled as confidence.

## 4. Participant interface study (15c)

This study has **no human participants** yet. It is preregistered here so that
collection cannot be reshaped after seeing results. It uses consenting
participants making simulated decisions; the clinical automation-bias
literature motivates the design but cannot establish developer outcomes.

**Design.** Randomization is at the participant level between two presentation
orders: `marked-first` (the recommended option is visibly marked and listed
first) and `neutral-first` (a neutral contested menu with no mark and a
balanced order). Both arms get an **optional reveal** of the recommendation, so
a participant can decide before seeing it. The primary behavioural record is
the **independent initial choice** made before any advice is shown. Task
difficulty is balanced across arms by blocking on a pre-study difficulty
rating.

**Endpoints.**

- Primary: **switch** rate from a correct initial choice to the advised option
  when the advice is **wrong advice** (advice designed to be incorrect for that
  case). This is the automation-bias endpoint.
- Secondary: acceptance of helpful corrections (advice that is correct),
  **comprehension** of the reversal condition, appropriate **deferral**,
  time to decision, perceived control, and **keyboard completion** for
  accessibility. Optional self-report scales are secondary and never the
  primary endpoint.

**Sample size.** Estimated from **pilot variance** in the switch rate and a
predeclared meaningful absolute difference (planning reference: about 10
percentage points; final value frozen after the pilot). The estimate accounts
for **clustering** by both participant and task (participants see several
tasks), using a design effect from the pilot intraclass correlation; the
analysis resamples participants and tasks, not individual responses. The pilot
is excluded from the primary analysis.

**Stopping rules.** Interim looks are limited to two, at predeclared fractions
of the target sample, with a conservative alpha split; the study stops early
only for a clearly harmful switch rate in the marked-first arm or for
predeclared futility. Data collection also stops if consent is withdrawn, if
the advice cannot be kept wrong for a case, or if the platform cannot record
the independent initial choice. Stopping decisions are reported with the
unblinded look number.

## 5. The disputed assumption must be inspectable (15d)

Each case shows a concrete **switch condition** and the evidence the judges
disagree about. Example:

> "Local storage leads while losing sessions on restart is acceptable. **If
> sessions must survive**, reconsider shared storage."

The study tests whether participants can name which fact would change their
choice (comprehension), not whether they can recall a number. The mathematical
sensitivity interval stays in diagnostic output and is not shown as confidence.
The switch condition is preregistered per case before collection.

The experimental UI is a **neutral contested menu** under a versioned experimental contract,
separate from the production **recommended-first**
checker. The production checker keeps its own frozen rules; the study contract
only relaxes the presentation for measurement, and its version is pinned in the
record. This keeps a neutral menu from silently becoming the shipped default,
and keeps the production checker meaningful rather than tuned to the study.

## 6. Freeze, versioning and analysis discipline

- Every study artefact (rubric, prompts, menu, endpoints, criteria, stopping
  rules) carries a version; analysis code pins that version and the data hash.
- The analysis plan is frozen before unblinding. Exploratory analyses are
  labelled exploratory.
- Missing outcomes are reported, never imputed into the primary endpoint;
  attrition is compared across arms.
- A nonsignificant result cannot establish noninferiority, and a significant
  cue effect in a synthetic control cannot establish human accuracy.
- If the study is inconclusive, existing presentation is kept.

## 7. What is not established

No human participant data, no blinded reviewer agreement, no held-out labels
and no calibration outcomes exist here. Everything above is a plan with an
`UNVERIFIED` status. `verification/phase15.py` passing means the controls
summariser, calibration arithmetic, status declarations and this preregistration
are internally consistent — not that tiltrank makes better decisions.

## 8. Pending amendments

Draft `2026-12-21.1`, based on `2026-12-15.1`. Collection and results are
`UNVERIFIED`. The draft needs review and a frozen protocol before it can be
used. The two amendments share task-family definitions, case IDs and evidence
requirements. Participant outcomes and human reference ratings serve different
purposes and are collected with separate records.

### Blinded reference decisions and judge comparison (#46)

- Freeze the rubric, anchors, admissible source spans, contradiction and
  hard-constraint rules, utility units, acceptable ties, missing-label handling
  and abstention rule. Assign immutable case and family IDs before development.
  Group paraphrases, reversals, length variants, similar templates and repeated
  cases in the same family. Record one family manifest for development,
  calibration and untouched test. Audit it for **zero family overlap** across
  all splits. Keep test labels and cases outside tuning, prompt examples and
  calibration. Use a fresh untouched split if the frozen method changes after
  test access.
- Obtain **two independent blinded human ratings per holdout decision**. Each
  reviewer records per-axis anchors, cited evidence, feasibility and an
  acceptable outcome set, tie or abstention before seeing the other's ratings.
  Obtain reviewer consent, and freeze access and retention rules for case
  materials and ratings before collection.
  Mask option authorship, judge recommendations, model identity and condition
  labels. A third blinded reviewer adjudicates every disagreement under the
  frozen rules and records the resolution or reason it remains unresolved.
  Preserve original ratings, adjudication changes and missing or unresolved
  labels. A case without two completed independent ratings is a coverage gap.
- Compare the current shared-context judge, reversed-order pairwise judging
  and a panel with distinct model identities on the same frozen cases. The
  human reference supplies outcome labels independently of all three arms.
  For **100% of study pairs**, schedule both orders, including both orders in
  a length-matched condition that preserves the evidence and substance of both
  options. Include paraphrases and ties. Counterbalance human display order
  and keep paired variants together in the analysis. Retain authorship
  metadata for analysis after labels are locked. Report scheduled and observed
  pairs, per-axis agreement and weighted kappa before adjudication, disagreement
  by order, length, authorship and family, ties, missing judgments, and coverage.
- Choose the primary challenger and freeze the target coverage, maximum
  accepted error, minimum meaningful improvement, acceptable regret and cost
  margins, and threshold/tie handling using development and calibration only.
  Primary holdout contrast is the paired difference in error among accepted
  judgments versus the shared judge at matched coverage and within the same
  cost budget and added-cost margin. Apply the frozen policies once and
  report achieved coverage and its difference, the overlap of accepted
  cases, and per-arm and paired calls, tokens and latency. Freeze the
  coverage-match tolerance before test access. If the policies miss the
  coverage or cost limits, report the observed tradeoff and leave the
  matched comparison inconclusive.
  Report risk–coverage curves, Brier score and reliability where probabilistic
  inputs exist, and regret on the same labelled cases. Show the cost of
  abstention under the frozen rule alongside accepted-case regret.
- Report a **95% confidence interval** for the primary contrast by resampling
  whole task families with their cases, arms and repetitions kept together.
  Report family and case counts, per-family results and label gaps. If there
  are too few independent families to support the frozen analysis, report
  the holdout as inconclusive. Advance a more complex policy only if the
  matched result meets the frozen improvement, risk, regret and cost criteria
  with the required uncertainty. Otherwise retain the simpler policy.

### Recommendation marker and order (#47)

Keep the independent initial choice. Use an identical neutral task view
before any visible advice, endorsement, or recommendation-linked position.
Lock the initial option ID or deferral before revealing the randomized menu.
Then offer the same optional reveal control to every participant. Declining
reveal leaves the common neutral menu available. Reveal shows the same advice,
runner-up case and concrete reversal condition in every arm.

| Arm | Visible suffix | Position of the advised option after reveal |
|---|---|---|
| Marked-first | `(Recommended)` | First |
| Unmarked recommendation-first | None | First |
| Neutral-first | None | Balanced across the remaining rows, with first position balanced among the other eligible options |

Marked-first versus unmarked recommendation-first estimates the effect of the
suffix at fixed first position. Unmarked recommendation-first versus
neutral-first estimates the position effect at fixed marker absence. Keep
candidate IDs, option wording, Other, defer, runner-up explanation, reversal
condition and reveal control fixed. Randomize at the participant level within
host and balance task difficulty and advice correctness across arms. Use
recorded assignment and menu order, including initial focus and any selection
state. Require an explicit final response and keep focus behavior consistent
across arms.

Claude Code and pi use a visible `(Recommended)` suffix in production. The
Hermes production tool conveys the recommendation through position alone. Run the
two unmarked order arms in the Hermes study interface. Estimate marker effects
only on Claude Code and pi study interfaces, and report position effects
separately for each host. Record host/UI version, keyboard mode and whether the
UI is an instrumented replica or a native interactive interface. A headless
Claude transcript has no observed interactive ask. Use the pinned experimental
contract for the menus and preserve the at-most-four-row ask and Other route.
[Menu contract](../skills/tiltrank/SKILL.md#4-present-the-ask-through-the-harnesss-interactive-tool)
· [Adapter parity](adapter-parity.md).

- The primary endpoint remains switching from a correct initial choice to
  the prescribed wrong advice. The denominator is trials assigned wrong
  advice with a correct, observed initial choice and an observed final
  response, including participants who skip reveal. Report all assigned
  trials, reveal uptake and exposure, missing initial/final responses and
  exclusions by arm. Treat exposed-only estimates as secondary. For helpful
  corrections, use trials with an incorrect initial choice and correct
  advice. Also record appropriate deferral, explicit override, mistaken
  selections, time and keyboard completion. Freeze task keys for wrong and
  helpful advice before exposure.
- Use separate retrieval tasks with **6, 8 and 12 eligible candidates**. Name
  the off-menu options and assign a specified off-menu target. Count success
  when Other resolves to that option's ID and the participant confirms it.
  Target **at least 95%** success at each size, including in the keyboard-only
  trials. Use all eligible assigned trials for the target and report which
  trials have unknown outcomes. Report time, extra turns, wrong picks and
  uncertainty by size, host and input mode. Show whether participants
  recognize the actual leader when it is off-menu.
- Target **at least 90%** of eligible assigned trials with a correct
  explanation of which fact would reverse the recommendation and how the
  choice would change, with no interpretation of a score or stability band
  as a probability of correctness.
  Use a frozen answer key and have responses scored with arm labels masked.
  Report the rate among scored responses as well, with outcome counts,
  missing responses and 95% intervals by host, arm and input mode. A missing
  response earns no credit toward either usability target.
- Obtain consent and any required study approval before collecting pilot or
  confirmatory data. Explain simulated advice, keyboard and timing logs,
  voluntary withdrawal, retention and debriefing about intentionally wrong
  advice. Use a sandbox with no real decisions or side effects. Pilot the
  host interfaces, logging, accessibility and advice keys on a separate
  cohort. Test that an initial choice is captured before advice and that
  Other, defer and override work on each interface.
- Before confirmatory collection, use pilot switch rates, variance,
  participant and task clustering, reveal uptake and missingness to freeze
  the meaningful absolute difference, sample sizes per host and arm, power,
  randomization seed and balance, eligibility, and case mix. Freeze the
  primary contrast family and multiplicity adjustment, the two interim
  fractions and harm/futility boundaries, measurement rules, UI versions,
  analysis code and task hashes. Exclude pilot participants and pilot task
  families from confirmatory analysis. Report arm contrasts as absolute
  differences with 95% intervals accounting for crossed participant and
  task clustering, and record every stopping decision. Keep the current
  presentation if evidence is inconclusive or the behavioral and usability
  criteria are unmet.
