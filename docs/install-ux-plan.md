# Install and onboarding remediation plan · phases 17–22

Source: `ux-critique.md` (December 2026 README/install audit, 0/12 on its install contract).
This plan picks up after phases 11–16 in `PLAN.md` and uses the same rules: every claim gets a judge, every rule exists in both prose and code, and every phase has an exit gate that a machine checks.

## Goal beyond the goal

A reader who has never seen tiltrank should be able to install it on their one harness with one native command, check that it loaded, and get a first ranked decision. This should take under two minutes, need no Node.js, and write nothing outside that harness's directory. CI proves this on Linux, macOS and Windows on every PR, so the README cannot drift from the real CLIs and never needs another `UNVERIFIED` disclaimer.

Ambition types used:
- **Altitude.** The aim is a funnel that stays correct without upkeep, not a nicer README. The rung-3 workflow below removes the human from release verification.
- **Depth.** Install engineering is checked against the real CLIs and the real `$HOME` filesystem, not against how the docs read.
- **Range.** Each of the five fields below produces its own artefact.

Not used: Speed.

### The crew and what each one ships

| Field | Job | Instrument | Artefact |
|---|---|---|---|
| Release engineer | Install, verify and remove in a clean room on 3 OSes | Isolated `HOME`/`HERMES_HOME`/`PI_CODING_AGENT_DIR`, before/after filesystem diff | `.github/workflows/install-smoke.yml` |
| Package architect | One native install per harness, one vendor-neutral layout | `claude plugin validate`, pi package manifest, `gh skill preview`, `hermes skills inspect` | `skills/tiltrank/`, root `package.json`, updated `marketplace.json` |
| AppSec reviewer | Blast radius, telemetry disclosure, hidden-dir trust, scanner verdicts, pinning by tag | Home-tree diff assertions, `hermes skills audit`, git tag pins | Threat notes in `docs/install.md`, CI assertions |
| Technical editor / IA | Progressive disclosure: README is the tutorial, `docs/install.md` the reference, porting doc the history | Diátaxis split plus the critique's own word-budget script as a lint | New README Quick start, `docs/install.md`, `readme_budget.py` |
| Usability researcher | Measure time to first decision, not word counts | README-only headless agent runs plus a few timed human sessions | `eval/onboarding` scenario family, results with Wilson bounds |

## Phase 17 — Claim ledger (verify before changing anything)

The critique came from an outside model working on a truncated README fetch, without the repo. Some of its claims have already gone stale. Every claim gets one of four verdicts (**confirmed**, **refuted**, **stale**, **unverified**) and the command transcript that produced it, before any code moves.

Probes already run on 2026-12-15 against the local CLIs:

| Claim (critique §) | Verdict | Evidence |
|---|---|---|
| `skills` npm latest is 1.10.1 (C4, §8) | **stale** | `npm view skills version` → `1.11.0`, modified 2026-12-14. The critique's own pin was out of date 11 days later. Version numbers must not appear in README prose (see 20d). |
| `claude plugin install <p> --marketplace <src>` adds the marketplace and installs in one shell command (C5, §4) | confirmed | `claude plugin install --help`: "--marketplace <source> Install <plugin> (its bare name) … marketplace not added yet" |
| `claude --plugin-dir` gives a zero-install trial (C12) | confirmed | `claude --help` lists `--plugin-dir <path>` |
| Pi installs skill and extension together from one git package with a root `"pi"` manifest (C6, §5) | confirmed | pi 1.10.0 `docs/packages.md`: `"pi": {"extensions": [...], "skills": [...]}`. `pi install git:github.com/u/r@v1`. Git tags pin. |
| `pi -e /path/to/tiltrank` as the try-once command (§Step A.2) | **corrected** | `-e` takes a package source or an extension file. The command to document is `pi -e git:github.com/tomkabel/tiltrank` (per the docs, `-e` accepts packages). Locally: `pi --skill ./skills/tiltrank -e ./extensions/tiltrank.ts`. |
| `hermes skills install owner/repo/path` exists and scans before installing (C7, §6) | confirmed (syntax) | `hermes skills install --help`: identifier `openai/skills/skill-creator`; has `--force` "despite blocked scan verdict" plus `inspect` and `audit`. The scan verdict on `host_broker.py` and `rubric.py` (subprocess, file I/O) is **unverified** and must be run. |
| `hermes plugins install owner/repo --enable` (§6) | confirmed (syntax) | `hermes plugins --help`. Whether a skill-only repo is a valid Hermes plugin is **unverified**. |
| `gh skill` skips hidden dirs and needs `--allow-hidden-dirs` (C8, §7) | confirmed | `gh skill install --help`: "--allow-hidden-dirs Include skills in hidden directories (e.g. .claude/skills/, .agents/skills/)". Has `--pin`, `--from-local`, `--dir`, `preview`, `search`. Still a preview feature. |
| `npx skills use <pkg>@<skill>` try-once, `--frozen-lockfile` (C12, §8) | confirmed | `npx skills@1.11.0 --help` |
| `DISABLE_TELEMETRY=1` also hides security badges; vercel-labs/skills issue #1340 (HERMES_HOME on Windows) (§8, §6) | **unverified** | Read the upstream source and issue before citing either. If they can't be reproduced, don't repeat them. |
| "Claude Code v2.1.337 installs single-repo plugins from owner/repo" (§4.3) | **unverified** | The `--marketplace owner/repo` path above covers the need. Don't cite the version claim. |
| Maintainer snippet fails on a fresh machine and leaves out Hermes (C9, §9) | confirmed by reading | README lines 143–153: only `~/.agents/skills` is created with `mkdir -p` |
| Peer star counts and install lines (benchmark table) | unverified, not load-bearing | Used only as context. No decision depends on them. |

**Deliverable.** `verification/install_claims.py` (stdlib). For each CLI on PATH it runs `--help` and checks that every subcommand and flag the README uses still exists. A missing binary gives `skip` (the same rule as `TILTRANK_REQUIRE_PI`). Results go to `docs/install-claims.md`, regenerated by the script.
**Exit.** No claim used in phases 18–20 is still `unverified`.

## Phase 18 — Packaging: one layout and one native command per harness

Fixes C6, C7, C8 and critiques §5, §7. This removes about 80% of the README text that only exists to explain workarounds.

**18a. Move the canonical skill to `skills/tiltrank/`** (`git mv`, so history is kept).
- There are 100 references to `.claude/skills/tiltrank` in 24 files. The biggest are `test_install_contract.py` (20), `verification/mutation_selftest.py` (15), `test.yml` (13) and `phase13.py` (7). Replace them with one constant per language (`SKILL_ROOT` in a small `verification/paths.py`, and a workflow-level `env: SKILL_DIR`), not with 100 string edits.
- `SKILL.md` already uses `${CLAUDE_SKILL_DIR}`, so the skill itself does not change.
- Dogfooding inside this repo: don't commit a `.claude/skills/tiltrank` symlink. Windows checkouts with `core.symlinks=false` turn it into a text file, and `gh skill` would also see a hidden copy. Maintainers load the working tree with `claude --plugin-dir .`, `pi --skill ./skills/tiltrank -e ./extensions/tiltrank.ts` and `hermes skills trust` / `external_dirs`. This is documented once, in CONTRIBUTING.md.
- `marketplace.json`: set `"skills": ["./skills/"]`, or drop the key if `claude plugin validate` confirms that `skills/` is found by default. Check this. Don't assume it.

**18b. Root `package.json` as the pi package.** Explicit paths only, never a glob or directory scan. That is the regression `test_pi_loads_only_the_extension` exists for (`tiltrank.test.ts` loading as a factory):
```json
{ "name": "tiltrank", "version": "0.5.0", "private": true, "type": "module",
  "pi": { "skills": ["./skills/tiltrank"], "extensions": ["./extensions/tiltrank.ts"] },
  "peerDependencies": { "@earendil-works/pi-coding-agent": "*", "typebox": "*" } }
```
- Keep `devDependencies` (typescript) in `extensions/package.json`. A git install runs npm in the package root, so the root must not pull in dev tooling. Remove the `pi` key from `extensions/package.json`, or keep it only if `pi install ./extensions` is still a supported path. Choose one, then test it.
- The house rule needs `test_pi_guard_goes_red_without_the_manifest` to be ported to the root manifest. It must still fail when the explicit path list is replaced with `"./extensions"`.

**18c. Hermes native path.** Run `hermes skills inspect tomkabel/tiltrank/skills/tiltrank`, then install into a scratch `HERMES_HOME`. Record the scan verdict.
- If the scanner blocks a file, fix the cause, for example by splitting `host_broker.py` so the default skill doesn't ship controller code it doesn't need. Never document `--force`.
- Find out whether `hermes plugins install` is a better fit. A plugin can only carry the ask tool if one is written. Otherwise `skills install` is the answer, and the README says nothing about plugins.

**18d. One version source and tagged releases.**
- `version` must match in root `package.json`, `extensions/package.json` and `marketplace.json`. Enforce this with a test in `test_install_contract.py`, plus a fixture that drifts on purpose and must go red.
- Releases are git tags `v0.5.0`, so `gh skill install … --pin v0.5.0` and `pi install git:github.com/tomkabel/tiltrank@v0.5.0` give byte-reproducible installs. The README's "read the lockfile before calling it reproducible" advice becomes unnecessary.
- 0.4.0 → 0.5.0 because the layout move breaks maintainer symlinks that point at `.claude/skills/tiltrank`. The CHANGELOG gets a migration note, and the doctor (19) detects that dangling target and prints the fix.

**Exit.** `claude plugin validate .` passes. `gh skill preview tomkabel/tiltrank tiltrank` works without `--allow-hidden-dirs` after the merge. A scratch-profile `pi install ./` loads `skill:tiltrank`, `/panel` and the ask tool once each, with zero factory errors (extend `test_live_pi_loads_tool_command_and_skill_once`). The Hermes scan verdict is `safe` or `caution` without `--force`.

## Phase 19 — `doctor.py`: one diagnostic for users on every OS

Fixes C11 and critique §9.4, and replaces the 5-row troubleshooting table.

`diagnose_profile` and the qualification logic already exist, but only inside `test_install_contract.py`, where no user will ever run them. Move them into `skills/tiltrank/scripts/doctor.py` (stdlib, ships with the skill) and have the test import it. The logic then exists once.

- `python3 <skill>/scripts/doctor.py [--harness claude|hermes|pi|all] [--json]` reports, per harness: where the loaded copy lives, whether its digest matches this release (the existing `SKILL.md` + `rubric.py` digest), duplicate or shadowing copies, dangling links (including the old `.claude/skills/tiltrank` target), and for pi whether the ask tool and extension are registered.
- Each finding keeps its existing code (`stale-hermes-copy`, `duplicate-discovery`, `missing-directory`, `broken-pi-link`, `missing-extension`) and adds a one-line fix that is correct for the current OS.
- Exit codes: 0 healthy, 1 broken, 2 harness absent (the same `skip` semantics as today).
- Windows: path resolution goes through `HERMES_HOME`, `PI_CODING_AGENT_DIR` and `CLAUDE_CONFIG_DIR`, with `Path.home()` as the fallback. Never a literal `~`. Junctions and symlinks are handled through `os.path.realpath`. Unit tests use `tmp_path`-style scratch profiles on both CI OSes.
- Verifying that the skill is *installed* is different from verifying that it *activates*. Issue #1 recorded 0/45 headless activations. The doctor says what it can't see, and phase 22 measures activation.

**Exit.** Each documented code has a healthy case and a broken case in the existing test, on Linux and Windows CI.

## Phase 20 — README information architecture and lints that enforce it

Fixes C2, C3, C5, C9, C10, C12 and critiques §1, §2, §3, §4, §8, §9, §10. This lands **after** phase 21 is green on `main`. The `UNVERIFIED` paragraph is removed because CI now proves the claim, not because it reads badly.

**20a. The split** (Diátaxis):
- `README.md` keeps the pitch and the Quick start.
- New `docs/install.md` is the reference: update, uninstall, pinning, telemetry, Windows, maintainer checkout and doctor codes.
- `docs/porting-hermes-pi.md` keeps the history: the pi factory-function postmortem, dated pi 1.7.0 observations, `external_dirs` rules.
- `docs/install-troubleshooting.md` becomes a doctor walkthrough.

**20b. Above the fold.**
- Line 7, "Pure Python, no dependencies", becomes something like "Runs on Python 3.10+ standard library. Native installs need no Node.js." It is now true on every path that is shown first.
- The pi badge becomes `skill + extension`, which is now true after a single `pi install`.
- The demo provenance sentence (lines 20–22) moves to `## Testing`. A short alt-text-level caption stays.

**20c. Quick start shape.** Value comes before caveats, with one harness per block:
1. One sentence on requirements.
2. Per harness, the native command, its verify command, and its try-once command. Claude Code (shell): `claude plugin install tiltrank --marketplace tomkabel/tiltrank`, with the in-session `/plugin install …` form shown in a separate, labelled block and never mixed with shell. Pi: `pi install git:github.com/tomkabel/tiltrank`. Hermes: `hermes skills install tomkabel/tiltrank/skills/tiltrank`. Other agents: `gh skill install tomkabel/tiltrank tiltrank` first, then `npx skills add tomkabel/tiltrank` as the Node option, interactive, with no `-a` list and no `-y`.
3. Try it: the queue prompt. `/panel` is mentioned in the pi line only, stated positively.
4. A collapsed `<details>` for update, uninstall, "ask your agent to install it", and a link to `docs/install.md`.

Telemetry (`DISABLE_TELEMETRY=1`) is disclosed next to the npx line, *before* it runs, and in PowerShell form too (`$env:DISABLE_TELEMETRY=1`).

**20d. Version numbers never appear in prose.** Pins live in one machine-read file, `.github/install-matrix.json` (CLI name, tested version, date). `docs/install.md` renders the pins from it, and `test_docs_quote_the_installer_pins` checks the rendering against the file. That removes the 3×/2× duplication the critique counted, which comes from copying the same fact by hand into three places.

**20e. Maintainer checkout, fixed.**
- POSIX: `mkdir -p` for every parent directory, Hermes included, links pointing at `skills/tiltrank`.
- A PowerShell equivalent using `New-Item -ItemType Junction`, which needs no admin rights.
- The snippet lives in `docs/install.md` and is tested by running it in CI under a scratch `HOME` on both OSes, not only by reading it.

**20f. The judge as a lint**, in `.github/scripts/readme_budget.py`, stdlib, running in CI.
- The critique's thresholds are tripwires that catch regressions, not targets to optimise toward:
  - ≤ 60 words in Quick start before the first example prompt
  - install-to-value-prop word ratio ≤ 1.0
  - caveat-token density ≤ 2.5%
  - no repeated caveat phrases across README and `docs/install.md`
  - every primary command is ≤ 55 characters and targets one harness
  - no block that passes several `-a` agents together with `-y`
  - no fenced block that mixes shell commands with `/slash` commands
- Every fenced command's binary, subcommand and flags must exist in the phase 17 help snapshot.
- Every local path a command names must exist in git.
- A deliberately bad README fixture has to fail each check (the same mutation rule as `test_skill_contract.py`).
- Invariant: the `## The problem` and `## What tiltrank does instead` sections, which the critique rated the strongest part, are hashed and must not change in this phase.

**Exit.** Run the critique's own 12-check audit script, unchanged, on the new README: **12/12**. Running my own lint is not enough on its own. `readme_budget.py` is green. The existing `test_install_contract.py` doc tests are rewritten for the new contract, each with its red fixture.

## Phase 21 — Clean-room install CI: turns `UNVERIFIED` into a passing CI check

Fixes C1 and C10 and is the critique's rung 3. New `.github/workflows/install-smoke.yml`. It runs on PRs that touch `README.md`, `docs/install.md`, `skills/`, `extensions/`, `package.json`, `.claude-plugin/` or `.github/install-matrix.json`, on a matrix of `ubuntu-latest`, `windows-latest` (required) and `macos-latest` (experimental, matching `test.yml`).

For each harness × OS:
1. Point `HOME`/`USERPROFILE` and the harness-specific home variables at `$RUNNER_TEMP`, and snapshot the tree.
2. Install from the PR checkout using each CLI's local-source form: `claude plugin install tiltrank --marketplace ./`, `pi install ./`, `gh skill install --from-local . tiltrank --dir …`, `npx skills@<matrix pin> add ./ -g -a <one agent> -y`. For Hermes, use a local identifier or `file://` URL if the CLI accepts one. If it doesn't, Hermes is covered by the post-merge job only, and the README says so.
3. Verify with the CLI's own list command, **and** with `doctor.py --json`, which must be healthy. For pi, the existing offline load test also runs.
4. **Blast-radius assertion:** the diff against the snapshot contains only that harness's expected paths, plus the documented lockfile for npx. Any other file fails the job.
5. Uninstall. The diff must then be empty, apart from config entries the CLI documents that it keeps.
6. Run the phase 20e maintainer snippet under its own scratch home on Linux and Windows.

Rung-3 automation removes the human:
- **Post-merge job on `main`** installs from `tomkabel/tiltrank` by remote address, which a PR can't test, and from the latest tag.
- **Nightly canary** runs the same matrix with `@latest` CLIs and `install_claims.py`. When upstream changes a flag, it opens one issue with the help diff instead of waiting for a user to hit it. A release workflow then refreshes the pins and tested dates in `install-matrix.json`.
- **README badge:** an `install` CI status badge replaces the prose disclaimer.

**Setup this needs (missing today):**
- A headless, auth-free install path for `claude`, `pi` and `hermes` on hosted runners. Check how each one installs (npm, pip/uv, release binary) and whether any of them needs credentials just to install a plugin. A CLI that can't run without an account goes to a self-hosted runner, or is marked as covered by the post-merge job only, and stated as such.
- Repo admin rights to make `install-smoke` a required check.

**Exit.** Two consecutive green runs on Linux and Windows for all four paths before 20 merges. One canary-detected drift, simulated by pinning a fake flag, opens exactly one issue.

## Phase 22 — Outside judge: can a stranger actually get to a decision?

Word counts measure the page, not the user. This phase measures the outcome.

**22a. README-only agent trials.** Add a new scenario family `onboarding` in `scenarios.json`, run through the existing `check_trace.py --live` driver.
- Setup: a fresh container per attempt, a scratch home, only the README URL, and the task "install tiltrank for this harness, then use it to pick between X, Y and Z".
- Recorded:
  - install success
  - tool calls and wall time to the first rubric call (ground truth from `$TILTRANK_LOG`)
  - files written outside the target harness directory
  - whether the agent ran any command that is not in the README
- Report pooled Wilson bounds the same way as phase 11, at N ≥ 20 per harness.
- **Hard target:** lower bound ≥ 90% install-and-activate on native paths, median time to first decision ≤ 120 s, zero out-of-scope writes.
- Re-run the same trials on the *old* README as the baseline, so the improvement is measured and not just asserted.

**22b. Human sessions**, five to eight people (think-aloud, timed, first exposure, one per harness where possible). Record time on task and every point where someone hesitated. This needs participants and can't be faked. If none can be recruited, the report says 22b was not run.

**Exit.** Results are published in `docs/phase22-evidence.md` with raw counts. A missed hard target, reported with real numbers, is still an acceptable result.

## Triage of every critique point

| Critique point | Verdict | Phase |
|---|---|---|
| C1 / §1 `UNVERIFIED` in Quick start | Accept the diagnosis. The fix is proof first (21), then removal (20). Not removed beforehand. | 21 → 20 |
| C2 / §2 "Pure Python" vs Node | Accept. Native paths need no Node. Copy fixed. | 18, 20b |
| C3 / §3 93-char, 3-agent `-y` command | Accept. One harness per command, enforced by lint. | 20c, 20f |
| C4 / §8 stale `1.7.4` pin | Accept the drift. Reject "pin 1.10.1" (already stale). Pins move to the matrix file, and the canary keeps them current. | 20d, 21 |
| C5 / §4 shell vs `/plugin` mix, leaked branch note | Accept. Use the one-command `--marketplace`. The branch note goes to CONTRIBUTING. | 20c |
| C6 / §5 pi split install | Accept, with the `pi -e` command corrected (see ledger). | 18b |
| C7 / §6 Hermes native installer ignored | Accept, depending on the scan verdict. Plugin route only if it adds value. Upstream bug claims unverified. | 17, 18c |
| C8 / §7 hidden `.claude/skills` layout | Accept. Dogfood via `--plugin-dir`, not a committed symlink. | 18a |
| C9 / §9 maintainer snippet broken, no Hermes | Accept. Fixed and run in CI. | 20e, 21 |
| C10 Windows parity | Accept. PowerShell forms, doctor and install-smoke on Windows. | 19, 20e, 21 |
| C11 no verify step | Accept. CLI list command plus `doctor.py`. | 19, 20c |
| C12 no try-once path | Accept: `claude --plugin-dir`, `pi -e git:…`, `npx skills use`, `gh skill preview`. | 20c |
| §10 inverted IA, demo caption above the fold, postmortems in Quick start | Accept. Diátaxis split. | 20a, 20b |
| IA metrics (ratio 2.66×, 215 words, 5.3% caveat tokens, 7 duplicates) | Accept as CI tripwires, not goals. | 20f |
| "Install in under 30 seconds" | Reject as unmeasured. Replaced by the measured ≤ 120 s median. | 22 |
| "Keep this" (value prop, stdlib-only, demo contract) | Accept as invariants. Value-prop sections are hash-frozen. | 20f |

## Order, risk and what is missing

Order: **17 → 18 → 19 → 21 → 20 → 22.** Phase 19 can start alongside 18. Phase 20 merges last so the README never documents a command CI hasn't run. Each phase is one PR with its fixtures.

| Risk | Mitigation |
|---|---|
| The layout move breaks existing installs and maintainer links | 0.5.0 release, CHANGELOG migration note, doctor detects the old target, `npx skills update -g` re-tested in 21 |
| The Hermes scanner blocks `host_broker.py` | Fix the cause or split the default skill. Never `--force`. |
| `gh skill` is a preview feature and its flags may change | Nightly canary plus `install_claims.py`. `npx skills` stays as the documented fallback. |
| Some harness CLI needs auth to install on CI | Self-hosted runner, or covered by the post-merge job only, and stated in `docs/install.md` |
| Metrics invite gaming | Treated as tripwires. The decisive judge is 22a's measured outcome against the old-README baseline. |

Missing access, and what it unlocks:
- Hosted-runner install recipes for `claude`, `pi` and `hermes` without accounts (unlocks 21 on hosted CI).
- Admin rights to make the check required (unlocks merge protection).
- Human participants (unlocks 22b).
- A model budget for N ≥ 20 × 3 harnesses × 2 READMEs of live trials (unlocks 22a).

## Execution prompt (for the implementing session)

```
Implement docs/install-ux-plan.md phase by phase in the order 17, 18, 19, 21, 20, 22, one PR per phase.
Before each phase, re-run verification/install_claims.py and stop on any claim that is not confirmed.
Follow the house rules in CLAUDE.md: every new contract rule gets a passing fixture and a deliberately broken
fixture that must go red; stdlib only; SKILL.md, scripts and checks change together.
Do not remove the README's UNVERIFIED paragraph until install-smoke.yml has been green twice on main
for Linux and Windows.
Outside judges, in priority order: (1) install-smoke.yml green on ubuntu+windows for claude, pi, hermes, gh-skill
and npx paths with an empty out-of-scope filesystem diff; (2) the critique's own unchanged 12-check audit script
scoring 12/12 on the new README; (3) eval onboarding trials: Wilson lower bound >= 90% install-and-activate,
median <= 120 s to first rubric call, zero out-of-scope writes, measured against the old README as baseline.
A phase passes only when its exit gate passes; report misses with the real numbers.
```
