"""Disposable Podman container lifecycle for onboarding observation adapters.

This module does not supply an observation adapter or produce trial evidence.
"""

import re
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

    def __enter__(self):
        result = self.command(
            [
                "podman",
                "create",
                "--pull=never",
                "--read-only",
                "--cap-drop=all",
                "--security-opt=no-new-privileges",
                "--pids-limit=256",
                "--user=1000:1000",
                "--tmpfs=/home/trial:rw,uid=1000,gid=1000,mode=700",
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
        self.ident = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{64}", self.ident):
            self.ident = None
            raise RuntimeError("invalid container ID")
        try:
            self.command(
                ["podman", "start", self.ident],
                capture_output=True,
                text=True,
                check=True,
                timeout=60,
            )
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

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
            ident, self.ident = self.ident, None
            self.command(
                ["podman", "rm", "--force", ident],
                capture_output=True,
                text=True,
                check=True,
                timeout=60,
            )
