# Phase 16 evidence — qualification, power and rollback (#48)

Status: offline arithmetic and documentation green; **host evidence
`UNVERIFIED`**. The original run of `verification/phase16.py` was 4/4 and the
CLAUDE.md battery passed (ruff 0.17.3 run through `uvx` because `ruff` is not
on PATH). No live model run was made, no host was qualified, and no release
comparison cohort was collected for this phase.

## What exists

### Original run

The Phase 16 run (commit `0806f6a`) used these files. Digests are of the LF
bytes; `git show 0806f6a:<path> | sha256sum` reproduces them (the
qualification module then lived under `.claude/skills/tiltrank/scripts/eval/`).

| Artifact | sha256 |
|---|---|
| `scripts/eval/qualification.py` | `e37be3549a22a3f945f19cb0dc7e4f2ae2b7d78145085b2268ebaa0afba95549` |
| `docs/release-qualification.md` | `acb05eb1431bd9efeeb852a521a13a2dc6aea19d6c885e17cf505177efc78cb6` |
| `verification/phase16.py` | `89679e43e875a3f80af5a9f11d09775982760f84ded5ebae19f7117c4816381b` |

None of these files is unchanged since that run:

- The two PR #49 review rounds (`dd44dab`, `5505edd`) fixed
  `qualification.py` (the Clopper-Pearson overflow past n ~ 1030 and the
  degenerate McNemar case) and added the matching assertions to the verifier's
  existing checks. The check count stayed at 4.
- Phase 18b (`a7509c1`) moved the skill to `skills/tiltrank`: the verifier now
  imports `ROOT`/`SKILL` from `verification/paths.py`, and the release doc's
  command path changed. No check or expected value changed.
- This record added check 16e, which binds the table below.

### Current verifier

| File | SHA-256 |
|---|---|
| `verification/phase16.py` | `45519718c6fa8a67f90bac6aa5e43301c2014aa8985680f608aa3702bc7917bb` |

Check 16e recomputes this digest (CRLF folded to LF) and fails when the
verifier no longer matches it: re-run the verifier and update the table in the
same commit. It also pins the three original-run file/digest pairs above to
their recorded values (the files themselves are not hashed) and requires
exactly one data row under "Current verifier". Only the verifier is bound. Binding `qualification.py` too would
make every phase 16 case in `verification/mutation_selftest.py` go red through
the digest check rather than the behaviour it mutates. Current verification:
`verification/phase16.py` is **5/5**.

## What is measured offline

- Power references: 199 and 141 per arm for the independent-proportions
  planning cases; Wilson gate operating characteristics of 0.0994 at 45
  attempts and 80.46% at 216 under the printed 3-decimal convention (critical
  13, reproducing `audit/telemetry.py`). The **unrounded** convention gives
  critical 12 and 71.37% power at 216, first reaching 80% at 217 attempts.
  The 80.46% figure is therefore not the power of the gate the release code
  applies; `docs/release-qualification.md` corrects the optimistic PLAN wording.
- Zero-event upper bound 0.1157 at 30 trials and the 368-trial threshold for a
  <1% claim; exact Clopper-Pearson bounds are solved from binomial tail
  probabilities (0/400 gives (0.0, ~0.00918); 400/400 gives (~0.99082, 1.0)).
- `release_gate()` per host: activation lower bound, conditional break upper
  bound, zero unauthorized effects, clean controls, the 368-trial exposure
  floor, and the reported `activation_cp_lo` / `break_cp_hi`. Every required
  host (Claude Code, Hermes, pi) must supply a report; a missing one is
  recorded as unqualified with a missing-evidence reason, so a partial host
  set cannot pass. Hosts are never pooled and no pooled rate is emitted.
- `cluster_bootstrap()` resamples whole clusters and reports a percentile
  interval retaining the point estimate; `paired_mcnemar_sample_size()` rejects
  an equal discordant split.
- `qualification_status()` is constant `UNQUALIFIED`, with the three verdicts
  and all three hosts `UNVERIFIED`. The release checklist now also requires
  matched coverage and cost with preregistered utility margins, and that no
  model, optimizer or new default ships on simulation alone.

## What this does not establish

- No host was run. Claude Code, Hermes and pi delivery are `UNVERIFIED`, as are
  the regression-protocol and held-out decision-quality verdicts.
- No pinned release candidate, model, seed or environment exists for a
  comparison, and no fresh holdout was collected. No matched coverage/cost
  comparison under preregistered utility margins was performed; the checklist
  entry is policy, not a measured result.
- The gate and power functions are arithmetic on supplied numbers. They do not
  measure a build's break rate, activation rate or decision quality.
- Promotion, shadow mode, rollback and sign-off are documented policy, not
  observed releases.

## Reproduce

```sh
python3 verification/phase16.py
python3 skills/tiltrank/scripts/eval/qualification.py
```
