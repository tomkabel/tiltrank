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
