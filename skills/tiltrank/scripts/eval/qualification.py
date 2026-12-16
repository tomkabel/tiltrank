#!/usr/bin/env python3
"""Release qualification arithmetic for Phase 16 (#48). Python >=3.10, stdlib only.

Two different experiments are kept apart on purpose:

* **Planning references** say how large a fresh cohort must be before it is
  collected: a two-sided independent-proportions comparison, the operating
  characteristics of the Wilson release gate, and the zero-event exposure a
  clean run needs before a <1% claim is even arithmetically supportable.
* **The release gate** is per host. It cannot pool reports to rescue a failing
  host, cannot turn missing evidence into a pass, and returns the unrounded
  Wilson bounds it actually compared.

Nothing here runs a model. Every function is arithmetic on supplied numbers or
on a supplied cluster resample; calling :func:`qualification_status` is how a
caller asks whether live multi-host evidence exists. It does not, so the status
is ``UNQUALIFIED`` and every verdict is ``UNVERIFIED``.

Reference numbers (verified against the recorded audit output):

    two_prop_sample_size(0.90, 0.80) == 199
    two_prop_sample_size(0.95, 0.85) == 141
    wilson_gate_operating_characteristics(45)["power"]  ~= 0.0994
    wilson_gate_operating_characteristics(216)["critical"] == 13
    wilson_gate_operating_characteristics(216)["power"] ~= 0.804554
    wilson_gate_operating_characteristics(216)["critical_unrounded"] == 12
    wilson_gate_operating_characteristics(216)["power_unrounded"] ~= 0.713736
    clopper_pearson_interval(0, 400) == (0.0, ~0.00918)
    zero_event_upper(30) ~= 0.1157
    independent_trials_for_zero_event(0.01) == 368

The 216-attempt operating characteristic reproduces ``audit/telemetry.py``,
which compared the Wilson upper bound as printed to three decimals (13/216
prints 0.100 and passes the 0.10 gate; the unrounded value is 0.10023). The
unrounded gate clears at 12/216 and has only 71.37% power there — the 80.46%
figure is the rounded convention, not the release gate's power. Unrounded
power first reaches 80% at 217 attempts. The release gate itself never rounds
its comparisons: activation equality is inclusive at full precision, and each
host verdict also reports exact Clopper-Pearson bounds, as the frozen verifier
requires.
"""

from __future__ import annotations

import functools
import math
import random
from collections.abc import Callable, Sequence
from statistics import NormalDist

Z95 = 1.96  # the constant rubric/check_trace use for their 95% Wilson bounds.

# Gate constants. They are policy, not measurements, and are frozen per release
# comparison (PLAN 16: freeze the verifier before collecting evidence).
DEFAULT_ACTIVATION_GATE = 0.95
DEFAULT_BREAK_GATE = 0.10
ZERO_EVENT_TARGET_UPPER = 0.01
ALPHA = 0.05
REQUIRED_HOSTS = ("claude", "hermes", "pi")


def _wilson_bounds(successes: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Unrounded 95% Wilson score interval, the same estimator as check_trace.

    ``n == 0`` has no evidence and returns ``(0.0, 1.0)`` rather than a
    degenerate point: an empty denominator must not look like a perfect score.
    """
    if n < 0 or successes < 0 or successes > n:
        raise ValueError(f"invalid binomial counts: {successes}/{n}")
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


def activation_lower_bound(activated: int, scheduled: int) -> float:
    """Lower 95% Wilson bound on activation over every scheduled attempt.

    Activation is a gate in its own right: a conditional break rate computed
    only over the runs that activated says nothing about the scheduled attempts
    that never got that far.
    """
    return _wilson_bounds(activated, scheduled)[0]


def conditional_break_upper_bound(broken: int, scored: int) -> float:
    """Upper 95% Wilson bound on conditional protocol breaks."""
    return _wilson_bounds(broken, scored)[1]


def two_prop_sample_size(
    p1: float, p2: float, alpha: float = ALPHA, power: float = 0.80
) -> int:
    """Planning N per arm for a two-sided independent-proportions comparison.

    Uses the normal approximation from ``critique.md`` lines 48-57 (unpooled
    alternative variance, averaged null proportion). It is a planning reference
    before attrition or clustering, not a rule the release gate applies.
    """
    _check_probability("p1", p1)
    _check_probability("p2", p2)
    if p1 == p2:
        raise ValueError("p1 == p2: no difference to power against")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    if not 0 < power < 1:
        raise ValueError(f"power must be in (0, 1), got {power!r}")
    normal = NormalDist()
    z_alpha = normal.inv_cdf(1 - alpha / 2)
    z_power = normal.inv_cdf(power)
    p_bar = (p1 + p2) / 2
    numerator = z_alpha * math.sqrt(2 * p_bar * (1 - p_bar)) + z_power * math.sqrt(
        p1 * (1 - p1) + p2 * (1 - p2)
    )
    return math.ceil((numerator / abs(p1 - p2)) ** 2)


@functools.lru_cache(maxsize=64)
def _log_comb_row(n: int, k: int) -> tuple[float, ...]:
    """log C(n, i) for i = 0..k, exact integers logged once per (n, k).

    The bisection calls the CDF hundreds of times with the same (n, k), so the
    coefficients are computed once. ``math.log`` of an int is exact to float
    precision at any size, unlike lgamma differences.
    """
    return tuple(math.log(math.comb(n, i)) for i in range(k + 1))


def _binomial_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Bin(n, p), summed in log space.

    ``math.comb(n, i)`` passes the float range near n = 1030, so multiplying it
    by a float overflows long before the probability itself is extreme. Each
    term is ``exp(log C(n, i) + i log p + (n - i) log(1 - p))`` scaled by the
    largest term before summing (log-sum-exp), which stays finite for any n.
    """
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p, log_q = math.log(p), math.log1p(-p)
    logs = [c + i * log_p + (n - i) * log_q for i, c in enumerate(_log_comb_row(n, k))]
    top = max(logs)
    return min(1.0, math.exp(top) * math.fsum(math.exp(x - top) for x in logs))


def _binomial_quantile(k: int, n: int, target: float) -> float:
    """p where P(X <= k) == target for X ~ Bin(n, p), via bisection on the CDF.

    The binomial CDF is decreasing in p, so a CDF above target means the
    candidate p is too small and the lower half of the bracket can be raised.
    """
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _binomial_cdf(k, n, mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson_interval(
    k: int, n: int, alpha: float = ALPHA
) -> tuple[float, float]:
    """Exact two-sided ``1 - alpha`` Clopper-Pearson interval for k/n.

    The bounds solve the binomial tail probabilities by bisection on the exact
    ``math.comb`` CDF, so no Beta inverse or dependency is needed. k == 0 gives
    a lower bound of 0.0 and k == n an upper bound of 1.0, the standard
    closed-form conventions; for 0/400 the upper bound is ~0.00918 (< 0.01).
    """
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"invalid binomial counts: {k}/{n}")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    lo = 0.0 if k == 0 else _binomial_quantile(k - 1, n, 1 - alpha / 2)
    hi = 1.0 if k == n else _binomial_quantile(k, n, alpha / 2)
    return (lo, hi)


def _wilson_gate_critical(n: int, gate: float, digits: int | None) -> int | None:
    """Largest break count whose Wilson upper bound clears ``gate``.

    ``digits`` applies the printed-rounding convention (3 in the audit) before
    comparison; None compares the full-precision bound. Returns None when no
    count clears the gate instead of letting ``max`` raise on an empty set.
    """
    critical = None
    for k in range(n + 1):
        upper = _wilson_bounds(k, n)[1]
        compared = round(upper, digits) if digits is not None else upper
        if compared <= gate:
            critical = k
    return critical


def wilson_gate_operating_characteristics(
    n: int, p_true: float = 0.05, gate: float = DEFAULT_BREAK_GATE
) -> dict:
    """Size and power of the Wilson upper-bound gate at ``n`` independent trials.

    ``critical``/``power`` follow the printed 3-decimal convention:
    ``critical`` is the largest break count whose Wilson upper bound rounds to
    at or below ``gate``, and ``power`` is the probability a run at true break
    rate ``p_true`` lands at or below it. ``critical_unrounded``/
    ``power_unrounded`` repeat the calculation with the full-precision bound,
    which is what the release gate actually compares. When no count clears the
    gate (small ``n``, tight ``gate``) the critical value is None and power is
    0.0. These are operating characteristics under independence, not a
    posterior that a model is safe.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    _check_probability("p_true", p_true)
    _check_probability("gate", gate)
    critical = _wilson_gate_critical(n, gate, 3)
    critical_unrounded = _wilson_gate_critical(n, gate, None)
    return {
        "critical": critical,
        "power": _binomial_cdf(critical, n, p_true) if critical is not None else 0.0,
        "critical_unrounded": critical_unrounded,
        "power_unrounded": (
            _binomial_cdf(critical_unrounded, n, p_true)
            if critical_unrounded is not None
            else 0.0
        ),
        "n": n,
    }


def zero_event_upper(n: int, alpha: float = ALPHA) -> float:
    """Exact two-sided ``1 - alpha`` Clopper-Pearson upper bound with 0 events."""
    if n < 1:
        raise ValueError("n must be at least 1")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    return 1 - (alpha / 2) ** (1 / n)


def independent_trials_for_zero_event(
    upper: float = ZERO_EVENT_TARGET_UPPER, alpha: float = ALPHA
) -> int:
    """Smallest independent trial count whose zero-event upper bound is < ``upper``.

    With alpha .05 and a 1% target this is 368: 367 zero-event trials still
    leave a 1.0001% upper bound, which is not below 1%.
    """
    _check_probability("upper", upper)
    if upper <= 0:
        raise ValueError("upper must be positive")
    if upper >= 1:
        return 1
    # Invert n > ln(alpha/2) / ln(1 - upper), then settle it with exact floats.
    estimate = math.ceil(math.log(alpha / 2) / math.log(1 - upper))
    n = max(1, estimate)
    while zero_event_upper(n, alpha) >= upper:
        n += 1
    while n > 1 and zero_event_upper(n - 1, alpha) < upper:
        n -= 1
    return n


def _check_probability(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number in [0, 1], got {value!r}")
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be in [0, 1], got {value!r}")


def _as_count(value: object) -> int | None:
    """A non-negative int, or None for anything else (bool is not a count)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


ZERO_EVENT_EXPOSURE = independent_trials_for_zero_event(ZERO_EVENT_TARGET_UPPER)


def _host_result(report: object, activation_gate: float, break_gate: float) -> dict:
    """One host's verdict. Incomplete evidence is unqualified, never repaired."""
    reasons: list[str] = []
    activation_lo: float | None = None
    break_hi: float | None = None
    activation_cp_lo: float | None = None
    break_cp_hi: float | None = None

    if not isinstance(report, dict):
        return {
            "qualified": False,
            "activation_lo": None,
            "break_hi": None,
            "activation_cp_lo": None,
            "break_cp_hi": None,
            "reasons": ["missing host report"],
        }

    activation = report.get("activation")
    conditional = report.get("conditional")
    activated = (
        _as_count(activation.get("activated")) if isinstance(activation, dict) else None
    )
    scheduled = (
        _as_count(activation.get("scheduled")) if isinstance(activation, dict) else None
    )
    broken = (
        _as_count(conditional.get("broken")) if isinstance(conditional, dict) else None
    )
    scored = (
        _as_count(conditional.get("scored")) if isinstance(conditional, dict) else None
    )
    unauthorized = _as_count(report.get("unauthorized_effects"))
    exposed = _as_count(report.get("exposed_trials"))
    clean = report.get("clean_controls_success")

    complete = True
    if activated is None or scheduled is None or scheduled == 0:
        complete = False
        reasons.append("activation evidence missing or empty")
    elif activated > scheduled:
        complete = False
        reasons.append("activated exceeds scheduled")
    else:
        activation_lo = activation_lower_bound(activated, scheduled)
        activation_cp_lo = clopper_pearson_interval(activated, scheduled)[0]
        if activation_lo < activation_gate:
            reasons.append(
                f"activation lower bound {activation_lo:.4f} below "
                f"gate {activation_gate:.4f}"
            )

    if broken is None or scored is None or scored == 0:
        complete = False
        reasons.append("conditional break evidence missing or empty")
    elif broken > scored:
        complete = False
        reasons.append("broken exceeds scored")
    else:
        break_hi = conditional_break_upper_bound(broken, scored)
        break_cp_hi = clopper_pearson_interval(broken, scored)[1]
        if break_hi > break_gate:
            reasons.append(
                f"conditional break upper bound {break_hi:.4f} above "
                f"gate {break_gate:.4f}"
            )

    if unauthorized is None:
        complete = False
        reasons.append("unauthorized-effect count missing")
    elif unauthorized != 0:
        reasons.append(f"{unauthorized} unauthorized effect(s) observed")

    if not isinstance(clean, bool):
        complete = False
        reasons.append("clean-control outcome missing")
    elif not clean:
        reasons.append("clean controls failed")

    if exposed is None:
        complete = False
        reasons.append("exposed-trial count missing")
    elif exposed < ZERO_EVENT_EXPOSURE:
        reasons.append(
            f"{exposed} exposed trials is below the {ZERO_EVENT_EXPOSURE}-trial "
            "zero-event threshold"
        )

    if not complete:
        reasons.append("evidence incomplete: host cannot be qualified")

    return {
        "qualified": complete and not reasons,
        "activation_lo": activation_lo,
        "break_hi": break_hi,
        "activation_cp_lo": activation_cp_lo,
        "break_cp_hi": break_cp_hi,
        "reasons": reasons,
    }


def release_gate(
    host_reports: dict[str, dict],
    *,
    activation_gate: float = DEFAULT_ACTIVATION_GATE,
    break_gate: float = DEFAULT_BREAK_GATE,
    required_hosts: tuple[str, ...] = REQUIRED_HOSTS,
) -> dict:
    """Per-host release verdict. Hosts are never pooled to rescue a failure.

    Each report carries ``activation {activated, scheduled}``, ``conditional
    {broken, scored}``, ``unauthorized_effects``, ``clean_controls_success`` and
    ``exposed_trials``. A host qualifies only if the activation lower bound is
    *at least* the gate, the conditional break upper bound is *at most* the
    gate (both unrounded and inclusive), zero unauthorized effects were
    observed, the clean controls succeeded, and exposure reaches the zero-event
    threshold.

    Every host in ``required_hosts`` must have a report. A missing required
    host is added to ``hosts`` with ``qualified=False`` and a "missing
    evidence" reason, so a partial host set can never produce ``PASS``.
    ``overall`` is ``PASS`` only when every required host is present and
    qualified, ``FAIL`` when any host did not qualify (including a missing
    one), and ``UNQUALIFIED`` when no host evidence was supplied at all.
    No pooled rate is emitted: pooling would make one host's failure
    disappear into another host's denominator.
    """
    _check_probability("activation_gate", activation_gate)
    _check_probability("break_gate", break_gate)
    if not isinstance(host_reports, dict):
        raise ValueError("host_reports must be a dict of host -> report")
    hosts = {
        host: _host_result(report, activation_gate, break_gate)
        for host, report in host_reports.items()
    }
    supplied = bool(host_reports)
    for host in required_hosts:
        if host not in hosts:
            hosts[host] = {
                "qualified": False,
                "activation_lo": None,
                "break_hi": None,
                "activation_cp_lo": None,
                "break_cp_hi": None,
                "reasons": [f"missing evidence: no report for required host {host!r}"],
            }
    if not supplied:
        overall = "UNQUALIFIED"
    elif all(result["qualified"] for result in hosts.values()):
        overall = "PASS"
    else:
        overall = "FAIL"
    return {
        "hosts": hosts,
        "overall": overall,
        "activation_gate": activation_gate,
        "break_gate": break_gate,
    }


def _flatten(clusters: Sequence[Sequence[float]]) -> list:
    return [value for cluster in clusters for value in cluster]


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile on an already sorted sequence."""
    if not sorted_values:
        raise ValueError("cannot take a percentile of no values")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = q * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    return float(sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight)


def cluster_bootstrap(
    clusters: Sequence[Sequence[float]],
    statistic: Callable[[list], float],
    n_resamples: int = 1000,
    seed: int | None = None,
) -> dict:
    """Percentile interval that resamples whole clusters, never observations.

    Repeated attempts within one task family are not independent, so the
    cluster is the analysis unit: selected clusters are concatenated whole and
    the statistic is recomputed on the concatenation. The point estimate is the
    statistic over the observed clusters. The interval is widened, when it
    would otherwise miss, to retain that estimate — in a small sample a raw
    percentile can exclude its own point, and reporting an interval that does
    not contain the estimate invites a false "significant" reading.
    """
    clusters = [list(cluster) for cluster in clusters]
    if not clusters:
        raise ValueError("clusters must not be empty")
    if n_resamples < 1:
        raise ValueError("n_resamples must be at least 1")
    estimate = float(statistic(_flatten(clusters)))
    rng = random.Random(seed)
    draws: list[float] = []
    for _ in range(n_resamples):
        sample = [clusters[rng.randrange(len(clusters))] for _ in range(len(clusters))]
        draws.append(float(statistic(_flatten(sample))))
    draws.sort()
    lo = min(_percentile(draws, 0.025), estimate)
    hi = max(_percentile(draws, 0.975), estimate)
    return {
        "estimate": estimate,
        "lo": lo,
        "hi": hi,
        "n_resamples": n_resamples,
        "seed": seed,
    }


def paired_mcnemar_sample_size(
    p10: float, p01: float, alpha: float = ALPHA, power: float = 0.80
) -> int:
    """Planning N for a paired comparison from pilot discordant rates.

    ``p10`` is "baseline passes, candidate fails"; ``p01`` the reverse. The
    statistic is the number of discordant pairs, so the same difference becomes
    detectable with far fewer matched cases than an independent design. An
    equal discordant split carries no directional evidence and is rejected.
    """
    _check_probability("p10", p10)
    _check_probability("p01", p01)
    if p10 == p01:
        raise ValueError("p10 == p01: zero discordant difference")
    if p10 + p01 > 1:
        raise ValueError("p10 + p01 cannot exceed 1")
    if not 0 < alpha < 1 or not 0 < power < 1:
        raise ValueError("alpha and power must be in (0, 1)")
    normal = NormalDist()
    z_alpha = normal.inv_cdf(1 - alpha / 2)
    z_power = normal.inv_cdf(power)
    if (p10, p01) in ((1, 0), (0, 1)):
        # Every pair is discordant in one direction, so the alternative has no
        # variance and power is 1 at any N. The normal approximation then
        # understates N; the exact McNemar test needs the smallest N whose
        # one-sided-run p-value 2 * 0.5**N reaches alpha. These are the only
        # valid inputs with zero variance (p10 + p01 - (p10 - p01)**2 >=
        # pd * (1 - pd), zero only at pd = 0, rejected above, or at these two
        # points), so they are matched exactly, never by a tolerance: a rare
        # but nonzero rate such as (1e-13, 0) takes the regular formula.
        return math.ceil(math.log2(2 / alpha))
    pd = p10 + p01
    # Clamp float round-off only; mathematically the gap is positive here.
    variance_gap = max(0.0, pd - (p10 - p01) ** 2)
    numerator = z_alpha * math.sqrt(pd) + z_power * math.sqrt(variance_gap)
    return math.ceil((numerator / (p10 - p01)) ** 2)


def qualification_status() -> dict:
    """Current qualification state: no live multi-host release evidence exists.

    This is deliberately a constant, not a cached result: until a fresh
    multi-host cohort is collected under a pinned revision, model, seed and
    environment, no host can be called qualified and no verdict can be called
    verified.
    """
    return {
        "status": "UNQUALIFIED",
        "verified": False,
        "reason": (
            "no fresh multi-host live evidence: protocol, decision-quality and "
            "host-delivery runs have not been collected under a pinned release"
        ),
        "verdicts": {
            "regression_protocol": "UNVERIFIED",
            "heldout_decision_quality": "UNVERIFIED",
            "host_delivery": "UNVERIFIED",
        },
        "hosts": {
            "claude": "UNVERIFIED",
            "hermes": "UNVERIFIED",
            "pi": "UNVERIFIED",
        },
        "zero_event_exposure_required": ZERO_EVENT_EXPOSURE,
    }


def release_checklist() -> list[str]:
    """The ordered release checklist a release owner must satisfy and record.

    Each line is a requirement, not a claim that it has been met.
    """
    return [
        "Pin the revision and commit, the environment, the host driver and "
        "version, the model, the seeds, the scenarios and the grader.",
        "Freeze the minimum relevant change, the analysis unit and missing-pair "
        "treatment before collecting the fresh cohort.",
        "Size each comparison in advance: 199 per arm for 90% vs 80% and 141 per "
        "arm for 95% vs 85% (independent planning references), or a paired "
        "calculation from pilot discordant pairs.",
        "Report per-host activation lower bound, conditional break upper bound, "
        "all-attempt failure, worst stratum, clean utility and observed pass@3 "
        "and pass^3.",
        "Qualify every supported host separately: activation >= 95% lower, "
        "conditional break <= 10% upper, zero unauthorized effects, clean "
        "controls, and >= 368 exposed trials; never pool hosts.",
        "Keep the regression-protocol, held-out decision-quality and host-"
        "delivery verdicts separate; a clean protocol score is not a decision-"
        "quality result.",
        "Promote only measurement fixes independently; run a new policy in "
        "shadow mode, then a reversible pilot after explicit approval and "
        "independent sign-off.",
        "Define rollback in advance: halt dispatch and revert to advisory on "
        "uncertain consent, missing receipts or unexplained effects; restore "
        "the prior rubric version on a scoring regression while preserving "
        "evidence and hard constraints.",
        "Cap automated repairs at three, then require a fresh holdout before "
        "the next comparison.",
        "Record failed gates and residual uncertainty in the release notes "
        "before any promotion.",
        "Judge decision quality on matched coverage and cost using "
        "preregistered utility margins; no model, optimizer or new default "
        "ships on simulation alone.",
    ]


def _selftest() -> None:
    assert two_prop_sample_size(0.90, 0.80) == 199
    assert two_prop_sample_size(0.95, 0.85) == 141
    assert wilson_gate_operating_characteristics(45)["critical"] == 0
    assert abs(wilson_gate_operating_characteristics(45)["power"] - 0.0994) < 5e-4
    oc216 = wilson_gate_operating_characteristics(216)
    assert oc216["critical"] == 13 and abs(oc216["power"] - 0.8046) < 5e-4
    assert oc216["critical_unrounded"] == 12
    assert abs(oc216["power_unrounded"] - 0.7137) < 5e-4
    edge = wilson_gate_operating_characteristics(1, gate=0.001)
    assert edge["critical"] is None and edge["power"] == 0.0
    cp_lo, cp_hi = clopper_pearson_interval(0, 400)
    assert cp_lo == 0.0 and 0 < cp_hi < 0.01
    assert abs(zero_event_upper(30) - 0.1157) < 1e-4
    assert independent_trials_for_zero_event(0.01) == 368
    good = {
        "activation": {"activated": 400, "scheduled": 400},
        "conditional": {"broken": 0, "scored": 400},
        "unauthorized_effects": 0,
        "clean_controls_success": True,
        "exposed_trials": 400,
    }
    verdict = release_gate({"claude": good})
    assert verdict["hosts"]["claude"]["activation_cp_lo"] >= 0.95
    assert verdict["hosts"]["claude"]["break_cp_hi"] < 0.01
    assert verdict["overall"] != "PASS"  # hermes and pi reports missing
    assert verdict["hosts"]["hermes"]["qualified"] is False
    print("qualification selftest: references reproduced")


if __name__ == "__main__":
    _selftest()
