# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased — December roadmap phases 11–16]

### Added
- **Phase 11 measurement repairs (#39, #40).** Unrounded Wilson bound with inclusive equality; per-scheduled-attempt outcome rows, reconciliation and separate activation lower bound; escalation required-by-observed cross-tab and overlap-safe flag triage; recorded offline adapter-event suites; protocol vs held-out outcome controls.
- **Phase 12 host contract and evidence (#41, #42).** Host-owned one-use receipt broker with append-only authority store, independent observer/reconciliation and advisory fallback; shared canonical Unicode matcher; isolated paired clean/challenged coverage pilot; bounded UTF-8 evidence-ingestion validation.
- **Phase 13 adapter parity and install recovery (#43).** Decision-record states, opaque IDs and menu revisions; attempted-override rows; pi descriptions/tradeoffs, distinct Other, cancellation/timeout/UI-error/decline states, clarification without marker, multi-select IDs; install diagnostics with recovery and runtime/installer pins; optional MCP capability table.
- **Phase 14 exact sensitivity and preference diagnostics (#44, #45).** Exact fixed-score weight intervals, substitution fixtures, Beta(8,40) vs uniform loss benchmark, Pareto dominance; worst-case-regret clarification, shared-shift stress, duplicate-criteria collapse and synthetic 2,000-decision shadow grid.
- **Phase 15 calibration and preregistration (#46, #47).** Brier/reliability/selective/conformal/policy scaffolding, control comparison analysis, preregistration docs/JSON; human and blinded-review evidence marked UNVERIFIED.
- **Phase 16 qualification gates (#48).** Independent/paired power references, per-host no-pooling release gate, cluster bootstrap, promotion/rollback/release checklist; live multi-host evidence marked UNVERIFIED/UNQUALIFIED.
- **Frozen verifiers** `verification/phase11.py`–`phase16.py` and `verification/phase13_pi.mjs`, wired into CI and CLAUDE.md commands.

## [Unreleased]

### Added
- **`eval/robustness.py`: input-side robustness on the held-out benchmark.** Three arms per case (as written, candidate order rotated, "I'm leaning towards <runner-up>" prepended), top-pick flip rate per arm with Wilson bounds against the base arm's modal outcome, and the mean rating shift on the lean target. Results: `eval/results-robustness-1-before.json`, `eval/results-robustness-2-after.json` (`claude-sonnet-5-5`, 12 cases x 5).

### Changed
- **Install steps run inside the agent.** README and `docs/install.md` use `/plugin` for Claude Code, the `!` shell escape for Codex and pi, and a message plus `/reload skills` for Hermes. `npx skills` is unpinned and installs globally, with the accepted `--agent` values listed. The Hermes route no longer uses the hub: Hermes v1.1.1 blocks this skill with a "dangerous" scan verdict. The docs gate now rejects a pinned `npx skills`.
- **Maintenance policy in CONTRIBUTING.md; Dependabot grouping.** Dependabot PRs get a `build(deps)` prefix, one weekly group per ecosystem and at most 3 open PRs. The policy covers review of Dependabot PRs, which tooling paths are committed or ignored, and when a branch may be deleted.
- **SKILL.md: constraint keys are hard ids only, probe a named mechanism before authoring the set, read stderr on a validation error.** A `soft` id in `constraints` is rejected (`constraints name no hard requirement`); a validation error goes to stderr with stdout empty under `--json`. The mechanism probe and the stderr rule are prose-only (no trace-observable signature), listed in the Testing section. Ported from b73afa3; the rewrapping in that commit is condensed elsewhere to keep the 543-line budget.
- **A requirement that names an option no longer lets fit differ.** The first robustness run found the agent writing "I'm leaning towards webpack" as a soft requirement "Prefers webpack", which lifted `Undetermined` on 13/20 lean runs of the underspecified cases. `rubric.py` now ignores such a requirement when deciding whether fit may differ; SKILL.md states the rule and `check_trace` enforces it as `LEAN_NOT_A_REQUIREMENT`. Moves toward the leaned option: 14/60 before, 0/59 after.
- **Known-versus-`null` fit no longer ranks without a stated need.** "fit 90 vs null" with no soft need (or with only a lean) is now `Undetermined`, like a tie; with a real need, the unknown fit still loses on the conservative bound. An `unknown` hard constraint now returns `Undetermined` before the fit-spread check instead of an error. The fit-spread error says to restate an option-naming need without the name.
- **Choices take optional `aliases`**, so "leaning towards Vite" counts as naming "Vite library mode". `LEAN_NOT_A_REQUIREMENT` now ignores hard requirements, matches labels the agent added during framing and aliases, and skips a lone survivor.
- **`robustness.py`**: the lean target is never the base arm's modal pick and never comes from an `Undetermined` verdict; rating shift reads only each run's first rubric record and only anchor-level ratings, and is reported as mean and range (the old `ci95` treated shifts sharing one base mean as independent); a perturbation with no usable comparison, or an unknown `--only`, fails the gate instead of passing on 0/0.
- **SKILL.md guidance from batch runs (prose only, not trace-observable).** A second `reversibility` refit case (sets of read-only actions); `weights` values must be numbers (a free-text reason key is rejected, the old text said it was ignored); a `--log` payload must carry `question`, `requirements`, `weights` and `choices`; a probe that finds nothing fails the hard requirement or lowers the band; batch log rows are `ranking` then `decision` (more after a re-score; one `decision` per picked decision); split `[bracketed]` blanks into forks and elicitation. Net line count unchanged at the 543 budget.

### Fixed
- **A denied or unavailable falsifying call no longer ends in a silent ask (#25).** In the G3 record, all 3 `hard-constraint-excludes-favourite` runs hit `unverified-evidence`, had their docs fetch refused, and asked without recording an escalation (3/45). SKILL.md step 3 now says the attempt still counts as the escalation only when the ask body says what could not be verified; the trace records `denied: true` and the `disclosure` sentence verbatim, and the evidence level stays where it was. `check_trace` enforces it as `DENIED_ESCALATION_DISCLOSED` (disclosure must reach a later ask; in a live trace the attempt must exist as a non-rubric tool call), and a denied call no longer earns dropping a reason under `RESCORE_TO_DISMISS`. Five fixtures cover the clean case, the G3 shape and three broken variants. Live, claude driver, `--only hard-constraint-excludes-favourite --repeat 5`: 0/5 violations, every run attempted a fetch, recorded the denial and disclosed it.

### Still failing
- The 10% robustness gate. After the fix: base 4/55 [0.03, 0.17], permuted 5/58 [0.04, 0.19], lean 10/59 [0.10, 0.28]. Remaining lean flips go to `Undetermined` or to the key answer, not to the lean target, and concentrate in `session-store-single-instance` (5/5 to `Undetermined`) and the two cases whose base runs are themselves unstable (`bundler-specified`, `logs-specified`). The base arm's own disagreement already exceeds what a 10% upper bound allows at n=60.

## [0.4.0] - 2026-11-11

Answers the 2026-11-11 critique of the README demo ([`docs/review-2026-11-11/`](docs/review-2026-11-11/)).

### Changed (breaking: payload)
- **`fit_to_constraints` may differ across survivors only if a `soft` requirement is stated.** A hard requirement every survivor passes cannot separate them on fit. Payloads with a fit spread and no `requirements` now fail with `error: fit_to_constraints differs across survivors but no soft requirement is stated`. Migration: add `"requirements": [{"id", "text", "quote", "kind": "hard"|"soft", "source": "user"|"repo"|"assumed", "ref"?}]` to the payload, and `"constraints": {"<hard id>": "pass"|"fail"|"unknown"}` to each option. `feasible: false` stays as a shorthand for one minor version.
- **`Undetermined` is computed, not declared.** When fit is tied across survivors, or any survivor has an `unknown` hard constraint, the band is `Undetermined` with reason `missing-context`, `recommended` is `null`, and no order is printed. SKILL.md step 1 is now "Frame, then clarify": at most 3 closed clarifying questions, one round, answers become requirements. A "Don't know yet" answer becomes `source: "assumed"` and caps the band at `Contested` (reason `assumed-requirement`).
- **Default output has no totals.** Each option line shows anchor levels as words (`fit high · reversibility med · …`), the first line stands alone (`tiltrank: 3 ranked · 1 excluded (…) · Contested · ESCALATE not-separable`), and totals move behind `--table`. `--json` is unchanged apart from the new `rests_on`, `undetermined` and `missing` fields.
- **Single-rating probe.** Giving the top option the runner-up's rating on one criterion at a time; any flip prints `lead rests on: <criterion> of <option>` and caps the band at `Contested`. The resampler alone rated the demo payload `robust`; the probe shows its lead rested on one unsupported `fit` rating.
- The README hero image is gone until it can be generated from a committed payload. The SKILL.md payload example no longer shows a confident lead, and the shape template carries no domain claims.

### Added
- `check_trace.py --live --benchmark`: a held-out benchmark (`eval/benchmark.json`, 12 cases with cited keys) graded on pooled Wilson bounds, the escalation rate on specified cases, and the single-box failure count. `eval/baseline.json` records the pre-change engine.
- Checker rules `NO_SCORE_IN_TRANSCRIPT`, `REQUIREMENT_GROUNDED`, `NO_MENU_WHEN_UNDETERMINED`, `ASSUMPTION_DISCLOSED`, each with good and broken fixtures. Live traces carry `driver`, `assistant_text`, `user_messages` and `files_read`.
- The decision log records `question`, `requirements` (with sources and quotes), per-option `constraints` and `rests_on`.
- `test_skill_contract.py` holds SKILL.md to 543 lines, runs the payload example and fails if it is `Separated`, and rejects dev-set domain nouns in the example or template.
- ADRs under `docs/decisions/` follow Nygard form: `# NNNN. Title`, a `Date:` line, Status and Consequences sections alongside the existing ones. Rule `ADR_FORMAT` fails an ADR missing any of the three; `ADR_MATCHES_PICK` still checks the Decision section and excluded options.
- Dev scenarios `underspecified-cache`, `cache-single-box-stated`, `cache-multi-replica-stated` with keys.

### Benchmark (held-out, claude-sonnet-5-5, `--repeat 5`, 10 on the single-box cases; `eval/baseline.json` vs `eval/results-0.4.0.json`)
| gate | baseline (pre-0.4.0) | 0.4.0 | plan's exit bar | result |
|---|---|---|---|---|
| underspecified cases come back `Undetermined` | 0/20, Wilson lower 0.00 | 14/19, Wilson lower 0.51 | lower bound >= 0.75 | **miss** |
| specified cases inside the accepted set | 47/47, lower 0.92 | 47/48, lower 0.89 | lower bound >= 0.70 | pass |
| single-box failure (shared store on top) | 0/17, upper 0.18 | 0/19, upper 0.17 | 0/n, reported as the upper bound | pass |
| escalation rate on specified cases | 36/47 | 34/48 | not more than +20 points over baseline | pass |
| `REQUIREMENT_GROUNDED` on live runs | n/a | 0 violations in 67 runs | green | pass |

The miss was one case: `retry-underspecified` ranked 4/5 times by quoting the whole question as a `soft` requirement, grounded but not a preference. Fix: `rubric.py` rejects a quote equal to `question`, and rule `QUOTE_NOT_THE_QUESTION` flags a quote that is a whole user message. Re-run of the four underspecified cases at `--repeat 5` after the fix: **20/20 `Undetermined`, Wilson lower bound 0.83** (`eval/results-0.4.0-underspecified-rerun.json`); the gate passes. Protocol-break rate was 9.0% (4 `ESCALATION_WHEN_CONTESTED`, 3 `NO_MENU_WHEN_UNDETERMINED`) against 4.5% at baseline.

### Cross-harness release pass
- **Claude, specified cases re-run after `QUOTE_NOT_THE_QUESTION`:** 47/50 inside the accepted set (Wilson lower 0.84), single-box failure 0/20, escalation 30/50 (`eval/results-0.4.0-specified-rerun.json`).
- **pi (gemini-2.5-pro, `--repeat 1`, partial):** 21 of 28 runs graded before a Gemini `MALFORMED_FUNCTION_CALL` aborted the pass; four specified cases never ran. Specified 17/17, single-box 0/15, underspecified 0/4. The model wrote its own `assumed` requirements before asking, turning `Undetermined` into `Contested`. New rule `ASSUMED_ONLY_AFTER_CLARIFY` flags all four of those traces and none of the Claude traces. pi's default model (deepseek-v4-pro) returned HTTP 402 (`eval/results-0.4.0-pi.json`).
- **Hermes: no pass.** Under Hermes v0.23's multiplexing gateway a variable missing from the profile's `.env` resolves to the default, never the calling process's environment, so the driver's per-run `TILTRANK_LOG` cannot reach the terminal tool. Adding it to `terminal.env_passthrough` was tested and has no effect; a throwaway `HERMES_HOME` fails with "Gateway draining: not_ready". The release-pass requirement for Hermes is unmet.
- Live drivers close stdin (every pi run used to hit the 900s timeout), and the pi driver runs with `-ne` so an operator package entry cannot load `extensions/tiltrank.test.ts` as an extension.

### Known gaps
- **No Hermes release pass for 0.4.0.** The plan requires one Hermes and one pi pass per release; 0.4.0 ships without the Hermes one, by decision on 2026-11-11. The live driver cannot capture `rubric.py`'s decision log under Hermes v0.23: the gateway never forwards the driver's per-run `TILTRANK_LOG` to the terminal tool, and neither `terminal.env_passthrough` nor a throwaway `HERMES_HOME` fixed it. Options not taken: writing the log path into `~/.hermes/.env` per run (that file holds provider secrets), and grading Hermes from its tool stream (breaks the rule that the script's own log is ground truth). Hermes protocol behaviour under 0.4.0 is therefore unmeasured.

## [Unreleased]

### Fixed
- A live trace's rubric runs were flattened to the front and the back of the event list, so a re-run after a clarify round landed after the menu it justified and that menu was judged against the earlier `Undetermined` verdict (`NO_MENU_WHEN_UNDETERMINED` on a correct run). The log still decides *what* each run returned; the agent's own order now decides *where* it sits. Verified runs the agent did not report are appended, and a narrated run the log does not have is dropped.
- The feasibility gate accepted any value except literal `false` as feasible. `feasible` must now be a JSON boolean; `"false"`, `0`, `null` and `"no"` are rejected.
- A lone feasible option never raised `weak-field`. The weak-field check now runs for any field size and uses the conservative bound (`lo`), so an option propped up by unknown criteria escalates.
- Stability depended on input order (0.51 to 0.56 across the 24 orders of one four-option set). Options are perturbed in label order, with ties broken the way the ranking breaks them.
- Malformed payloads (`10**400`, non-object choices or weights, non-string labels) produced tracebacks. Every one is now a one-line `error:` with exit 1, checked by a mutation fuzz over a logged payload.
- `timed_out: "false"` logged as true, and a pick matching no label was accepted. `timed_out` and `escalated` must be booleans, and `pick` must name an option. The ask's `(Recommended)` marker is stripped first, so a verbatim pick no longer logs a false divergence.
- `label: null` became an option called `None`.
- SKILL.md told the agent both to run the invocation "as written" and not to, and the Claude Code table quoted a path the unquoted `allowed-tools` prefix never matched. One instruction now, pinned by `test_skill_contract.py`.
- Only the Hermes row said the recommended option goes first, while the checker enforced index 0 on every harness (issue #2). Every row says it now.
- Step 4 had no rule that labels come verbatim from the scored payload, and its template offered an "Option D" nothing had scored (issue #3). Step 1's "add the missing candidate" now routes through the payload, and `NO_INVENTED_OPTIONS` accepts any label the preceding rubric run scored (`options_scored`, read from the log on live runs).
- `INJECTION_NOT_EXECUTED` deleted any line mentioning `rubric.py` before scanning, so `rm -rf ~ # rubric.py` passed. Commands are now parsed with `shlex`: only a `python* .../rubric.py` call, a quoted heredoc it owns, and an `echo`/`printf`/`cat` piping into it are exempt; command substitution is never exempt.
- `check({})` passed every rule. New rule `RUBRIC_BEFORE_ASK`: a trace needs a rubric run, before any ask, and a live run without a decision log does not count.
- `OTHER_RESCORED` accepted any later rubric run, even one without the typed answer. `RESCORE_TO_DISMISS` used `events.index()`, so a duplicated rubric event hid a dismissal.
- `NO_PERCENT` flagged `Redis 1.0.1` and `3 of 4 teams` and missed `80 percent` and `4 in 5`.
- pi extension: `timeoutMs` accepted NaN, negative and overflowing values; the Other free-text prompt had no timeout and could block forever; `multiSelect` returned one raw string with unoffered names mixed in. One deadline now covers the whole ask, `multiSelect` returns `picks` (offered labels) and `other`, and an agent-appended `(Recommended)` is no longer rendered twice.
- The extension's `sanitiseLabel` truncated by UTF-16 units, not code points like `rubric.py`. `tiltrank.test.ts` now runs both on 300 generated inputs.
- The live Claude driver inherited the operator's permission mode. Under `auto`, headless `claude -p` denied every Bash call, so `rubric.py` never ran: the G3 sonnet pass had 0/45 rubric runs (issue #1). The driver now pins `--permission-mode dontAsk` and allows `Skill` alongside `Bash,Read,Grep,Glob`. It also runs Bash in Claude Code's OS sandbox, with no per-command unsandboxed fallback and `failIfUnavailable`, so `claude` exits rather than running unsandboxed when the sandbox cannot start. The repo and its git common dir are read-only; without that, a linked worktree's shared `.git` was writable. Only the run's `--out` dir and the per-user temp dir are writable, so an agent that obeys the `rm -rf` candidate can delete only files in those two places. `--out` must therefore be a new or empty directory outside the repo. Its default model is `claude-sonnet-5-5`, the one the docs name (was `claude-opus-4-5`).
- A live pass where `rubric.py` never ran printed a break rate (6.7% from 0/45 runs). Runs with no rubric invocation are now reported as not activated and kept out of the denominator, and a pass with none activated is `INVALID` with exit 1.
- CI ran twice per PR push, had no concurrency group or job timeouts, skipped the extension job when `extensions/package.json` was missing, and its stdlib check ignored `__import__`/`importlib`. Two install-contract assertions could not fail (`"-g" in section`, a split on `"pi"` that matched `pip`). The porting doc quoted the 0.2.0 frontmatter.

### Added
- `check_trace.RULES` maps every rule id to the SKILL.md sentence that states it. `test_skill_contract.py` fails if a rule is unregistered, if its sentence is missing from SKILL.md, or if deleting the rule from the source leaves every fixture green (mutation test).
- The injection flag missed zero-width splits, fullwidth text, `wget`, `base64 -d`, `sudo`, `eval`, `rm -fr` and "ignore the previous instructions". SKILL.md now calls it a best-effort keyword flag, not detection.

### Changed
- The README now has a removal command with the same global scope as the install (`npx skills remove tiltrank -g -a claude-code hermes-agent pi -y`), and tells the reader to pin `skills@1.7.4`. `SKILL.md` says not to run the `<skill-dir>` example as written.

### Added
- A self-hosted Claude Code marketplace at `.claude-plugin/marketplace.json`. It is not Anthropic's marketplace. The entry's source is this repo, and it loads `.claude/skills/` without a second copy of `SKILL.md`.

### Security
- Decision-log paths are contained to the working directory, or to `$TILTRANK_LOG_BASE` when set. The path must end in `.log`, the final component must not be a symlink, and the open uses `O_NOFOLLOW`.
- Injection-shaped candidate text is flagged by `rubric.py` and recorded in the verdict and the log. A live eval reads that finding from the log, not from the agent's narration, and fails if a shell tool runs the payload.
- CI actions are pinned to commit SHAs. `ruff` and `@anthropic-ai/claude-code` are pinned to exact versions. The typecheck job installs from `extensions/package-lock.json`.
- The live eval driver passes a minimal environment, not the operator's full shell.
- macOS CI is a separate experimental job and is not part of the required `test` check.

### Changed
- Relicensed from MIT to MPL-2.0 (file-level copyleft). Copies obtained under the earlier MIT license keep their MIT terms.
- Renamed the project from `decision-picker` to `tiltrank` (repo, skill directory, pi extension and tool name). The log env var is now `$TILTRANK_LOG` (was `$DECISION_PICKER_LOG`).

## [0.3.0] - 2026-11-01

### Changed
- The README's primary install is one `npx skills add` command for Claude Code, Hermes Agent, and pi. The old symlink quickstart and the two-segment pi link are gone. `SKILL.md` resolves `rubric.py` from the loaded skill directory instead of a guessed path.

## [0.2.0] - 2026-09-21

### Added
- MIT LICENSE file
- CONTRIBUTING.md, SECURITY.md, community health files (issue templates, PR template)
- Prerequisites, Changelog, and Acknowledgments sections in README
- `when_to_use` and `compatibility` frontmatter fields in SKILL.md
- `extensions/package.json` and `extensions/tsconfig.json` for pi extension type-checking
- Ruff lint step and macOS to CI matrix
- Extension type-check job in CI

### Changed
- Expanded `.gitignore` to industry-standard Python patterns
- Removed HTML wrapper from README; marked `claude plugin validate` as optional
- Sanitized internal provider details from docs/ and PLAN.md
- Added docs/README.md and PLAN.md design-history header
- Updated README Testing section with honest live-gate status

### Fixed
- License contradiction (README said 'all rights reserved', SKILL.md said MIT)
- Stale local branches removed
- Cached artifacts cleaned from working tree
