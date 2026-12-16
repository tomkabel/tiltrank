#!/usr/bin/env python3
"""Inspect legacy standalone skill profiles; this does not prove model activation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import posixpath
import re
import shutil

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
DIGEST_FILES = ("SKILL.md", "scripts/rubric.py")
HERMES_LOCAL_SKILL = pathlib.Path(".hermes/skills/productivity/tiltrank")
PI_AGENT_DIR = pathlib.Path(".pi/agent")


def skill_digest(skill_dir) -> str:
    """SHA-256 over the skill's defining files; missing files are marked, not ignored."""
    digest = hashlib.sha256()
    for rel in DIGEST_FILES:
        path = pathlib.Path(skill_dir) / rel
        digest.update(rel.encode("utf-8"))
        if path.is_file():
            digest.update(b"\0" + path.read_bytes())
        else:
            digest.update(b"\0file-missing")
    return digest.hexdigest()


_YAML_ESCAPES = {
    "0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n",
    "v": "\v", "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"',
    "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": "\u2028",
    "P": "\u2029",
}  # fmt: skip
_YAML_HEX_ESCAPES = {"x": 2, "u": 4, "U": 8}


def _decode_double_quoted(body: str) -> str:
    """YAML double-quoted escapes (`\\\\`, `\\"`, `\\t`, `\\x41`, `\\u00e9`, ...).

    Raises ValueError for an escape that names no character; the config
    readers treat that as a malformed file.
    """
    out: list[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\" or index + 1 >= len(body):
            out.append(char)
            index += 1
            continue
        code = body[index + 1]
        width = _YAML_HEX_ESCAPES.get(code)
        if width is not None:
            digits = body[index + 2 : index + 2 + width]
            # `\x4`, `\u00g1`: a hex escape with too few or non-hex digits is
            # not a YAML escape at all, so the scalar (and the file) is
            # malformed. It is never kept as literal text in a path.
            if len(digits) != width or not all(
                d in "0123456789abcdefABCDEF" for d in digits
            ):
                raise ValueError(f"malformed YAML escape: \\{code}{digits}")
            point = int(digits, 16)
            # `\U00110000` and beyond is not a code point, and a lone
            # surrogate is not a character YAML can carry: both make the
            # scalar (and so the file) malformed, never a crash.
            if point > 0x10FFFF or 0xD800 <= point <= 0xDFFF:
                raise ValueError(f"malformed YAML escape: \\{code}{digits}")
            out.append(chr(point))
            index += 2 + width
            continue
        if code in _YAML_ESCAPES:
            out.append(_YAML_ESCAPES[code])
            index += 2
            continue
        out.append(char)  # not a YAML escape: keep the backslash as written
        index += 1
    return "".join(out)


def _unquote(value: str) -> str:
    """One YAML flow scalar as the path it denotes.

    Single-quoted scalars escape a quote by doubling it (`'it''s'` is
    `it's`); double-quoted ones use backslash escapes; plain scalars are
    taken as written.
    """
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        body = value[1:-1]
        if value[0] == "'":
            return body.replace("''", "'")
        return _decode_double_quoted(body)
    return value


def _split_flow_list(inner: str) -> list[str]:
    """Split the inside of `[a, 'b, c', "d"]` on commas outside quotes."""
    items: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(inner):
        char = inner[index]
        if quote == '"':
            if char == "\\" and index + 1 < len(inner):
                current.append(inner[index : index + 2])
                index += 2
                continue
            if char == '"':
                quote = ""
        elif quote == "'":
            if char == "'":
                if inner[index + 1 : index + 2] == "'":
                    current.append("''")
                    index += 2
                    continue
                quote = ""
        elif char in "\"'" and not "".join(current).strip():
            quote = char
        elif char == ",":
            items.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    items.append("".join(current))
    return [item for item in items if item.strip()]


def _strip_comment(line: str) -> str:
    """Drop a trailing ` # ...` comment, but never a `#` inside quotes.

    YAML starts a comment only at a `#` preceded by whitespace (or at the start
    of the line) and outside a quoted scalar, so `"/tmp/skills #1"` is a path,
    not `"/tmp/skills` plus a comment. Single-quoted scalars escape `'` by
    doubling it; double-quoted ones use backslash escapes.
    """
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        if quote == '"':
            if char == "\\":
                index += 2
                continue
            if char == '"':
                quote = ""
        elif quote == "'":
            if char == "'":
                if line[index + 1 : index + 2] == "'":
                    index += 2
                    continue
                quote = ""
        elif char in "\"'" and (index == 0 or line[index - 1] in " \t[,"):
            # Quotes open a scalar only at its start: `bob's` stays plain text.
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index]
        index += 1
    return line


class PathExpansionError(ValueError):
    """A configured `~` or `~user` path names a home that cannot be resolved.

    `Path.expanduser()` raises RuntimeError for `~no_such_account/skills` (and
    for `~` with no home at all). That is a defect in one configured value,
    so it is reported against that value and inspection carries on.
    """

    def __init__(self, entry: str, cause: Exception) -> None:
        super().__init__(f"cannot resolve the home directory in {entry!r}: {cause}")
        self.entry = entry


def _expand_user(entry) -> pathlib.Path:
    """`Path(entry).expanduser()`, with failure raised as :class:`PathExpansionError`."""
    try:
        return pathlib.Path(entry).expanduser()
    except RuntimeError as exc:
        raise PathExpansionError(str(entry), exc) from exc


def _expand_home(entry: str) -> str:
    """Expand a leading `~` against the process home, as Hermes does.

    Hermes resolves `~/.agents/skills` against the running user's home, not
    the profile directory, so a literal `~` path would be checked relative to
    the working directory and never found. Any other entry keeps the exact
    string the config wrote: a diagnosis must quote the user's own path, not a
    normalised one (no dropped trailing slash, no flipped separators).
    Raises :class:`PathExpansionError` when the home cannot be resolved.
    """
    if entry.startswith("~"):
        return str(_expand_user(entry))
    return entry


class HermesConfigError(ValueError):
    """`~/.hermes/config.yaml` exists but cannot be read as the documented shape.

    Carries the config path and the parse or read error, so a diagnosis can
    say what is wrong with the file instead of reporting a missing skill.
    """

    def __init__(self, path: pathlib.Path, detail: str) -> None:
        super().__init__(f"{path}: {detail}")
        self.path = path
        self.detail = detail


def _hermes_external_dirs(profile_dir) -> list[str]:
    """Read `skills.external_dirs` out of config.yaml without a yaml dependency.

    Only the documented block shape is modelled: a top-level `skills:` key, an
    `external_dirs:` child, then `- <path>` items (or an inline `[a, b]` list).
    No config file means no entries. A file that exists but cannot be read or
    decoded (an escape past U+10FFFF, a lone surrogate, unreadable bytes)
    raises :class:`HermesConfigError` with the parse error kept: that is a
    broken configuration to fix, not a skill that is merely missing.
    """
    config = pathlib.Path(profile_dir) / ".hermes" / "config.yaml"
    if not config.is_file():
        return []
    try:
        text = config.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise HermesConfigError(config, f"cannot be read: {exc}") from exc
    try:
        return _parse_external_dirs(text)
    except ValueError as exc:
        raise HermesConfigError(
            config, f"malformed skills.external_dirs: {exc}"
        ) from exc


def _parse_external_dirs(text: str) -> list[str]:
    """`skills.external_dirs` with `~` expanded; see :func:`_external_dir_entries`.

    An entry whose home cannot be resolved raises :class:`PathExpansionError`
    (a ValueError), which the legacy readers report as a config error.
    """
    return [_expand_home(entry) for entry in _external_dir_entries(text)]


def _external_dir_entries(text: str) -> list[str]:
    """The `skills.external_dirs` entries exactly as written (unquoted, unexpanded).

    Scope follows YAML's relative indentation, not a fixed width: the first
    child line under the top-level `skills:` fixes the indent of its direct
    keys, and only an `external_dirs:` key at exactly that indent is read, so
    `skills.other.external_dirs` contributes nothing. A block list belongs to
    the key until a line at or left of the key's own indent that is not one of
    its items (a sibling such as `disabled:`, or a parent key). Items may sit
    deeper than the key or, as YAML allows, at the key's indent; the first
    item fixes the item indent, and deeper lines are nested content, not paths.
    """
    dirs: list[str] = []
    in_skills = False
    child_indent: int | None = None  # indent of direct children of `skills:`
    key_indent: int | None = None  # indent of the open `external_dirs:` key
    item_indent: int | None = None  # indent of that key's `- ` items
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 0:
            in_skills = stripped == "skills:" or stripped.startswith("skills: ")
            child_indent = key_indent = item_indent = None
            continue
        if not in_skills:
            continue
        if key_indent is not None:
            if (
                stripped.startswith("- ")
                and indent >= key_indent
                and item_indent in (None, indent)
            ):
                item_indent = indent
                dirs.append(_unquote(stripped[2:]))
                continue
            if indent > key_indent:
                continue  # nested content inside the list, not an entry
            key_indent = item_indent = None  # a sibling or parent key closes it
        if child_indent is None:
            child_indent = indent
        if indent != child_indent or not stripped.startswith("external_dirs:"):
            continue
        rest = stripped[len("external_dirs:") :].strip()
        if rest.startswith("[") and rest.endswith("]"):
            dirs.extend(_unquote(item) for item in _split_flow_list(rest[1:-1]))
        elif not rest:
            key_indent = indent
    return dirs


PI_REMOTE_SOURCE_PREFIXES = ("npm:", "git:", "http://", "https://", "ssh://", "git@")
PI_PACKAGE_NAME = "tiltrank"  # extensions/package.json "name"


def _remote_package_name(source: str) -> str:
    """The package or repository name an npm/git/URL source installs.

    `npm:@scope/name@1.0` -> `name`; `git:host/owner/name@v1`,
    `git:host/owner/name@feature/branch`, `https://host/owner/name.git` and
    `git@host:owner/name` -> `name`. A git revision starts at the first `@`
    after the host, and may itself contain `/`, so it is cut off before the
    last path component is read.
    """
    if source.startswith("npm:"):
        spec = source[len("npm:") :]
        if spec.startswith("@"):  # @scope/name[@version]
            spec = "@" + spec[1:].split("@", 1)[0]
        else:
            spec = spec.split("@", 1)[0]
        return spec.rstrip("/").rsplit("/", 1)[-1].lower()
    rest = source[len("git:") :] if source.startswith("git:") else source
    rest = rest.split("#", 1)[0]
    if "://" in rest:  # https://[user@]host/owner/name[@rev]
        rest = rest.split("://", 1)[1]
        _authority, _, path = rest.partition("/")
    elif rest.split("/", 1)[0].count(":") == 1:  # [user@]host:owner/name[@rev]
        _authority, _, path = rest.partition(":")
    else:  # host/owner/name[@rev]
        _authority, _, path = rest.partition("/")
    path = path.split("@", 1)[0].rstrip("/")
    return path.rsplit("/", 1)[-1].removesuffix(".git").lower()


def _is_tiltrank_dir(path: pathlib.Path) -> bool:
    """A local source that really is this extension, not just any package."""
    if path.is_file():
        return path.name == "tiltrank.ts"
    manifest = path / "package.json"
    try:
        name = json.loads(manifest.read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        name = None
    return name == PI_PACKAGE_NAME or (path / "tiltrank.ts").is_file()


def _pi_package_source(entry) -> str | None:
    """The `source` of one packages[] entry: a string, or the object form's `source`."""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("source"), str):
        return entry["source"]
    return None


# Where this package's resources sit relative to its root (package.json `pi`).
PI_SKILL_FILE = "skills/tiltrank/SKILL.md"
PI_EXTENSION_FILE = "extensions/tiltrank.ts"


def _glob_regex(pattern: str) -> re.Pattern[str]:
    """A minimatch-style glob as a regex: `*`/`?` stay inside one path segment,
    `**` crosses segments (`**/` also matches no directory), `[...]` is a
    character class and `{a,b}` an alternation."""
    out: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
            continue
        if pattern.startswith("**", index):
            out.append(".*")
            index += 2
            continue
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[" and "]" in pattern[index + 2 :]:
            end = pattern.index("]", index + 2)
            body = pattern[index + 1 : end]
            if body[:1] == "!":
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            index = end + 1
            continue
        elif char == "{" and "}" in pattern[index:]:
            end = pattern.index("}", index)
            options = pattern[index + 1 : end].split(",")
            out.append(
                "(?:" + "|".join(_glob_regex(o).pattern[4:-3] for o in options) + ")"
            )
            index = end + 1
            continue
        else:
            out.append(re.escape(char))
        index += 1
    return re.compile("(?s:" + "".join(out) + r")\Z")


def _norm_pattern(pattern: str) -> str:
    pattern = pattern.replace("\\", "/")
    return posixpath.normpath(pattern) if pattern else pattern


class PiFilterError(ValueError):
    """A packages[] filter pattern that cannot be compiled into a matcher."""

    def __init__(self, pattern: str, cause: Exception) -> None:
        super().__init__(f"invalid pattern {pattern!r}: {cause}")
        self.pattern = pattern


def _filter_subjects(root: pathlib.Path | None, rel: str) -> list[str]:
    """The strings pi matches a glob against: a resource's path relative to the
    package root, its basename and its absolute path; for a skill's SKILL.md
    also the same three for the skill directory."""
    subjects = [rel, posixpath.basename(rel)]
    if root is not None:
        subjects.append((root / rel).as_posix())
    if posixpath.basename(rel) == "SKILL.md":
        parent = posixpath.dirname(rel)
        subjects += [parent, posixpath.basename(parent)]
        if root is not None:
            subjects.append((root / parent).as_posix())
    return subjects


def _exact_subjects(root: pathlib.Path | None, rel: str) -> set[str]:
    """The strings a `+path`/`-path` entry may name: the package-relative and the
    absolute path (a skill's directory too), never a bare file name."""
    subjects = [rel]
    if root is not None:
        subjects.append((root / rel).as_posix())
    if posixpath.basename(rel) == "SKILL.md":
        parent = posixpath.dirname(rel)
        subjects.append(parent)
        if root is not None:
            subjects.append((root / parent).as_posix())
    return {s.removeprefix("./") for s in subjects}


def _pi_filter_admits(
    patterns, root: pathlib.Path | None, rel: str, autoload: bool = True
) -> bool:
    """Whether a packages[] object-form filter lets pi load one resource.

    With autoload on, mirrors pi's `applyPatterns` for a single file: an absent
    filter loads everything; `[]` loads nothing; plain patterns select (all,
    when there are none); `!glob` excludes; `+path` force-includes an exact
    path; `-path` force-excludes one, last and strongest.

    With `autoload: false` the package contributes nothing of its own, so a
    resource loads only when an entry enables it (pi's
    `applyAutoloadDisabledPatterns`): entries apply in order, the last one that
    matches wins, and `!`/`-` entries only ever switch a resource off.

    Raises :class:`PiFilterError` for a pattern that is not a valid glob.
    """
    if patterns is None:
        return autoload
    if not patterns:
        return False
    subjects = _filter_subjects(root, rel)
    exact = _exact_subjects(root, rel)

    def globbed(globs: list[str]) -> bool:
        for glob in globs:
            try:
                matcher = _glob_regex(_norm_pattern(glob))
            except re.error as exc:
                raise PiFilterError(glob, exc) from exc
            if any(matcher.match(s) for s in subjects):
                return True
        return False

    def exactly(paths: list[str]) -> bool:
        return any(_norm_pattern(p.removeprefix("./")) in exact for p in paths)

    if not autoload:
        enabled = False
        for pattern in patterns:
            marker = pattern[:1]
            target = pattern[1:] if marker in ("+", "-", "!") else pattern
            hit = exactly([target]) if marker in ("+", "-") else globbed([target])
            if hit:
                enabled = marker not in ("-", "!")
        return enabled

    def kind(prefix: str) -> list[str]:
        return [p[1:] for p in patterns if p.startswith(prefix)]

    includes = [p for p in patterns if p[:1] not in ("!", "+", "-")]
    enabled = not includes or globbed(includes)
    if enabled and globbed(kind("!")):
        enabled = False
    if not enabled and exactly(kind("+")):
        enabled = True
    if exactly(kind("-")):
        enabled = False
    return enabled


class PiPackage:
    """One settings.json packages[] entry: its source and per-type filters.

    The object form narrows what loads from the package (`"skills": []` loads
    no skill from it); a string entry, or an absent key, loads everything the
    package declares. `"autoload": false` inverts that: nothing loads except
    what a filter entry switches on. A filter that is not a list of strings is
    not one pi can apply, so it is treated as absent.
    """

    def __init__(
        self, source: str, filters: dict | None = None, autoload: bool = True
    ) -> None:
        self.source = source
        self.filters = filters or {}
        self.autoload = autoload

    @classmethod
    def from_entry(cls, entry) -> PiPackage | None:
        source = _pi_package_source(entry)
        if source is None:
            return None
        filters = {}
        if isinstance(entry, dict):
            for kind in ("skills", "extensions"):
                value = entry.get(kind)
                if isinstance(value, list) and all(isinstance(v, str) for v in value):
                    filters[kind] = value
        autoload = not (isinstance(entry, dict) and entry.get("autoload") is False)
        return cls(source, filters, autoload)

    def loads(self, kind: str, root: pathlib.Path | None, rel: str) -> bool:
        return _pi_filter_admits(self.filters.get(kind), root, rel, self.autoload)


def _pi_local_path(source: str, settings: pathlib.Path) -> pathlib.Path | None:
    """The filesystem path a local source names, or None for npm/git/URL sources.

    pi resolves a relative local path from the settings file that holds it,
    not from the working directory, and installs npm and git sources into its
    own directories, so those have no path here to check. Raises
    :class:`PathExpansionError` for a `~user` path whose home is unknown.
    """
    if source.startswith(PI_REMOTE_SOURCE_PREFIXES):
        return None
    path = _expand_user(source)
    return path if path.is_absolute() else settings.parent / path


def _pi_packages(profile_dir) -> tuple[pathlib.Path, list[str]]:
    settings = pathlib.Path(profile_dir) / PI_AGENT_DIR / "settings.json"
    if not settings.is_file():
        return settings, []
    try:
        raw = json.loads(settings.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings, []
    packages = raw.get("packages") if isinstance(raw, dict) else None
    if not isinstance(packages, list):
        return settings, []
    sources = (_pi_package_source(p) for p in packages)
    return settings, [s for s in sources if s]


def _issue(code: str, path, recovery: str, **extra) -> dict:
    issue = {"code": code, "path": str(path), "recovery": recovery}
    issue.update(extra)
    return issue


def _path_expansion_issue(exc: PathExpansionError, where: str) -> dict:
    """A configured `~user` path that names no account: quote it, keep going."""
    return _issue(
        "config_error",
        exc.entry,
        f"Correct the {where}: {exc}. Use an absolute path or `~/` for your "
        "own home directory.",
        error=str(exc),
    )


def diagnose_profile(profile_dir, harness: str, checkout_root=None) -> list[dict]:
    """Diagnose a disposable profile: what this harness would actually load.

    Returns issue dicts `{code, path, recovery, ...}`. Empty means the profile
    loads this checkout's skill and nothing else. Recovery text names an
    action; it is written for a reader who has already run the install.
    """
    profile = pathlib.Path(profile_dir)
    checkout_skill = (
        pathlib.Path(checkout_root) / "skills/tiltrank"
        if checkout_root is not None
        else SKILL_DIR
    )
    name = harness.lower()
    if name in ("hermes", "hermes-agent"):
        return _diagnose_hermes(profile, checkout_skill)
    if name == "pi":
        return _diagnose_pi(profile, checkout_skill)
    if name in ("claude", "claude-code"):
        return _diagnose_claude(profile, checkout_skill)
    raise ValueError(f"unknown harness: {harness!r}")


def _diagnose_hermes(profile: pathlib.Path, checkout_skill: pathlib.Path) -> list[dict]:
    issues: list[dict] = []
    local = profile / HERMES_LOCAL_SKILL
    try:
        external = _hermes_external_dirs(profile)
    except HermesConfigError as exc:
        # The parse error is the diagnosis. It replaces missing_skill: the
        # skill may well be installed where the broken entry points.
        external = []
        issues.append(
            _issue(
                "config_error",
                exc.path,
                f"Fix ~/.hermes/config.yaml: it {exc.detail}. Hermes cannot use "
                "skills.external_dirs until the file parses; correct the quoted "
                "path or escape named here.",
                error=exc.detail,
            )
        )
    config_broken = bool(issues)
    usable_local = local.is_dir()
    ext_skills = [
        pathlib.Path(d) / "tiltrank" for d in external if pathlib.Path(d).is_dir()
    ]
    ext_hits = [p for p in ext_skills if (p / "SKILL.md").is_file()]
    expected = skill_digest(checkout_skill)

    if not usable_local and not external and not config_broken:
        # An empty profile has no discovery path at all. Reporting it as
        # healthy would say "nothing loaded" is the same as "the right skill
        # loaded".
        issues.append(
            _issue(
                "missing_skill",
                profile / ".hermes",
                "No local tiltrank copy and no skills.external_dirs entry, so "
                "Hermes loads nothing. Run the documented `npx skills add` "
                "command, or edit skills.external_dirs in ~/.hermes/config.yaml "
                "to point at this checkout's skills.",
            )
        )

    if usable_local:
        local_digest = skill_digest(local)
        if local_digest != expected:
            issues.append(
                _issue(
                    "stale_shadow",
                    local,
                    "Remove the copy at this path, or update it from the checkout: "
                    "Hermes loads ~/.hermes/skills/ before skills.external_dirs, so "
                    "a stale copy is what loads and the external_dirs source is never read.",
                    expected_digest=expected,
                    actual_digest=local_digest,
                )
            )
        elif ext_hits:
            issues.append(
                _issue(
                    "duplicate_discovery",
                    local,
                    "Keep one source: remove the local copy at this path so the "
                    "external_dirs entry is the only discovery path (both currently "
                    "register tiltrank).",
                    paths=[str(local)] + [str(p) for p in ext_hits],
                )
            )
    for configured in external:
        path = pathlib.Path(configured)
        if not path.exists():
            if usable_local:
                continue
            issues.append(
                _issue(
                    "missing_directory",
                    configured,
                    "Create the directory, or correct the entry by editing "
                    "skills.external_dirs in ~/.hermes/config.yaml: a nonexistent "
                    "path is skipped with no error, so a typo installs nothing.",
                )
            )
            continue
        ext_skill = path / "tiltrank"
        if not (ext_skill / "SKILL.md").is_file():
            if not usable_local:
                issues.append(
                    _issue(
                        "missing_skill",
                        configured,
                        "Point skills.external_dirs at the directory that contains the "
                        "tiltrank skill dir (this checkout's skills), or run the "
                        "documented `npx skills add` command.",
                    )
                )
            continue
        # A copy that exists under external_dirs is not automatically this
        # checkout's skill: digest it exactly like a local shadow.
        ext_digest = skill_digest(ext_skill)
        if ext_digest != expected:
            issues.append(
                _issue(
                    "stale_external",
                    ext_skill,
                    "Remove the stale copy at this path, or update it from the "
                    "checkout: external_dirs is a discovery path, not a fresh "
                    "link, so an old copy there is what Hermes loads.",
                    expected_digest=expected,
                    actual_digest=ext_digest,
                )
            )
    return issues


def _diagnose_pi(profile: pathlib.Path, checkout_skill: pathlib.Path) -> list[dict]:
    issues: list[dict] = []
    settings, packages = _pi_packages(profile)
    local = []
    for source in packages:
        try:
            local.append((source, _pi_local_path(source, settings)))
        except PathExpansionError as exc:
            issues.append(_path_expansion_issue(exc, "packages[] entry in pi settings"))
    # Presence means *this* extension, not any package: an unrelated extension
    # that exists must not hide a missing tiltrank. npm and git sources live in
    # pi's own directories, so they are identified by the package name they
    # install; a local source by its package.json (or tiltrank.ts) on disk.
    present = [
        p
        for p, path in local
        if (
            _remote_package_name(p) == PI_PACKAGE_NAME
            if path is None
            else _is_tiltrank_dir(path)
        )
    ]
    missing = [str(path) for _, path in local if path is not None and not path.exists()]
    if not packages:
        issues.append(
            _issue(
                "missing_extension",
                settings,
                "Install the extension from a clone: `pi install ./extensions` "
                "(this repo is not on the pi package registry, so there is no "
                "registry command).",
            )
        )
    elif not present and missing:
        issues.append(
            _issue(
                "missing_extension",
                missing[0],
                "This packages[] entry does not exist. From a clone of this repo run "
                "`pi install ./extensions`, which rewrites the entry; then restart pi.",
            )
        )
    elif not present:
        issues.append(
            _issue(
                "missing_extension",
                settings,
                "packages[] lists other extensions but not tiltrank. From a clone "
                "of this repo run `pi install ./extensions`; then restart pi.",
            )
        )

    link = profile / PI_AGENT_DIR / "skills/tiltrank"
    if link.is_symlink() and not link.exists():
        target = None
        try:
            target = os.readlink(link)
        except OSError:
            pass
        issues.append(
            _issue(
                "broken_link",
                link,
                "Recreate the link with three parent segments: "
                "`ln -sfn ../../../.agents/skills/tiltrank ~/.pi/agent/skills/tiltrank`; "
                "a two-segment relative link does not resolve from ~/.pi/agent/skills/.",
                target=target,
            )
        )
    elif link.is_dir():
        resolved = link.resolve()
        expected = skill_digest(checkout_skill)
        if skill_digest(resolved) != expected:
            issues.append(
                _issue(
                    "stale_shadow",
                    link,
                    "Relink the skill dir to this checkout (or update it from the "
                    "checkout): the loaded copy no longer matches SKILL.md/rubric.py.",
                    resolved=str(resolved),
                    expected_digest=expected,
                )
            )
    elif link.exists() and not link.is_dir():
        issues.append(
            _issue(
                "stale_shadow",
                link,
                "Remove the file at this path and relink it to the checkout's "
                "skills/tiltrank directory.",
            )
        )
    else:
        issues.append(
            _issue(
                "missing_skill",
                link,
                "Link the skill dir: `ln -sfn ../../../.agents/skills/tiltrank "
                "~/.pi/agent/skills/tiltrank` (three parent segments).",
            )
        )
    return issues


def _diagnose_claude(profile: pathlib.Path, checkout_skill: pathlib.Path) -> list[dict]:
    local = profile / ".claude/skills/tiltrank"
    if not local.is_dir():
        return [
            _issue(
                "missing_skill",
                profile / ".claude/skills",
                "No tiltrank copy under ~/.claude/skills, so Claude Code loads "
                "nothing. Run the documented `npx skills add` command, or copy "
                "this checkout's skills/tiltrank to "
                "~/.claude/skills/tiltrank.",
            )
        ]
    expected = skill_digest(checkout_skill)
    actual = skill_digest(local)
    if actual == expected:
        return []
    return [
        _issue(
            "stale_shadow",
            local,
            "Remove the copy at this path, or update it from the checkout, so the "
            "session loads the skill you think it loads.",
            expected_digest=expected,
            actual_digest=actual,
        )
    ]


def _loaded_skill_dir(profile: pathlib.Path, harness: str) -> pathlib.Path | None:
    """The directory this harness would load tiltrank from, or None.

    A Hermes config that cannot be parsed raises :class:`HermesConfigError`
    (unless a local copy wins first): "the config is broken" is not reported
    as "nothing is installed".
    """
    name = harness.lower()
    if name in ("hermes", "hermes-agent"):
        local = profile / HERMES_LOCAL_SKILL
        if local.is_dir():
            return local  # ~/.hermes/skills/ wins over external_dirs
        for configured in _hermes_external_dirs(profile):
            candidate = pathlib.Path(configured) / "tiltrank"
            if candidate.is_dir():
                return candidate
        return None
    if name == "pi":
        link = profile / PI_AGENT_DIR / "skills/tiltrank"
        return link if link.is_dir() else None
    if name in ("claude", "claude-code"):
        local = profile / ".claude/skills/tiltrank"
        return local if local.is_dir() else None
    raise ValueError(f"unknown harness: {harness!r}")


def check_loaded_skill(profile_dir, harness: str, checkout_root=None) -> dict:
    """Where the loaded skill lives and whether its bytes are this checkout's.

    Tool availability is a separate question: a harness can load the skill and
    the extension can be missing, or the reverse. This reports the skill only.
    """
    profile = pathlib.Path(profile_dir)
    checkout_skill = (
        pathlib.Path(checkout_root) / "skills/tiltrank"
        if checkout_root is not None
        else SKILL_DIR
    )
    config_error = ""
    try:
        location = _loaded_skill_dir(profile, harness)
    except HermesConfigError as exc:
        location, config_error = None, exc.detail
    expected = skill_digest(checkout_skill)
    digest = skill_digest(location) if location is not None else ""
    return {
        "location": str(location) if location is not None else "",
        "config_error": config_error,
        "digest": digest,
        "expected_digest": expected,
        "matches_checkout": location is not None and digest == expected,
        "issues": diagnose_profile(profile, harness, checkout_root=checkout_root),
    }


def _usable_binary(binary: object) -> bool:
    """True only for an existing executable file (not a directory, not a stub)."""
    try:
        path = os.fspath(binary)
    except TypeError:
        return False
    return os.path.isfile(path) and os.access(path, os.X_OK)


def install_qualification(binary, require: bool = False) -> dict:
    """Can this run claim install qualification credit?

    A missing or non-executable harness binary is an explicit skip with no
    credit unless it was required, in which case it is still no credit and no
    exception: the caller decides whether it fails its own job. A path that is
    merely non-None is not evidence that anything ran.
    """
    if binary is None:
        if require:
            return {
                "binary": None,
                "status": "required-missing",
                "qualified": False,
                "credit": False,
                "reason": "required binary was not found on PATH",
            }
        return {
            "binary": None,
            "status": "skipped",
            "qualified": False,
            "credit": False,
            "reason": "binary not found on PATH; check skipped",
        }
    if not _usable_binary(binary):
        return {
            "binary": str(binary),
            "status": "not-executable",
            "qualified": False,
            "credit": False,
            "reason": (
                f"{binary} is not an existing executable file; no qualification credit"
            ),
        }
    return {
        "binary": str(binary),
        "status": "available",
        "qualified": True,
        "credit": True,
        "reason": "executable binary supplied by the caller",
    }


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _real(path):
    return pathlib.Path(os.path.realpath(path))


def _empty_report(profile, issues: list[dict]) -> dict:
    return {
        "status": "broken",
        "profile": str(profile),
        "loaded_path": None,
        "loaded_path_status": "unknown",
        "candidates": [],
        "issues": issues,
    }


def _is_old_layout(path: pathlib.Path) -> bool:
    """True when a link resolves into the pre-package `.claude/skills/tiltrank`.

    Compared by trailing path components, so a target such as
    `.claude/skills/tiltrank-worktree/skills/tiltrank` (already the new layout)
    is not mistaken for it.
    """
    real = _real(path)
    # Only the entry itself may redirect (a symlink, or a Windows junction that
    # realpath follows). Comparing against abspath also fired when an ancestor
    # resolved elsewhere (Windows 8.3 TEMP, macOS /var -> /private/var), which
    # flagged a plain copy at ~/.claude/skills/tiltrank as an old link.
    moved = path.is_symlink() or real != _real(path.parent) / path.name
    return moved and real.parts[-3:] == (".claude", "skills", "tiltrank")


def _pi_extension_rel(path: pathlib.Path | None) -> str:
    """The extension file's path inside a pi source, for filter matching."""
    if path is not None and (path / "tiltrank.ts").is_file():
        return "tiltrank.ts"  # an extension-only source (the old ./extensions)
    return PI_EXTENSION_FILE


def _pi_extension_loads(package: PiPackage, path: pathlib.Path | None, loads) -> bool:
    """Whether pi would load tiltrank's extension from this packages[] entry.

    A remote source cannot be opened here, so only its filter is consulted. A
    local directory must actually hold the extension file: a package.json and a
    skill beside a missing `extensions/tiltrank.ts` supply no extension. A
    source that is the extension file itself needs no filter.
    """
    if path is None:
        return loads(package, "extensions", None, PI_EXTENSION_FILE)
    if path.is_file():
        return True
    rel = _pi_extension_rel(path)
    return (path / rel).is_file() and loads(package, "extensions", path, rel)


def inspect_host(host: str, home: pathlib.Path, environ, manifest=None) -> dict:
    """Inspect configured sources; a running session's actual load is not observable."""
    roots = {
        "claude": environ.get("CLAUDE_CONFIG_DIR") or home / ".claude",
        "hermes": environ.get("HERMES_HOME") or home / ".hermes",
        "pi": environ.get("PI_CODING_AGENT_DIR") or home / ".pi/agent",
    }
    try:
        root = _expand_user(roots[host])
    except PathExpansionError as exc:
        # One unresolvable override breaks this host's report, not the run.
        return _empty_report(
            exc.entry, [_path_expansion_issue(exc, f"{host} profile directory")]
        )
    issues = []
    candidates = []
    packages: list[tuple[PiPackage, pathlib.Path | None]] = []
    external_candidates = set()
    filter_errors: set[tuple[str, str]] = set()

    def pi_loads(package: PiPackage, kind: str, path, rel: str) -> bool:
        """`package.loads`, but a malformed glob is that package's config_error
        (the resource then counts as not loaded) rather than a crash."""
        try:
            return package.loads(kind, path, rel)
        except PiFilterError as exc:
            if (package.source, exc.pattern) not in filter_errors:
                filter_errors.add((package.source, exc.pattern))
                issues.append(
                    _issue(
                        "config_error",
                        root / "settings.json",
                        f"Correct the {kind} filter of pi package {package.source!r}: {exc}",
                    )
                )
            return False

    if host == "claude":
        candidates.append(root / "skills/tiltrank")
        plugins_file = root / "plugins/installed_plugins.json"
        plugins = _read_json(plugins_file)
        if plugins_file.exists() and not isinstance(plugins, dict):
            issues.append(
                _issue(
                    "config_error",
                    plugins_file,
                    "Correct the installed plugins JSON and restart Claude.",
                )
            )
        if isinstance(plugins, dict):
            entries = plugins.get("plugins", {})
            if isinstance(entries, dict):
                for name, installs in entries.items():
                    if name.split("@", 1)[0] == "tiltrank" and isinstance(
                        installs, list
                    ):
                        for install in installs:
                            if isinstance(install, dict) and isinstance(
                                install.get("installPath"), str
                            ):
                                candidates.append(
                                    pathlib.Path(install["installPath"])
                                    / "skills/tiltrank"
                                )
    elif host == "hermes":
        skill_root = root / "skills"
        candidates.extend(sorted(skill_root.glob("*/tiltrank")))
        candidates.append(skill_root / "tiltrank")
        try:
            config = root / "config.yaml"
            external = (
                _external_dir_entries(config.read_text(encoding="utf-8"))
                if config.is_file()
                else []
            )
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            external = []
            issues.append(
                _issue(
                    "config_error",
                    root / "config.yaml",
                    f"Correct the Hermes config: {exc}",
                )
            )
        seen_dirs: set[pathlib.Path] = set()
        for entry in external:
            try:
                directory = pathlib.Path(_expand_home(entry))
            except PathExpansionError as exc:
                issues.append(_path_expansion_issue(exc, "skills.external_dirs entry"))
                continue
            if not directory.is_absolute():
                directory = root / directory
            # Hermes scans a directory once however often the config lists it.
            if _real(directory) in seen_dirs:
                continue
            seen_dirs.add(_real(directory))
            if not directory.is_dir():
                issues.append(
                    _issue(
                        "missing_directory",
                        directory,
                        "Correct the skills.external_dirs entry in the Hermes config.",
                    )
                )
            else:
                candidates.append(directory / "tiltrank")
                external_candidates.add(directory / "tiltrank")
    else:
        candidates.append(root / "skills/tiltrank")
        settings = root / "settings.json"
        data = _read_json(settings)
        if settings.exists() and not isinstance(data, dict):
            issues.append(
                _issue(
                    "config_error",
                    settings,
                    "Correct the pi settings JSON and restart pi.",
                )
            )
        entries = data.get("packages", []) if isinstance(data, dict) else []
        for entry in entries if isinstance(entries, list) else []:
            package = PiPackage.from_entry(entry)
            if package is None:
                continue
            try:
                packages.append((package, _pi_local_path(package.source, settings)))
            except PathExpansionError as exc:
                issues.append(
                    _path_expansion_issue(exc, "packages[] entry in pi settings")
                )
        for package, path in packages:
            if (
                path
                and path.is_dir()
                and (path / PI_SKILL_FILE).is_file()
                and pi_loads(package, "skills", path, PI_SKILL_FILE)
            ):
                candidates.append(path / "skills/tiltrank")

    found = [p for p in candidates if (p / "SKILL.md").is_file()]
    for path in candidates:
        if path.is_symlink() and not path.exists():
            issues.append(
                _issue(
                    "broken_link", path, "Repair this link or install the skill again."
                )
            )
        if _is_old_layout(path):
            issues.append(
                _issue(
                    "old_link",
                    path,
                    "Update this link to the current skills/tiltrank package after preserving local edits.",
                )
            )
    if len(found) > 1:
        issues.append(
            _issue(
                "duplicate_discovery",
                found[0],
                "Keep one configured discovery source after preserving local edits.",
                paths=[str(p) for p in found],
            )
        )
    # A remote tiltrank package whose skill pi would load. Its files live in
    # pi's own install directories, which this check does not resolve, so the
    # package stays unverified even when a standalone copy elsewhere matches:
    # that copy is reported as a candidate with its own hashes, but it proves
    # nothing about what the configured package supplies.
    remote_pi = host == "pi" and any(
        path is None
        and _remote_package_name(package.source) == PI_PACKAGE_NAME
        and pi_loads(package, "skills", None, PI_SKILL_FILE)
        for package, path in packages
    )
    if remote_pi:
        issues.append(
            _issue(
                "source_unresolved",
                root / "settings.json",
                "Inspect the installed pi package location with pi and verify its skill files.",
            )
        )
    if (
        not found
        and not remote_pi
        and not any(
            i["code"] in ("broken_link", "config_error", "missing_directory")
            for i in issues
        )
    ):
        issues.append(
            _issue(
                "missing_skill",
                root,
                "Install tiltrank using the current install guide.",
            )
        )
    if host == "pi":
        # Presence means this extension, loaded: the right package (by name for
        # npm/git, by its files for a local path) and not filtered out.
        present = [
            (package, path)
            for package, path in packages
            if (
                _remote_package_name(package.source) == PI_PACKAGE_NAME
                if path is None
                else _is_tiltrank_dir(path)
            )
            and _pi_extension_loads(package, path, pi_loads)
        ]
        if not present:
            issues.append(
                _issue(
                    "missing_extension",
                    root / "settings.json",
                    "Install the root tiltrank package with pi, then restart pi.",
                )
            )
        legacy = [
            package.source
            for package, path in present
            if (path is not None and path.name == "extensions")
            or package.source.rstrip("/").endswith("/extensions")
        ]
        if legacy and len(present) > len(legacy):
            issues.append(
                _issue(
                    "legacy_extension_source",
                    root / "settings.json",
                    "Remove the old extension-only pi source after confirming the root package is installed.",
                    sources=legacy,
                )
            )

    if manifest is None:
        manifest = _read_json(SKILL_DIR / "release-manifest.json")
    expected = manifest.get("sha256", {}) if isinstance(manifest, dict) else {}
    if not isinstance(expected, dict) or any(
        not isinstance(expected.get(rel), str)
        or len(expected[rel]) != 64
        or any(c not in "0123456789abcdef" for c in expected[rel])
        for rel in DIGEST_FILES
    ):
        expected = {}
        issues.append(
            _issue(
                "manifest_unavailable",
                SKILL_DIR / "release-manifest.json",
                "Use a release that includes its SHA-256 manifest to verify integrity.",
            )
        )
    files = []
    for path in found:
        hashes = {}
        for rel in DIGEST_FILES:
            try:
                actual = hashlib.sha256((path / rel).read_bytes()).hexdigest()
            except OSError:
                actual = None
            hashes[rel] = {
                "sha256": actual,
                "expected": expected.get(rel),
                "matches": actual == expected[rel] if expected else None,
            }
            if actual is None:
                issues.append(
                    _issue(
                        "missing_file",
                        path / rel,
                        "Restore the missing skill file from the release.",
                    )
                )
            elif expected and actual != expected[rel]:
                issues.append(
                    _issue(
                        "stale_external"
                        if path in external_candidates
                        else "stale_shadow",
                        path / rel,
                        "Update this copy from the verified release after preserving local edits.",
                    )
                )
        files.append({"path": str(path), "realpath": str(_real(path)), "files": hashes})
    return {
        "status": "broken" if issues else "healthy",
        "profile": str(_real(root)),
        "loaded_path": None,
        "loaded_path_status": "unknown",
        "candidates": files,
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", choices=("claude", "hermes", "pi", "all"), default="all"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    hosts = ("claude", "hermes", "pi") if args.host == "all" else (args.host,)
    results = {}
    for host in hosts:
        if not shutil.which(host):
            results[host] = {"status": "absent", "issues": []}
        else:
            results[host] = inspect_host(host, pathlib.Path.home(), os.environ)
    report = {
        "limitation": "Filesystem inspection cannot prove what a running host loaded or that a model activates the skill.",
        "hosts": results,
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["limitation"])
        for host, result in results.items():
            print(f"{host}: {result['status']}")
            if result["status"] != "absent":
                print("  Loaded path: unknown")
                for candidate in result["candidates"]:
                    print(
                        f"  Candidate: {candidate['path']} (realpath: {candidate['realpath']})"
                    )
                    for name, digest in candidate["files"].items():
                        print(
                            f"    {name}: SHA-256 {digest['sha256']}; expected {digest['expected']}; match {digest['matches']}"
                        )
            for issue in result["issues"]:
                print(f"  {issue['code']}: {issue['path']} — {issue['recovery']}")
    statuses = {r["status"] for r in results.values()}
    return 1 if "broken" in statuses else 2 if "absent" in statuses else 0


if __name__ == "__main__":
    raise SystemExit(main())
