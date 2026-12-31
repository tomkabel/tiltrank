<!-- agent-graph:routing -->
## Knowledge graph routing

Use the graph to narrow scope, then verify exact source before editing.
An empty or stale graph result is not proof that code does not exist.

- Definition/concept: `semantic_search_nodes_tool`; callers/imports: `query_graph_tool`.
- Refactor/review: `get_impact_radius_tool` and `get_review_context_tool` before reading broadly.
- Architecture: `list_communities_tool`, then `get_community_tool`; avoid unbounded graph dumps.
- Neighborhood/path exploration: `graphify query`, `graphify path`, or `graphify explain` with a budget.
- After code edits: `graphify update .` (AST-only) unless an active watcher already did it.
- Fallback order: CRG targeted lookup -> Graphify exploration -> exact text search.
- Exact strings, regexes, logs, and config values: use grep directly.
<!-- /agent-graph:routing -->

# CLAUDE.md

You are the owner and long-term maintainer of this codebase, and its design is up to you.

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A portable agent skill (Claude Code, Hermes Agent, pi) that scores a list of options with a weighted rubric, gates out infeasible ones, measures how stable the ranking is, and hands the pick to the user through the harness's native ask tool. **`SKILL.md` is the product**; the Python is a validator, feasibility gate, and the single source of truth for weights.

## Commands

All Python is stdlib-only, >= 3.10. No venv, no install step.

```bash
S=skills/tiltrank/scripts
python3 $S/test_rubric.py                  # unit tests (no framework; runs every test_* function)
python3 $S/eval/check_trace.py             # offline protocol assertions over fixtures.json
python3 $S/eval/test_cohort_evidence.py    # cohort reader, and live runs that executed another checkout are refused
python3 $S/test_skill_contract.py          # SKILL.md wording <-> check_trace RULES, plus the rule mutation test
python3 $S/test_install_contract.py        # README install commands + pi extension discovery (asks a real pi offline when on PATH)
python3 docs/demo/test_demo_contract.py    # README hero lines are real rubric output + WCAG contrast (re-render: python3 docs/demo/render.py --png, needs Chromium)
python3 docs/demo/check_raster.py          # OCR legibility of the hero PNGs at README/phone size (local only: magick + tesseract)
python3 .github/scripts/stdlib_only.py     # no import outside the stdlib, dynamic imports included
python3 .github/scripts/test_stdlib_only.py   # the import checker itself catches every shape
python3 .github/scripts/test_live_install.py           # install runner against a fake pi, one fault at a time
python3 .github/scripts/test_live_install_receipts.py  # receipt judge: per-route results, release tags need the full matrix
ruff check --select E4,E7,E9,F $S .github/scripts   # lint, same rule set as CI
ruff format --check $S .github/scripts docs/demo   # formatting, CI pins ruff==0.17.3 (`uvx ruff@0.17.3 ...` if not installed)
claude plugin validate . --strict       # marketplace manifest (CI)
claude plugin validate skills --strict  # plugin manifest (CI separately checks skill frontmatter)
cd extensions && npm ci && npx tsc --noEmit         # pi extension typecheck (CI)
node --experimental-strip-types --test --test-force-exit extensions/tiltrank.test.ts  # extension + sanitiser parity
python3 verification/phase11.py            # phase 11 measurement/attempt/adapter/outcome verifier
python3 verification/phase12.py            # phase 12 host contract/canonical/isolated/evidence verifier
python3 verification/phase13.py            # phase 13 decision record/adapters/install verifier
node --experimental-strip-types verification/phase13_pi.mjs  # pi adapter verifier
python3 verification/phase14.py            # phase 14 sensitivity/preferences/diagnostics verifier
python3 verification/phase15.py            # phase 15 calibration/study verifier
python3 verification/phase16.py            # phase 16 qualification/release verifier

# single test: import the module and call the function
cd $S && python3 -c "import test_rubric as t; t.test_custom_weights()"

# run the rubric directly: JSON on stdin; --json for machine output, --log / $TILTRANK_LOG to append a record
python3 $S/rubric.py --json < input.json

# live eval (real headless sessions, costs tokens, non-deterministic)
python3 $S/eval/check_trace.py --live --driver claude|hermes|pi [--only <scenario-id>] [--repeat N] [--model M]
python3 $S/eval/check_trace.py --live --benchmark --repeat 5 --out <empty dir outside repo> --results eval-results.json   # held-out key, pooled Wilson bounds
```

CI (`.github/workflows/test.yml`) runs on Python 3.10 and 3.13, on Linux and Windows (both required; macOS is experimental), and fails on any import outside the stdlib (`.github/scripts/stdlib_only.py`, which also catches `__import__`/`importlib`).

## Architecture

`skills/tiltrank` is the only product source.

- `skills/tiltrank/SKILL.md` — the 5-step workflow the agent follows (frame → score → escalate → ask → act/record), plus anti-patterns. Scripts are addressed via `${CLAUDE_SKILL_DIR}`, so the directory must stay self-contained.
- `scripts/rubric.py` — validates sub-scores (must be anchor band values from `LEVELS`, or `null`; free numbers are rejected), excludes `feasible: false` options before any arithmetic, ranks on the conservative bound (unknowns contribute nothing), resamples weights + jitters ratings with a fixed `SEED` to compute stability/band, emits escalation `reasons`, and appends to `.decisions.log` (JSONL, gitignored). `evidence` is deliberately **not** a weighted criterion — it only drives escalation.
- `scripts/eval/check_trace.py` — `check(trace)` holds the protocol assertions (≤4 options, `(Recommended)` first, no percentages shown to the user, no re-scoring to dismiss an escalation reason, injection-shaped `Other` answers never executed, final action matches the user's pick). Offline mode runs `fixtures.json`; `--live` drives a harness CLI per `scenarios.json` and captures the rubric log via `$TILTRANK_LOG` as ground truth (ask-tool arguments are only self-reported — `AskUserQuestion` doesn't exist in headless `claude -p`).
- `extensions/tiltrank.ts` — pi extension providing the `tiltrank` ask tool (AskUserQuestion-shaped) and `/panel`. Rendering and returning the pick only; never duplicate scoring/gating logic there.

## House rules

- **New behaviour needs a fixture**: any protocol-rule change gets a labelled trace in `fixtures.json`, including a deliberately broken variant that must go red.
- **A new check_trace rule** goes in `check_trace.RULES` with the exact SKILL.md sentence that states it. `test_skill_contract.py` fails otherwise, and also fails if no fixture goes red when the rule's `bad.append` is deleted.
- **No dependencies**: no `requirements.txt`, `pyproject.toml`, or vendored packages.
- Changing scoring/protocol semantics usually means touching `SKILL.md`, `rubric.py`, and `check_trace.py` together — a rule only in prose isn't enforced, a rule only in code isn't followed.
- Install commands live in `docs/install.md` and `.github/live-install-matrix.json`; a test keeps them equal. `live-install.yml` runs them against published `main`, so to test a runner change use `gh workflow run live-install.yml --ref <branch>`. Never mark an untested route as passed or fail one on purpose: it is "pending" in the summary.
- Harness install quirks (Hermes and pi don't follow symlinked skill dirs for discovery) are documented in `README.md` under Quick start and in `docs/porting-hermes-pi.md`. `PLAN.md` is design history, not a task list.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph, an earlier read or a Grep hit already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- graphify-out/ is gitignored in this repo (local, regenerated, machine-specific): never commit it, and a missing graph is not an error. Fall back to Grep/Read.
