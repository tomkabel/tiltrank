# Install tiltrank

Choose one route per agent. Blocks marked for a session are typed at the agent's prompt, one line at a time. In Claude Code, Codex and Pi, a leading `!` runs a shell command from that prompt; leave it out in a terminal. Check `python3 --version` for Python 3.10 or later in the agent's shell. The scorer uses the standard library. Each interactive agent needs its own working installation. Use Git for repository installs. Use a POSIX shell on Linux or macOS, or the same environment inside WSL. Native Windows installs are tested for the four main routes; see the status below. In PowerShell, check `python3 --version` and `git --version`. Use the single-line native install and list commands below when those executables and the agent are on PATH. For Bash examples, open a WSL shell with those tools installed inside WSL. The PowerShell trial below uses native tools.

Inspect the skill, scripts and Pi extension before use. Decisions may write `.decisions.log` and high-stakes records under `docs/decisions/`. Use a scratch project for trials. [Skill and scripts](../skills/tiltrank/) · [Pi extension](../extensions/tiltrank.ts)

## Verification status

The [live install workflow](https://github.com/tomkabel/tiltrank/actions/workflows/live-install.yml)
runs the published commands for Pi, Claude Code, Codex and Hermes on Linux,
macOS and native Windows. It
installs, repeats, removes and reinstalls in a scratch home, compares every
installed skill file with the source commit and runs the scorer. Each run on
`main` lists the result, commit and tool versions per route in its summary. A
route is verified only for the commit and versions in a passing run.

It also runs the GitHub CLI route, the project-scoped installs and the trials on
those systems, and the four main routes inside WSL. On Windows, Git may check
files out with CRLF line endings; the comparison ignores that difference only.
The GitHub CLI adds tracking fields to the skill's header, so there the text,
name and description are compared.

**Pending:** anything a model does. The workflow signs in to no agent, so it
does not show that a menu appears or that an agent follows the skill.
[Reviewed commands and tool versions](../.github/live-install-matrix.json) · [Receipt requirements](install-review/live-install.md)

For your own install, verify the resolved source revision and the skill a fresh
session actually discovers. A list entry confirms registration. For an
interactive invocation, send the queue example using the host command below and
look for RabbitMQ to be excluded and a choice or clarifying question.
[Queue example](../README.md#quick-start) · [Host evidence](porting-hermes-pi.md#discovery-and-invocation-evidence)

## Source revisions

The current package uses `skills/tiltrank` at version **0.5.0** in the
audited checkout. Older tags have different layouts. v0.2.0 uses the
`decision-picker` skill under Claude's skill directory. v0.3.0 uses
`.claude/skills/tiltrank`. Use the guide for the revision you actually resolved.
[v0.2.0 tree](https://github.com/tomkabel/tiltrank/tree/1063984d5cfa66abefafef26bceba7403702bcf8/.claude/skills/decision-picker) · [v0.3.0 tree](https://github.com/tomkabel/tiltrank/tree/4db8c5f40296c2dce5f5d5a982e528cacab43ff2/.claude/skills/tiltrank)

The quick-start routes can follow upstream or select a tagged release.
For Pi, append `@` and a reviewed full commit SHA to the Git source and use
that same source for install, update and removal. For Claude, the checkout
trial below can use a reviewed commit, and the GitHub CLI route supports
`--pin`. The Vercel skills commands use the current installer release. Record the
actual skill commit and inspect the lock where that installer writes
one. For Hermes, record the resolved revision before accepting it as evidence
for that version.

## Codex

Run these in a Codex session. The npx route requires Node.js >=22.20. Review the skill and scripts first, because `-y` skips the confirmation.

```text
!npx skills add tomkabel/tiltrank --skill tiltrank --agent codex -g -y
!npx skills list -g --agent codex
```

`--agent` takes `claude-code`, `codex`, `hermes-agent`, `pi`, `cursor`, `gemini-cli`, `github-copilot`, `opencode`, `openclaw`, `kilo`, `kimi-code-cli`, `qwen-code`, `droid`, `windsurf`, `cline`, `roo`, `goose`, `amp` and [others](https://github.com/vercel-labs/skills/blob/main/docs/agents.md). List several separated by spaces, or use `'*'` for all.

Check the list for `tiltrank`. The installer copies the skill to `~/.agents/skills`, and Codex discovers user skills in `~/.agents/skills` for every project. Restart Codex if the skill does not appear. In Codex chat, start with `$tiltrank` followed by your task. Use the queue example above to check behavior.

Update with `!npx skills update tiltrank -g -y` and remove with `!npx skills remove tiltrank -g --agent codex -y`.

To limit the install to one repository, work from that repository and replace `-g` with `--project` in the add command. Then list with `!npx skills list --agent codex`, update with `!npx skills update tiltrank --project -y` and remove with `!npx skills remove tiltrank --agent codex -y`. `list` and `remove` have no project flag; they use the project when `-g` is absent.

Review changes and preserve local edits before updating or removing. Both the installer and the skill source follow upstream; inspect the skill before use. See the verification status above for what is tested.

## Pi

In a Pi session, install the package for your user, check for one matching source and reload.

```text
!pi install git:github.com/tomkabel/tiltrank
!pi list
/reload
```

For one session instead, use the following shell command. Pi caches the package and loads it without adding it to settings.

```sh
pi -e git:github.com/tomkabel/tiltrank
```

In Pi chat, look for `/panel` in completion and start the prompt with `/skill:tiltrank`. The bundled extension provides the menu and `/panel` for extra review. A skill copy alone lacks that menu.

Pi loads executable TypeScript from the package. Review it as trusted code and
verify the skill, command and tool from the same reviewed package. Qualify the
installed Pi runtime and extension together. [Component inventory requirements](release-qualification.md#what-has-to-be-pinned-before-collection)

To update, run `!pi update git:github.com/tomkabel/tiltrank`. To remove, run `!pi remove git:github.com/tomkabel/tiltrank`. Recheck `!pi list` and run `/reload`.

## Claude Code

Run these in a Claude Code session. This adds the repository's own marketplace. Choose user scope when asked.

```text
/plugin marketplace add tomkabel/tiltrank
/plugin install tiltrank@tiltrank
/plugin list
```

Look for one enabled `tiltrank@tiltrank` in the list. For a single session instead, run this **from the reviewed checkout root** in your shell before installing.

```sh
claude --plugin-dir ./skills
```

In Claude chat, start the prompt with `/tiltrank:tiltrank`. For updates, run `/plugin marketplace update tiltrank`, update the plugin on the **Installed** tab of `/plugin`, then run `/reload-plugins`. To remove, use `/plugin uninstall tiltrank@tiltrank`. Remove the catalog with `/plugin marketplace remove tiltrank` only if you added it solely for this plugin.

## Hermes

Install a skill into the active profile. Hermes already provides `clarify`. In a Hermes session, run the inspection first.

```text
/skills inspect tomkabel/tiltrank/skills/tiltrank
```

Then install. Hermes has no `!` shell escape, so send the first line as a message and approve the command if asked.

```text
Run `npx skills add tomkabel/tiltrank --skill tiltrank --agent hermes-agent -g -y`
/reload skills
/skills list
```

Do not use `/skills install`. Hermes v1.1.1 blocks this skill with a "dangerous" verdict, which `--force` cannot override. The findings are pattern matches in the bundled tests, fixtures and usage comments, such as the prompt-injection samples the eval checks against. The route above skips that scan, so review the skill and scripts first.

In Hermes chat, start the prompt with `/tiltrank`. Check that `skill_view` reports the expected directory. To update or remove, send "Run `npx skills update tiltrank -g -y`" or "Run `npx skills remove tiltrank -g --agent hermes-agent -y`", then `/reload skills`.

For a trial, run this in a POSIX shell **instead of** the regular install. It creates a separate home on disk. Configure a provider there for chat. After exiting, discard the printed trial directory when you have saved any records you want. The `-s` flag preloads an installed skill for that session. With `HERMES_HOME` set, `-g` installs into the trial home, but the installer's shared `~/.agents/skills` copy and global lock file stay outside it. Keep both extra flags: `--copy` stops a configured symlink mode from overwriting an existing shared `tiltrank`, including local edits, and `--no-lockfile` leaves its lock entry alone.

```sh
(
  trial=$(mktemp -d) || exit 1
  export HERMES_HOME="$trial"
  printf '%s\n' "$trial"
  npx skills add tomkabel/tiltrank --skill tiltrank --agent hermes-agent -g -y --copy --no-lockfile &&
    hermes skills list &&
    hermes -s tiltrank
)
```

In PowerShell, use this equivalent disposable home. Save any records you need before deleting the printed directory.

```powershell
$trial = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $trial -ErrorAction Stop | Out-Null
$previousHome = $env:HERMES_HOME
try {
    $env:HERMES_HOME = $trial
    Write-Output $trial
    npx skills add tomkabel/tiltrank --skill tiltrank --agent hermes-agent -g -y --copy --no-lockfile
    if ($LASTEXITCODE -ne 0) { throw "Hermes install failed" }
    hermes skills list
    if ($LASTEXITCODE -ne 0) { throw "Hermes list failed" }
    hermes -s tiltrank
} finally {
    $env:HERMES_HOME = $previousHome
}
```

## Other installers for Claude Code

These install a standalone `/tiltrank`. Choose one, without the plugin. Vercel skills installs for your user, so check for exactly one copy under `~/.claude/skills/tiltrank`. The GitHub CLI route installs in a Git project, so check `.claude/skills/tiltrank` there. For a trial of that route, use a disposable project. A disposable project does not isolate the user-wide Vercel install; use its project-scoped trial below. Keep local edits before removal.

**GitHub CLI** has a preview installer. Always give `--pin`. Run `git ls-remote https://github.com/tomkabel/tiltrank HEAD`, copy the 40-character commit at the start of the line, review that commit and put it in place of `COMMIT_SHA`. Without it the CLI picks the latest release, v0.2.0, which predates the current layout, and installs nothing. Confirm the source and version in the list.

```sh
gh skill install tomkabel/tiltrank tiltrank --agent claude-code --scope project --pin COMMIT_SHA
gh skill list --agent claude-code --scope project
```

To change the revision, repeat the command with the new commit and `--force`, which overwrites local edits. This version lacks a skill removal command. Remove only the verified project copy after reviewing its contents.

**Vercel skills** needs Node.js 22.20.0+ and npm. Setting `DISABLE_TELEMETRY=1` also suppresses security audit requests. Inspect the source yourself. The skill revision follows upstream. In a Claude Code session:

```text
!npx skills add tomkabel/tiltrank --skill tiltrank --agent claude-code -g -y
!npx skills list -g --agent claude-code
```

To disable telemetry for one command in a POSIX shell (WSL on Windows):

```sh
DISABLE_TELEMETRY=1 npx skills list -g --agent claude-code
```

In PowerShell, restore the previous setting after the command:

```powershell
$previousTelemetry = $env:DISABLE_TELEMETRY
try {
    $env:DISABLE_TELEMETRY = "1"
    npx skills list -g --agent claude-code
} finally {
    $env:DISABLE_TELEMETRY = $previousTelemetry
}
```

To remove, run `!npx skills remove tiltrank -g --agent claude-code -y`.

For a trial, start Claude Code in a disposable project and replace `-g` with `--project` in the add command above. The skill and its `skills-lock.json` stay in that project. Check it with `!npx skills list --agent claude-code` and remove it with `!npx skills remove tiltrank --agent claude-code -y`.

## Migrating

Check existing user copies and project copies first. Back up edits. Remove an old global Vercel copy only from the agent you chose, for example `!npx skills remove tiltrank -g --agent claude-code -y`. Check shared `~/.agents/skills` consumers before changing a shared copy. For Hermes, check trusted project skills and local copies before editing individual `skills.external_dirs` entries. For Pi, use `pi list` to find any previous extension-only source and remove that exact source before switching. Retain unrelated settings. Reopen the agent and check the skill path and menu separately. Run the [doctor](install-troubleshooting.md) to check for duplicate sources.

## Checkout migration

`skills/tiltrank` is the only product source. See [troubleshooting](install-troubleshooting.md) for its checks and limitations.
