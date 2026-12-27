# tiltrank

**Give your AI agent a few options. It scores them openly, drops the ones that break your rules, and lets you make the final pick from a menu.**

The name comes from the stability check: tiltrank tilts the weights a few hundred times and reports whether the top pick still wins.

Works as a skill in **Claude Code**, **Codex**, **Hermes Agent**, and **pi**. The scorer is Python 3.10+ standard library. Pi runs the bundled [extension](extensions/tiltrank.ts); review it first.

<p align="center">
  <!-- docs/demo.png and docs/demo-light.png are 2x rasters of docs/demo.svg
       and docs/demo-light.svg; the SVGs' rubric lines are checked against
       real rubric.py output by test_demo_contract.py.
       Regenerate: python3 docs/demo/render.py --png -->
  <picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/demo-light.png">
  <img src="docs/demo.png" alt="tiltrank in a Claude Code session: the first run comes back Undetermined and asks two clarifying questions; the second run ranks signed cookies first with the lead holding on every rating, excludes the managed SaaS for failing the self-hosted requirement, and an ADR records the pick" width="900">
  </picture>
</p>



<div align="center">

[![CI](https://img.shields.io/github/actions/workflow/status/tomkabel/tiltrank/test.yml?style=for-the-badge&label=CI)](https://github.com/tomkabel/tiltrank/actions/workflows/test.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/downloads/)
[![Dependencies](https://img.shields.io/badge/scorer%20deps-0-brightgreen?style=for-the-badge)](docs/install.md)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-D97757?style=for-the-badge)](https://docs.claude.com/en/docs/claude-code/skills)
[![Hermes Agent](https://img.shields.io/badge/Hermes%20Agent-skill-4B3B8F?style=for-the-badge)](https://hermes-agent.nousresearch.com/docs)
[![pi](https://img.shields.io/badge/pi-skill%20%2B%20extension-2D7D6E?style=for-the-badge)](https://github.com/earendil-works/pi-mono)
[![Agent Skills format with host extensions](https://img.shields.io/badge/Agent%20Skills-host%20extensions-8A2BE2?style=for-the-badge)](docs/porting-hermes-pi.md#agent-skills-format-and-host-extensions)

</div>

## The problem

Ask an agent "which of these four should I use?" and you get one confident
paragraph. You can't tell what it weighed, whether the runner-up lost by a mile
or a hair, or whether it checked anything first.

## What tiltrank does instead

1. **Drops options that break a hard rule.** "Must be self-hosted" takes out the
   SaaS option before any scoring, and the menu tells you it was removed and why.
2. **Scores the rest against fixed descriptions** (fit, reversibility, how proven
   it is), so a score means the same thing every time.
3. **Checks whether the winner really wins.** It shuffles the weights and ratings
   a few hundred times, and swaps in the runner-up's rating one criterion at a
   time. If the leader changes either way, it says the call is contested and
   names the rating the lead rests on.
4. **Refuses to rank without context.** If nothing you stated separates the
   survivors, the band is *Undetermined* and the agent asks up to three closed
   questions first. Every requirement it then scores against is quoted from you
   or from a file it read; the eval checks that.
5. **Asks you.** You get a normal menu in your agent's own UI: the top pick
   marked *(Recommended)*, the rating the lead rests on, and an *Other* option.
   Your pick wins, it gets logged, and a high-stakes decision gets an ADR under
   `docs/decisions/`.

You never see percentages or "82/100". Those numbers are utility scores, not
probabilities, and people read too much into them. The menu shows plain labels
like *Strong lead*, *Contested*, and *Weak*.

## Quick start

Python 3.10+; Git.

Enter these inside your agent, one line at a time.

**Claude Code:**

```text
/plugin marketplace add tomkabel/tiltrank
/plugin install tiltrank@tiltrank
/plugin list
```

Chat: `/tiltrank:tiltrank`

**Codex:**

```text
!npx skills add tomkabel/tiltrank --skill tiltrank --agent codex -g -y
!npx skills list -g --agent codex
```

Chat: `$tiltrank` (Node.js >=22.20; [details](docs/install.md#codex)).

`--agent` also takes `claude-code`, `hermes-agent`, `pi`, `cursor`, `gemini-cli`, `github-copilot`, `opencode`, `openclaw`, `kilo` and [others](https://github.com/vercel-labs/skills/blob/main/docs/agents.md).

**Pi:**

```text
!pi install git:github.com/tomkabel/tiltrank
/reload
```

Chat: `/skill:tiltrank`

**Hermes:**

```text
Run `npx skills add tomkabel/tiltrank --skill tiltrank --agent hermes-agent -g -y`
/reload skills
```

Chat: `/tiltrank`

> Pick a queue for our job runner. We run Postgres. Compare a Postgres table using SKIP LOCKED, a Postgres advisory lock and a new RabbitMQ service. Keep our current infrastructure.

Look for RabbitMQ to drop out before scoring. You make the final pick.

<details>
<summary>Other installers, updates and removal</summary>

The published routes still need matching install receipts. See the guide for
versioned paths, host checks, other routes, migration, updates and removal.
[Installation guide](docs/install.md)

</details>

## How it decides

```mermaid
flowchart LR
    A[your options] --> B{breaks a<br/>hard rule?}
    B -- yes --> X[excluded, shown with the reason]
    B -- no --> C[score each one]
    C --> D[shuffle weights<br/>check the lead holds]
    D --> E{close or risky?}
    E -- yes --> G[gather evidence,<br/>second opinion]
    E -- no --> H
    G --> H[menu: top 4, no numbers]
    H --> I[you pick, it's logged]
```

### The scorecard

| criterion | weight | question it answers |
|---|---:|---|
| `fit_to_constraints` | 0.50 | Does it do what you asked, within your limits? |
| `reversibility` | 0.30 | How painful is it to undo? |
| `precedent` | 0.20 | Has this been done before for this kind of problem? |
| `evidence` | not weighted | Did the agent check this, or is it from memory? Weak evidence triggers a review instead of changing the score. |

Each score has to be one of three levels: `90`, `60`, or `20`. Values like `87`
are rejected because three written descriptions can't support that much
precision. An unknown (`null`) counts as zero, so an option can't win by never
being checked. Ranking compares the unrounded conservative totals. Equal
highest totals require clarification before a recommendation. The numeric
fields remain rounded for display.

<details>
<summary><b>What each level means</b></summary>

<br>

| | `90` | `60` | `20` |
|---|---|---|---|
| **fit_to_constraints** | meets every stated need | meets the main need, misses a preference | misses a need, or the need is a guess |
| **reversibility** | config flag or one revert commit | scripted rollback, no data loss | data migration, destructive, or already user-visible |
| **precedent** | widely used for exactly this | used for similar problems or at another scale | new, or the known cases differ |
| **evidence** | verified in this repo this session | official docs or a named precedent | remembered from training, not checked |

</details>

### When it asks for a second look

| signal | meaning | what the agent does |
|---|---|---|
| `not-separable` | the lead flips when weights shift | reviews, or tells you it's a coin flip |
| `weak-field` | every option is poor | reconsiders the question; maybe none of these |
| `unverified-evidence` | the top pick was never checked | runs a test, grep, or doc lookup |
| `no-feasible-option` | everything breaks a hard rule | asks you to relax a rule |

The second look has to bring in new information, such as a tool call that could
prove the top pick wrong. The same model arguing with itself four times doesn't
count.

## Run the scorer yourself

The agent normally calls this script for you. To run it by hand:

```bash
python3 skills/tiltrank/scripts/rubric.py <<'JSON'
{"choices": [
  {"label": "Redis",         "evidence": 90, "scores": {"fit_to_constraints": 90, "reversibility": 60, "precedent": 90}},
  {"label": "In-memory LRU", "evidence": 60, "scores": {"fit_to_constraints": 20, "reversibility": 90, "precedent": 20}},
  {"label": "Managed SaaS",  "feasible": false, "note": "violates the self-hosted requirement"}
]}
JSON
```

```console
tiltrank: 2 ranked · 1 excluded (Managed SaaS) · Separated
1. Redis  fit high · reversibility med · precedent high · evidence high
2. In-memory LRU  fit low · reversibility high · precedent low · evidence med
--. Managed SaaS  EXCLUDED — violates the self-hosted requirement

lead holds on every single rating tested against the runner-up
separation: robust — how often this option stays on top under resampled weights and one-band rating noise
band: Separated
separated: yes — a recommendation is defensible
NOTE: levels are anchor bands, not a confidence. Quote the band and the `lead rests on` line to the user; pass --table or --json for numbers.
```

The default output has no totals: Claude Code shows this text to you, and a
weighted sum next to a label reads as precision the three-level inputs do not
have. `--table` prints the totals and bounds, `--json` is for tooling, and
`--log` appends the decision to `.decisions.log` (or `$TILTRANK_LOG`). Each
record holds the question, the requirements, the weights, every level, the
verdict, your pick, and whether you overrode the recommendation.

Ranking uses unrounded conservative totals, with unknown ratings contributing
zero. A tie at the top asks for clarification. In JSON, `ranked[].lo` (also
`rank_key`) shows the rounded lower total. `ranked[].hi` adds 100 times the unknown
weight before rounding. The same bounds appear as `[lo-hi, unknown: …]` in
`--table`. This deliberate 100-point envelope covers all legal completions.
The highest attainable completion instead fills each unknown with the highest
accepted anchor, 90. With default weights and scores `(90, null, null)`,
`lo` is 45, `hi` is 95, and the highest attainable total is 90.

The `lead rests on` line is a deterministic probe: give the top option the
runner-up's rating on one criterion at a time. If a swap ties the two or
puts the runner-up ahead, the line names the rating and the verdict cannot be
`Separated`. This probe uses the runner-up's ratings.

## Testing

The image is generated from [`docs/demo/payload.json`](docs/demo/payload.json)
by `docs/demo/render.py`, and `docs/demo/test_demo_contract.py` fails if any
rubric line in it is not real output.

```bash
S=skills/tiltrank/scripts
python3 $S/test_rubric.py          # scoring, gating, validation
python3 $S/eval/check_trace.py     # agent-behaviour checks on recorded traces
python3 $S/eval/check_trace.py --live --driver claude --model claude-sonnet-5-5 --repeat 3   # real sessions, costs tokens
```

A skill is a prompt, so the main risk is the agent not following it.
`check_trace.py` fails a trace if the agent:

- offers more than 4 options, or offers an excluded one
- shows a score-like number (`82%`, `82/100`, `0.82`, "confidence"), passes
  `--json` on Claude Code, or repeats a logged total in its reply
- marks the wrong option *(Recommended)*
- skips a required review, or re-scores to make a warning go away
- runs an *Other* answer that looks like an injected command
- acts on anything other than your pick

Every rule has a deliberately broken example in `fixtures.json` that must fail.

<details>
<summary><b>Live eval results and limits</b></summary>

<br>

The offline suite runs in CI. In a historical Hermes cohort (15 scenarios × 3
repeats, 2026-09-21), 8/45 runs broke protocol (17.8%, 95% Wilson interval
9.3–31.3%). A separate isolated Claude cohort (`claude-sonnet-5-5`,
Claude Code 2.1.319, 2026-11-10) also reported 8/45 broken runs and 45/45
rubric invocations. Its nine rule flags were six recommendation-marker flags
and three escalation flags. The reported rescore was 3/45 (6.7%, 95% Wilson
interval 2.3–17.9%). Both reported Claude bounds exceed the 10% ceiling.
The operator-configured #21 cohort separately reported 7/45 before and 1/45
after the marker correction. The original traces for both Claude cohorts are
unavailable for replay, so the corrections and isolated flag overlap remain
unverified. [Porting history](docs/porting-hermes-pi.md#historical-live-cohorts)

Headless `claude -p` has no `AskUserQuestion` tool, so menu contents in live runs
are self-reported by the agent. The scorer log records scores, gating and
verdicts from rubric calls. Release evidence also requires independent
execution identity and outcome observations. [Release qualification](docs/release-qualification.md)

The first live run caught the agent bumping an evidence score to make the
`unverified-evidence` warning disappear. That's now a test (`RESCORE_TO_DISMISS`)
and an explicit rule in `SKILL.md`.

</details>

<details>
<summary><b>Design decisions</b></summary>

<br>

| decision | why |
|---|---|
| Rank on the conservative bound | Filling unknowns with the average let an all-unknown option outrank a fully checked one. |
| Only three score levels | Three descriptions can't justify 100 levels; the extra precision was noise. |
| `evidence` kept out of the score | Researching an option doesn't make it better. |
| Measured stability instead of a fixed margin | The old margin was a guess, and it decided when to escalate. |
| No numbers shown to user or agent | A number the agent sees tends to end up in the menu. |

The design came from three review rounds, including an adversarial review by
five models from different families ([`docs/review-2026-09-04/`](docs/review-2026-09-04/)).
The net result was deleting two of the three original scripts.

</details>

## Project layout

```
skills/tiltrank/
├── SKILL.md              the workflow the agent follows (the actual product)
└── scripts/
    ├── rubric.py         scoring, rule gating, stability, decision log
    ├── test_rubric.py    unit tests
    └── eval/
        ├── check_trace.py   behaviour checks + live harness + --benchmark
        ├── fixtures.json    recorded traces, including broken ones
        ├── scenarios.json   dev-set scenarios for --live runs
        ├── benchmark.json   held-out benchmark key (frozen; nobody tunes against it)
        └── baseline.json    benchmark results on the pre-0.4.0 engine
docs/demo/               hero payloads, renderer, font subset, contract test and OCR check
extensions/tiltrank.ts   pi menu tool and /panel
```

## Contributing

Issues and PRs welcome. Two rules:

1. **New behaviour needs a fixture**, including a broken trace that must fail.
2. **No dependencies.**

Run both test suites, `claude plugin validate . --strict`, and
`claude plugin validate skills --strict` before opening a
PR. See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md), and
[PLAN.md](PLAN.md) for design history.

## License

[Mozilla Public License 2.0](LICENSE) (MPL-2.0). Copyright © 2026 Tom Kristian Abel (ProksiAbel OÜ).

MPL-2.0 is file-level copyleft: you can bundle tiltrank into any project, open or proprietary, but changes to tiltrank's own files must stay under MPL-2.0. Copies obtained while the project was MIT-licensed keep their MIT terms.
