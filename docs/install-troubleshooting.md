# Install troubleshooting

The install is a contract, and `test_install_contract.py` treats it as one.
This page is the short version: what a broken install looks like, which name it
has, and what fixes it. The authoritative statements live in
[`README.md`](../README.md#quick-start) and
[`porting-hermes-pi.md`](porting-hermes-pi.md); if this page disagrees, they win.

## Diagnose a profile

Run the doctor shipped with the skill:

```sh
python3 skills/tiltrank/scripts/doctor.py --host all --json
```

Select `claude`, `hermes`, `pi`, or `all`; omit `--json` for text. Exit 0 means the inspected state has no findings, 1 means a finding, and 2 means a requested host binary is absent, unless another host has a finding. Profile overrides are `CLAUDE_CONFIG_DIR`, `HERMES_HOME`, and `PI_CODING_AGENT_DIR`.

The report lists discovered candidates and their real paths, with separate SHA-256 values for `SKILL.md` and `scripts/rubric.py`. A bundled `release-manifest.json` must contain a `sha256` object mapping those names to lowercase hexadecimal digests. If it is missing or invalid, `manifest_unavailable` is a finding: checkout bytes alone cannot establish release integrity. No manifest is bundled yet.

The loaded path is unknown because filesystem inspection cannot establish what a running host actually loaded. The doctor also cannot prove a model activates the skill. It never deletes files; back up local edits before following a finding's fix. Remote pi packages and project or session-specific sources may not be visible from the profile.

Finding codes include `missing_skill`, `missing_file`, `missing_extension`, `missing_directory`, `config_error`, `broken_link`, `old_link`, `stale_shadow`, `duplicate_discovery`, `legacy_extension_source`, `source_unresolved`, and `manifest_unavailable`. Each report includes a one-line recovery. The legacy profile test helpers retain their existing finding codes, including `stale_external`.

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
