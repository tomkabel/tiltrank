# Contributing to tiltrank

Issues and PRs welcome. This skill ships in three harnesses (Claude Code,
Hermes Agent, pi) from one codebase, so a few small rules keep it portable.

## Run tests locally

Both suites are stdlib-only Python — no virtualenv needed.

```bash
# unit tests: validation, gating, ranking, stability
python3 skills/tiltrank/scripts/test_rubric.py

# protocol-trace assertions + fixture regressions
python3 skills/tiltrank/scripts/eval/check_trace.py

# install-page contract (forbidden commands, relative links, skill paths)
python3 skills/tiltrank/scripts/test_install_contract.py
```

CI runs the unit tests, the protocol assertions, and the install contract on **Python 3.10 and 3.13**.

## House rules

1. **New behaviour needs a fixture.** Any change to protocol rules gets a
   labelled trace in
   `skills/tiltrank/scripts/eval/fixtures.json` — including a
   deliberately broken variant that must go red. If a rule isn't asserted, it
   isn't real.
2. **No dependencies.** CI fails on any import outside the Python standard
   library. The skill is intentionally copy-paste portable; don't add a
   `requirements.txt`, a `pyproject.toml`, or a vendored package.

## Branch & PR workflow

- Create a branch off `main` (`git checkout -b my-fix`); never push directly
  to `main`.
- Open a pull request against `main`. Keep one concern per PR.
- Before opening a PR, run locally:

  ```bash
  claude plugin validate skills
  ```

  (requires [Claude Code](https://docs.claude.com/en/docs/claude-code)
  installed). This catches SKILL.md / frontmatter problems CI can't see from
  the Python side.

## Adding live-eval scenarios

The `--live` harness draws scenarios from
`skills/tiltrank/scripts/eval/scenarios.json`. To add one:

1. Append a scenario object (prompt, options, any expected reasons).
2. Re-run `check_trace.py` — it picks up new scenarios automatically.
3. If the scenario is meant to exercise a new rule, add a matching fixture in
   `fixtures.json` so the offline suite covers it too.

Live runs call a real model and are non-deterministic; the fixtures are the
deterministic contract.

## Maintenance

### Dependabot

`.github/dependabot.yml` opens at most 3 PRs per ecosystem, one weekly grouped PR for
`/extensions` (npm) and one for GitHub Actions, titled `build(deps): ...`. Every PR is
read before it is touched: the diff, plus the upstream release notes for any behaviour
change. Then one of two outcomes:

- **Merge.** The full local suite and CI are green on Linux and Windows, and the owner
  approves with the evidence (what was read, which commands ran) in the review body.
  Squash-merge with a conventional title.
- **Close.** Leave one standalone comment: the failing command, an excerpt, the root
  cause, and what would make it mergeable. Prefer adding an `ignore` rule to
  `dependabot.yml` so it does not return.

`extensions/package-lock.json` only feeds the typecheck, so peer-range drift (pi `*`)
is acceptable when `tsc --noEmit` and the node extension test pass. There is no
auto-merge and no auto-approve workflow.

### Tooling paths

Committed: `AGENTS.md`, `.graphifyignore`, `.code-review-graphignore`.

Ignored (see `.gitignore`): `/graphify-out/`, `/.code-review-graph/`, `/.agent-graph/`,
`/.claude/settings.json*`, `/.claude/CLAUDE.md`, `/.claude/skills/graphify/`,
`/.agents/`, `/.codex/`, `/.mcp.json`, `/.pi/mcp.json`, `.hermes/`, `.claude/worktrees/`.

Vendored third-party skills and machine-local hook settings are never committed.
`skills/tiltrank/` stays self-contained: it is the only skill this repo ships.

### Branches

- Merged head branches are deleted automatically (`delete_branch_on_merge`).
- A branch with no open PR may be deleted once `git cherry main <branch>` shows every
  commit merged, or the superseding commit SHA is recorded in the deleting PR or commit
  message. A squash merge makes `git cherry` show `+`, so the SHA is the evidence there.
- No long-lived `backup/*` branches. Use a tag if a snapshot is needed.

## Local package sessions

From a reviewed checkout, use `claude --plugin-dir ./skills` or `pi -e .`. For Hermes use a scratch `HERMES_HOME`. `skills/tiltrank` is the only product source.
