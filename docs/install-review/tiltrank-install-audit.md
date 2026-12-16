# tiltrank installation review · 15 December 2026

**Verdict — replace the default before promoting it.** The current command asks for global writes to three agents and skips confirmation, yet one of those agents still lacks the menu the first sentence sells. The original queue prompt fits on one line. Installation and recovery consume 1,128 words. Readers should reach the decision before they need a lesson on link traversal.

**Rung 2** includes the [candidate README](README.md.in), [Quick Start excerpt](quick-start.md), [per-agent guide](install.md), [manifest and migration blueprint](packaging.md). **Rung 3** is the [live CI specification](live-install.md). These are proposed files for a future release. The public repository still has the old layout. Do not publish the commands separately from the package.

## Provenance and limits

I fetched the [requested blob](https://github.com/tomkabel/tiltrank/blob/main/README.md) through Firecrawl and the original Markdown through GitHub raw after the Composio GitHub read returned HTTP 401. The main-branch response, [commit-pinned original][R] and local README matched. **20,327 bytes, 400 lines, SHA-256 `435b56bb674990e11360ee47ded028a83212d76ff4623fe58f7129c71bc99268`**. No truncation. The last line ends “Copies obtained while the project was MIT-licensed keep their MIT terms.” An earlier local critique stopped inside row five of the repair table, around L194. Its counts are lower bounds for that excerpt.

[Source ledger](sources.json) gives exact GitHub URLs, sizes, digests, npm version, engine, publish time and integrity. I fetched the [marketplace][M], [nested manifest][E], [skill][K], [install tests][T] and [CI][CI]. Root `package.json` and `.claude-plugin/plugin.json` each returned HTTP 404 and were absent in the audited Git tree. The latter is optional. A Hermes plugin manifest, published tiltrank npm package, release receipts, peer implementation internals and Windows run logs are **missing from the evidence**. No assumption about their contents or availability is needed. Pi's web gallery was unsuitable as a reference, so I used the upstream package and skill manuals. Time-sensitive claims below refer to the retrieval date.

## Ranked critique

| Priority and lens | Verbatim evidence in the [original][R] | Consequence and action |
|---|---|---|
| 1 · Package architecture | L68 “One command installs the skill for Claude Code, Hermes Agent, and pi.” L132 “pi's extension is a separate install” L168 “Optional, convenience only” | A copy can load instructions while leaving the agent unable to ask. [SKILL.md L306][K] selects the extension tool. [Pi packages][P] ship both resources, support Git and can load a test file on an overly broad scan. Declare one skill root and exactly one entry point. Keep the scorer usable alone. |
| 2 · Supply chain | L73 `npx skills add tomkabel/tiltrank --skill tiltrank -g -a claude-code hermes-agent pi --copy -y`. L7 “Pure Python, no dependencies.” | [Vercel flags][V] mean user scope, three selections, copies and skipped installer confirmation. This says nothing about npm’s own prompt. [Agent paths][A] include a shared Pi directory. Three named agents is a lower bound on potential readers. [npm][N] requires Node ≥22.20.0 for this route. Limit the Python claim to the scorer, disclose extension execution and use one native target. |
| 3 · Release evidence | L91–93 “a live install/repeat/remove cycle, were **not** executed in this environment. That evidence is **UNVERIFIED**.” L172 “tested 2026-11-01” | [The tests][T] model profile transitions and pre-populate a skill in the Pi probe. [CI][CI] exercises real Pi discovery, but that setup can pass even if package discovery omits the skill. [Pi][P] distinguishes configured packages from successful loads. Keep the honest caveat in the guide and qualify the actual distribution. |
| 4 · Shell and session QA | L118–119 `claude plugin marketplace add tomkabel/tiltrank` followed by `/plugin install tiltrank --marketplace tomkabel/tiltrank`. L103 “You can also call it with `/tiltrank`.” | Both install forms exist. The slash instruction belongs in Claude chat, already adds the source and cannot be pasted into the preceding shell. [Claude install][C] also permits shell `--marketplace` from 2.1.292. [Plugin skills][S] use `/tiltrank:tiltrank`, [Pi][PS] uses `/skill:tiltrank`, [Hermes][H] exposes `/tiltrank`. Give each an explicit context. |
| 5 · Discovery and portability | L370 `.claude/skills/tiltrank/`. L123–124 “add `~/.agents/skills` to `skills.external_dirs` by editing the list.” | [gh skill install][G] discovers public `skills/*/SKILL.md` and requires explicit hidden-directory inclusion for hidden discovery. A precise path is another option. [Hermes][H] supports direct GitHub subdirectories and scans referenced assets. [Hermes plugins][HP] require their own plugin structure. Move the canonical tree once and use the native skill route. A missing plugin manifest does not invalidate a marketplace-only Claude route. |
| 6 · Shell QA | L149 `mkdir -p ~/.agents/skills`. L151–152 end in `~/.claude/skills/tiltrank` and `~/.pi/agent/skills/tiltrank`. | In an empty temporary HOME the exact L149–152 sequence exited 1 with “No such file or directory” twice. The three-level Pi target is correct. Its parent is absent. Links also leave Windows users without a native recipe. Retire the snippet in favor of [Pi temporary packages][P] and [Claude local loading][C]. |
| 7 · Supply chain and maintenance | L114 “1.7.4 was still the npm `latest` tag on 2026-11-01.” L114 and L177–178 “Set `DISABLE_TELEMETRY=1` to skip the CLI's usage report” | The dated claim may have been true. [Registry latest][N] was 1.11.0, published 14 December. [Vercel][VR] documents that the opt-out also suppresses security audit requests. Its v2 **project** lock tracks content and Git commit. A CLI pin alone cannot freeze repository bytes. Replace both warnings with one precise note and keep global migration separate. |
| 8 · Technical editing and IA | L76 “The same flags remove it.” L99 “That's the install.” L121 “If the command fails” L181 “If the install is wrong” | Removal precedes first use, then a second install, requirements and two recovery sections follow. [Anthropic][AN] pairs install with a PDF task. [gstack][GS] folds operational details. [Pi][PS] documents explicit invocation. Use one example with a falsifiable outcome and send maintenance to the guide. |

**Keep the product narrative.** L45 “Drops options that break a hard rule.” and L57 “Asks you.” describe distinct observable behaviors. L20–22 “real output” is backed by [the demo contract](../../docs/demo/test_demo_contract.py). L101 “We can't add new infra.” gives the reader a reason to care about exclusion. Preserve the problem and value sections verbatim. Use two existing-infrastructure alternatives in the example so there can still be a decision after exclusion. The [Pi skill manual][PS] explicitly warns that automatic triggering can miss. Show the explicit command instead of promising automatic activation.

## Measurements

[Python judge](judge.py) · [complete machine results](results.json). Run `python3 docs/install-review/judge.py` from the repo with Python 3.10+, Bash, sh and network access. Optional first argument names a directory containing the raw files under their ledger keys. Length and hash mismatches abort. The bundled results use the December snapshot, so a mutable registry tag cannot change the replay.

| Acceptance criterion | Original | Rung 2 | Gate |
|---|---:|---:|---:|
| C1–C12 | 0/12 | **10/12** | ≥10 |
| Install / value words | 1,128 / 347 = 3.251× | 98 / 362 = **0.271×** | ≤1× |
| Words before user prompt in Quick Start | 238 | **48** | ≤60 |
| Friction hits / install words | 57 / 1,128 = 5.053% | 1 / 98 = **1.020%** | ≤2.5% |
| Repeated warning clauses | 1 pair | **0** | 0 |
| Primary characters / tokens / flags | 93 / 13 / 5 | **43 / 3 / 0** | ≤55 / 5 / 1 |
| Named agents | 3 | **1** | 1 |
| Static installation and session defects | 4 | **0** | 0 |

The whole README falls from 2,684 to 1,709 words and from 3.428% to 1.58% markers. Whole-document FK/FRE/LIX goes from 9.3/65.2/41.3 to 8.5/67.1/39.3. Even dividing by the 215-word “What tiltrank does instead” alone gives 0.456× for the proposal. The separate guide costs 856 words. This is a reduction in required reading, with a substantial maintenance reference still available.

| Install window | Whole words | Value | Install | Ratio | To use | Friction | FK / FRE / LIX | First input chars / tokens / flags / agents |
|---|---:|---:|---:|---:|---:|---:|---|---|
| tiltrank L66–205 | 2,684 | 347 | 1,128 | 3.25 | 238 | 5.05% | 8.9 / 66.2 / 41.0 | 93 / 13 / 5 / 3 |
| [Superpowers][SP] L52–307 | 1,783 | 317 | 662 | 2.09 | 634 | 0.45% | 17.0 / 18.8 / 62.0 | 51 / 3 / 0 / 1 |
| [Anthropic][AN] L31–62 | 670 | 327 | 163 | 0.50 | 98 | 0% | 17.3 / 32.1 / 58.8 | 41 / 4 / 0 / 1 |
| [gstack][GS] L48–113 | 2,284 | 860 | 600 | 0.70 | 620 | 1.67% | 11.9 / 51.8 / 48.3 | 54 / 4 / 0 / 1 |
| [Vercel][VR] L17–43 | 580 | 23 | 89 | 3.87 | 55 | 1.12% | 15.6 / 41.6 / 62.3 | 39 / 4 / 0 / picker |
| Proposal | 1,709 | 362 | 98 | 0.27 | 48 | 1.02% | 3.8 / 82.2 / 28.3 | 43 / 3 / 0 / 1 |

**Interpret the comparisons narrowly.** Superpowers explicitly says “install Superpowers separately for each one.” Its Pi Git input is 42/3/0 and Hermes plugin 48/5/1. The first explicit example in the install block is for Muse. Anthropic’s `/plugin marketplace add anthropics/skills` registers a catalog and needs another step. gstack’s “Install gstack from https://github.com/garrytan/gstack” is an agent request. Its Claude manual shell chain costs 139/12/2. With details collapsed, the count to `/review` falls to 70. Vercel’s first line is interactive, its scoped example costs 84/8/2, and `skills use` is a CLI action. These are different tasks. Avoid treating text length as observed conversion or peer quality. The twelve release checks apply specifically to tiltrank’s three-host promise.

### How to reproduce the judge

A local transcript, `ux-critique.md` L321–457, contains counting functions and a C1–C12 list with **literal False values for all twelve**. It cannot grade new text unchanged. I reused the second analysis’s syllable, readability, whitespace and negative-pattern rules, replaced its truncated manual strings with complete Markdown, and implemented the named criteria as predicates. This is a reconstruction. The first preliminary score used a different checklist and is superseded.

- Count whitespace tokens after removing comments, HTML, badges, link destinations, Markdown delimiters, table separators and fence markers. Keep code, visible link labels and folded content. Value is the lead before the install heading. Count to the first identified **use** after that heading, even if beyond the section. Exact boundaries, prompt anchors and line numbers live in `WINDOWS`. Raw whitespace also clears the proposal gate at 50 words.
- Friction is 100 × case-insensitive whole-word matches over budget words. Lexicon includes not, no, without, unverified, fail(s), failed, wrong, broken, stale, missing, cannot, never, shadow(s), duplicate, typo, skipped, remove, removal. The proposal's sole match is “remove”. Check repeated normalized clauses of six or more words containing a marker, “skip” or “telemetry”. The telemetry clause recurs with different trailing punctuation. Whole warning sentences identical including punctuation number zero in both. The old pin appears four times, date three, “no version flag of its own” twice. All three counts drop to zero.
- Readability uses alphanumeric tokens with internal hyphens/apostrophes, sentence punctuation and at least two tokens per sentence. Let A be words/sentence, B estimated vowel-group syllables/word and L the percentage with over six alphabetic characters. FK = 0.39A + 11.8B − 15.59. FRE = 206.835 − 1.015A − 84.6B. LIX = A + L. Code and short fragments distort these proxies. The JSON gives both token counts.
- Count Unicode characters, shell-split tokens and dash-prefixed tokens. Count selected agent names after `-a` or the single host implied by a native command. Human-entered peer strings have annotated intended scope. The static checker runs shell parse mode and checks reviewed command forms, parent creation and session context. Its four original findings are two missing parents, one unlabeled context change and one universal slash invocation. No parser error is attributed to valid slash syntax in its own session.

### Binary contract and evidence

All original rows fail under these criteria. C1 and C10 stay red on the proposal. Each row points to the original evidence and a current reference. Static checks can establish a documented route, never successful remote execution.

| Check | Original excerpt | Candidate evidence | Result |
|---|---|---|---|
| C1 public lifecycle | L92 “UNVERIFIED” | [CI specification](live-install.md), no remote receipt [Pi][P] | FAIL |
| C2 runtime clarity | L7 “Pure Python, no dependencies.” | Interpreter, Git, agent and extension before primary. [Node][N] in optional route | PASS |
| C3 one agent | L73 `-a claude-code hermes-agent pi --copy -y` | [Pi][P] user scope | PASS |
| C4 current pin and lock | L111 `skills@1.7.4` | [1.11.0][N], [v2 project lock][VR] | PASS |
| C5 Claude context | L119 `/plugin install tiltrank --marketplace tomkabel/tiltrank` | [Shell pair][C], enabled inventory, separate chat | PASS |
| C6 Pi package | L133 `pi install ./extensions` | [Root manifest](package.json.in), [Git install][P] | PASS |
| C7 Hermes native | L124 `skills.external_dirs` | [Inspect and install][H] | PASS |
| C8 public discovery | L370 `.claude/skills/tiltrank/` | [gh][G] local discovery on moved tree | PASS |
| C9 link parents | L149 `mkdir -p ~/.agents/skills` | Retired links, [session loading][C] | PASS |
| C10 Windows parity | L150 `ln -sfn` | PowerShell guidance, no native run or [Pi][P] parity receipt | FAIL |
| C11 verification | L103 “The skill triggers by itself.” | [Pi][P], [Claude][C], [Hermes][H] inventories and expected exclusion | PASS |
| C12 trial | L147 `git clone https://github.com/tomkabel/tiltrank.git` | [Pi -e][P], [Claude --plugin-dir][C]. Hermes trial writes a disposable profile | PASS |

[R]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/README.md
[M]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/.claude-plugin/marketplace.json
[E]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/extensions/package.json
[K]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/.claude/skills/tiltrank/SKILL.md#L306
[T]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/.claude/skills/tiltrank/scripts/test_install_contract.py#L1633-L1655
[CI]: https://github.com/tomkabel/tiltrank/blob/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/.github/workflows/test.yml#L165-L172
[C]: https://code.claude.com/docs/en/plugins/install
[S]: https://code.claude.com/docs/en/skills#where-skills-live
[P]: https://github.com/earendil-works/pi/blob/224bba619a443144a5ec6298738fb0c16937839a/packages/coding-agent/docs/packages.md
[PS]: https://github.com/earendil-works/pi/blob/224bba619a443144a5ec6298738fb0c16937839a/packages/coding-agent/docs/skills.md
[H]: https://hermes-agent.nousresearch.com/docs/user-guide/features/skills
[HP]: https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins
[G]: https://cli.github.com/manual/gh_skill_install
[N]: https://registry.npmjs.org/skills/latest
[V]: https://github.com/vercel-labs/skills/blob/589a5553fa12fdb489a2b551c3a289f4db7ad4c4/docs/commands.md
[VR]: https://github.com/vercel-labs/skills/blob/589a5553fa12fdb489a2b551c3a289f4db7ad4c4/README.md
[A]: https://github.com/vercel-labs/skills/blob/main/docs/agents.md
[AN]: https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/README.md
[GS]: https://github.com/garrytan/gstack/blob/ca80a6f88297cb3229abe1539ed93cfcfe0d139f/README.md
[SP]: https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/README.md

---

# Rung 2 · Candidate packaging change

This is a blueprint for a coordinated PR. The included files are copy-ready at the destinations below. The checkout still needs the consumer and test changes listed here. A documentation-only release would direct users to an absent package.

## One source for all hosts

```text
package.json                       Pi Git package
.claude-plugin/
  marketplace.json                 one relative plugin at ./
  plugin.json                      plugin identity
skills/tiltrank/
  SKILL.md                         canonical workflow
  scripts/                         move the entire existing subtree
    rubric.py
    eval/                          keep fixtures and historical results intact
extensions/
  tiltrank.ts                      only public Pi entry
  tiltrank.test.ts                 test only
  package.json                     legacy extension route and development tooling
  package-lock.json
  tsconfig.json
docs/install.md                    lifecycle and migration guide
```

Apply in a clean branch after reviewing local edits. From the repository root, the file moves for the packaging portion are

```sh
D=docs/install-review
mkdir -p skills
git mv .claude/skills/tiltrank skills/tiltrank
cp "$D/package.json.in" package.json
cp "$D/plugin.json.in" .claude-plugin/plugin.json
cp "$D/marketplace.json.in" .claude-plugin/marketplace.json
cp "$D/README.md.in" README.md
cp "$D/install.md" docs/install.md
```

The [root manifest](package.json.in) uses Git delivery and `private: true`. No npm publication or root install scripts. The [Pi manual](https://github.com/earendil-works/pi/blob/224bba619a443144a5ec6298738fb0c16937839a/packages/coding-agent/docs/packages.md) supplies both peers. The root lists `./skills` and one file, `./extensions/tiltrank.ts`. Keep the nested manifest and lock as the TypeScript project and a temporary compatibility path for existing `pi install ./extensions` users. It must never be the second step of a fresh installation. Test that it cannot cause duplicate registration. Remove the old entry from the user's Pi configuration before adding the root package. No symlink or mirrored skill directory.

The [marketplace](marketplace.json.in) points at the root with `./`. [plugin.json](plugin.json.in) owns identity and version. Default [Claude discovery](https://code.claude.com/docs/en/plugins/create) found the public skill without a custom skills key. The proposed 0.5.0 is a candidate version only. Sync the skill frontmatter, extension manifest and lock root metadata at release. Derive the Claude version from the release version and keep the marketplace entry free of a conflicting override. Validate version equality against the tag. Publish a release containing the move before advertising unpinned [gh installs](https://cli.github.com/manual/gh_skill_install), which can prefer an earlier release.

Use [Hermes skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills) for the current `clarify` workflow. The GitHub installer copies referenced support files. Keep `scripts/rubric.py` literal in the skill, verify the Hub bundle and do not rely on test or evaluation files shipping. A [Hermes plugin](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) would need its own manifest, code and activation. No new tool is required here.

## Migration dependencies

1. **Distinguish source and installation paths.** Change checkout references in `scripts/test_install_contract.py` including `ROOT` from `parents[4]` to `parents[3]`. In `scripts/eval/decisions_eval.py` change `SKILL_SCRIPTS.parents[3]` to `parents[2]`. Update `docs/demo/render.py` L34, `extensions/tiltrank.test.ts` L10, workflow commands, `.github/scripts/stdlib_only.py` default scan root, CODEOWNERS and PR template. Inspect path components as well as strings. Keep `profile/.claude/skills`, historical fixture payloads and old-version diagnostics intact. Update current guidance in CLAUDE.md, CONTRIBUTING, SECURITY, porting, troubleshooting, release docs and ignore comments. Record the old checkout link break in the changelog.
2. **Protect the existing protocol.** Route frozen phase verifiers 11–16 and mutation tests to the new checkout through a path-only migration reviewed separately. Keep the frozen phase 13 legacy pins and failure fixtures as historical cases. Add a separate current release profile. Verify no change to fixture outcomes. Never weaken assertions to make path changes green.
3. **Make paths with spaces work.** At SKILL.md L4 and L175 replace the unquoted preapproval and its “unquoted” instruction together. Use `allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/rubric.py" *)` with the same quoted path in the actual invocation, following [Claude substitutions](https://code.claude.com/docs/en/skills). Test both the command and the exact permission match. If the narrow rule fails, require approval for that operation. Keep Hermes's resolved `skill_dir` and Pi’s discovered skill directory. Quote runtime paths. Do not pass literal angle-bracket placeholders to a shell. The CLI discovery tests below do not qualify this permission change.
4. **Replace obsolete checks.** The [current install tests](../../.claude/skills/tiltrank/scripts/test_install_contract.py) L35–75 and L1504–1536 require the global command, symlink and November pins. Move legacy assertions to legacy fixtures. Test the current guide and README together for host-specific install/list/trial/removal and actual requirements. Update `pi_extension_entries`, its negative mutation and `pi_session` to load the root without injecting a skill. Assert the loaded byte paths and one command/tool each. Mutate the entry to include the test file, remove the skill, alter a pin, mix a chat command into shell and change the target count. Require every corresponding check to fail.
5. **Release in order.** Run the repository test matrix on the moved tree, including the demo, stdlib scan, tool parity, phase verifiers and mutation checks. Run `claude plugin validate .` on the repository, checking its JSON warnings against the one known root project-context warning. Keep strict validation on a clean distribution tree that omits the maintainer CLAUDE.md. Validate the Git package itself separately. Publish qualification per [the CI gate](live-install.md). Keep the prior tag and its guide available for rollback. A rollback restores only the owned package and its matching docs. Preserve decisions, local edits, unrelated package entries and external directories.

## What was actually exercised

Local Linux sandbox, 15 December. I used a Git archive of the audited revision, moved the entire tree and overlaid the proposed manifests. Separate temporary homes and a consumer Git project with spaces kept installation state out of the user's normal profiles.

| Tool | Observation | Boundary |
|---|---|---|
| Pi 1.10.0 | Local package install, `pi list`, offline RPC, repeat install, one list entry, removal and “No packages installed.” One `panel`, one `skill:tiltrank` and active `tiltrank` with `questions` and `timeoutMs`. Paths pointed to the proposed skill and extension. | Local package, no manually supplied skill, no remote fetch, no model or UI. |
| Claude Code 2.1.341 | Local marketplace add, install, list, details, uninstall and marketplace removal. Also exercised the single shell `--marketplace` form. Enabled at user scope, “Skills (1)  tiltrank”. Validator reported `tiltrank:tiltrank`. | Strict validation passed on release files. Full root failed strict because CLAUDE.md is project context. Directory icon advice was nonblocking. |
| gh 2.107.0 | `gh skill install` with the local source and `--from-local`, explicit Claude project scope. JSON list returned one project skill. Its installed scorer ranked three, excluded Managed auth SaaS and selected Signed cookies first. | Local selection avoids remote release resolution. [List fields](https://cli.github.com/manual/gh_skill_list). The preview CLI has no `gh skill remove`. |
| Vercel skills 1.11.0, Node 24.22.3 | Local project `add` with `--copy` and one Claude target, then list. One skill and version 2 project lock with computedHash, sourceType local. | No global or remote lifecycle claim. Local sources lack Git commit evidence. |
| Hermes Agent 1.0.2 | Checked installer and list help. A manually staged skill inside a scratch HERMES_HOME appeared as local and enabled. | No Hub install, scan verdict, menu or remote bundle proof. |
| sh, Bash, ShellCheck 0.12.0 | All 12 shell fences across the candidate README and guide passed parse and ShellCheck. Resolved local guide and README paths after staging. | Syntax alone cannot prove runtime behavior. Native PowerShell, WSL and macOS were not run. |

The audit judge and packaging experiments do not constitute a merged repo migration. No production manifests, global agent profiles, release tags or CI jobs were changed.

---

## Proposed root package.json

```json
{
  "name": "tiltrank",
  "version": "0.5.0",
  "private": true,
  "type": "module",
  "license": "MPL-2.0",
  "description": "Rank feasible options and ask for the final choice in Pi.",
  "keywords": ["pi-package"],
  "pi": {
    "skills": ["./skills"],
    "extensions": ["./extensions/tiltrank.ts"]
  },
  "peerDependencies": {
    "@earendil-works/pi-coding-agent": "*",
    "typebox": "*"
  }
}
```

---

## Claude plugin manifest

```json
{
  "name": "tiltrank",
  "author": { "name": "Tom Kristian Abel" },
  "description": "Rank feasible options and ask for the final choice in Claude Code.",
  "version": "0.5.0",
  "license": "MPL-2.0"
}
```

---

## Claude marketplace manifest

```json
{
  "name": "tiltrank",
  "description": "Self-hosted marketplace for the tiltrank skill.",
  "owner": { "name": "Tom Kristian Abel", "url": "https://github.com/tomkabel" },
  "plugins": [
    {
      "name": "tiltrank",
      "source": "./",
      "description": "Rank feasible options and ask for the final choice in Claude Code."
    }
  ]
}
```

---

# Candidate onboarding copy

The following example assumes the proposed release is available. The commands target the future layout.

---

## Quick start

Use Python 3.10+ as `python3`, Git and one agent. [Claude Code](install.md#claude-code) · [Hermes](install.md#hermes) · [Try once](install.md#pi)

**Pi** runs extension code. [Review the source](../../extensions/tiltrank.ts) first. In your shell, install for your account and check the list for `tomkabel/tiltrank`.

```sh
pi install git:github.com/tomkabel/tiltrank
pi list
```

Start Pi. Send this in chat.

> /skill:tiltrank Pick a queue for our job runner. We run Postgres. Compare a Postgres table using SKIP LOCKED, a Postgres advisory lock and a new RabbitMQ service. Keep our current infrastructure.

Look for RabbitMQ to drop out before scoring. You make the final pick.

[Check installation status, update or remove](install.md)

---

# Install tiltrank

Choose one route per agent. Check `python3 --version` for Python 3.10 or later in the agent's shell. The scorer uses the standard library. Each interactive agent needs its own working installation. Use Git for repository installs. Use a POSIX shell on Linux or macOS, or the same environment inside WSL. Native Windows qualification is pending. In PowerShell, check `python3 --version` and `git --version`. Use the single-line native install and list commands below when those executables and the agent are on PATH. For the parenthesized trial or Bash examples, open a WSL shell with those tools installed inside WSL.

Inspect the [skill and scripts](https://github.com/tomkabel/tiltrank/tree/73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a/.claude/skills/tiltrank/) and [Pi extension](../../extensions/tiltrank.ts) before use. These commands follow upstream changes. For a fixed version, append `@` and a reviewed commit SHA to the Pi Git source in every command, or use a reviewed checkout for a session. Decisions may write `.decisions.log` and high-stakes records under `docs/decisions/`. Use a scratch project for trials.

**Verification status** — Remote install, repeat and removal await [live evidence](live-install.md). A list entry confirms registration. To check behavior, send the [queue example](#quick-start) with the invocation for your agent. Look for RabbitMQ to be excluded and a choice or clarifying question.

## Pi

In your shell, install the package for your user and check for one matching source.

```sh
pi install git:github.com/tomkabel/tiltrank
pi list
```

For one session instead, use the following shell command. Pi caches the package and loads it without adding it to settings.

```sh
pi -e git:github.com/tomkabel/tiltrank
```

In Pi chat, look for `/panel` in completion and start the prompt with `/skill:tiltrank`. The bundled extension provides the menu and `/panel` for extra review. A skill copy alone lacks that menu.

To update, run `pi update git:github.com/tomkabel/tiltrank` in your shell. To remove, run `pi remove git:github.com/tomkabel/tiltrank`. Recheck `pi list` and start a fresh session.

## Claude Code

With Claude Code 2.1.341, run these in your shell. This adds the repository's own marketplace and installs for your user.

```sh
claude plugin marketplace add tomkabel/tiltrank
claude plugin install tiltrank@tiltrank
claude plugin list
```

Look for one enabled `tiltrank@tiltrank`. Start a fresh session. For a single session instead, run this **from the reviewed checkout root** in your shell before installing.

```sh
claude --plugin-dir .
```

In Claude chat, start the prompt with `/tiltrank:tiltrank`. For updates, run `claude plugin marketplace update tiltrank` then `claude plugin update tiltrank@tiltrank` in the shell. To remove, use `claude plugin uninstall tiltrank@tiltrank`. Remove the catalog with `claude plugin marketplace remove tiltrank` only if you added it solely for this plugin.

## Hermes

Install a skill into the active profile. Hermes already provides `clarify`. Read the scan result before accepting the install. In your shell run the inspection first.

```sh
hermes skills inspect tomkabel/tiltrank/skills/tiltrank
```

Then install and check the Hub list for `tiltrank`.

```sh
hermes skills install tomkabel/tiltrank/skills/tiltrank
hermes skills list --source hub
```

In a fresh Hermes chat, start the prompt with `/tiltrank`. Check that `skill_view` reports the expected directory. To update or remove, run `hermes skills update tiltrank` or `hermes skills uninstall tiltrank` in that profile's shell.

For a trial, run this in a POSIX shell **instead of** the regular install. It creates a separate home on disk. Configure a provider there for chat. After exiting, discard the printed trial directory when you have saved any records you want. The `-s` flag preloads an installed skill for that session.

```sh
(
  trial=$(mktemp -d) || exit 1
  export HERMES_HOME="$trial"
  printf '%s\n' "$trial"
  hermes skills install tomkabel/tiltrank/skills/tiltrank &&
    hermes skills list --source hub &&
    hermes -s tiltrank
)
```

## Other installers for Claude Code

These install a standalone `/tiltrank` in a Git project. Choose one in a fresh project without the plugin. Start Claude Code there. Check for exactly one copy under `.claude/skills/tiltrank`. For a trial, use a disposable project. Keep local edits before removal.

**GitHub CLI 2.107.0** has a preview installer. Use an authenticated CLI. For a fixed revision add `--pin` with a reviewed commit SHA. The default can select an earlier tagged release. Confirm the source and version in the list.

```sh
gh skill install tomkabel/tiltrank tiltrank --agent claude-code --scope project
gh skill list --agent claude-code --scope project
```

This version lacks a skill removal command. Remove only the verified project copy after reviewing its contents.

**Vercel skills** needs Node.js 22.20.0+ and npm. The CLI records project state in `skills-lock.json` (version 2). Review the computedHash and the Git commit. Keep this lock for frozen restores. Setting `DISABLE_TELEMETRY=1` also suppresses security audit requests. Inspect the source yourself. The CLI version pin leaves the skill revision floating.

```sh
npx skills@1.11.0 add tomkabel/tiltrank --skill tiltrank -a claude-code --copy
npx skills@1.11.0 list -a claude-code
```

To remove from the same project, run `npx skills@1.11.0 remove tiltrank -a claude-code`. Inspect the lockfile diff.

## Migrating

Check existing user copies and project copies first. Back up edits. Remove an old global Vercel copy only from the agent you chose, for example `npx skills@1.11.0 remove tiltrank -g -a claude-code`. Check shared `~/.agents/skills` consumers before changing a shared copy. For Hermes, check trusted project skills and local copies before editing individual `skills.external_dirs` entries. For Pi, use `pi list` to find any previous extension-only source and remove that exact source before switching. Retain unrelated settings. Reopen the agent and check the skill path and menu separately.

---

# Rung 3 · Live installation release gate

Workflow specification for `.github/workflows/live-install.yml`. This is a design. The remote candidate has yet to ship. Keep the status link in [the proposed guide](install.md) until a matching public run exists.

## Which claims each run can support

| Event | Source and purpose | Required evidence |
|---|---|---|
| Pull request | Unprivileged, offline checks of a staged tree and fresh consumer. Never install the remote default branch as a proxy for the PR. | Judge, schema, ShellCheck, unit and phase tests, local discovery. Label local. |
| Protected main push after packaging or docs change, manual dispatch, weekly schedule | Resolve main before the run. Exercise the exact published commands against that repository from an unrelated working directory. Resolve again afterwards. If it moved, discard and rerun. | One remote receipt per route, OS and CLI version. A run against yesterday's main cannot qualify today. |
| Release candidate tag, then published tag | Resolve the tag to a commit. Run the pinned routes against that commit, then repeat the published quick path. For a default-only route require identical source bytes or mark that route pending. | Required checks must all succeed on the release bytes. Publish links with the version, matrix, date and hashes. |

Use `permissions: contents: read`, a reviewed workflow on a trusted branch, checkout without persisted credentials, actions pinned to full SHAs, fail-fast disabled, 15 minutes per job, a concurrency group per source revision and a final required aggregation job running even on failure. No `pull_request_target`, shared writable cache, model keys or user profiles. Fetch private CI dependencies in a separate step. For public GitHub CLI operations requiring authentication give that subprocess only a short-lived read token. Keep it out of agent environments and logs. Do not run PR-supplied extension code on a persistent worker.

Run Linux and macOS as required for the POSIX instructions, plus a separate Windows runner for native-compatible commands, using PowerShell argument arrays and a working `python3`. Test WSL separately before claiming it. Native Windows and WSL stay explicitly pending until their respective jobs pass. Test the scorer on Python 3.10 and the CI high version. Freeze a reviewed tool inventory with version, distribution digest and install provenance. Start with the observed Pi 1.10.0, Claude 2.1.341, gh 2.107.0, skills 1.11.0 and Node 24.22.3. Qualify a supported Hermes build including the documented GitHub skill path, scan and bundle behavior. Record its exact revision. Run latest in a separate scheduled drift job and open a maintainer-visible failure on drift. A missing binary fails its required job. Preserve the existing `TILTRANK_REQUIRE_PI=1` gate.

## Test algorithm

1. Create a fresh disposable machine or account per route. Install tool binaries outside the test profile. Use a temporary home and Git project with spaces, unrelated to the source checkout. Redirect HOME, USERPROFILE, XDG paths, APPDATA, LOCALAPPDATA, GH_CONFIG_DIR, CLAUDE_CONFIG_DIR, PI_CODING_AGENT_DIR, HERMES_HOME and npm cache. On Windows verify the actual known folders too. Assert each CLI resolves into the scratch tree before writes. Start once, then snapshot initialized profiles. Include a sentinel unrelated skill, package and external directory with known contents. A fresh profile must initially have zero tiltrank commands.
2. Extract the documented command lines from the candidate Markdown. Compare each to a reviewed argv list before launching via subprocess, shell disabled. Run shell examples separately under their labeled shell. Handle interactive confirmation through a PTY only after matching reviewed source, scope and prompt. Abort on unexpected requests or a scan refusal. Apply no blanket trust flags. Keep all other routes absent. Use a second fresh profile for each try-once route.
3. Install, verify, run the scorer, repeat the same install and verify again. If a CLI reports “already installed”, require the documented status, identical source bytes and exactly one registration. A changed package, second registration, generic nonzero exit or partial install fails. Snapshot after each step. Compare semantic settings and lock entries, allowing only identified bookkeeping such as last-checked timestamps. Re-run once with warm caches. Compare all unrelated sentinel hashes and configuration, including agent directories outside the target.
4. Verify the **loaded** skill path and required file inventory against a manifest derived from the trusted source SHA. No link or search path may resolve into the test checkout. Compare SHA-256 of `SKILL.md` and `scripts/rubric.py` separately. For gh compare the body and original frontmatter fields separately, allowing only documented tracking metadata. For Hermes require every referenced runtime file, check origin, content hash and scanner record. Do not demand copies of unrelated fixtures. Hash every other executable the host actually loads.
5. In the consumer directory run the installed `scripts/rubric.py` with `docs/demo/payload.json` supplied through stdin. Compare exit zero, three ranked, one excluded, first label Signed cookies and excluded Managed auth SaaS against the frozen fixture. Retain a negative case using an invalid score such as 87 and require rejection. Confirm user records stay within the scratch workspace. Keep menu interaction and model adherence as distinct claims. A human or UI automation must exercise the prompt and cancellation on each interactive surface before claiming menu behavior.
6. Remove by the matching mechanism, restart and check for zero registrations and zero active package entries. Inspect remaining caches and lockfiles separately. Remove only owned content and compare all pre-existing settings and sentinels. Reinstall once from clean state to expose stale caches. Test a conflicting copy in a second profile and require visible diagnostics or a halted migration. Never erase that copy to get a green result.

## Route-specific assertions

| Job | Execute and verify | Removal and trial |
|---|---|---|
| Pi Git package | Run the exact README block. Require one matching `pi list` entry. Use the existing `PI_PROBE` with offline RPC `get_commands` and `/tiltrank-probe`, loading **only** the installed package and the test probe. Assert exactly one `skill:tiltrank` from its skills tree, one `panel`, one active `tiltrank` tool with `questions` and `timeoutMs` from `extensions/tiltrank.ts`. Reject discovery errors, test factories or duplicate paths. Never prelink a skill. | `pi remove` with the original full source. In a second profile `pi -e` must register all three, leave settings unchanged and disappear on restart. A documented download cache is allowed. |
| Claude marketplace | Run both shell steps in the guide. Require an enabled user plugin in `claude plugin list` and one skill in `claude plugin details tiltrank@tiltrank`. Inspect the actual installed source. Require `/tiltrank:tiltrank` in interactive discovery on fresh start. Inventory alone earns inventory credit. | Uninstall exact ID and remove only the test-owned marketplace. For `claude --plugin-dir .` use a reviewed copy, assert session-only discovery, then launch outside it. |
| Hermes Hub | Inspect and install the exact subdirectory. Check `hermes skills list --source hub`, Hub lock, active `skill_view` path, availability of `clarify` and the referenced scorer. Fail a blocked scan or shadowing. | Uninstall by skill name. For trial use a new HERMES_HOME and `-s` after installation. Check the original profile stayed unchanged. |
| gh preview | Exercise the guide, inspect `gh skill list --agent claude-code --scope project --json skillName,path,scope,version,sourceURL,pinned`. Assert the actual resolved release. Separately test `--pin` at the candidate SHA. | Dispose of the verified test project copy using the test runner within its scratch directory. No invented gh uninstall. |
| Vercel skills | Run the pinned project copy route, inspect `skills-lock.json` source, mode and hash, list only Claude. Check no other agent directories gained this skill. | Remove by project and agent and check unrelated lock entries. A retained global legacy claim needs its own isolated install/repeat/remove job against its exact version and target set. |

## Evidence and publication

Each job uploads a redacted JSON record and selected logs even on failure. Record run URL and ID, event, UTC time, OS, CLI versions and distribution hashes, target ref and resolved SHAs, exact argv, scope, outcome, exit status, source and loaded file hashes, registration counts, scorer assertions, before/after semantic diffs, removal and sentinel results. Never upload full homes, user data or auth files. Preserve a signed manifest of artifact hashes with the release.

The aggregate job compares actual jobs against an explicit expected matrix. Fail on skipped, cancelled, timed-out, missing, mismatched, stale or duplicate receipts. Include negative tests for a missing scorer, an extra Pi factory, a stale source, an altered sentinel and a placebo CLI returning zero. Only after validating all artifacts may the job emit a summary keyed by `pi`, `claude`, `hermes` with boolean `install`, `repeat`, `discover`, `score`, `remove` and `preserve`, plus the evidence URL, source SHA and matrix. The judge's receipt check is a coverage indicator. Never accept hand-authored booleans for publication.

Replace the pending line with “Install, repeat and removal passed on the tested platforms and tool versions for commit … on … UTC.” Link that sentence to the matching run. State scope for each optional route. Do not transfer a pass to the retired global command or claim model quality from these jobs. Restore pending status for any changed, untested route.
