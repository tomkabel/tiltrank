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
