"""Disposable Podman container lifecycle for onboarding observation adapters.

This module does not supply an observation adapter or produce trial evidence.
"""

import re
import secrets
import subprocess


class Sandbox:
    """A fresh image-backed container; execute commands through a narrow adapter."""

    def __init__(self, image, command=subprocess.run):
        if not isinstance(image, str) or not re.fullmatch(
            r"[^\s@]+@sha256:[0-9a-f]{64}", image
        ):
            raise ValueError("a digest-pinned local container image is required")
        self.image = image
        self.command = command
        self.ident = None
        # Named before creation: if `podman create` times out or fails after
        # Podman has stored the container, there is no ID to remove it by.
        self.name = f"tiltrank-onboarding-{secrets.token_hex(8)}"

    def __enter__(self):
        try:
            self._create_and_start()
        except BaseException:
            self.ident = None
            self._remove(check=False)
            raise
        return self

    def _create_and_start(self):
        result = self.command(
            [
                "podman",
                "create",
                f"--name={self.name}",
                "--pull=never",
                "--read-only",
                "--cap-drop=all",
                "--security-opt=no-new-privileges",
                "--pids-limit=256",
                "--user=1000:1000",
                # Podman rejects tmpfs uid=/gid= (a Docker option); U chowns
                # the mount to the --user above.
                "--tmpfs=/home/trial:rw,U,mode=700",
                "--tmpfs=/tmp:rw,mode=1777",
                "--env=HOME=/home/trial",
                "--env=TILTRANK_LOG=/home/trial/decisions.log",
                "--env=TILTRANK_LOG_BASE=/home/trial",
                "--workdir=/home/trial",
                "--entrypoint=/bin/sleep",
                self.image,
                "infinity",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        ident = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{64}", ident):
            raise RuntimeError("invalid container ID")
        self.ident = ident
        self.command(
            ["podman", "start", self.ident],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )

    def _remove(self, *, check):
        """Remove the container by name; --ignore covers one never created.

        On a failure path check is False and errors are swallowed, so the
        original exception is the one the caller sees.
        """
        try:
            self.command(
                # --time=0: sleep as PID 1 ignores SIGTERM, so the default
                # 10 s grace period is always spent waiting for nothing.
                ["podman", "rm", "--force", "--time=0", "--ignore", self.name],
                capture_output=True,
                text=True,
                check=check,
                timeout=60,
            )
        except Exception:
            if check:
                raise

    def run(self, argv, *, timeout=900):
        if not self.ident or not argv or not all(isinstance(arg, str) for arg in argv):
            raise ValueError("started container and command arguments required")
        return self.command(
            ["podman", "exec", self.ident, *argv],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def __exit__(self, exc_type, exc, traceback):
        if self.ident:
            self.ident = None
            # A failing body keeps its own exception; a clean exit must not
            # report success while the container is still on the host.
            self._remove(check=exc_type is None)
