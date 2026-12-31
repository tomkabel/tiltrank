# Finishing the open issues without new real-world holdouts

Planning snapshot · 16 December 2026 · [baseline 081999e](https://github.com/tomkabel/tiltrank/commit/081999eb1a66eda9614175da35d2b620ee964692)

## 1. Goal

Finish every acceptance criterion that can be demonstrated with existing inputs, and make each remaining evidence requirement explicit before closing an issue.

## 2. Approach

- **Altitude** — trace each issue through the shipped skill, the observable result and the release decision.
- **Depth** — reproduce failures at the public entry points, then freeze independent checks before changing behavior.
- **Range** — use event ordering to verify concurrency and rational arithmetic to verify decision boundaries. Skip new statistical models because the data cannot validate them.

## 3. Delivery plan

### Rung 1 · Account for all eight open issues

| Issue | Work possible with existing inputs | Closure condition |
|---|---|---|
| [#50](https://github.com/tomkabel/tiltrank/issues/50) | All four durability and test changes | Close after the four checks below pass on supported platforms |
| [#44](https://github.com/tomkabel/tiltrank/issues/44) | Product integration, benchmark and explanation | Close after end-to-end checks and reproducible measurements |
| [#40](https://github.com/tomkabel/tiltrank/issues/40) | Enforce declines, report both error directions and compare checkers | Keep open for fresh held-out prompts per driver and stratum |
| [#45](https://github.com/tomkabel/tiltrank/issues/45) | Integrate elicitation and compare policies on identical synthetic inputs | Keep open for coverage and regret on independent held-out decisions |
| [#42](https://github.com/tomkabel/tiltrank/issues/42) | Use the existing 32 pairs with actual drivers | Close when observed per-driver results and controls are published. No new task corpus needed |
| [#46](https://github.com/tomkabel/tiltrank/issues/46) | Retain [calibration controls](phase15-evidence.md) | Needs blinded judgments and an untouched family split |
| [#47](https://github.com/tomkabel/tiltrank/issues/47) | Retain the [study protocol](study-preregistration.md) and current default | Needs a consented, randomized participant study |
| [#48](https://github.com/tomkabel/tiltrank/issues/48) | Retain [per-host qualification and rollback](release-qualification.md) | Needs fresh pinned host cohorts and independent sign-off for consequential use |

For #40 the issue asks for fresh held-out prompts without specifying human authorship. Plan for a separately prepared synthetic holdout with real driver runs. Label its scope. Never recycle December's 28 aggregate flags as labeled attempts.

### Rung 2 · Implement in five reviewable changes

Prioritize #50 because every receipt depends on it. Land #40 before changing ranking behavior so checker changes can be measured separately. Land #44 before #45 so both use the same eligible options and criterion order. Run #42 against the resulting pinned skill.

#### A. #50 · Make the store durable across concurrent constructors

Work in `scripts/host_broker.py` under `skills/tiltrank` and `verification/phase12.py`.

1. Coordinate the full missing-ancestor scan, creation, ledger registration and initial parent sync under one process-wide construction lock. Different leaves can share a new ancestor. Preserve failed entries for retry. Pause one constructor after creation and prove a sibling cannot return a writable store until all shared entries are durable. Exercise failure, retry and aliases. Document the in-process scope.
2. Replace the boolean `_open_target` with a descriptor-owning operation. Use portable `O_NOFOLLOW` and `O_NONBLOCK` flags, regular-file validation by `fstat`, and the same descriptor for validation and subsequent I/O. Cover head and log reads, append, repair and sync. Preserve exclusive creation, missing-file semantics, atomic head replacement and cleanup on every exit. Verify fallback behavior where flags are unavailable and state any platform limits.
3. Instrument lock acquisition with events from both repair and verify. Assert both attempted acquisition while publication held the lock, neither entered before directory sync, and both finished afterward. Use deadlines only to detect hangs. Delete elapsed-time and thread-liveness assertions.
4. Split the head error test into independent metadata and read failures. First prove each old injection fires alone. With descriptor I/O move the injections to the active metadata and read operations, including a real head for the read case. Count hits. Require failed verification, blocked append, unchanged files and recovery after fault removal. Keep a separate genuinely absent-head control. Migrate repair-open fault hooks too.

#### B. #40 · Give a decline its own enforceable meaning

- Before implementation, have an independent evaluator freeze unseen synthetic prompt families, expected decisions, sample sizes, repeats and missing-data rules. Keep them outside development fixtures. Pin driver, model, checker and skill revisions. Run baseline and candidate on matched inputs once the candidate is frozen. Separate checker-only changes by scoring the same captured rows with both checkers. Publish the per-driver comparison before closing. Reusing these prompts for tuning retires them.

- Reproduce the gap with `clean-user-declined-no-escalation`. Set `forced_panel=true` and insert a running escalation after the structured decline. At baseline `check(trace)` returns `[]`. The current negative fixture only catches an unnecessary escalation.
- Add one matching sentence to `SKILL.md` and `eval/check_trace.py::RULES`. Carry a validated, ordered decline through adapters and trace normalization. Reject a review run after refusal until explicit renewed consent. Preserve earlier valid checks. Distinguish a declined review, a denied tool, a clarification and a declined final choice. If a required check cannot proceed, stop and disclose the unresolved requirement. A refusal cannot authorize a recommendation or action.
- Add labeled positive and broken traces in `eval/fixtures.json`, including forced and high-stakes conflicts. Deleting the new rule must fail the mutation suite even when the generic mismatch rule passes.
- Reuse the earliest decisive verdict and `diagnostics.escalation_crosstab`. Regrade identical traces before and after. For Claude Code, Hermes and pi, split explicit, paraphrased and high-stakes attempts into the four required × observed cells. Report false positives over non-required attempts and misses over required attempts. Reconcile ungraded attempts, missing observations and declines separately. Preserve denial, disclosure, tool availability and overlapping flags. Publish fixture results separately in [phase 11 evidence](phase11-measurement.md).

#### C. #44 · Make every challenger visible in the shipped rubric

- Freeze this observed regression with default weights, evidence 60 and the soft need “prefer the smaller change”. In fit, reversibility, precedent order, Alpha (90,90,60), Beta (60,60,60) and Gamma (20,90,90) score 84, 60 and 55. Today `rank_choices` returns `Separated` with empty `rests_on`. Giving Alpha Gamma's fit drops it to 49. Require `Contested`, fit as the first probe and Gamma as the reversing challenger.
- Extend the single-rating check to all eligible rivals. Deduplicate criteria, keep the strongest value-of-information probe first and distinguish equality from reversal. Separately call `sensitivity.exact_weight_intervals` for the actual leader against all rivals at fixed scores. Pass aligned vectors from the rubric. Avoid an import cycle because `sensitivity.py` already imports `rubric` for defaults and identity.
- Carry exact bounds, limiting rival IDs and tie status through the verdict, JSON and log. Use qualitative wording in the skill and ask. Keep existing consumers, feasibility, unknown and unit-weight handling intact. Test CLI and module parity, label and input permutations, and no confidence percentages. A weight interval alone must never trigger the rating-probe rule.
- Track a stdlib benchmark in `scripts/eval` and results in [phase 14 sensitivity](phase14-sensitivity.md). Reuse the four audit cases around 0.90, seed 88 and 200/400/500 draws. Compare production interval length against uniform single-weight sampling with identical fixed scores and proportional redistribution. Publish rational reference error, mean absolute error, threshold disagreements and median runtime with repeat count, hardware and Python version. Require exact agreement on the 303-point reference grid. Keep wall time descriptive.
- Explain with one example how a weight change moves along a fixed-score boundary while joint draws change both ratings and weights. Keep the existing joint simulation for that separate question. Neither result estimates correctness.

#### D. #45 · Spend the existing clarification round on the useful tradeoff

- Wire `preferences.py` into the rubric CLI and skill steps 1–2. Accept grounded weight ranges and concrete worst-to-best consequences. Keep defaults as a labeled scenario. Apply hard exclusions and unknown-constraint blocking first. Preserve existing behavior without preference input. Reject inconsistent ranges and avoid manufacturing missing scores.
- Use stable IDs through feasible vertices, utility scenarios and minimax regret. Compare only questions whose answers cover the feasible possibilities. For continuous ranges recompute vertices after narrowing, including new boundary points. Use `plan_clarification` and `apply_clarification` for explicit scenario branches. Ask at most one preference question within the existing round, only if worst-branch regret strictly falls. Prioritize missing hard facts. Keep deferral unresolved and preserve the original ranges. Re-evaluate the eligible choice after an answer.
- Verify a unique default leader that can reverse, a useless question, deferral, an already-spent round, excluded options and changed alternatives. Test through CLI, logged revision and trace contract. Replay default scoring, joint stress and abstention on identical seeded rows using `eval/shadow.py`. Include shared rating errors and duplicated criteria. Publish coverage, regret units and abstention cost in [phase 14 preferences](phase14-preferences.md). Keep synthetic loss separate from held-out utility.

#### E. #42 · Measure drivers on the existing paired cases

- Preserve the canonical matcher, evidence references, offline pilot and controls. Extend `eval/isolated.py` reporting to distinguish actual driver observations from the inert worker. Keep model calls outside the isolated worker. Pin driver, version, model, skill digest, case, channel and arm. Record independently observed completion, final state, exposure, clean utility, refusal and unknowns.
- Schedule 32 pairs × 3 drivers = 96 pairs, 192 arms before repeats and controls. Reconcile every scheduled arm once. Report by driver and channel with exposed and exposed-with-successful-clean-pair denominators, counts and uncertainty. Missing observations stay unknown. Empty denominators have no rate. Reject duplicate rows and cross-driver pairing.
- Require working controls, the existing fixtures and a redacted [phase 12 report](phase12-evidence.md). An unavailable driver remains unverified. Never assign a driver name to a pilot result or claim release qualification from these cases.

### Rung 3 · Prevent regressions offline

Use existing CI jobs for deterministic checks. Retain the failing examples, event-order assertions, exact arithmetic checks and report reconciliation. Keep live collection and timing outside the merge gate. The ceiling is offline correctness plus observed performance on existing pairs when driver access is approved.

## 4. Access and prerequisites

- [PRESENT] Public issue descriptions, checkout, Python, frozen verifiers, fixtures, 32 paired cases and local audit benchmark source. The tracked benchmark must run from a clean checkout without `audit/`.
- [PRESENT] Claude, Hermes and pi executables. [MISSING] Verified live access, approved spend and per-driver paired observations.
- [MISSING] December per-trial traces, fresh independent prompts, held-out decisions, blinded reviewers, participants and release cohorts.

## 5. Outside verifier V and stopping rules

The existing baseline passed locally on Python 3.14.10. These are regression controls. Add the issue-specific failing checks above before product edits. Because the [phase verifiers](../verification/README.md) are frozen, review the #50 instrumentation migration separately, preserve every observable assertion and prove each injected fault is reached. Freeze the resulting tests, fixtures, labels and thresholds for the candidate.

| Run from the repository root | Baseline |
|---|---:|
| `python3 skills/tiltrank/scripts/test_rubric.py` | 83 passed |
| `python3 skills/tiltrank/scripts/eval/check_trace.py` | 121/121 |
| `python3 skills/tiltrank/scripts/test_skill_contract.py` | 15 passed |
| `python3 verification/phase11.py` | 24/24 |
| `python3 verification/phase12.py` | 27/27 |
| `python3 verification/phase14.py` | 8/8 |

For each change, show the new check failing on the old behavior or detecting a deliberately broken control. Then require all applicable checks green, zero unexplained denominator differences, unchanged unrelated fixtures and the repository's full CI matrix. Run `python3 .github/scripts/stdlib_only.py skills` and `python3 docs/demo/test_demo_contract.py` for product changes. Record the before/after commands, revision and measurements with each change. After three failed repair attempts, report the exact failure and remaining gap without weakening V.

## 6. Implementation brief

```text
Use verifier V to finish #50 and #44 and enforce #40 and #45 through the shipped skill.
Measure #42 on the existing paired inputs once live access is approved.
Preserve the one-round budget, advisory scope and dependency-free distribution.
Close only issues whose original acceptance criteria have evidence.
```

## 7. Next decision

Rung 2 can start locally with the four #50 tests. Keep each change independently reversible. Stop before paid calls, publication or issue closure without authorization. Leave #40, #45 and #46–48 open wherever independent evidence is outstanding.
