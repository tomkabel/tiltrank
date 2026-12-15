# Install troubleshooting

The install is a contract, and `test_install_contract.py` treats it as one.
This page is the short version: what a broken install looks like, which name it
has, and what fixes it. The authoritative statements live in
[`README.md`](../README.md#quick-start) and
[`porting-hermes-pi.md`](porting-hermes-pi.md); if this page disagrees, they win.

## Diagnose a scratch profile first

Never delete anything in your real profile before you know which copy loads.
`diagnose_profile()` reads a profile — a directory that looks like a `$HOME` —
and returns one issue per break, each with `code`, `path` and `recovery`:

```bash
cd .claude/skills/tiltrank/scripts
python3 - <<'PY'
import pathlib
import test_install_contract as tic

home = pathlib.Path.home()
for issue in tic.diagnose_profile(home, "hermes"):
    print(issue["code"], issue["path"])
    print("  ->", issue["recovery"])
print(tic.check_loaded_skill(home, "hermes"))
PY
```

Swap `"hermes"` for `"pi"` or `"claude"` for the other harnesses. An empty list
means the profile loads this checkout's skill and nothing else.

`check_loaded_skill()` answers a different question from the issue list: where
the loaded skill lives, and whether its bytes are this checkout's (a SHA-256
over `SKILL.md` and `scripts/rubric.py`). `matches_checkout` is the second half
only. Tool availability is a third question, and it is deliberately not folded
into either — a harness can load a stale skill with a working ask tool, or the
reverse, and the two failures need different fixes.

## Issue codes

| code | harness | cause | recovery |
|---|---|---|---|
| `stale_shadow` | Hermes, pi, claude | the loaded copy's bytes differ from the checkout | remove the copy, or update it from the checkout; relink pi's skill dir |
| `stale_external` | Hermes | a `tiltrank` copy under a configured `external_dirs` path has stale `SKILL.md`/`rubric.py` bytes | remove that copy, or update it from the checkout |
| `duplicate_discovery` | Hermes | a matching local copy **and** an `external_dirs` entry that also contains `tiltrank` | keep one source: remove the local copy |
| `config_error` | Hermes | `~/.hermes/config.yaml` exists but cannot be read, or a `skills.external_dirs` entry does not parse (an escape past U+10FFFF, a lone surrogate); the issue's `error` field keeps the parser's message, and it replaces `missing_skill` because the skill may be installed where the broken entry points | fix the quoted path or escape the `error` names, then re-run the diagnosis |
| `missing_directory` | Hermes | a configured `skills.external_dirs` path does not exist (skipped with no error) | create it, or correct the entry by editing the list |
| `missing_skill` | Hermes, pi, claude | no local copy and no `external_dirs` entry (an empty profile), the configured directory does not contain `tiltrank`, or the pi link does not resolve | install with the documented `npx skills add`, point the entry at the directory that contains `tiltrank`, or link the skill dir |
| `broken_link` | pi | `~/.pi/agent/skills/tiltrank` is a symlink whose target is missing | `ln -sfn ../../../.agents/skills/tiltrank ~/.pi/agent/skills/tiltrank` |
| `missing_extension` | pi | `settings.json` has no `packages[]`, or its entry does not exist | from a clone: `pi install ./extensions` |

An empty profile is an issue, not a healthy one: no local copy and no configured
discovery path means the harness loads nothing, and `diagnose_profile` returns a
`missing_skill` entry with a path and recovery instead of an empty list. A
Claude profile with no `~/.claude/skills/tiltrank` is diagnosed the same way.

Two details that cause most of these reports:

- **Hermes order.** `~/.hermes/skills/` is scanned before `skills.external_dirs`.
  A copy left by an earlier install is what loads; leaving this checkout in
  `external_dirs` does not make the repo the source.
- **The pi link has three parent segments.** From `~/.pi/agent/skills/`,
  `../../../.agents/skills/tiltrank` resolves; a two-segment relative link does
  not, and pi reports nothing when it fails.

## When the harness binary is missing

A missing `pi` (or `claude`, or `hermes`) is an explicit skip, not a failure
and not a pass. `install_qualification(None)` returns `status: "skipped"` with
`qualified: false` and `credit: false`; with `require=True` it returns
`status: "required-missing"`, still no credit, and raises nothing. A path that
is non-`None` but does not exist — or is not executable — also earns no credit:
`install_qualification("/no/such/pi-binary")` returns `qualified: false` and
`credit: false`. The caller decides whether the miss fails its job — which is
what `TILTRANK_REQUIRE_PI=1` does in CI.

## Global installs are not exercised here

The live global `npx skills add`/`npx skills remove` commands, and a live
install/repeat/remove cycle, were **not** run in this environment: that evidence
is **UNVERIFIED**. `apply_installer_action` and `diagnose_profile` are
deterministic profile-state contract tests, not proof of a global install.
