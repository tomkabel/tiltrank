Project rules, test commands and house rules for this repo live in `CLAUDE.md`. Read it first; it applies to every agent, not only Claude Code.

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

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph, an earlier read or a Grep hit already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- graphify-out/ is gitignored in this repo (local, regenerated, machine-specific): never commit it, and a missing graph is not an error. Fall back to Grep/Read.
