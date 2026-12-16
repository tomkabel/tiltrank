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
        # Podman has no tmpfs uid=/gid= option; U makes the home the user's.
        self.assertIn("--tmpfs=/home/trial:rw,U,mode=700", create)
        self.assertEqual(
            calls[2], ["podman", "exec", IDENT, "cli", "README URL and task"]
        )
        name = next(a.split("=", 1)[1] for a in create if a.startswith("--name="))
        self.assertRegex(name, r"^tiltrank-onboarding-[0-9a-f]{16}$")
        self.assertEqual(
            calls[3], ["podman", "rm", "--force", "--time=0", "--ignore", name]
        )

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
            self.assertEqual(
                calls[-1][:5], ["podman", "rm", "--force", "--time=0", "--ignore"]
            )

    def test_cleanup_when_create_fails_after_storing_the_container(self):
        """A create that times out, errors or prints garbage may still have
        stored the container. It is removed by the name chosen up front, and
        the original error is the one raised."""
        failures = {
            "timeout": subprocess.TimeoutExpired(["podman", "create"], 60),
            "error": subprocess.CalledProcessError(125, ["podman", "create"]),
            "bad id": None,
        }
        for label, error in failures.items():
            calls = []

            def command(argv, **kwargs):
                calls.append(argv)
                if argv[1] == "create":
                    if error is not None:
                        raise error
                    return subprocess.CompletedProcess(argv, 0, "not-an-id\n", "")
                if argv[1] == "rm":
                    raise subprocess.CalledProcessError(1, argv)  # cleanup failure
                return subprocess.CompletedProcess(argv, 0, "", "")

            sandbox = Sandbox(IMAGE, command)
            expected = type(error) if error is not None else RuntimeError
            with self.subTest(label), self.assertRaises(expected):
                with sandbox:
                    self.fail("body ran without a container")
            self.assertIn(f"--name={sandbox.name}", calls[0])
            self.assertEqual(
                calls[-1],
                ["podman", "rm", "--force", "--time=0", "--ignore", sandbox.name],
            )
            self.assertIsNone(sandbox.ident)

    def test_image_must_be_pinned(self):
        with self.assertRaises(ValueError):
            Sandbox("image:latest")


if __name__ == "__main__":
    unittest.main()
