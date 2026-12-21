# Phase 14a — exact fixed-score sensitivity

`scripts/sensitivity.py` answers one narrow question about an already-scored
option set: with every sub-score held fixed, how far can a single criterion's
weight move before the leader stops leading? The arithmetic is exact
(`fractions.Fraction`), so endpoints are reproducible and can be checked against
a rational grid. Nothing here resamples; `rubric.py` owns the noisy stability
figure.

## Weight-interval formula

For criterion `i`, let `x` be its proposed weight. The remaining `1 - x` is
redistributed proportionally among the other criteria:

    w_j' = (1 - x) * w_j / (1 - w_i)

The margin against one rival is then affine in `x`:

    margin(x) = x * d_i + (1 - x) * b,   b = sum_{j != i} w_j * d_j / (1 - w_i)

Each `margin(x) >= 0` half-line is intersected with `[0, 1]` and with every
rival; the result is `(lo, hi)` inclusive, or `None` when no weight works.
Constant margins (all `d` equal) become `(0, 1)` when ahead and `None` when
behind. A criterion already carrying all the weight (`w_i == 1`) has no residual
to redistribute; the convention is that the others carry zero weight, so the
interval is `(0, 1)` when every rival is no better on `i`, else `None`.

## Pair report

`fixed_score_sensitivity(choices, weights=None, requirements=None)` excludes
`feasible: false`, orders the eligible options by exact total (ties by score
vector, then opaque id), and reports the leader against every lower option for
every criterion. Each entry carries `status` (`computed` / `unknown` /
`degenerate`), inclusive `lo`/`hi`, `empty`, the current exact `margin`, and
`relation` (`ahead` / `tie` / `behind`). A missing sub-score makes the whole
pair `unknown`; values are never imputed.

## Unnamed weight vectors and antisymmetry

A bare sequence of weights has no criterion names. `score_margin` attaches its
slots to criteria **by position in a canonical criterion order**, never by
display name and never by the leader's rating alone. The canonical order is
symmetric in the two vectors: descending by the pair's **average** rating on
each criterion, ties by original index. Because that order is unchanged when
the two vectors are swapped, the weight attached to each criterion is unchanged
and every difference flips sign. The margin is therefore exactly
**antisymmetric**:

    score_margin(a, b, w) == -score_margin(b, a, w)

for a bare weight vector `w`. Using the leader's own rating to order criteria
made this fail: `[1, 5]` vs `[4, 4]` with weights `[9/10, 1/10]` gave `3/5`,
while the reversed call gave `13/5`. The symmetric order gives `3/5` and
`-3/5`. It also preserves the PLAN fixture: the last slot of
`[(1-x)/5] * 5 + [x]` lands on the pair's weakest criterion (the `1` in
`[5, 5, 5, 5, 1, 5]`), which is why the sweep is `1 - 4x` and ties at `x = 1/4`.
A mapping keeps its own value order; an equal-weight call needs no order at all.

## Substitution fixture

`analyze_substitutions` replaces one leader rating at a time with the rival's
and reports the post-swap margins. The two PLAN rows give:

| leader vs rival | reversals | min margin |
|---|---|---|
| `(5,5,5,5,1,5)` vs `(4,4,4,4,4,4)` | 0/6 | 1/6 |
| `(3,3,5,5,5,5)` vs `(5,5,3,3,3,3)` | 0/6 | 1/3 |

`axis_totals` reproduces the collapsed comparison: grouping the four repeated
proxies as one equally weighted axis moves the totals from `13/3` vs `11/3` to
`11/3` vs `13/3` (the average of the three axis means).

## Beta loss

Under a symmetric Dirichlet with parameter 8 per axis, the fifth weight's
marginal is `Beta(8, 40)`; the fixture's lead `1 - 4 w5` is lost at `w5 >= 1/4`.
`beta_tail(8, 40, 1/4)` is computed from the exact binomial identity
`P(Beta(a,b) >= x) = P(Binomial(a+b-1, x) <= a-1)` and is `0.0708`. The uniform
simplex gives `(1 - x)^(n-1)` for six axes: `uniform_simplex_loss(6, 1/4)`
returns the exact float `0.2373046875` (the PLAN figure, `0.2373`, is its
four-decimal rendering). No rounding is applied to the return value.

`beta_loss_benchmark` samples `Beta(8, 40)` with a fresh `random.Random(seed)` per
draw budget, records the prior, draw count, seed, Monte-Carlo mean and standard
error, and sets `tolerance = 4 * se`. It is deterministic for a fixed
`(seed, draws)`.

## Pareto dominance

`rubric.pareto_dominance(choices, weights=None, requirements=None)` runs after
feasibility and before pairwise judging. It reports complete-score componentwise
dominance (`>=` everywhere, `>` at least once); a missing value blocks the claim.
Zero-weight axes still count as strict dominance, though utility may tie.
Eligible dominated options are preserved in `eligible_ids` (never deleted).
Both `pareto_dominance` and `fixed_score_sensitivity` take their identities
from `rubric.assign_choice_ids`, so two options whose labels canonicalise equal
(`Alpha` / `Ａｌｐｈａ`) keep distinct ids and a strict dominance between them
is still reported. For a unique label the assigned id equals `option_id`'s.

`rank_choices` compares unrounded conservative totals. Tied highest totals
produce an Undetermined verdict and a clarification request. Pareto dominance
orders tied rows for display, with point, rating profile and label as further
display keys. When context is already missing, a stable dominance-only pass
orders the eligible rows.
