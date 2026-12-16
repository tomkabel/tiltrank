# Install and onboarding remediation plan · phases 17–22

Sources:
- **U** = an outside model's README critique that scored 0/12 on its install contract. It worked from a README fetch truncated around L194, with no access to the repo. The transcript was a local file and is not in the repository, so nothing here rests on it alone: each U claim this plan uses is re-checked against repository files as a `U-*` row in `verification/install-claims.json` (confirmed, refuted, stale or unverified), and A §"How to reproduce the judge" describes the part of it that A reused.
- **A** = `docs/install-review/tiltrank-install-audit.md`. A second audit with a complete fetch (SHA-256 `435b56bb…`) and a source ledger. It ran real CLIs in scratch homes: Pi 1.10.0, Claude Code 2.1.341, gh 2.107.0, skills 1.11.0 and Hermes 1.0.2. It ships candidate files in `docs/install-review/`: `README.md.in`, `install.md`, `package.json.in`, `plugin.json.in`, `marketplace.json.in`, `live-install.md` and `judge.py`.

Where U and A disagree, A wins unless this plan says otherwise. A ran the commands; U read about them.

This plan picks up after phases 11–16 in `PLAN.md` and uses the same rules:
- every claim gets a judge;
- every rule exists in both prose and code;
- every phase has an exit gate that a machine checks;
- legacy fixtures are kept, never weakened to get a green run.

## Goal beyond the goal

A reader who has never seen tiltrank should be able to:
- install it on their one agent with one native command;
- confirm it is **loaded** and that the ask step works, which is more than confirming it is registered;
- get a first decision in which an infeasible option is visibly excluded.

This should take under two minutes, need no Node.js, and leave every byte outside that agent's own directory unchanged. Published receipts, tied to a commit, prove each claim per route, OS and CLI version. When a claim has no receipt, the docs say "pending" and do not say "verified".

Ambition types used:
- **Altitude.** The aim is a release pipeline that keeps the install claims true without upkeep, not a better README.
- **Depth.** Each claim is proved by loaded-file hashes, a filesystem diff and a scorer run in a clean profile. Reading docs is not proof.
- **Range.** Five fields each ship their own artefact (see the crew table).

Not used: Speed.

| Field | Job | Instrument | Artefact |
|---|---|---|---|
| Release engineer | Install, repeat, verify, score, remove and preserve in clean profiles, on each OS and route | Redirected home and agent dirs, sentinel files, semantic diffs, receipts with an aggregation job | `.github/workflows/live-install.yml` (A's `live-install.md` spec) |
| Package architect | One canonical tree, one manifest per host, one version | `claude plugin validate` on a clean distribution tree, pi package rules, `gh skill preview`, `hermes skills inspect` | `skills/tiltrank/`, root `package.json`, `.claude-plugin/plugin.json` |
| AppSec reviewer | Blast radius, extension-execution disclosure, telemetry trade-off, scanner verdicts, least-privilege CI | Sentinel hashes, `hermes skills audit`, SHA-pinned actions, `permissions: contents: read` | Security notes in `docs/install.md`, workflow hardening |
| Technical editor / IA | README teaches, guide is the reference, porting doc holds the history | Diátaxis split, and A's `judge.py` promoted to a CI lint | README Quick start, `docs/install.md` |
| Usability researcher | Measure time to first decision and failure points, not word counts | README-only headless agent runs and timed human sessions | `onboarding` scenario family with Wilson bounds |

## Phase 17 — Claim ledger (verify before changing anything)

Every claim from U and A gets one of four verdicts: **confirmed**, **refuted**, **stale** or **unverified**. Each verdict comes with the transcript or source that produced it.

| Claim | Verdict | Evidence / action |
|---|---|---|
| `skills` npm latest is 1.10.1 (U C4) | **stale** | Registry shows 1.11.0, published 2026-12-14 (local `npm view` and A's ledger). Any pin in prose goes stale within days. See 20d. |
| `claude plugin install <p> --marketplace <src>` adds the marketplace and installs in one shell command | confirmed | Local `--help`. A also exercised it. |
| A Claude **plugin** skill is invoked as `/tiltrank:tiltrank`, not `/tiltrank` (A #4) | confirmed by A's run | The validator reported `tiltrank:tiltrank`. My first draft of this plan had `/tiltrank`, which was wrong. Pi uses `/skill:tiltrank`, Hermes uses `/tiltrank`, and a standalone copy installed by gh or npx uses `/tiltrank`. |
| Default Claude discovery finds `skills/` without a `skills` key | confirmed by A's run | Drop the key from `marketplace.json`. Identity and version move to `plugin.json`. |
| Strict `claude plugin validate` fails on the repo root | confirmed by A's run | The root `CLAUDE.md` is project context. Validate a clean distribution tree, and check the root's warnings against the one known warning. |
| One root `"pi"` manifest ships the skill and the extension, and `pi install git:` works | confirmed (local docs and A's install, list, repeat and remove) | — |
| `pi -e /path/to/tiltrank` as the try-once command (U) | **refuted** | Use `pi -e git:github.com/tomkabel/tiltrank`. A confirmed that it registers all three and leaves settings unchanged. |
| The current CI pi check proves package discovery (A #3) | **refuted** | `pi_session` symlinks `.claude/skills/tiltrank` into the agent dir (`test_install_contract.py` around L1640). It would pass even if the package never declared a skill. Fix in 18e. |
| `hermes skills install owner/repo/path`, plus `inspect`, `audit` and `list --source hub` | confirmed (help) | Hub install, scan verdict and bundled-file behaviour are **unverified**. A only staged the files by hand. |
| A skill-only repo can be a Hermes plugin (U §6) | **refuted** | A Hermes plugin needs its own manifest, code and activation. The skill route is used, and no plugin command is documented. |
| gh discovers `skills/*/SKILL.md` and skips hidden dirs | confirmed | Default scope is **project**. Remote installs need an authenticated CLI. The preview has **no remove command**. An unpinned install can pick an **earlier tagged release**. |
| `DISABLE_TELEMETRY=1` also suppresses security checks (U §8) | **confirmed, reworded** | Vercel documents that it suppresses *security audit requests* (A #7). Disclose exactly that. Do not use U's wording, "safety badges". |
| v2 lockfile records content and commit | confirmed, with a scope note | It is a **project** lock. A CLI version pin does not freeze the skill's revision. Local sources have no commit. |
| vercel-labs/skills issue #1340 (HERMES_HOME on Windows) | **unverified** | Don't cite it. |
| Maintainer snippet fails on a fresh machine (U C9) | **confirmed by running it** | In an empty HOME, A got exit 1 with two "No such file or directory" errors. The three-`..` Pi target is correct; its parent directory is missing. |
| U's audit script, run "unchanged", can grade a new README | **refuted** | U's C1–C12 list has every result hard-coded to `False`. A's `judge.py` re-implements the checks as predicates. See 20f for its limits. |
| U's word counts (906 install words, 2.66×, 215 words to prompt) | **superseded** | The complete text gives 1,128 install words, 3.25× and 238 words to prompt (A). U's numbers were lower bounds from the truncated fetch. |
| Peer comparisons (star counts, command lengths) | context only | A shows that peers do different jobs (multi-step catalogs, agent requests, interactive pickers). No decision may depend on them. |

**Deliverable.** `verification/install_claims.py` (stdlib):
- Snapshots `--help` from every CLI on PATH into `verification/install-claims.json`, with tool version and date.
- Checks that every subcommand and flag in the README and guide still exists.
- A missing binary gives `skip`, with no credit.
- Absorbs A's `sources.json` ledger: URL, size, digest, retrieval date.

**Exit.** No claim used by phases 18–20 is still `unverified`.

## Phase 18 — Packaging, docs and migration in one coordinated PR

Fixes U C2, C6, C7, C8, C9 and A #1, #2, #5, #6.

Rule from A: **don't publish commands separately from the package.** Packaging and the matching README and guide go in one PR. The PR states its own verification status honestly ("pending" for remote routes, see 18g), so nothing has to wait for phase 21 to merge.

**18a. Canonical tree.**
- Run `git mv .claude/skills/tiltrank skills/tiltrank`.
- Start from A's candidate files and review them. Don't rewrite them from scratch.
- No symlink or mirror of the skill anywhere in the repo. A Windows checkout with `core.symlinks=false` would turn it into a text file, and gh would see a hidden duplicate.
- Maintainers load the working tree for a session with `claude --plugin-dir .` or `pi -e .`. For Hermes, use a scratch `HERMES_HOME`. This is documented once, in CONTRIBUTING.

**18b. Path migration.** Check path components, not just strings. A's list is the minimum:
- In `test_install_contract.py`, change `ROOT` from `parents[4]` to `parents[3]`.
- In `eval/decisions_eval.py`, change `SKILL_SCRIPTS.parents[3]` to `parents[2]`.
- Also update: `docs/demo/render.py` L34, `extensions/tiltrank.test.ts` L10, the default scan root in `.github/scripts/stdlib_only.py`, the `test.yml` commands, CODEOWNERS, the PR template, CLAUDE.md, CONTRIBUTING, SECURITY and the porting, troubleshooting and release docs.
- There are 100 hits in 24 files. Each language gets one path constant (`verification/paths.py`, and `env: SKILL_DIR` in workflows) instead of 100 literals.
- **Keep unchanged:**
  - `profile/.claude/skills` paths inside the installer tests (they model *install targets*, not this repo's source);
  - historical fixture payloads;
  - the frozen phase 11–16 verifiers' legacy pins and failure fixtures.
- Phase verifiers get a separate, reviewed PR that changes paths only. The gate is the same fixture outcomes before and after, checked with `mutation_selftest.py`.

**18c. Manifests.**
- Root `package.json` from A's `package.json.in`:
  - `private: true`, `"keywords": ["pi-package"]`;
  - `pi.skills: ["./skills"]` and `pi.extensions: ["./extensions/tiltrank.ts"]`: one explicit entry file, never a directory scan, which would load `tiltrank.test.ts` as a factory;
  - peer dependencies only, no install scripts, no npm publish.
- `.claude-plugin/plugin.json` holds identity and version. `marketplace.json` has a single entry with `source: "./"` and no version override.
- `extensions/package.json` keeps its TypeScript tooling and lockfile. Its `pi` key stays for **one release** only, so existing `pi install ./extensions` users keep working. A test proves it can't cause a duplicate registration alongside the root package. The guide never presents it as a second install step.

**18d. Version and releases.**
- One release version, used by `SKILL.md` frontmatter (now `0.4.0`), both `package.json` files, `package-lock.json` root metadata and `plugin.json`.
- A test checks they all match the tag, with a deliberately drifted fixture that must go red.
- Bump to 0.5.0, because the move breaks maintainer links.
- **Publish the v0.5.0 release before advertising unpinned gh installs.** Otherwise gh can resolve to an older tag that still has the hidden layout.
- Pinned forms: `pi install git:github.com/tomkabel/tiltrank@<tag|sha>`, `gh skill install … --pin <tag|sha>`.
- The previous tag and its guide stay available for rollback. A rollback restores only the package we own and its docs, never user decisions, local edits or unrelated config.

**18e. Make the pi test prove package discovery.**
- `pi_session` stops linking or copying the skill into the agent dir. It loads only the installed root package plus the probe.
- It asserts one `skill:tiltrank` whose path is under the package's `skills/`, one `panel`, and one `tiltrank` tool with `questions` and `timeoutMs`, loaded from `extensions/tiltrank.ts`.
- Mutations that must each go red:
  - the entry widened to `./extensions` (test file loads);
  - the `skills` key removed (no skill);
  - a pin altered;
  - a chat command mixed into a shell block;
  - the agent count raised above one.

**18f. SKILL.md works when the path contains spaces** (A, packaging §3).
- Today `allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/rubric.py:*)` and the L175 instruction ("unquoted") both break when the path has a space.
- Change both together to the quoted form `Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/rubric.py" *)`.
- Test that the exact permission matches the exact invocation from a path with spaces. If the narrow rule can't match, fall back to requiring approval for that call. Never widen the rule.
- This is a protocol change: update SKILL.md, the check_trace rule and fixtures, and `test_skill_contract.py` together.
- Hermes's resolved `skill_dir` and pi's discovered directory are quoted at runtime. No `<placeholder>` ever reaches a shell.

**18g. Hermes route.**
- `hermes skills inspect` then `install tomkabel/tiltrank/skills/tiltrank`, checked with `hermes skills list --source hub`.
- Hermes's built-in `clarify` does the ask step, so no plugin is needed.
- Keep `scripts/rubric.py` referenced literally in SKILL.md so Hermes bundles it. Don't rely on tests or eval files being shipped.
- Record the scanner verdict. If it blocks `host_broker.py`, fix the cause (for example, move controller code out of the default skill). Never document `--force`.

**18h. Product parity, stated honestly** (A #1).
- In Claude Code and Hermes, the skill alone is the complete product, because the host provides the ask tool.
- In pi, a copy of the skill without the extension has no menu. So:
  - every pi route installs the package, never a bare skill copy;
  - the doctor (phase 19) reports "pi skill without extension" as its own finding.
- The README stops saying "one command installs it for all three".

**Exit.**
- Clean distribution tree passes strict `claude plugin validate`. Repo root has only the known warning.
- Full CI matrix is green on the moved tree: demo contract, stdlib scan, tool parity, phase verifiers, mutation self-test.
- 18e's pi test is green, and each of its mutations goes red.
- gh local `--from-local` discovery finds the skill without `--allow-hidden-dirs`.

## Phase 19 — `doctor.py`: one diagnostic, every OS

Fixes U C11 and A #3 (inventory is not the same as a working load).

- Move `diagnose_profile` and the qualification logic out of `test_install_contract.py` into `skills/tiltrank/scripts/doctor.py` (stdlib, ships with the skill). The test imports it, so the logic exists in one place.
- Run as `python3 "<skill>/scripts/doctor.py" [--host claude|hermes|pi|all] [--json]`. Per host it reports:
  - the **loaded** path;
  - a separate SHA-256 for `SKILL.md` and `rubric.py` against the release manifest;
  - shadowing or duplicate copies;
  - leftover links pointing at the old `.claude/skills/tiltrank`;
  - the pi skill-without-extension finding;
  - a legacy extension-only pi source alongside the root package (duplicate risk).
- Existing finding codes are kept. Each finding gets a one-line fix for the current OS.
- Exit codes: 0 healthy, 1 broken, 2 host absent (same skip semantics as today).
- Paths are resolved from `CLAUDE_CONFIG_DIR`, `HERMES_HOME`, `PI_CODING_AGENT_DIR` and `Path.home()`. Never a literal `~`. `os.path.realpath` handles junctions. Tested with scratch profiles on Linux and Windows.
- The doctor states its limit: it proves files are present and loadable, **not** that a model will activate the skill (issue #1: 0/45). That is measured in phase 22.

**Exit.** Every finding code has a healthy and a broken fixture, green on Linux and Windows CI.

## Phase 20 — README and guide content (ships inside the phase 18 PR)

Fixes U C3, C5, C10, C12 and §1–4, §8–10, and A #2, #4, #7, #8.

**20a. Split** (Diátaxis):
- README: pitch plus Quick start.
- `docs/install.md`: the reference, starting from A's `install.md`. Covers routes, update, remove, trials, migration, security and the verification status.
- `docs/porting-hermes-pi.md`: history.
- `docs/install-troubleshooting.md`: a walkthrough of the doctor.
- The demo provenance sentence moves to `## Testing`.
- The value sections ("The problem", "What tiltrank does instead") are preserved word for word and hash-frozen (both U and A ask for this).

**20b. Above the fold.**
- "Pure Python, no dependencies" becomes a claim limited to the scorer, for example "The scorer is Python 3.10+ standard library."
- The pi line discloses that "Pi runs the bundled extension; review `extensions/tiltrank.ts` first" (A #2).
- The `dependencies-0` badge is removed or relabelled as `scorer deps: 0`.
- The pi badge becomes `skill + extension`.

**20c. Quick start.**
- One sentence of requirements: `python3` ≥ 3.10, Git, one agent.
- Then one short block per host. Each block gives:
  - the context it runs in ("in your shell" or "in chat"), stated explicitly;
  - the native install;
  - the list or verify command;
  - the explicit invocation.
- Per host:
  - **Claude Code** (shell): `claude plugin marketplace add tomkabel/tiltrank`, then `claude plugin install tiltrank@tiltrank`, then `claude plugin list`. In chat: `/tiltrank:tiltrank …`.
  - **Pi** (shell): `pi install git:github.com/tomkabel/tiltrank`, then `pi list`. In chat: `/skill:tiltrank …`. `/panel` should show up in completion.
  - **Hermes** (shell): `hermes skills inspect …` then `install …`, then `hermes skills list --source hub`. In chat: `/tiltrank …`.
- I'm departing from A here. A's candidate Quick start shows only pi and links to the other hosts. I keep all three hosts in the Quick start: Claude Code is the largest audience and needs no extension. The gate at ≤ 60 words before the first prompt still holds, because each block is about 15 words.
- **Example prompt** (A): two options that use existing infrastructure, plus one that is excluded, so a real decision is left after the exclusion. Also state what the user should see: "Look for RabbitMQ to drop out before scoring. You make the final pick." This is a check the reader can fail.
- Use the explicit invocation instead of promising that the skill triggers on its own. Pi's own manual warns that automatic triggering can miss.
- A collapsed `<details>` ends the section, holding "Other installers", update and remove, and a link to the guide.

**20d. Guide content (A's `install.md`, amended).**
- **Versions are never written in prose.** Pins come from `.github/install-matrix.json` (tool, tested version, distribution digest, date), and a test checks that the guide matches it.
- **Other installers** are listed as project-scoped. Each needs a fresh project without the plugin, and you check there is exactly one copy:
  - **gh:** `gh skill install tomkabel/tiltrank tiltrank --agent <agent> --scope project`, and `--pin <sha>` for a fixed revision. Notes: needs an authenticated CLI; no remove command, so delete only the verified project copy.
  - **npx skills:** project scope, one `-a`, and **no `-y`**. Notes: Node ≥ 22.20.0; v2 project lockfile (`computedHash`, commit); "the CLI pin leaves the skill revision floating". `DISABLE_TELEMETRY=1` is disclosed *before* the command, with its exact side effect (it also suppresses security audit requests), in both POSIX and PowerShell form.
- **Trials:**
  - `pi -e git:…`;
  - `claude --plugin-dir .` from a reviewed checkout;
  - Hermes: a disposable `HERMES_HOME` plus `hermes -s tiltrank`, with the POSIX block from A and an equivalent PowerShell block.
- **Updates:**
  - Claude: `marketplace update` then `plugin update`.
  - pi: `pi update <source>`.
  - Hermes: `hermes skills update tiltrank`.
- **Removal** uses the matching mechanism. Remove the marketplace only if it was added just for tiltrank.
- **Migrating from the old global npx install.** Check user and project copies and back up edits first. Then remove only the agent you chose (`npx skills@<pin> remove tiltrank -g -a <agent>`). Check other readers of the shared `~/.agents/skills` before touching it. For pi, `pi remove` the old extension-only source before adding the root package. Unrelated settings are left alone. Afterwards, the doctor confirms there is one source.
- **Side effects of use.** Decisions write `.decisions.log` and high-stakes ADRs under `docs/decisions/`, so trials belong in a scratch project.
- **Windows:**
  - The native commands are single lines that work in PowerShell.
  - Bash examples are labelled as needing WSL.
  - The words "Native Windows qualification: pending" stay until the phase 21 Windows job publishes a receipt.
- **Verification status line**, replacing today's `UNVERIFIED` paragraph. It goes in the guide, not the Quick start: "Remote install, repeat and removal: pending live evidence ([spec](…))." Phase 21 replaces it with a sentence linked to the receipt.
- **The maintainer symlink snippet is retired, not fixed** (A #6). Session loading (`pi -e .`, `claude --plugin-dir .`, scratch `HERMES_HOME`) replaces it on every OS with no links. This supersedes my earlier 20e.

**20e. Static gates on the docs**, in CI:
- every shell fence passes `sh -n` and ShellCheck;
- every PowerShell fence passes the PowerShell parser on the Windows job;
- no fence mixes shell and chat commands;
- every local path a command names exists in git;
- every command, subcommand and flag exists in the 17 help snapshot.

**20f. The judge.** Promote A's `judge.py` to `.github/scripts/install_judge.py`. Fix three weaknesses first:
1. **It is tied to the wording of A's own draft.** It checks for exact strings such as `"skills-lock.json\` (version 2)"` and a literal `claude plugin marketplace add …\nclaude plugin install …`. Rewrite each check as a **property** (for example, "a shell fence contains a Claude install for this plugin ID and a list command") so that a correct rewording still passes.
2. **C4 compares the pin with npm `latest`.** That goes red after every upstream release. In CI, compare with `install-matrix.json`. Comparing with `latest` belongs to the drift job in 21.
3. **Mutation test.** One bad-README fixture for each check, each of which must go red. This follows the house rule from `test_skill_contract.py`.

The thresholds stay as tripwires, not targets:
- ≤ 60 words before the first prompt;
- install-to-value ratio ≤ 1.0;
- friction ≤ 2.5%;
- 0 repeated warning clauses;
- primary command ≤ 55 characters, ≤ 5 tokens, ≤ 1 flag, one host, no `-y`.

The judge runs in **snapshot mode** for replay, using the frozen ledger so a moving registry can't change history, and in **live mode** for current text.

**Exit (static, at merge of 18 + 20).** The judge scores **≥ 10/12**: C2–C9, C11 and C12 pass, with every metric at or under its tripwire. A scored its own proposal 10/12. C1 and C10 stay red **by design**, because they need live receipts.

## Phase 21 — Live install gate: replaces "pending" with a published receipt

Fixes U C1, C10 and A #3. Implements A's `live-install.md` as `.github/workflows/live-install.yml`. My earlier draft had two mistakes, and this version follows A on both:
- it installed from the PR checkout and called that proof;
- it had nothing that proved a load was actually working.

**21a. What each trigger is allowed to claim.**
- **PR:** unprivileged and offline. A staged tree is installed into a fresh consumer project using **local** sources. Results are labelled "local" and earn no remote credit. The remote default branch is never installed as a stand-in for the PR.
- **Push to protected main** (packaging or docs paths), manual dispatch, and weekly: resolve the `main` SHA, run the **published** commands from an unrelated directory, then resolve `main` again. If it moved, discard the run and repeat it. Each route, OS and CLI version gets its own receipt.
- **Release-candidate tag, then the published tag:** pinned routes run against the tag's commit, then the quick path runs again. A route that only works on the default branch needs identical source bytes, or it stays pending.

**21b. Hardening.**
- `permissions: contents: read`, and checkout without persisted credentials.
- Every action pinned to a full SHA.
- No `pull_request_target`, no shared writable cache, no model keys.
- gh gets only a short-lived read token, scoped to that one subprocess and kept out of agent environments and logs.
- PR-supplied extension code never runs on a persistent worker.
- `fail-fast: false`, 15 minutes per job, concurrency grouped per source revision.

**21c. Algorithm for each route** (A's six steps, adopted unchanged):
1. **Clean profile.**
   - Redirect HOME, USERPROFILE, XDG, APPDATA, LOCALAPPDATA, GH_CONFIG_DIR, CLAUDE_CONFIG_DIR, PI_CODING_AGENT_DIR, HERMES_HOME and the npm cache.
   - Use a project path that contains spaces.
   - Plant sentinel files: an unrelated skill, an unrelated package and an external directory.
   - Assert that every CLI resolves into the scratch tree before it writes anything.
2. **Commands come from the docs.**
   - Extract them from the candidate Markdown and compare each with a reviewed argv list.
   - Run them without a shell.
   - Prompts are handled through a PTY only after the source, scope and prompt text match.
   - Abort on a scanner refusal. No blanket trust flags.
3. **Install, verify, score, repeat, verify again.**
   - "Already installed" must be the documented status, with identical bytes and exactly one registration.
   - Snapshot after each step.
   - Semantic diffs may contain only the bookkeeping on the allowed list.
   - Every sentinel hash must be unchanged.
4. **The loaded files match the source.**
   - The loaded path and file inventory match a manifest built from the trusted source SHA.
   - Hash `SKILL.md` and `rubric.py` separately.
   - No link may resolve into the test checkout.
5. **Behaviour.**
   - The installed `rubric.py` reads `docs/demo/payload.json` from stdin.
   - Expected: exit 0; three ranked; one excluded; first is Signed cookies; Managed auth SaaS excluded.
   - The negative case (a score of 87) must be rejected.
   - Records must stay inside the scratch workspace.
   - Menu interaction and model adherence are separate claims. They need UI automation or a human before anyone claims them.
6. **Remove and reinstall.**
   - Remove with the matching mechanism, restart, and expect zero registrations.
   - Reinstall from clean state to catch stale caches.
   - Put a conflicting copy in a second profile. It must produce a visible diagnostic, and the test may never delete it just to get a green run.

**21d. Per-route assertions.** As in A's table (Pi, Claude, Hermes, gh, Vercel), plus a `doctor.py --json` check after every install and every removal. Two Pi specifics:
- `pi_session` from 18e becomes the Pi verifier, with no pre-linked skill.
- `pi -e` must register all three in a second profile, leave settings unchanged, and be gone after a restart.

**21e. Matrix.**
- **Linux and macOS** are required for the POSIX docs.
- **Windows** is required for the native-compatible commands, using PowerShell argv arrays and a working `python3`.
- **WSL** is a separate job. Native Windows and WSL each stay "pending" until their own job passes.
- The scorer runs on Python 3.10 and 3.13.
- The tool inventory is frozen: version, distribution digest and install provenance, starting from Pi 1.10.0, Claude 2.1.341, gh 2.107.0, skills 1.11.0 and Node 24.22.3. Hermes is added once a supported build has qualified its GitHub skill path, scan and bundle.
- A missing binary fails its required job. `TILTRANK_REQUIRE_PI=1` is kept.

**21f. Drift job.**
- Runs weekly with `@latest` tools and `install_claims.py`.
- On a change it opens one maintainer-visible issue containing the help diff. It never edits the pins itself.
- A release PR moves `install-matrix.json` forward.

**21g. Evidence.**
- Each job uploads a redacted JSON receipt, even when it fails. The receipt records:
  - run URL, event, UTC time, OS;
  - CLI versions and digests, ref and resolved SHAs, exact argv and scope;
  - exit status, source and loaded hashes, registration counts;
  - scorer assertions, semantic diffs, removal and sentinel results.
- Full homes and auth files are never uploaded.
- An aggregation job compares the receipts with the expected matrix. It fails on any receipt that is skipped, cancelled, timed out, missing, mismatched, stale or duplicated. It has negative tests: missing scorer, extra pi factory, stale source, altered sentinel, and a **placebo CLI that exits 0**.
- Only then does it emit `{pi, claude, hermes} × {install, repeat, discover, score, remove, preserve}` with the evidence URL and SHA. Hand-written booleans are never accepted.
- Release artefacts get a signed manifest of hashes.

**21h. Publication.**
- The aggregation output (not a hand edit) replaces the guide's pending line with "Install, repeat and removal passed on <platforms/versions> for commit <sha> on <UTC>", linked to the run.
- Each optional route states its own scope.
- A pass never transfers to the retired global command.
- A pass says nothing about model quality.
- Any route that changes without a new receipt goes back to pending automatically.
- `judge.py` C1 and C10 read the aggregated receipt.

**Exit.**
- The judge scores 12/12, with C1 and C10 backed by a receipt for the published v0.5.0 commit on Linux, macOS and Windows.
- One injected drift opens exactly one issue.
- The placebo-CLI negative test is red.

## Phase 22 — Outside judge: can a stranger actually get to a decision?

**22a. README-only agent trials.**
- New scenario family `onboarding`, run with the existing `check_trace.py --live` driver.
- Each attempt gets a fresh container, a scratch home, only the README URL, and one task: "install tiltrank for <host> and use it to pick between …".
- Recorded:
  - install success;
  - activation;
  - tool calls and wall time to the first rubric call (from `$TILTRANK_LOG`);
  - writes outside scope (sentinel diff from 21c);
  - commands that are not in the docs.
- Pooled Wilson bounds, N ≥ 20 per host.
- The same trials also run on the **old** README at its pinned SHA, as the baseline.
- **Hard target:**
  - Wilson lower bound ≥ 90% for install-and-activate on native routes;
  - median ≤ 120 s to the first decision;
  - zero out-of-scope writes;
  - zero undocumented commands.

**22b. Human sessions.**
- Five to eight people, think-aloud and timed, all seeing tiltrank for the first time.
- If none can be recruited, the report says so.

**Exit.** `docs/phase22-evidence.md` with raw counts. A missed target, reported with real numbers, is an acceptable result.

## Triage — U (ux-critique.md)

| Point | Verdict | Where |
|---|---|---|
| C1 / §1 `UNVERIFIED` in Quick start | Accept. It moves to a "pending" line in the guide, which a receipt replaces. | 20d, 21h |
| C2 / §2 "Pure Python" vs Node | Accept. Claim limited to the scorer; native routes need no Node. | 18, 20b |
| C3 / §3 one command, three agents, with `-y` | Accept. One host per command, no `-y`, enforced by the judge. | 20c, 20f |
| C4 / §8 stale pin | Accept the drift. Reject "pin 1.10.1" (already stale). Use the matrix file plus the drift job. | 20d, 21f |
| C5 / §4 shell and `/plugin` mixed, branch note leaked | Accept. Explicit context per line. The branch note moves to CONTRIBUTING. | 20c |
| C6 / §5 pi split install | Accept, with the `pi -e` source corrected. | 18c |
| C7 / §6 Hermes native route | Accept the skill route. Reject the plugin route. | 18g |
| C8 / §7 hidden layout | Accept. | 18a |
| C9 / §9 maintainer snippet | Accept the defect. Retire the snippet instead of fixing it. | 20d |
| C10 Windows | Accept. Pending until the native Windows receipt. | 20d, 21e |
| C11 verify step | Accept, and go further: verify the loaded files, not only the list. | 19, 21c |
| C12 try-once | Accept. | 20d |
| §10 information architecture | Accept. | 20a |
| Metrics | Superseded by A's complete-text numbers. Used as tripwires. | 20f |
| "Unchanged 12-check script = 12/12" | Refuted (hard-coded `False`). Replaced by A's judge, as amended. | 20f |
| "Under 30 seconds" | Rejected as unmeasured. Replaced by the measured ≤ 120 s. | 22 |

## Triage — A (tiltrank-install-audit.md)

| # / point | Verdict and the fix in this plan | Where |
|---|---|---|
| 1 A skill copy without the pi extension has no menu | Accept. Pi routes always install the package. Parity stated per host. The doctor flags a bare skill. | 18h, 19 |
| 2 Supply chain: multi-agent `-y`, Node requirement, extension execution | Accept. One target, extension-execution disclosure, claim limited to the scorer. | 20b, 20c |
| 3 CI pi probe pre-links the skill | Accept (confirmed in the source). Probe only the package; mutation test. | 18e, 21d |
| 4 Shell vs chat context; per-host invocation | Accept. Fixes my `/tiltrank` error for Claude plugins. | 17, 20c |
| 5 Discovery: hidden tree, external_dirs editing, plugin structure | Accept. | 18a, 18g |
| 6 Snippet fails in an empty HOME | Accept. Retire it. | 20d |
| 7 Stale pin, telemetry side effect, scope of the project lock | Accept, with versions coming from the matrix and not from latest. | 20d |
| 8 Removal before first use, two recovery sections | Accept. | 20a, 20c |
| Keep the value narrative; example with a decision left after exclusion; explicit invocation | Accept. Hash-frozen value sections. | 20a, 20c |
| Root `package.json`, `plugin.json`, marketplace `./` | Accept. Extension manifest kept for one release, with a duplicate-registration test. | 18c |
| Version sync, including SKILL frontmatter and lock metadata; release before advertising unpinned gh | Accept. | 18d |
| Quoted `${CLAUDE_SKILL_DIR}` | Accept as a protocol change, with the full contract triple. | 18f |
| Path migration list; legacy fixtures and frozen verifiers kept | Accept. Separate path-only PR for the verifiers. | 18b |
| Strict validation on a clean distribution tree | Accept. | 18 exit |
| gh: project default, authentication, no remove, older-tag risk | Accept. | 20d, 18d |
| Hermes: inspect, then install; `clarify`; literal script reference; trial with scratch `HERMES_HOME` | Accept. Add a PowerShell equivalent of the trial. | 18g, 20d |
| Migration from global installs and the legacy pi source | Accept. Doctor confirms the result. | 20d, 19 |
| Side effects: `.decisions.log` and ADRs | Accept. Disclosed in the guide. | 20d |
| Live gate: trigger scopes, hardening, 6-step algorithm, receipts, aggregation, placebo test, publication sentence | Accept everything, and replace my earlier PR-checkout design. | 21 |
| Judge reconstruction | Accept, with three amendments: property-based checks, C4 against the matrix, mutation fixtures. | 20f |
| Peer comparisons "interpret narrowly" | Accept. They are context only. | 17 |
| Quick start with only pi | **Partly rejected.** All three hosts, explicit invocation each, still ≤ 60 words to the prompt. | 20c |

## Order, risks, missing access

Order: **17 → 18 + 20 (one PR) and 19 in parallel → 18b verifier path-only PR → v0.5.0 tag → 21 → 22.**

18 and 20 ship together, because commands must never be published without their package. 21 can only produce remote receipts after the tag exists.

| Risk | Mitigation |
|---|---|
| The move breaks maintainer links and old global installs | Migration section in the guide, doctor finds old targets, rollback tag kept |
| Legacy and root pi sources both register the extension | Duplicate-registration test. The guide tells users to remove the legacy source first. The extension manifest is dropped in 0.6.0. |
| Hermes scanner blocks a script | Fix the cause. Never `--force`. |
| gh preview changes or resolves an older tag | Drift job, pinned-SHA docs, release published before unpinned advice |
| A host CLI needs auth to run in CI | That route stays pending, which is stated publicly. A self-hosted runner is optional and only with the 21b hardening. |
| The judge gets gamed | It is a tripwire. The verdict comes from 21's receipts and 22's measured outcomes. |

Missing access, and what it unlocks:
- Account-free install recipes for `claude`, `pi` and `hermes` on hosted runners, plus a qualified Hermes build (unlocks 21).
- Admin rights to make the aggregation job a required check.
- A token budget for N ≥ 20 × 3 hosts × 2 READMEs (unlocks 22a).
- Participants (unlocks 22b).

## Execution prompt

```
Implement docs/install-ux-plan.md in the order 17 -> (18+20 one PR, 19 in parallel) -> 18b verifier
path-only PR -> tag v0.5.0 -> 21 -> 22. Start each phase by running verification/install_claims.py and
stop on any claim used by that phase that is not confirmed.
Start from the candidate files in docs/install-review/ and amend them per this plan; do not rewrite from scratch.
House rules from CLAUDE.md apply: every new contract rule gets a passing fixture and a broken fixture that must
go red; stdlib only; SKILL.md, scripts and check_trace change together; never weaken frozen phase 11-16 fixtures.
Do not state any remote install as verified until a receipt from live-install.yml's aggregation job exists for
that route, OS and commit.
Outside judges: (1) install_judge.py >= 10/12 at the 18+20 merge with C1/C10 red by design, 12/12 only once
receipts exist; (2) live-install.yml aggregation green on Linux, macOS, Windows for the published v0.5.0 commit,
with sentinel hashes unchanged and the placebo-CLI negative test red; (3) onboarding trials: Wilson lower bound
>= 90% install-and-activate, median <= 120 s to first rubric call, zero out-of-scope writes, against the old
README baseline. Report misses with real numbers.
```
