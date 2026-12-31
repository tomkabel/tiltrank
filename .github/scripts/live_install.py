#!/usr/bin/env python3
"""Run one documented install route in a throwaway home and write a receipt.

    live_install.py resolve --ref refs/heads/main
    live_install.py tools --route pi --prefix DIR [--latest]
    live_install.py run --route pi --prefix DIR --ref REF --sha SHA --out FILE

The commands install the published default branch, never this checkout. The
checkout supplies only the reviewed matrix, the demo payload and the expected
hashes. No model is called and no credential reaches a host CLI.
"""

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / ".github/live-install-matrix.json"
REPOSITORY = "https://github.com/tomkabel/tiltrank"
SKILL = "skills/tiltrank"
EXTENSION = "extensions/tiltrank.ts"
ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")
SHA = re.compile(r"[0-9a-f]{40}\Z")
CACHES = {"__pycache__", ".ruff_cache"}
SYSTEM = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
WINDOWS = SYSTEM == "windows"
# Where each host keeps user skills, and the JSON file its installer edits.
HOSTS = {
    "pi": (".pi/agent", ".pi/agent/settings.json", {"theme": "dark"}),
    "claude": (".claude", ".claude/settings.json", {"env": {"SENTINEL": "1"}}),
    "codex": (".agents", ".agents/.skill-lock.json", None),
    "hermes": (
        "AppData/Local/hermes" if WINDOWS else ".hermes",
        ".agents/.skill-lock.json",
        None,
    ),
}
# What a correct install shows. The receipt judge uses the same values.
PI = {"skill": 1, "panel": 1, "tool": 1, "factories": 0}
SCORER = {
    "exit_status": 0,
    "ranked": 3,
    "excluded": 1,
    "first": "Signed cookies",
    "excluded_label": "Managed auth SaaS",
    "invalid_score_exit": 1,
}
FOREIGN_LOCK = {
    "version": 3,
    "skills": {
        "unrelated": {
            "source": "example/unrelated",
            "sourceType": "github",
            "sourceUrl": "https://github.com/example/unrelated.git",
            "skillPath": "skills/unrelated/SKILL.md",
            "skillFolderHash": "0" * 40,
            "installedAt": "2026-01-01T00:00:00.000Z",
            "updatedAt": "2026-01-01T00:00:00.000Z",
        }
    },
}


class InstallError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise InstallError(message)


def utc_now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_matrix(path=MATRIX):
    """Return (core, cells): one cell per route and OS, tool pins filled in."""
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    cells = [
        {
            **cell,
            "os": system,
            "tools": {name: spec["tools"][name] for name in cell["tools"]},
        }
        for system in spec["core"]["os"]
        for cell in spec["cells"]
        if system in cell["os"]
    ]
    return spec["core"], cells


def find_cell(route, system=SYSTEM):
    for cell in load_matrix()[1]:
        if (cell["route"], cell["os"]) == (route, system):
            return cell
    raise InstallError(f"no reviewed cell for {route} on {system}")


def installed_hash(path):
    """Git for Windows checks text out with CRLF, so that alone is no difference."""
    data = path.read_bytes()
    return sha256(data.replace(b"\r\n", b"\n") if WINDOWS else data)


def source_hashes(sha, route, root=ROOT):
    """Hash the shipped files at a commit, straight from git."""
    require(SHA.fullmatch(sha), "invalid source SHA")
    paths = [SKILL] + ([EXTENSION] if route == "pi" else [])
    data = subprocess.run(
        # Without the setting, archive on Windows converts to CRLF like checkout.
        ["git", "-C", str(root), "-c", "core.autocrlf=false", "archive"]
        + ["--format=tar", sha, *paths],
        check=True,
        capture_output=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return {m.name: sha256(tar.extractfile(m).read()) for m in tar if m.isfile()}


def resolve(ref):
    """The commit a branch or tag points at on the public repository now."""
    out = subprocess.run(
        ["git", "ls-remote", REPOSITORY, ref, ref + "^{}"],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout
    found = dict(reversed(line.split("\t")) for line in out.splitlines())
    sha = found.get(ref + "^{}") or found.get(ref)
    require(sha and SHA.fullmatch(sha), f"cannot resolve {ref}")
    return sha


# --- tools ---------------------------------------------------------------


def executable(argv, path=None):
    """Windows launchers are `npm.cmd`, which only a full path starts."""
    return [shutil.which(argv[0], path=path) or argv[0], *argv[1:]]


def tool_dirs(prefix):
    """Where npm puts launchers under a prefix, and Hermes's own environment."""
    if WINDOWS:
        return [prefix, prefix / "hermes-src/.venv/Scripts"]
    return [prefix / "bin", prefix / "hermes-src/.venv/bin"]


def checked(argv, **kwargs):
    print("+", " ".join(map(str, argv)), flush=True)
    return subprocess.run(executable(argv), check=True, timeout=600, **kwargs)


def install_npm(pin, prefix, latest):
    version = pin["version"]
    if latest:
        version = checked(
            ["npm", "view", pin["npm"], "version"], capture_output=True, text=True
        ).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        checked(["npm", "pack", "--silent", f"{pin['npm']}@{version}"], cwd=tmp)
        tarballs = list(Path(tmp).glob("*.tgz"))
        require(len(tarballs) == 1, f"expected one tarball for {pin['npm']}")
        digest = sha256(tarballs[0].read_bytes())
        require(
            latest or digest == pin["digest"],
            f"{pin['npm']}@{version} has digest {digest}, reviewed {pin['digest']}",
        )
        checked(
            ["npm", "install", "-g", "--prefix", str(prefix), "--no-audit"]
            + ["--no-fund", "--ignore-scripts", str(tarballs[0])]
        )
    if pin["npm"] == "@anthropic-ai/claude-code":
        # Its postinstall unpacks the binary. Newer npm blocks install scripts,
        # so all are off and this one is run by name.
        modules = "node_modules" if WINDOWS else "lib/node_modules"
        package = prefix / modules / pin["npm"]
        checked(["node", "install.cjs"], cwd=package)
    return {**pin, "version": version, "digest": digest}


def newest_release(listing):
    """(version, commit) of the highest vX.Y.Z tag in `git ls-remote` output."""
    tags = {}
    for line in listing.splitlines():
        sha, ref = line.split("\t")
        # Hermes also has older date tags such as v2026.9.24; those are not versions.
        match = re.fullmatch(r"refs/tags/v(\d{1,3})\.(\d+)\.(\d+)(\^\{\})?", ref)
        # The peeled line of an annotated tag follows it and wins.
        if match:
            tags[tuple(map(int, match.groups()[:3]))] = sha
    require(tags, "no release tag found")
    newest = max(tags)
    return ".".join(map(str, newest)), tags[newest]


def install_hermes(pin, prefix, latest):
    version, commit = pin["version"], pin["digest"]
    if latest:
        out = checked(
            ["git", "ls-remote", "--tags", pin["git"], "v*"],
            capture_output=True,
            text=True,
        ).stdout
        version, commit = newest_release(out)
    source = prefix / "hermes-src"
    checked(["git", "init", "-q", str(source)])
    git = ["git", "-C", str(source)]
    checked([*git, "fetch", "-q", "--depth", "1", pin["git"], commit])
    checked([*git, "checkout", "-q", "FETCH_HEAD"])
    checked(["uv", "sync", "--quiet", "--frozen", "--no-dev", "--project", str(source)])
    return {**pin, "version": version, "digest": commit}


def install_tools(route, prefix, latest=False):
    prefix = Path(prefix).resolve()
    prefix.mkdir(parents=True, exist_ok=True)
    installed = {}
    for name, pin in find_cell(route)["tools"].items():
        install = install_npm if "npm" in pin else install_hermes
        installed[name] = install(pin, prefix, latest)
        if latest and installed[name]["version"] != pin["version"]:
            print(f"::notice::{name} {pin['version']} -> {installed[name]['version']}")
    (prefix / "tools.json").write_text(json.dumps(installed), encoding="utf-8")


# --- one route -----------------------------------------------------------


def prune(value):
    """Drop empty containers: `{"packages": []}` means the same as `{}`."""
    if isinstance(value, dict):
        value = {k: prune(v) for k, v in value.items()}
        return {k: v for k, v in value.items() if v not in ({}, [])}
    return value


def semantic_diff(before, after, path=""):
    if isinstance(before, dict) and isinstance(after, dict):
        return [
            line
            for key in sorted(set(before) | set(after))
            for line in semantic_diff(before.get(key), after.get(key), f"{path}/{key}")
        ]
    return [] if before == after else [path or "/"]


def codex_skill_paths(text):
    """Paths of every `tiltrank` entry in Codex's model-visible skill list."""
    roots = dict(re.findall(r"- `(r\d+)` = `([^`]+)`", text))
    found = []
    for path in re.findall(r"(?m)^- tiltrank: .*\(file: ([^)]+)\)", text):
        head, _, tail = path.partition("/")
        found.append(f"{roots[head]}/{tail}" if head in roots else path)
    return found


class Route:
    def __init__(self, cell, prefix, base):
        self.cell, self.route = cell, cell["route"]
        self.prefix = Path(prefix).resolve()
        self.base = Path(base).resolve()
        self.home = self.base / "home with spaces"
        if WINDOWS and self.route == "codex":
            self.home = self.runner_profile()
        self.project = self.base / "consumer project"
        self.project.mkdir(parents=True)
        self.steps = []
        root, config, seed = HOSTS[self.route]
        self.config = self.home / config
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.seed = FOREIGN_LOCK if seed is None else seed
        self.config.write_text(json.dumps(self.seed), encoding="utf-8")
        host = self.home / root
        self.sentinels = {
            "skill": host / "skills/unrelated/SKILL.md",
            "package": host / "unrelated-package/package.json",
            "external": self.base / "external/notes.txt",
        }
        for name, path in self.sentinels.items():
            path.parent.mkdir(parents=True)
            path.write_text(
                f"---\nname: unrelated\ndescription: Sentinel {name}.\n---\nKeep.\n",
                encoding="utf-8",
            )
        self.env = {
            "PATH": os.pathsep.join(
                [*map(str, tool_dirs(self.prefix)), os.environ["PATH"]]
            ),
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "LANG": "C.UTF-8",
            "TERM": "dumb",
            "CI": "1",
            "DISABLE_TELEMETRY": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_TERMINAL_PROMPT": "0",
            # `npx skills` then finds the pinned copy, not whatever is newest.
            "npm_config_prefix": str(self.prefix),
        }
        if WINDOWS:
            keep = ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR")
            keep += ("PROGRAMFILES", "PROGRAMDATA", "NUMBER_OF_PROCESSORS")
            self.env.update({k: os.environ[k] for k in keep if k in os.environ})
            for name, folder in (
                ("APPDATA", "AppData/Roaming"),
                ("LOCALAPPDATA", "AppData/Local"),
                ("TEMP", "AppData/Local/Temp"),
                ("TMP", "AppData/Local/Temp"),
            ):
                (self.home / folder).mkdir(parents=True, exist_ok=True)
                self.env[name] = str(self.home / folder)
            # Redirected output is otherwise the ANSI code page.
            self.env["PYTHONUTF8"] = "1"

    @staticmethod
    def runner_profile():
        """Codex asks Windows for the profile folder, so no variable moves it.

        The route then has to write to the real one. Only a CI machine that is
        thrown away afterwards, with no agent files yet, is safe for that.
        """
        home = Path.home().resolve()
        require(
            os.environ.get("GITHUB_ACTIONS") == "true"
            and not (home / ".agents").exists()
            and not (home / ".codex").exists(),
            "codex on Windows needs a disposable CI profile",
        )
        return home

    def sentinel_hashes(self):
        return {
            name: sha256(path.read_bytes()) if path.is_file() else "missing"
            for name, path in self.sentinels.items()
        }

    def command(self, argv, stdin="", ok=(0,)):
        try:
            done = subprocess.run(
                executable(argv, self.env["PATH"]),
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.env,
                cwd=self.project,
                timeout=180,
            )
            code, out, err = done.returncode, done.stdout, done.stderr
        except (OSError, subprocess.TimeoutExpired) as exc:
            code, out, err = None, "", str(exc)
        tail = ANSI.sub("", out + err).replace(str(self.base), "<scratch>")[-1500:]
        self.steps.append({"argv": argv, "exit_status": code, "tail": tail})
        print(f"[{code}] {' '.join(argv)}", flush=True)
        require(code in ok, f"{' '.join(argv)} exited {code}: {tail[-500:]}")
        return out

    def check_versions(self):
        """The pinned binaries run, and nothing on the machine shadows them."""
        for name, pin in self.cell["tools"].items():
            if name == "skills":
                argv = ["npx", "skills", "--version"]
            else:
                argv = [name, "--version"]
                where = shutil.which(name, path=self.env["PATH"])
                require(
                    where and Path(where).parent in tool_dirs(self.prefix),
                    f"{name} is not the pinned binary: {where}",
                )
            out = self.command(argv)
            # A Hermes source checkout reports its commit, not a version.
            want = pin["digest"][:7] if "git" in pin else pin["version"] + r"(?![\d.])"
            require(
                re.search(rf"(?<![\d.]){want}", out),
                f"{name} is not version {pin['version']}: {out[:200]}",
            )

    def discover(self):
        """Ask the host what it loads. Returns (skill directories, pi counts)."""
        return getattr(self, "discover_" + self.route)()

    def discover_pi(self):
        sys.path.insert(0, str(ROOT / SKILL / "scripts"))
        from test_install_contract import PI_PROBE

        probe = self.base / "probe.ts"
        probe.write_text(PI_PROBE, encoding="utf-8")
        out = self.command(
            ["pi", "--offline", "--mode", "rpc", "--no-session", "-e", str(probe)],
            '{"type":"get_commands"}\n{"type":"prompt","message":"/tiltrank-probe"}\n',
        )
        commands = tools = None
        for line in out.splitlines():
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("command") == "get_commands":
                commands = message["data"]["commands"]
            text = message.get("message")
            if isinstance(text, str) and text.startswith("TILTRANK_PROBE "):
                tools = json.loads(text.split(" ", 1)[1])["tools"]
        require(commands is not None and tools is not None, "pi reported no inventory")
        skills = [c for c in commands if c["name"] == "skill:tiltrank"]
        panels = [c for c in commands if c["name"] == "panel"]
        asks = [t for t in tools if t["name"] == "tiltrank"]
        output = out + self.steps[-1]["tail"]
        found = {
            "skill": len(skills),
            "panel": len(panels),
            "tool": len(asks),
            # A test file loaded as an extension prints node:test results.
            "factories": len(
                re.findall(r"Failed to load extension|(?m:^# tests \d+)", output)
            ),
        }
        folders = [Path(s["sourceInfo"]["path"]).parent for s in skills]
        for folder in folders:
            package = folder.parents[1]
            require(
                all(
                    Path(x) == package / EXTENSION
                    for x in [c["sourceInfo"]["path"] for c in panels]
                    + [t["path"] for t in asks]
                ),
                "pi loaded the menu from a different package",
            )
        return folders, found

    def discover_claude(self):
        plugins = json.loads(self.command(["claude", "plugin", "list", "--json"]))
        found = []
        for plugin in plugins:
            if plugin["id"].split("@")[0] == "tiltrank" and plugin["enabled"]:
                details = self.command(["claude", "plugin", "details", plugin["id"]])
                require(
                    re.search(r"Skills \(1\)\s+tiltrank\b", details),
                    "claude does not list exactly the tiltrank skill",
                )
                found += Path(plugin["installPath"]).rglob("tiltrank/SKILL.md")
        return [path.parent for path in found], None

    def discover_codex(self):
        items = json.loads(self.command(["codex", "debug", "prompt-input"]))
        texts = []

        def walk(value):
            if isinstance(value, dict):
                value = list(value.values())
            if isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, str):
                texts.append(value)

        walk(items)
        text = "\n".join(texts)
        # Without this, a changed output format would read as "not installed".
        require("- unrelated: " in text, "codex did not list the sentinel skill")
        return [Path(p).parent for p in codex_skill_paths(text)], None

    def discover_hermes(self):
        table = self.command(["hermes", "skills", "list", "--enabled-only"])
        require(re.search(r"│\s*unrelated\s*│", table), "hermes lost the sentinel")
        rows = len(re.findall(r"│\s*tiltrank\s*│", table))
        skills = self.home / HOSTS["hermes"][0] / "skills"
        folders = [path.parent for path in skills.rglob("tiltrank/SKILL.md")]
        require(rows == len(folders), f"hermes lists {rows} of {len(folders)} copies")
        return folders, None

    def loaded_hashes(self, folder):
        """Hash every installed file; extra and missing files both show up."""
        folder = folder.resolve()
        require(folder.is_relative_to(self.home), f"loaded outside the home: {folder}")
        hashes = {
            f"{SKILL}/{path.relative_to(folder).as_posix()}": installed_hash(path)
            for path in folder.rglob("*")
            if path.is_file() and not CACHES & set(path.parts)
        }
        if self.route == "pi":
            hashes[EXTENSION] = installed_hash(folder.parents[1] / EXTENSION)
        return hashes

    def score(self, folder):
        script = str(folder / "scripts/rubric.py")
        payload = json.loads(
            (ROOT / "docs/demo/payload.json").read_text(encoding="utf-8")
        )
        argv = [sys.executable, script, "--json"]
        result = json.loads(self.command(argv, json.dumps(payload)))
        payload["choices"][0]["scores"]["reversibility"] = 87
        self.command(argv, json.dumps(payload), ok=(0, 1, 2))
        return {
            "exit_status": 0,
            "ranked": len(result["ranked"]),
            "excluded": len(result["excluded"]),
            "first": result["ranked"][0]["label"],
            "excluded_label": result["excluded"][0]["label"],
            "invalid_score_exit": self.steps[-1]["exit_status"],
        }

    def execute(self, receipt, expected):
        self.check_versions()
        before = self.sentinel_hashes()
        counts = receipt["registrations"] = {}

        def observe(stage, want):
            folders, pi = self.discover()
            counts[stage] = len(folders)
            require(
                len(folders) == want, f"{stage}: {len(folders)} registrations, {want=}"
            )
            if pi:
                expect = PI if want else dict.fromkeys(PI, 0)
                require(pi == expect, f"{stage}: pi loaded {pi}")
            if not want:
                return None
            if pi:
                receipt["pi_discovery"] = pi
            receipt["loaded_hashes"] = self.loaded_hashes(folders[0])
            changed = semantic_diff(expected, receipt["loaded_hashes"])
            require(not changed, f"{stage}: loaded files differ from source: {changed}")
            return folders[0]

        def perform(action):
            for argv in self.cell[action]:
                self.command(argv)

        observe("initial", 0)
        perform("install")
        scorer = receipt["scorer"] = self.score(observe("install", 1))
        require(scorer == SCORER, f"unexpected scorer result: {scorer}")
        perform("install")
        observe("repeat", 1)
        perform("remove")
        observe("remove", 0)
        perform("install")
        observe("reinstall", 1)
        perform("remove")
        after = self.sentinel_hashes()
        receipt["sentinels"] = {k: [before[k], after[k]] for k in before}
        require(before == after, "a sentinel file changed")
        config = json.loads(self.config.read_text(encoding="utf-8"))
        receipt["semantic_diff"] = semantic_diff(prune(self.seed), prune(config))
        require(not receipt["semantic_diff"], f"config: {receipt['semantic_diff']}")


def run_route(cell, prefix, ref, sha, expected, context, resolver=resolve):
    """Run every step and return the receipt, failed or not."""
    receipt = {
        **{k: cell[k] for k in ("route", "os", "scope", "tools", "install", "remove")},
        **context,
        "sha": sha,
        "utc": utc_now(),
        "status": "failure",
        "exit_status": 1,
    }
    # Hermes can still be writing in the background when its command returns, so
    # a leftover scratch file must not cost the receipt.
    with tempfile.TemporaryDirectory(
        prefix="live-install-", ignore_cleanup_errors=True
    ) as tmp:
        route = None
        try:
            route = Route(cell, prefix, tmp)
            receipt["resolved_before"] = resolver(ref)
            require(receipt["resolved_before"] == sha, f"{ref} moved before the run")
            route.execute(receipt, expected)
            receipt["resolved_after"] = resolver(ref)
            require(receipt["resolved_after"] == sha, f"{ref} moved during the run")
            receipt.update(status="success", exit_status=0)
        except (InstallError, subprocess.SubprocessError) as exc:
            receipt["error"] = str(exc)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            receipt["error"] = f"unreadable host output: {exc!r}"
        receipt["steps"] = route.steps if route else []
        receipt["utc"] = utc_now()
    return receipt


def run_url():
    env = os.environ
    return "{}/{}/actions/runs/{}".format(
        env.get("GITHUB_SERVER_URL", "https://github.com"),
        env.get("GITHUB_REPOSITORY", "local/local"),
        env.get("GITHUB_RUN_ID", "0"),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("resolve")
    sub.add_argument("--ref", required=True)
    sub = commands.add_parser("tools")
    sub.add_argument("--route", required=True)
    sub.add_argument("--prefix", type=Path, required=True)
    sub.add_argument("--latest", action="store_true")
    sub = commands.add_parser("run")
    sub.add_argument("--route", required=True)
    sub.add_argument("--prefix", type=Path, required=True)
    sub.add_argument("--ref", required=True)
    sub.add_argument("--sha", required=True)
    sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "resolve":
        print(resolve(args.ref))
        return 0
    if args.command == "tools":
        install_tools(args.route, args.prefix, args.latest)
        return 0
    cell = find_cell(args.route)
    # What `tools` really installed: the pins, or the newest for a drift run.
    # The aggregate compares this with the reviewed pins.
    cell["tools"] = json.loads((args.prefix / "tools.json").read_text(encoding="utf-8"))
    receipt = run_route(
        cell,
        args.prefix,
        args.ref,
        args.sha,
        source_hashes(args.sha, args.route),
        {
            "event": os.environ.get("GITHUB_EVENT_NAME", "local"),
            "ref": os.environ.get("GITHUB_REF", "local"),
            "run_url": run_url(),
        },
    )
    args.out.write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    if receipt["status"] != "success":
        print(f"::error::{args.route}: {receipt['error']}")
        return 1
    print(f"{args.route}: install, repeat, remove and reinstall passed at {args.sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
