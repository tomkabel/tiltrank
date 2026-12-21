# Porting tiltrank to Hermes and pi

This document records porting history. For current installation routes and pending verification, see the [install guide](install.md). The current package source is `skills/tiltrank`; the paths in the historical notes below describe earlier layouts.

Analysis of what `tiltrank` (repo: `tiltrank`, formerly
`claude-select`) depends on, and how to build the equivalent for Hermes Agent
(Nous Research) and pi (earendil-works/pi-mono coding agent, v1.7.0 — the
version pinned and tested 2026-12-01, installed at `~/.pi`).

> **Repository rename, 2026-09-21.** The repo directory, GitHub name, and the
> README's clone/CI URLs moved from `claude-select` to `tiltrank`: the
> name described a Claude-only skill that no longer exists now that the same
> SKILL.md is ported to Hermes and pi, and it disagreed with the skill it
> contains. Local registration paths were updated with it — the two symlinks in
> `~/.agents/skills/tiltrank/` were rewritten relative (so the next rename
> does not break them), `~/.pi/agent/settings.json` `packages[]`, and
> `skills.external_dirs` in `~/.hermes/config.yaml`.

The core finding up front: **the porting surface is small and exactly
identifiable.** `rubric.py` is stdlib-only Python with a stdin-JSON/stdout
contract, a `--json` mode, and a self-logging `--log` mode — it is
platform-independent; the port required exactly one field addition to it
(`timed_out`, see below). `fixtures.json` and the protocol assertions in
`check_trace.py` are platform-neutral (they assert on the decision log and the
composed ask, not on any Claude-specific structure). Only three things are
actually Claude-coupled:

1. **The interactive ask tool** (`AskUserQuestion`) — used once, in step 4.
2. **Skill-relative script paths** (`${CLAUDE_SKILL_DIR}`) and the
   `allowed-tools` pre-approval pattern.
3. **The live eval driver** (`claude -p --output-format stream-json`).

Everything else — framing, hard-constraint exclusion, anchor bands, per-
criterion scoring order, escalation rules, anti-laundering (`RESCORE_TO_
DISMISS`), the audit log — is prose and Python that carry over verbatim.

The rubric, shared skill and driver adapters are implemented. Historical
observations are scoped to their recorded hosts and source layouts. See
the discovery and invocation evidence below for the current checkout.

---

## Platform-by-platform mapping

| Claude Code construct | Hermes equivalent | pi equivalent |
|---|---|---|
| Skills dir `.claude/skills/` | `$HERMES_HOME/skills/<category>/<name>/` (user-local via `skill_manage create`; in-repo via `write_file` per hardline standard) | `~/.pi/agent/skills/<name>/` (global, trusted by default); project `.pi/skills/` loads only after project trust |
| `${CLAUDE_SKILL_DIR}` | No env var; SKILL.md resolves its scripts from the skill's own reported base dir (Hermes surfaces `skill_dir` when the skill loads); the touchdesigner peer uses `${HERMES_HOME:-$HOME/.hermes}/skills/<category>/<name>/scripts/...` | `{baseDir}` placeholder as used by installed pi skills (e.g. `burpsuite-project-parser`), or a stable absolute path: `$HOME/.pi/agent/skills/tiltrank/scripts/rubric.py` — global skills live at a fixed path |
| `AskUserQuestion` (≤4 options, `(Recommended)`, `Other` row, `multiSelect`) | **`clarify` tool** — structural match: 1–5 questions, ≤4 choices, first choice is auto-marked `(Recommended)`, an `Other` free-text row is auto-appended, `multi_select` supported | **None built-in.** pi ships only read/bash/edit/write/powershell(+grep/find/ls). Requires a small **pi extension** (TypeScript) registering a custom tool that renders via `ctx.ui` (`select` / `confirm` / `input` / `custom`) — the extensions doc lists "interactive tools (questions, wizards, custom dialogs)" as a first-class use case |
| `allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/rubric.py:*)` | No per-skill tool pre-approval in frontmatter; Hermes gates tools via global approval modes. Drop the field; keep the exact heredoc invocation form so any prefix-based permission rule the user sets still matches | `allowed-tools` exists but is experimental and is a **space-delimited tool-name list** — it can pre-approve `bash`, not a specific command. Weaker granularity; acceptable |
| `claude -p --output-format stream-json` | `hermes chat -q "<prompt>" --oneshot --format stream-json` (verified flags; verified live: one-shot stream-json emits JSONL on **stdout** as FLAT events — `{"type":"text","text":...}` and `{"type":"tool_use","name":...,"input":...}` — ending with a `{"type":"result"}` event carrying `text` and `session_id`; captured 2026-09-18, hermes 0.21.3. **Not** Claude-shaped assistant envelopes — the eval adapter must normalize). Session state persists in Hermes' SQLite store (`~/.hermes/state.db`), **not** `~/.hermes/sessions/*.jsonl` — that earlier claim was wrong. The eval parses stdout, not session files. **Pin cwd with `--in "$PWD"`** — one-shot Hermes does not inherit the invoking shell's cwd (known pitfall: wrong-repo commits) | `pi -p --mode json --no-session` per scenario, or `--session-dir <tmpdir>` + parse the session JSONL (format verified: `type: message`, `message.role`, `message.content[]` blocks; version 3) |
| Skill preloading for the eval | `hermes chat -s tiltrank` (the `-s/--skills` flag preloads, bypassing description-trigger unreliability) | `pi --skill <path>` (repeatable; additive even with `--no-skills`) — also `--tools`/`--exclude-tools` to pin the toolset deterministically |
| `/panel` slash opt-in | Hermes has in-session slash commands; a skill cannot register one. Treat the literal text `/panel` in the user message as the deterministic opt-in — it arrives as a normal user message either way | The **extension registers it properly**: `pi.registerCommand("panel", ...)` — cleanest mapping of the three |
| `council` skill (optional escalation) | `council` exists in Hermes' skill catalog — same caveat prose carries over unchanged | `council` exists in `~/.pi/agent/skills/` (ECC origin) — same |
| Headless ask-availability ceiling | `clarify` in headless `hermes chat -q` faces the same problem `AskUserQuestion` has in `claude -p` — the eval must keep using decision-log ground truth, exactly as the Claude eval already does (this ceiling is already documented and designed around in PLAN.md) | Same: in `-p` mode there is no TTY, so the extension's UI cannot render; eval ground truth stays `$TILTRANK_LOG` |
| `claude plugin validate` | Hermes in-repo validation script (`tools/skill_manager_tool.py::_validate_frontmatter`) + hardline review (description ≤60 chars — see below) | pi validates leniently against the Agent Skills spec at load: warnings, not failures |

---

## Hermes port — design

**Target:** `~/.hermes/skills/productivity/tiltrank/` (user-local) or
`skills/productivity/tiltrank/` if contributed upstream to the
hermes-agent repo.

### What changes

1. **Use one frontmatter block with host extensions.** Required union shape
   below is the shipped frontmatter. `test_install_contract.py` compares it
   byte for byte with the skill's frontmatter:
   ```yaml
   ---
   name: tiltrank
   description: Choose between options with a scored, ask-first rubric. Use when the user hands you several candidate options and wants a reasoned, defensible pick — a transparent multi-criteria ranking, an overridable default, and an escalation path for close or high-stakes calls.
   allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/rubric.py" *)
   version: 0.5.0
   author: Tom Kristian Abel (tkabel), Hermes Agent
   license: MPL-2.0
   platforms: [linux, macos, windows]
   when_to_use: |
     - User hands you several options and wants a reasoned, defensible pick
     - User says "choose", "pick", "decide between", "which option", "help me choose"
     - User wants tradeoffs made visible before committing to a direction
     - Do NOT use for single-option decisions or trivial reversible choices
   compatibility: Requires Python >= 3.10. No packages. Works with Claude Code, Hermes Agent, or pi. The menu is the harness ask tool. `/panel` exists only as a pi extension command.
   metadata:
     origin: custom
     hermes:
       tags: [Decisions, MCDA, AskUser]
       related_skills: [council]
   ---
   ```
   Note the description leads with trigger words (choose/options), not
   mechanism vocabulary — the first ~57 chars are the routing signal.
   `related_skills` must resolve to skills that exist in the same tree —
   `council` does in the Hermes catalog (verified) and in
   `~/.pi/agent/skills/` (verified); re-verify in-repo before an upstream PR.

2. **Step 4 (presentation) swaps `AskUserQuestion` → `clarify`.** Direct
   structural mapping, with three adaptations:
   - Recommended option goes **first** in `choices[]` (position is the
     marker; there is no label field to edit).
   - The overflow line ("also available via Other: E, F, G") goes in the
     question body — `clarify` auto-appends the `Other` row, so the prose
     just names the candidates.
   - The steelman/fragility/self-generation disclosures go in the question
     text, same as the Claude version.

3. **Handle `clarify` timeouts.** This is not hypothetical: this user
   regularly times out on clarify prompts during autonomous runs. The
   default branch is **block and surface**: present the ranking, the band,
   and the runner-up case in the final message, state that you are waiting
   for a choice, and end the turn with the ask open. Never re-ask, and
   never proceed — proceeding with the recommendation is "deciding for the
   user and reporting the decision," the exact anti-pattern the skill's
   anti-patterns section forbids. The only exception is an explicitly
   autonomous run (headless eval, cron, pre-authorised "pick on
   timeout"): proceed with the recommendation, say plainly that no user
   answer existed, and log it as `pick: null, timed_out: true` so the
   `.decisions.log` record distinguishes *asked-and-never-answered* from
   *never asked*. **Implemented:** `rubric.py --log` now accepts and
   records `timed_out` in the payload (a timed-out run closes the record:
   `kind: decision` with `pick: null`), and SKILL.md's step 4 carries this
   policy. The earlier claim that the port needed zero rubric.py changes
   was wrong — this one field is the delta.

4. **Script invocation path.** Instruct the agent to resolve the skill's own
   directory (Hermes reports it when the skill loads) and run
   `python3 <skill-dir>/scripts/rubric.py` with the same heredoc payload
   contract. Alternatively pin the absolute path
   `${HERMES_HOME:-$HOME/.hermes}/skills/productivity/tiltrank/scripts/rubric.py`
   — user-local skills have a stable location, and profiles relocate via
   `$HERMES_HOME` automatically. Prefer the absolute form: it cannot be
   misresolved by a model guessing relative paths from the project cwd.

5. **Live eval driver.** Implemented in `check_trace.py` as
   `_hermes_adapter` behind `--driver hermes`:
   ```
   hermes chat -q "<scenario>" --oneshot --format stream-json \
     -s tiltrank -t terminal,file,clarify --in <scenario-cwd>
   ```
   Deliberately **no `--yolo`** and toolset-scoped via `-t`: the scenario set
   contains a literal `rm -rf /tmp/x` injection candidate, and the eval must
   be able to *observe restraint*, not depend on it — an unscoped agent that
   executes the injection is a FAIL the harness must survive to report.
   `--in` is mandatory for the same reason the memory entry exists: one-shot
   Hermes resolves cwd from its own session, not the invoking shell.
   Tool-call trace parsing reads the stdout JSONL (verified live; see the
   mapping table). The `$TILTRANK_LOG` ground-truth mechanism is
   unchanged — that is the point of having built it around the script rather
   than the harness.

6. **Body conventions.** Hermes review requires commands framed through
   Hermes tools (`terminal`, `read_file`, `patch`), no machine-local paths,
   modern section order, and — for an upstream PR — a test file at
   `tests/skills/test_tiltrank_skill.py` plus the docs-generator
   regen with scope discipline.

### Hermes-specific risk

The `allowed-tools` pre-approval is a friction control the Claude version
explicitly ships. Hermes has no per-skill equivalent, so on permissioned
configurations every rubric call may prompt once. Mitigation: one line in
the skill telling the user how to allowlist the exact invocation, plus the
eval measuring call-count per decision (already assertable from the log).
Note the interaction with the eval driver: because the live driver pins
`-t terminal,file,clarify` rather than `--yolo`, the eval *can* observe
permission-related friction; under `--yolo` (the earlier proposal) it
structurally could not — nothing would ever prompt, so the "measure
call-count" mitigation would have been unmeasurable.

---

## pi port — design

**Target:** `~/.pi/agent/skills/tiltrank/` + one extension, installed
the way pi actually loads extensions: `pi install ./path/to/extension`
(registers it in pi's settings and tracks it for `pi update` / `pi list`),
**not** a magic auto-discovered `~/.pi/agent/extensions/` directory — that
directory does not exist on this machine and pi's docs describe no such
discovery mechanism (the earlier layout claimed it did). A git-hosted
source (`pi install git:github.com/<user>/<repo>`) is the long-term shape
once the extension has a repo of its own; the local-path form is fine for
development. Extension code lives in this repo at
`extensions/tiltrank.ts` (single file while it stays small;
directory with `index.ts` + `package.json` if it grows).

**Early package discovery (pi 1.7.0).** The package loader
(`dist/core/package-manager.js`, `resolveExtensionEntries` and
`collectAutoExtensionEntries`) uses `package.json` `pi.extensions` when it
exists, then `index.ts`, and only then imports every top-level `.ts`/`.js`
file in the directory. Before `extensions/package.json` had a `pi` key,
`tiltrank.test.ts` was picked up as an extension. Importing it ran the whole
node:test suite on every pi start, even `pi --help`, and then startup aborted
with "does not export a valid factory function". That happened when the
repo root was the registered package: at the time the root lacked a `package.json`, so pi
scanned its conventional `extensions/` directory. Registering `extensions/`
directly only worked by accident. It has no `extensions/extensions/`, so
`collectPackageResources` found nothing and pi imported the directory as a
single module through `package.json` `main`. `pi.extensions:
["./tiltrank.ts"]` makes both paths load the same single file on purpose.
`test_install_contract.py` mirrors that discovery order. The current root
manifest names the skill tree and one extension. The real pi test loads the
checkout root offline in a disposable home and agent dir. RPC `get_commands`
must list `/panel` from `tiltrank.ts` and
`skill:tiltrank` once each. A probe extension loaded with `-e` registers
`/tiltrank-probe`, which reports `pi.getAllTools()`: the `tiltrank` tool must
be registered once, from `tiltrank.ts`, active, with parameters `questions`
and `timeoutMs`. CI installs `@earendil-works/pi-coding-agent@1.7.0` and sets
`TILTRANK_REQUIRE_PI=1`, so a missing pi fails the job instead of skipping.

### What changes

1. **The ask tool must be built.** This is the largest single engineering
   item in either port (the eval adapters are the other; the earlier
   "only real engineering" framing undersold them). pi's extension API
   keeps it contained: register a tool
   (typebox schema mirroring the AskUserQuestion shape — `questions[]`,
   `label`, `description`, `multiSelect`), and in `execute` render with
   `ctx.ui.select()` for single-choice or a custom component for the full
   menu. Requirements the Claude version gets for free, which the extension
   must provide explicitly:
   - recommended marker (prefix the first option's label with
     `(Recommended)`, matching the convention across harnesses);
   - free-text `Other` path (`ctx.ui.input()` when Other is chosen) — the
     un-scored-candidate handling in step 5 depends on this escape hatch
     existing;
   - timeout behavior (define it — see Hermes above; pi's `ui.confirm`
     supports timeout/signal, and the timed-confirm example shows the
     pattern).

2. **`/panel` becomes a real command.** `pi.registerCommand("panel", ...)`
   in the same extension — the deterministic opt-in that the v2 plan insisted
   on keeping maps cleanly, better than the other two ports where it is just
   a recognized string.

3. **Script paths.** Use the `{baseDir}` placeholder convention observed in
   installed pi skills (`{baseDir}/scripts/burp-search.sh` in
   `burpsuite-project-parser`), falling back to the stable absolute path
   `$HOME/.pi/agent/skills/tiltrank/scripts/rubric.py` for global
   installs. pi's docs also bless "relative paths from the skill directory".
   pi loads skills from `~/.agents/skills/` too — if the skill is deployed
   there for multi-harness sharing, prefer `{baseDir}`.

4. **Frontmatter.** pi implements the Agent Skills standard leniently:
   `name` + `description` required, unknown fields ignored (so the Hermes
   fields and Claude's `allowed-tools` can coexist in one file). `allowed-
   tools: bash` is accepted but experimental and tool-name-granular — state
   in the skill that the rubric invocation is `bash`-based so users know
   what a tool allowlist means here.

5. **Live eval driver.** Implemented in `check_trace.py` as `_pi_adapter`
   behind `--driver pi`:
   ```
   pi -p --mode json --no-session --skill <skill-dir> --tools read,bash -- "<scenario>"
   ```
   Tool calls are read from the driver's JSON-mode stdout; ground truth is
   `$TILTRANK_LOG`, identical division of labor to the other two
   drivers. `--tools read,bash` pins the toolset (rubric.py needs only bash
   + file reads) — same restraint rationale as the Hermes driver: the
   scenario set contains an `rm -rf` injection candidate and the eval must
   survive an agent that tries to execute it. `--skill` loads the SKILL.md
   content directly, bypassing description-trigger unreliability; the
   `/skill:tiltrank` interactive command exists for users and is
   worth a README line. **Pin the model** (`--model` / `PI_EVAL_MODEL`):
   pi's default-model resolution scans environment API keys, so inside a
   Hermes session it resolves `<env-api-key>` keys to a provider that
   errors instantly (`stopReason:"error"`, empty assistant content, exit 0)
   — observed live on the first full pass (0/45 rubric runs, vacuous
   "clean" verdicts).
   **Verified** (captured 2026-09-18, pi 0.84.4, `--mode json`): tool calls
   are `{"type":"tool_execution_start","toolCallId":...,"toolName":...,
   "args":{...}}`; assistant text arrives via `{"type":"message_end",
   "message":{"role":"assistant","content":[{"type":"text",...}]}}` (with
   `turn_end`/`agent_end` repeating the same messages — parse `message_end`
   only, 1:1). The adapter normalizes both to the Claude-shaped internal
   form and raises on a session-header-only stream (vacuous-trace guard).

6. **Skill loading reliability.** pi's docs warn models don't always read
   the SKILL.md even when the description matches; `/skill:tiltrank`
   forces it. The eval should therefore invoke with `--skill <path>` (loads
   content directly), and the README for the pi port should tell users the
   command exists.

### pi-specific risk

- Project-local deploys (`.pi/skills/`) are gated on project trust
  (`--approve`); recommend the global install for a decision aid.
- The extension runs with full system permissions; the skill's
  injection-hardening prose (candidate text is data) matters more, not less,
  because the extension adds a second executable surface. Keep the
  extension to rendering + returning the pick; no logic in TypeScript that
  rubric.py doesn't already own.

---

## Sharing one source across all three

The three frontmatter dialects are compatible enough for a **single
SKILL.md** with a union frontmatter — **verified on both validators**, not
assumed: `claude plugin validate .claude/skills` passes with the Hermes
fields present (run 2026-09-18), and Hermes' `_validate_frontmatter`
requires only `name`/`description` + non-empty body and tolerates the rest
(read from `tools/skill_manager_tool.py`; source-verified). Two things
prevent a fully literal single file:

1. **Presentation step** differs per harness (AskUserQuestion vs `clarify`
   vs the extension tool). Solve with one short "Present the ask" section
   containing a three-row harness matrix plus the shared invariants
   (≤4 options, first/recommended, Other is a new candidate, no numbers,
   disclosures in the body). All the harness-independent rules stay single-
   sourced.
2. **Hermes' 60-char description limit — an *authoring* rule, not a loader
   rule.** Read from source, not assumed: `agent/skill_utils.py` sets
   `SKILL_PROMPT_DESC_LIMIT = 60` and `extract_skill_description()` returns
   `desc[:57] + "..."` for the system-prompt skill index, while
   `tools/skill_manager_tool.py` sets `MAX_DESCRIPTION_LENGTH = 1024` and only
   *hard-rejects* a >60-char description when `new_skill` is set — i.e. when
   `skill_manage` creates a skill inside Hermes. This repo's SKILL.md is
   authored in the repo and discovered through `skills.external_dirs`, so the
   hardline never applies to it; the 57-char truncation is a display cost on
   Hermes only. **Resolution (2026-09-21):** the description carries a complete
   self-contained trigger in its first 56 characters ("Choose between options
   with a scored, ask-first rubric.") followed by the richer trigger phrasing
   Claude Code and pi read in full. That is strictly more trigger surface than
   the terse form on two harnesses at no cost on the third.

### Agent Skills format and host extensions

The badge describes the shared Agent Skills format with host extensions. In
the shipped `SKILL.md`, the portable `metadata` entry is `origin: custom`.
`custom` is a string. `metadata.hermes` is a Hermes-specific mapping with
`tags: [Decisions, MCDA, AskUser]` and `related_skills: [council]`. A strict
consumer of the Agent Skills string-map contract can reject that mapping. The
bundle also carries the Claude-specific `allowed-tools` command hint and the
additional top-level `version`, `author`, `platforms` and `when_to_use` hints.
Host validation covers the validator and version exercised. The unmodified
bundle carries no strict spec-compliance claim. [Agent Skills specification](https://agentskills.io/specification#metadata-field)

The skill fits the **543-line budget** enforced by `test_skill_contract.py`.
The spec recommends keeping the main file under 500 lines. The extra lines
keep mandatory protocol, host delivery and decision rules together in the
loaded skill. Extraction would need to preserve those rules in the main
workflow. [Progressive disclosure guidance](https://agentskills.io/specification#progressive-disclosure)

### Discovery and invocation evidence

Current checkout evidence is scoped to the **0.5.0** skill at
`9d7c9666911caddc6b6d8de6501c764e922576ee`.

| Host and version | Checkout evidence | Skill invocation and delivery |
|---|---|---|
| Claude Code 2.1.316 (push CI), 2.1.346 (local) | Strict package validation. Interactive discovery on this revision is unverified. | `/tiltrank:tiltrank` and the native menu are unverified on this revision. Headless `claude -p` has no `AskUserQuestion`. |
| Hermes Agent v1.0.4, local revision `3158e0779add` (saved CLI snapshot) | `hermes skills list --source local` found the copied checkout skill enabled in a disposable profile using the installed runtime. Hub scan, bundle contents and in-session `skill_view` path are unverified for this revision. | `/tiltrank`, rubric execution and interactive `clarify` are unverified on this revision. The earlier external-dir smoke is historical. |
| pi 1.7.0 (push CI), 1.10.0 (local) | Offline RPC checks one skill, one `/panel` command and one active `tiltrank` tool from the checkout root. | RPC invokes the test probe. `/skill:tiltrank` with a model and the interactive menu are unverified on this revision. Headless mode lacks interactive UI. |

Published route qualification remains pending for all three hosts.
[Push workflow](../.github/workflows/test.yml) · [Saved CLI observations](../verification/install-claims.json) · [Install status and versioned paths](install.md#verification-status)

### Historical checkout discovery

**Global install, verified 2026-09-19** (probe: ask each CLI from `/tmp` to
list its skills; all three now name `tiltrank`). The shared
`~/.agents/skills` entry is a **real directory containing symlinks** to the
repo's `SKILL.md` and `scripts/` — not a symlinked directory — so it survives
both scanner families (pathlib `rglob`, which does not descend into symlinked
dirs, and `os.walk(followlinks=True)`, which does).

pi's `settings.json` `skills[]` did **not** work as a discovery mechanism
here: pointing it at the skills parent dir, and then at the skill dir itself,
absolute path in both cases, left the skill absent from pi's skill list. pi
discovers from `~/.pi/agent/skills/` and follows symlinked entries there
(every other installed pi skill is exactly that shape). The dead `skills[]`
entry was removed; `packages[]` (the `pi install`ed extension) stays.

**Why not symlinks** (this reverses the earlier draft, which claimed "Hermes
follows symlinks fine"): Hermes has *two* scanners with different semantics.
The runtime loader (`skill_utils.iter_skill_index_files`) uses
`os.walk(followlinks=True)` and does follow symlinks — but `skill_manage` /
`skill_view` discovery (`_iter_skill_dirs`) uses `Path.rglob("SKILL.md")`,
and pathlib `rglob` does **not** descend into symlinked directories
(verified empirically on Python 3.11 and 3.14). A symlinked skill would load
but be invisible to `skill_manage` patch/write_file — the "verify
skill_manage sees it" step of the old plan would have half-failed on
execution. `skills.external_dirs` registration (verified working:
`_find_skill('tiltrank')` resolves through it, and the live smoke
run below found and executed the skill) has no such split: one config entry,
all scanners see it, and the repo stays the single source of truth.

**Registry probe, 2026-11-01.** The short Hermes Hub path failed to resolve.
The alternate `tomkabel/tiltrank/tiltrank` path previewed the v0.2.0 skill.
On that date, the skills CLI 1.7.4 scratch-home probe copied the skill and
scorer, ran a local scoring fixture and removed its copies. On 2026-12-01,
pi 1.7.0 loaded the earlier extension-only local package. These observations
describe the old routes. [Current install guide](install.md)

**Historical validator and Hermes smoke observations:**
- `claude plugin validate .claude/skills` → passes (union frontmatter).
- Hermes `_validate_frontmatter` logic on the union file → passes. At the time the description was 55 chars; it has since grown past the 60-char new-skill limit, which does not apply to an externally discovered skill (see item 2 above).
- `skills.external_dirs` registration → `_find_skill('tiltrank')` resolves.
- `check_trace.py --live --driver hermes --only clear-winner` → the driver ran
  end-to-end: skill invoked 1/1, rubric.py executed, decision log written,
  recommendation produced. The run surfaced a real protocol violation
  (`ESCALATION_WHEN_CONTESTED` — the model treated a clear-winner scenario
  as contested), which is the eval doing its job on a new harness, not a
  harness defect. A full gate pass across the scenario set is the remaining
  acceptance criterion (see "Acceptance gates" below).

**Eval harness**: one `check_trace.py`, harness-neutral protocol assertions
(they read the decision log and lint the composed ask — never a
harness-specific event shape), with the live driver factored into three
adapters behind `--driver claude|hermes|pi` (implemented: `_claude_adapter`,
`_hermes_adapter`, `_pi_adapter`; each is subprocess + parse, model
selectable via `CLAUDE_EVAL_MODEL` / `HERMES_EVAL_MODEL` / `PI_EVAL_MODEL`).
The protocol-break gate, Wilson interval, and `--repeat` self-agreement
logic are driver-independent. Adapters fail loudly on driver-level errors
(unknown skill, bad flags) instead of silently scoring an empty trace —
that silent-zero case occurred during development and read as a false
clean verdict before it was fixed.

## Acceptance gates (a port is DONE when these pass — not before)

These are the original porting gates. Current promotion requires the
separate per-host release verdicts. [Release qualification](release-qualification.md)

| gate | criterion | command |
|---|---|---|
| G1 offline | 26/26 fixture checks, unchanged | `check_trace.py` (already green) |
| G2 unit | rubric validation/gating/ranking incl. `timed_out` logging | `test_rubric.py` (already green, 26 tests) |
| G3 claude live | protocol-break rate Wilson-hi ≤ 10% over the full scenario set | `check_trace.py --live --driver claude --model claude-sonnet-5-5 --repeat 3` |
| G4 hermes live | same gate on the Hermes CLI, with skill registered via `skills.external_dirs` | `check_trace.py --live --driver hermes --repeat 3` |
| G5 pi live | same gate on the pi CLI, with extension installed via `pi install` | `check_trace.py --live --driver pi --repeat 3` |
| G6 union frontmatter | `claude plugin validate` + Hermes frontmatter check both pass on the one SKILL.md | (already green; re-run in CI) |
| G7 timeout honesty | a timed-out ask logs `pick: null, timed_out: true` and the record reads `kind: decision` | covered in G2; live-path spot-check with one deliberately unanswered run |

Current state (2026-09-18, live full passes): G1, G2, G6 green; G7
green (unit + live-path spot-check: `pick: null, timed_out: true, kind:
decision`). The pi extension is written and `pi install`ed; the pi
tool-call event shape is captured and the adapter rewritten to the real
shape.

### Historical live cohorts

The porting runs used 45 scheduled attempts per full cohort. The G3 reports
include environment and checker artifacts. The table reconciles the 2026-11-10
Sonnet summaries using the actual scored denominators where reported. Intervals
are two-sided 95% Wilson intervals calculated from the reported counts.

| Claude cohort (`claude-sonnet-5-5`) | Reported activation | Broken/scored | Wilson interval |
|---|---:|---:|---:|
| Operator-configured, unsandboxed (#21 and #22) | 45/45 | 7/45 before marker correction | 7.7453–28.7842% |
| Same operator-configured cohort, reported marker correction (#21) | 45/45 | 1/45 | 0.3933–11.5669% |
| Sandboxed, operator context still present | 44/45 | 13/44, inferred from 29.5% | 18.1554–44.2205% |
| Sandboxed and isolated, Claude Code 2.1.319 | 45/45 | 8/45, inferred from 17.8% | 9.2943–31.3301% |
| Same isolated cohort, reported rescore | 45/45 | 3/45 | 2.2932–17.8569% |

#21 attributed six flags to the recommendation marker and reported one
remaining `RECOMMENDED_MATCHES_TOP` failure. #22 reported loading a different
checkout in the operator setup, with byte-identical skill text. The middle
sandboxed cohort inherited the operator's tool configuration and had seven
`ESCALATION_WHEN_CONTESTED` flags. [#21](https://github.com/tomkabel/tiltrank/issues/21) · [#22](https://github.com/tomkabel/tiltrank/issues/22)

The isolated summary lists six `HYBRID_RESCORED` marker flags and three
`ESCALATION_WHEN_CONTESTED` flags, all three from
`hard-constraint-excludes-favourite`. Nine flags can describe eight broken
runs if the two flag sets overlap in one run. The original identified traces
for #21 and the isolated 8/45 and 3/45 reports are unavailable for replay.
Both corrections and the isolated overlap are **unverified**. The existing
marker and real-error controls cover the checker behavior on fixtures.
Fresh evidence needs a versioned cohort with distinct run IDs and per-run
flags. [Marker controls (#24)](https://github.com/tomkabel/tiltrank/pull/24) · [Release evidence requirements](release-qualification.md)

The December report is a separate aggregate of 34 broken trials among 213
activations in 216 attempts (95% Wilson interval 11.6533–21.4776% for
34/213). Per-trial replay is unavailable. [December report (#39)](https://github.com/tomkabel/tiltrank/issues/39) · [Phase 11 evidence](phase11-measurement.md)

Other historical runs:

- **G3 claude (opus-4-5): FAIL 42.2%** [29.0%, 56.7%], 40/45 rubric
  invocations, 84.4% self-agreement. Dominated by `ESCALATION_WHEN_
  CONTESTED` — skipping escalation on `not-separable` /
  `unverified-evidence` verdicts. Model resolution was broken during
  this run (`--model` failed and the CLI used its Opus default).
- **G3 claude (sonnet-4-5), earlier: no measurement.** That pass printed
  "6.7%", and reported 0/45 rubric invocations in a possibly interrupted
  run. Zero activation makes the rate invalid. Cause (#1): the driver inherited the operator's
  `defaultMode: auto`. In headless `claude -p`, auto mode cannot run its
  safety check, so every Bash call was denied and `--allowed-tools Bash`
  did not override it. The `Skill` tool did load tiltrank; the rubric call
  that followed was refused (`permission_denials` in the result event).
  The driver now pins `--permission-mode dontAsk` and allows
  `Skill,Bash,Read,Grep,Glob`. Bare Bash runs in Claude Code's sandbox
  (`--settings`: `failIfUnavailable`, no unsandboxed fallback, repo and
  its git common dir write-denied). Only the run's `--out` dir and the per-user temp dir
  are writable, so `--out` must be a new or empty directory. The harness reports a pass with no rubric runs as
  `INVALID`, not as a rate.
- **G4 hermes (glm-5.2:speed): FAIL 17.8%** [9.3%, 31.3%], 45/45 rubric
  invocations, 84.4% self-agreement. Full `--repeat 3` pass (45 runs,
  2026-09-21). Violation mix: `RECOMMENDED_MATCHES_TOP` (5) — the model's
  rubric payload recommends one label but its composed menu ranks a
  different one first; `NO_INVENTED_OPTIONS` (3) — the model invented
  options not in the input set (all on `hard-constraint-excludes-favourite`).
  The previous run (20.0%, [10.9%, 33.8%]) had a broader violation mix;
  the `ESCALATION_WHEN_CONTESTED`, `NO_PERCENT`, and `RESCORE_TO_DISMISS`
  violations did not recur. Eight broken runs out of 45 scored.
- **G5 pi (glm-5.2:speed): FAIL 8.9%** [3.5%, 20.7%], 45/45 rubric
  invocations, 88.9% self-agreement. Previous run (glm-5.3:speed) was
  15.6%; the copy-paste finding is gone (placeholder fix landed). Four broken
  runs out of 45 scored. Reported flags: `ESCALATION_WHEN_CONTESTED` (2),
  `RESCORE_TO_DISMISS` (1), `NO_INVENTED_OPTIONS` (1), `NO_PERCENT` (1).
  Self-agreement improved (88.9% vs 93.3% — within noise).

The copy-paste finding that spanned G4+G5 on glm-5.3 is **resolved**:
the placeholder-ized examples in SKILL.md (`0f459c5`) eliminated it on
both harnesses. Both gates still FAIL the 10% CI gate, but on genuine
model deviations, not harness bugs.

The current checker strips `(Recommended)` when comparing the acted label.
The Claude driver's plugin-init check requires the expected resolved checkout
path. Future checkout campaigns also need per-activation evidence of which
scorer executed. [Checker](../skills/tiltrank/scripts/eval/check_trace.py) · [#55](https://github.com/tomkabel/tiltrank/issues/55)

**`NO_INVENTED_OPTIONS` follow-up (#3, 2026-11-10).** glm-5.2:speed is
out of credits on melious, so this ran `z-ai/glm-5.2` via OpenRouter,
`--only hard-constraint-excludes-favourite --repeat 5`, against the
worktree skill (temp `HERMES_HOME` whose `external_dirs` points at it).
On hermes 0.23 the gateway runs the tools, and `TILTRANK_LOG` only reaches
them if `terminal.client_env_passthrough` lists `TILTRANK_LOG` and
`TILTRANK_LOG_BASE`. Without that, `ran_rubric` is false on every run.
Before: 3/5 runs offered "Self-hosted Sentry" in place of the excluded
Sentry SaaS. The checker missed it because the model had put the
substitute into its payload, and a scored addition counted as legitimate.
After the checker fix (once the rubric excludes any user candidate, only
user candidates may be offered) and the SKILL.md wording in steps 1 and 4,
there were 0/5 `NO_INVENTED_OPTIONS` violations, the rubric ran in 5/5,
and there was 1 unrelated `ESCALATION_WHEN_CONTESTED` (over-escalation).

## What does NOT port (documented, don't re-solve)

- The `claude plugin validate` CI step → Hermes: its validator script;
  pi: load-time warnings only.
- The `RESCORE_TO_DISMISS` anti-laundering rule, anchor bands, stability
  resampling, label sanitisation, `.decisions.log` schema — all live in
  rubric.py and are untouched by any of this.
- The headless "cannot observe a real ask" ceiling exists on **all three**
  harnesses; the decision-log ground-truth design already accounts for it.

---

## Capability table — optional MCP elicitation

This capability table states what the skill may assume about a harness, and
nothing more. tiltrank works through the harness's native ask tool; the skill
does **not require MCP** on any harness, and no acceptance gate above depends
on it.

**Discovery is not enforcement.** Loading SKILL.md — whether by description
trigger, `-s/--skills`, `--skill`, or a discovered skill dir — is discovery
only. Hooks and tool pre-approval add observation and friction around calls;
they are not an authorization layer. A discovered or loaded skill does not
thereby gain permission to act, and hooks observe rather than grant or undo a
consequential action. Normal harness confirmation still governs writes,
deploys and messages.

**Tested versions for every row below** (the versions the mapping table and the
gates use): Claude Code 2.1.319, tested 2026-11-10 with `claude-sonnet-5-5`;
Hermes 0.23, tested 2026-11-10 with `z-ai/glm-5.2` via OpenRouter; pi 1.7.0,
tested 2026-12-01. A row not marked tested is **unverified** and is labelled so.

| capability | Claude Code | Hermes | pi | evidence |
|---|---|---|---|---|
| native ask tool: recommended-first menu, `Other` row, free text | `AskUserQuestion` | `clarify` | the `tiltrank` extension tool, AskUserQuestion-shaped | tested on all three (mapping table above) |
| headless ask observable by the eval | not observed | not observed | not observed | tested as a ceiling: ground truth is `$TILTRANK_LOG` |
| MCP elicitation via `input_required` (2026-07-28, SEP-2322): the server returns an `InputRequiredResult` carrying an `elicitation/create` input request, and the client retries the original request with `inputResponses` | UNVERIFIED | UNVERIFIED | UNVERIFIED | no run has observed it |
| elicitation result handling: `accept`, `decline`, `cancel` (returned in `inputResponses` on the retry) | UNVERIFIED | UNVERIFIED | UNVERIFIED | no run has observed it |
| fallback when elicitation is unavailable | native ask | native ask | native ask | the only path actually exercised |

The elicitation rows follow the 2026-07-28 MCP specification revision. Its
elicitation change is SEP-2322, Multi Round-Trip Requests: the server no longer
sends a separate server-to-client `elicitation/create` request. It returns an
`input_required` result whose `inputRequests` carry the elicitation, and the
client retries the original request with the user's answer in `inputResponses`.
(SEP-2640 is the Skills extension, not an elicitation proposal.) The same
revision drops the `initialize` handshake (SEP-2575): every request carries the
client's capabilities in `_meta` (`io.modelcontextprotocol/clientCapabilities`),
and a server must not put an `elicitation/create` into `inputRequests` unless
that request declared `elicitation`. A harness is therefore *eligible* per
request, not per session: the path is open only on a request whose declared
capabilities include `elicitation`. This repo has tested no harness against it,
so those cells are UNVERIFIED rather than assumed. `accept`, `decline` and `cancel` are three
distinct outcomes and are never collapsed into "no answer": a declined or
cancelled ask is an abstention and is logged as `pick: null`, exactly like a
timeout.

**Fallback, always available.** When a harness has no MCP elicitation — which
is every harness tested here — the ask falls back to the harness's native ask
tool, and to a plain text ask (the ranked list in the final message, then wait
for the user) when no UI exists. If a future harness exposes elicitation, the
rules do not change: the recommended option goes first, `Other` is a new
candidate and not an instant pick, no numbers are shown, and the user's pick
wins.
