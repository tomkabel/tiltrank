"""Test container lifecycle with a fake command adapter, without a container."""

import subprocess
import unittest

from onboarding_sandbox import Sandbox

IMAGE = "example.invalid/trial@sha256:" + "a" * 64
IDENT = "b" * 64


class SandboxTests(unittest.TestCase):
    def test_fresh_container_and_cleanup(self):
        calls = []

        def command(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(
                argv, 0, IDENT + "\n" if argv[1] == "create" else "", ""
            )

        with Sandbox(IMAGE, command) as sandbox:
            sandbox.run(["cli", "README URL and task"])
        self.assertEqual([c[1] for c in calls], ["create", "start", "exec", "rm"])
        create = calls[0]
        self.assertIn("--pull=never", create)
        self.assertIn("--read-only", create)
        self.assertFalse(
            any(arg.startswith(("--volume", "--mount", "-v")) for arg in create)
        )
        self.assertIn("--env=HOME=/home/trial", create)
        self.assertEqual(
            calls[2], ["podman", "exec", IDENT, "cli", "README URL and task"]
        )
        self.assertEqual(calls[3], ["podman", "rm", "--force", IDENT])

    def test_cleanup_on_start_or_execution_failure(self):
        for fail in ("start", "exec"):
            calls = []

            def command(argv, **kwargs):
                calls.append(argv)
                if argv[1] == fail:
                    raise subprocess.TimeoutExpired(argv, 1)
                return subprocess.CompletedProcess(
                    argv, 0, IDENT if argv[1] == "create" else "", ""
                )

            with self.subTest(fail=fail), self.assertRaises(subprocess.TimeoutExpired):
                with Sandbox(IMAGE, command) as sandbox:
                    sandbox.run(["cli"])
            self.assertEqual(calls[-1], ["podman", "rm", "--force", IDENT])

    def test_image_must_be_pinned(self):
        with self.assertRaises(ValueError):
            Sandbox("image:latest")


if __name__ == "__main__":
    unittest.main()
