# Phase 14b/14c — preference uncertainty and shared-error diagnostics (#45)

Status: `verification/phase14.py` 14b/14c checks pass (8/8 including 14a), and the
CLAUDE.md battery is green. Evidence: `phase14b-green.txt` in the operator's
scratch dir; the grid below is reproducible from `shadow.run_grid()`.

## 14b — `scripts/preferences.py`

Preferences are a box, not a point. `feasible_weight_vertices(ranges)` returns
the corners of `{w : Σw = 1, lo_i ≤ w_i ≤ hi_i}` — enough because a linear
utility attains its extreme at a vertex. Weights come back as Fractions so a
vertex sums to exactly one; an inconsistent or empty box returns `[]`.

`worst_case_regret(options, scenarios)` is minimax regret: per option the worst
`best − own` over the declared scenarios, then the minimizing set. Regret is in
the caller's utility units; it is not a probability of being right.

`weighted_utility_scenarios(choices, weight_ranges)` is the bridge from the
vertex list to those scenarios: one dict per feasible vertex, keyed by choice
label, with each choice's declared scores on the ranged criteria multiplied by
that vertex's weights. A missing or null score raises rather than being
imputed, so an invented input cannot fabricate a regret. In the two-option
fixture (A `fit 90 / rev 20`, B `fit 20 / rev 90`, both weights in `(0.2, 0.8)`)
the two vertices give mirrored utilities, equal regret for both options and a
positive worst-case regret; a question that splits the vertices by preference
leaves zero residual regret and is therefore the one to ask.

`plan_clarification` spends the one clarification round on the question with the
smallest residual worst-case regret. Each answer's scenario subset is scored on
its own; the question's residual is the max over answers, because the branch the
user picks is not under the tool's control. Two skip conditions:

- residual ≥ baseline (the question cannot improve the decision);
- non-informative: every answer maps to the same scenario subset, so the answer
  cannot change the decision or its regret. `q_noop` in the verifier is exactly
  this case — its residual happens to be 0, but it must not be asked.

`apply_clarification` narrows the scenario list to the chosen branch. A deferral
(`deferred=True`, no answer, or `defer/unsure/can't tell/decline/…`) returns the
scenarios unchanged with `unresolved=True`. An unrecognised answer is treated
the same way: the clarifying question must not become a way to smuggle in a
preference.

## 14c — `scripts/eval/shadow.py`

- `smaa_rank_frequencies` — rank frequencies per option over a declared
  scenario set; ties break on option name so the vectors partition the sample.
- `shared_shift_stress` — the leader's ratings drop one anchor band, clipped at
  the floor, against every rival at once, then the verdict is recomputed.
  `retained` counts a still-Separated verdict with the same leader; `abstention`
  is a separation that did not survive. Hard exclusions are preserved and are
  never part of the stress.
- `collapse_duplicate_criteria` — group scores are means, so four proxies for
  one axis average instead of summing; `equal_axes` gives each group 1/|groups|
  (otherwise the summed member weight). Works on plain 1-5 probe scores; those
  stay outside `rubric.LEVELS == (20, 60, 90)`.
- `run_grid` — the 2,000-decision shared-error grid, pure stdlib port of
  `audit/halo.py`: one judge, two options (truth Alpha −0.1, Beta +0.1), three
  criteria, a shared per-option error `rho`, and a directional shift `delta`
  favouring the worse option. Ratings are discretised to the production anchor
  levels and the band is cached by rating pair (729 pairs at most). On this
  host that is roughly 90–100 s wall / 45–50 s CPU, not ~20 s: one run measured
  90.8 s wall / 45.1 s CPU and another ~100.5 s / 49 s. The figure varies with
  load, so treat it as an order-of-minutes check, not a fixed cost.

### Grid (seed 2026, n = 2,000)

Error rates are conditional on a Separated verdict, which is what a user would
have met had the tool spoken up:

| rho | delta | separated | wrong among Separated | wrong ∧ Separated / all | abstention | regret |
|---|---|---|---|---|---|---|
| 0.0 | 0.0 | 554 | 0.3105 | 0.0860 | 0.7230 | 0.8090 |
| 0.0 | 0.6 | 606 | 0.7607 | 0.2305 | 0.6970 | 0.9275 |
| 0.0 | 0.8 | 656 | 0.8628 | 0.2830 | 0.6720 | 0.9550 |
| 0.0 | 1.0 | 723 | 0.9184 | 0.3320 | 0.6385 | 0.9705 |
| 0.5 | 0.0 | 881 | 0.3916 | 0.1725 | 0.5595 | 0.7320 |
| 0.5 | 0.6 | 857 | 0.6849 | 0.2935 | 0.5715 | 0.8650 |
| 0.5 | 0.8 | 888 | 0.7669 | 0.3405 | 0.5560 | 0.8965 |
| 0.5 | 1.0 | 909 | 0.8405 | 0.3820 | 0.5455 | 0.9275 |
| 0.6 | 0.0 | 937 | 0.3917 | 0.1835 | 0.5315 | 0.7150 |
| 0.6 | 0.6 | 924 | 0.6764 | 0.3125 | 0.5380 | 0.8505 |
| 0.6 | 0.8 | 924 | 0.7597 | 0.3510 | 0.5380 | 0.8890 |
| 0.6 | 1.0 | 960 | 0.8302 | 0.3985 | 0.5200 | 0.9185 |
| 0.7 | 0.0 | 999 | 0.4014 | 0.2005 | 0.5005 | 0.7010 |
| 0.7 | 0.6 | 999 | 0.6667 | 0.3330 | 0.5005 | 0.8335 |
| 0.7 | 0.8 | 1004 | 0.7440 | 0.3735 | 0.4980 | 0.8715 |
| 0.7 | 1.0 | 1021 | 0.8208 | 0.4190 | 0.4895 | 0.9085 |

The stressed cells (rho ≥ 0.5, delta ≥ 0.6) span 0.6667–0.8405. That range
**overlaps** the audit's synthetic 66.13–82.27% band (0.6613–0.8227): the lower
end agrees, while the reproduced upper end sits above the audit's. It is not a
subset of that band. The model is ported
from `audit/halo.py`; `regret` is mean 0/1 utility loss (an abstention counts as
a loss), not a calibrated cost.

Variance: the 2,000 decisions are antithetic pairs (each Gaussian error vector
and its negation). The expectation is unchanged and the sign flip is symmetric
in the model, but the per-cell rate has roughly half the variance, so a fixed
seed does not sit near the verifier's bound by luck. An exact 60-node
Gauss–Hermite cross-check of the same model gives 0.6765–0.8462 for the stressed
cells, which the reported 0.6667–0.8405 tracks.

## What this does not establish

A separated verdict is not a claim that the leader is correct; under a judge
with shared error it can be wrong most of the time while looking stable. These
numbers are a synthetic stress result — they live in shadow evaluation, are not
shown to the user, and must not be read as an accuracy estimate. Whether the
tool *decides better* is a Phase 15 question.
