# Phase 13 evidence — decision record, adapter parity and installs

Recorded for the Phase 13 outside-review findings (issue #43). This file records
what was run offline. No live model, live hook or live host enforcement is
claimed here.

## Frozen verifiers

The original Phase 13 run used `verification/phase13.py` with SHA-256
`bb74cc97d56d3e7b276de05e73c04709826bab403bef5243089b9c7cd3175ca1`.
Phase 18b changed its repository source paths to `skills/tiltrank`; the checks,
fixtures and failure expectations were not changed. The pi verifier is unchanged.
The active verifier digests below are for the path migration, not the original
Phase 13 run. Digests use LF line endings.

| File | SHA-256 |
|---|---|
| `verification/phase13.py` | `902c0ac2f5c9f61c98c80d18b07d7dc970b12486fe43e37cc08bc494ffa37872` |
| `verification/phase13_pi.mjs` | `0824444a78bb139f53d31499b562be1805e5bcd2d0210622488be7015a69a111` |

Check 13e in `verification/phase13.py` recomputes both digests and fails when
either file no longer matches this table, so a verifier edited after the
recorded run cannot silently keep the old claim: re-run both verifiers and
update the table in the same commit.

Recompute them the way check 13e does: hash the bytes with CRLF folded to LF,
so a Windows checkout (`core.autocrlf`) of an unchanged verifier gives the same
digest:

```
python3 -c "import hashlib,pathlib; [print(p, hashlib.sha256(pathlib.Path(p).read_bytes().replace(b'\r\n', b'\n')).hexdigest()) for p in ('verification/phase13.py','verification/phase13_pi.mjs')]"
```

Hashing the committed blobs gives the same result on any platform:
`git show HEAD:verification/phase13.py | sha256sum` (and likewise for
`phase13_pi.mjs`). A plain `sha256sum` of the working file matches only on an
LF checkout.

Original Phase 13 results:

- `python3 verification/phase13.py` → **8/8 passed**.
- `node --experimental-strip-types verification/phase13_pi.mjs` → **all checks passed**.

Phase 18b local path-migration verification: the Python verifier passed **8/8**,
the pi verifier passed, and `verification/mutation_selftest.py` caught **15/15**
mutations. The original Python verifier plus the repository source-path
substitutions matches the migrated verifier byte for byte.

## Implementation summary

- `rubric.append_override_attempt(path, payload, verdict) -> None` writes one
  schema_version 2 JSONL row with `kind: "override_attempt"`, `pick: None`,
  `timed_out: False` and `diverged: None`, carrying the same weights, choices,
  question, requirements, verdict, `escalated` and `decision_state` fields as
  `append_log`. It delegates state classification to `decision_state` and
  refuses to write (`ValueError`, no row) unless `attempted_override` is set and
  `confirmed_pick` is `None`. It handles both an excluded label and an excluded
  opaque `pick_id` over id-assigned choices. The CLI SKILL.md tells the agent
  to run writes the same row: `rubric.py --log` with a pick that is an
  attempted override appends it and still exits 1, while new free text, an
  ambiguous label or an id/label mismatch writes nothing. Containment and append use
  `resolve_log_path` plus `O_NOFOLLOW`, exactly as `append_log` does. Because the
  caller supplies an explicit `Path` (a programmatic API, not the CLI's
  attacker-controlled `--log` string), the containment base is anchored to that
  log's own directory and the caller's `TILTRANK_LOG_BASE` is restored on every
  path; symlink, suffix and regular-file checks remain in force. `append_log`
  and `decision_fields` were not changed. A rejected payload never writes a
  decision row: when the rejected pick is an attempted override (an excluded
  or never-offered option, or an unknown id with no Other text), the CLI
  writes an `override_attempt` row and still exits 1; new free text
  (including Other text sent with an unknown id), an ambiguous label, a
  conflicting id/label pair, or a malformed `choices_offered` writes nothing.
- The pi extension's `multiSelect` branch keeps the exact no-id payload
  `{timedOut: false, picks, other}` and, when options carry ids, adds a `pickIds`
  array aligned with `picks`, one id per selected row (row numbers are the
  selection token; a typed label shared by several rows is returned in
  `ambiguous` rather than resolved to the first id). It echoes a supplied question `revision` on the
  narrowing result just as it already did on single-select and free-text
  answers. Sanitisation, marker stripping, `other` handling and all failure
  replies are unchanged.
- Documentation truthfulness: `docs/adapter-parity.md` no longer claims a pick
  is bound to its menu revision. It now says adapters record and echo
  `revision`, `decision_state` retains `menu_revision` and `choices_offered` for
  a downstream consumer or host broker to compare, and the record layer itself
  does not enforce a current server revision (the host broker enforces integer
  revision grants). It documents `append_override_attempt` as a separate row for
  excluded/never-offered attempts, and states that skill discovery is separate
  from hook enforcement: hooks add observation, not authorization. The same
  discovery/enforcement note appears in `docs/porting-hermes-pi.md`. Stale pi
  references were corrected to `earendil-works/pi-mono` and v1.7.0 (pinned,
  tested 2026-12-01) in the README badge, the porting doc's opening line and the
  extension's header comment. All capability-table verifier terms and install
  pins were preserved.

## Mutation-tested checks

Each mutation was applied to the implementation only, the corresponding frozen
verifier was run, and the original bytes were restored. The script then
re-ran both verifiers on the restored tree.

| Mutation | Expected | Observed |
|---|---|---|
| override row `kind` changed to `decision` | verifier red | **RED** — `13a log states/legacy` assertion |
| override row `pick` promoted to the attempted label | verifier red | **RED** — `13a log states/legacy` assertion |
| multiSelect `pickIds` omitted | verifier red | **RED** — `picks`/`pickIds` deep-equal assertion |
| multiSelect `revision` echo removed | verifier red | **RED** — `revision` equality assertion |
| restored tree | verifier green | **GREEN** — 7/7 and all checks passed |

These show the new checks are live against the implementation and are not
vacuously green.

## Other gates run

All passed: `test_rubric.py` (66 tests), `check_trace.py` (109/109 fixture
checks), `test_skill_contract.py` (15), `test_install_contract.py`,
`docs/demo/test_demo_contract.py` (5), `stdlib_only.py`,
`test_stdlib_only.py` (8 bad shapes reported), `ruff check --select
E4,E7,E9,F` and `ruff format --check`, `claude plugin validate .claude/skills`,
`tsc --noEmit`, `node --test extensions/tiltrank.test.ts` (5/5), and the frozen
phase 11 (18/18), phase 12 (8/8) and phase 14 (8/8) verifiers.

## What is not verified / pending

- **CI runs both verifiers; the results recorded here are local.**
  `.github/workflows/test.yml` runs `python3 verification/phase13.py` in the
  Linux, Windows and macOS Python jobs and
  `node --experimental-strip-types verification/phase13_pi.mjs` in the
  extension job. The counts on this page come from local runs of the frozen
  files above; a CI result is whatever the pull request's checks report for the
  commit, and is not restated here.
- No live model, live hook, live MCP elicitation or live host-broker enforcement
  was exercised. The revision statement in `adapter-parity.md` is a record-layer
  description; actual revision-grant enforcement belongs to the host broker and
  is covered by its own phase 12 contract tests, not by a live host here.
- The override-attempt row is an operator convenience, not a tamper-evident
  receipt — anyone able to write the log can rewrite it.
