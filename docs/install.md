# Install tiltrank

Choose one route per agent. Check `python3 --version` for Python 3.10 or later in the agent's shell. The scorer uses the standard library. Each interactive agent needs its own working installation. Use Git for repository installs. Use a POSIX shell on Linux or macOS, or the same environment inside WSL. **Native Windows qualification: pending.** In PowerShell, check `python3 --version` and `git --version`. Use the single-line native install and list commands below when those executables and the agent are on PATH. For Bash examples, open a WSL shell with those tools installed inside WSL. The PowerShell trial below uses native tools.

Inspect the skill, scripts and Pi extension before use. Decisions may write `.decisions.log` and high-stakes records under `docs/decisions/`. Use a scratch project for trials. [Skill and scripts](../skills/tiltrank/) · [Pi extension](../extensions/tiltrank.ts)

## Verification status

Published install, repeat and removal are **pending**. Local checks cover the
package and, where stated, host registration. For each route, verify the
resolved source revision and the skill a fresh session actually discovers.
A list entry confirms registration. For an interactive invocation, send the
queue example using the host command below and look for RabbitMQ to be excluded
and a choice or clarifying question. [Queue example](../README.md#quick-start) · [Host evidence](porting-hermes-pi.md#discovery-and-invocation-evidence)

At audited commit `9d7c9666911caddc6b6d8de6501c764e922576ee`, the push suite
passed all nine jobs. The separate scheduled published-install workflow passed
`local-validation` and failed `published-routes-pending` and `aggregate`
because published receipts were missing. That workflow reports that it attempted
no remote installation. Passing the push suite leaves the published gate
pending. [Push run 49778524527](https://github.com/tomkabel/tiltrank/actions/runs/49778524527) · [Published-install run 50795508608](https://github.com/tomkabel/tiltrank/actions/runs/50795508608) · [Receipt requirements](install-review/live-install.md)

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
`--pin`. The `skills@1.11.0` pin selects the installer version. Record the
actual skill commit and inspect the project lock where that installer writes
one. For the Hermes Hub route, inspect the bundle and record the resolved
revision before accepting it as evidence for that version.

## Codex

In the project where you use Codex, run these in your shell. The npx route requires Node.js >=22.20. Review the skill and scripts before accepting the install.

```sh
npx skills@1.11.0 add tomkabel/tiltrank --skill tiltrank --agent codex --project --copy
npx skills@1.11.0 list --agent codex
```

Check the list for `tiltrank`. The installer copies the project skill under `.agents/skills`; Codex discovers repository `.agents/skills`. In Codex chat, start with `$tiltrank` followed by your task. Use the queue example above to check behavior.

From the same project, update with `npx skills@1.11.0 update tiltrank --project` and remove with `npx skills@1.11.0 remove tiltrank --agent codex`. Review changes and preserve local edits before updating or removing. The CLI version is pinned, but the skill source follows upstream; inspect it and the lockfile before use. Remote installation and removal have not been qualified; see the verification status above.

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

Pi loads executable TypeScript from the package. Review it as trusted code and
verify the skill, command and tool from the same reviewed package. Qualify the
installed Pi runtime and extension together. [Component inventory requirements](release-qualification.md#what-has-to-be-pinned-before-collection)

To update, run `pi update git:github.com/tomkabel/tiltrank` in your shell. To remove, run `pi remove git:github.com/tomkabel/tiltrank`. Recheck `pi list` and start a fresh session.

## Claude Code

Run these in your shell. This adds the repository's own marketplace and installs for your user.

```sh
claude plugin marketplace add tomkabel/tiltrank
claude plugin install tiltrank@tiltrank
claude plugin list
```

Look for one enabled `tiltrank@tiltrank`. Start a fresh session. For a single session instead, run this **from the reviewed checkout root** in your shell before installing.

```sh
claude --plugin-dir ./skills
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

In PowerShell, use this equivalent disposable home. Save any records you need before deleting the printed directory.

```powershell
$trial = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $trial -ErrorAction Stop | Out-Null
$previousHome = $env:HERMES_HOME
try {
    $env:HERMES_HOME = $trial
    Write-Output $trial
    hermes skills install tomkabel/tiltrank/skills/tiltrank
    if ($LASTEXITCODE -ne 0) { throw "Hermes install failed" }
    hermes skills list --source hub
    if ($LASTEXITCODE -ne 0) { throw "Hermes list failed" }
    hermes -s tiltrank
} finally {
    $env:HERMES_HOME = $previousHome
}
```

## Other installers for Claude Code

These install a standalone `/tiltrank` in a Git project. Choose one in a fresh project without the plugin. Start Claude Code there. Check for exactly one copy under `.claude/skills/tiltrank`. For a trial, use a disposable project. Keep local edits before removal.

**GitHub CLI** has a preview installer. Use an authenticated CLI. For a fixed revision add `--pin` with a reviewed commit SHA. The default can select an earlier tagged release. Confirm the source and version in the list.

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

To disable telemetry for one command in a POSIX shell (WSL on Windows):

```sh
DISABLE_TELEMETRY=1 npx skills@1.11.0 list -a claude-code
```

In PowerShell, restore the previous setting after the command:

```powershell
$previousTelemetry = $env:DISABLE_TELEMETRY
try {
    $env:DISABLE_TELEMETRY = "1"
    npx skills@1.11.0 list -a claude-code
} finally {
    $env:DISABLE_TELEMETRY = $previousTelemetry
}
```

To remove from the same project, run `npx skills@1.11.0 remove tiltrank -a claude-code`. Inspect the lockfile diff.

## Migrating

Check existing user copies and project copies first. Back up edits. Remove an old global Vercel copy only from the agent you chose, for example `npx skills@1.11.0 remove tiltrank -g -a claude-code`. Check shared `~/.agents/skills` consumers before changing a shared copy. For Hermes, check trusted project skills and local copies before editing individual `skills.external_dirs` entries. For Pi, use `pi list` to find any previous extension-only source and remove that exact source before switching. Retain unrelated settings. Reopen the agent and check the skill path and menu separately. Run the [doctor](install-troubleshooting.md) to check for duplicate sources.

## Checkout migration

`skills/tiltrank` is the only product source. See [troubleshooting](install-troubleshooting.md) for its checks and limitations.
