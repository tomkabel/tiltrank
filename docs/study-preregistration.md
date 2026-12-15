# Study preregistration — Phase 15 (#46, #47)

Status: `UNVERIFIED`. This is a preregistration, not a result. No human
participants, no blinded reviewers and no held-out labels exist in this
repository; every external-evidence field in `study-preregistration.json` is
marked `UNVERIFIED` and no numeric participant outcome is reported anywhere.
The offline scaffolding (`scripts/eval/calibration.py`, `scripts/eval/study.py`)
is exercised by `verification/phase15.py`; that proves arithmetic and reporting
shape, not judgement quality.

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
