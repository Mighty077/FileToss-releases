#!/usr/bin/env python3
"""Tests for the verify helper scripts. Run: python3 -m unittest .github/scripts/test_scripts.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import report  # noqa: E402
import seal  # noqa: E402
import update_channel  # noqa: E402


class RedactTest(unittest.TestCase):
    def test_tokens_are_removed(self):
        text = "\n".join([
            "token github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz",
            "classic ghp_abcdefghijklmnopqrstuvwxyz0123456789",
            "docker dckr_pat_abcdefghijklmnopqrstuvw",
            "key AGE-SECRET-KEY-1QQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQQ",
            "Authorization: Bearer abc.def",
            "url https://x-access-token:s3cret@github.com/a/b",
        ])
        out = seal.redact(text)
        for secret in ("github_pat_11", "ghp_abc", "dckr_pat_abc", "AGE-SECRET-KEY-1Q", "abc.def", "s3cret"):
            self.assertNotIn(secret, out)
        self.assertIn("Authorization: [redacted]", out)

    def test_normal_text_is_kept(self):
        line = "error[E0308]: mismatched types --> src/main.rs:12:5"
        self.assertEqual(seal.redact(line), line)


class CollectTest(unittest.TestCase):
    def test_failed_and_passed_steps(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "00-npm-ci.log").write_text("ok")
            Path(d, "01-npm-test.failed").write_text("boom ghp_abcdefghijklmnopqrstuvwxyz0123456789")
            text = seal.collect(Path(d), "web")
        self.assertIn("Passed before the failure: npm-ci", text)
        self.assertIn("boom [redacted GitHub token]", text)

    def test_setup_failure_without_logs(self):
        text = seal.collect(Path("/nonexistent"), "server")
        self.assertIn("failed in a setup step", text)


class SealRoundTripTest(unittest.TestCase):
    def test_encrypt_then_decrypt(self):
        try:
            from pyrage import x25519
        except ImportError:
            self.skipTest("pyrage is not installed")
        identity = x25519.Identity.generate()
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d, "logs")
            logs.mkdir()
            Path(logs, "00-cargo-test.failed").write_text("assertion failed")
            os.environ["LOG_PUBLIC_KEY"] = str(identity.to_public())
            os.environ["LOG_PRIVATE_KEY"] = f"# created: now\n{identity}\n"
            seal.seal(str(logs), str(Path(d, "sealed", "server.age")), "server")
            self.assertNotIn(b"assertion", Path(d, "sealed", "server.age").read_bytes())
            seal.open_all(str(Path(d, "sealed")), str(Path(d, "opened")))
            self.assertIn("assertion failed", Path(d, "opened", "server.log").read_text())


class LayoutTest(unittest.TestCase):
    def test_parts_fit_in_a_comment(self):
        text = "".join(f"line {i} " + "x" * 200 + "\n" for i in range(2000))
        parts, note = report.log_parts([("web", text)])
        self.assertIsNone(note)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part), report.MAX_BODY - 200)
        joined = "".join(p.split("text\n", 1)[1].rsplit("\n```", 1)[0] + "\n" for p in parts)
        self.assertEqual(joined, text)

    def test_long_line_is_split(self):
        chunks = report.split_text("a" * 25 + "\n", budget=10)
        self.assertEqual(chunks, ["a" * 10, "a" * 10, "aaaaa\n"])

    def test_fence_is_longer_than_backticks_in_log(self):
        parts, _ = report.log_parts([("web", "before ```` after")])
        self.assertIn("`````text\n", parts[0])
        self.assertTrue(parts[0].endswith("`````"))

    def test_huge_logs_keep_head_and_tail(self):
        text = ("y" * 1000 + "\n") * 2000   # about 2 MB
        parts, note = report.log_parts([("docker", text)])
        self.assertEqual(len(parts), report.MAX_COMMENTS)
        self.assertIn("part 1 of", parts[0])
        self.assertIn("are left out", note)

    def test_summary_table(self):
        table = report.summary_table([("Rust Server", "success"), ("Desktop (windows-x64)", "failure"), ("Web", None)])
        self.assertIn("| Rust Server | ✅ passed |", table)
        self.assertIn("| Desktop (windows-x64) | ❌ failed |", table)
        self.assertIn("did not finish", table)


class JobSelectionTest(unittest.TestCase):
    JOBS = [("Check the release tag", "success"), ("Verify / Start", "success"), ("Verify / Rust Server", "failure"),
            ("Verify / Report", "success"), ("Build desktop (macos-arm64)", "success"), ("Report", None)]

    def test_called_workflow_keeps_its_own_jobs(self):
        self.assertEqual(report.select_jobs(self.JOBS, prefix="Verify / "), [("Rust Server", "failure")])

    def test_release_report_skips_verify_jobs(self):
        self.assertEqual(report.select_jobs(self.JOBS, exclude="Verify / "),
                         [("Check the release tag", "success"), ("Build desktop (macos-arm64)", "success")])

    def test_markers_differ_by_kind(self):
        os.environ["REPORT_KIND"] = "Release"
        try:
            self.assertEqual(report.marker(7, 1, 0), "<!-- filetoss-release run=7 attempt=1 part=0 -->")
        finally:
            del os.environ["REPORT_KIND"]
        self.assertEqual(report.marker(7), "<!-- filetoss-verify run=7 -->")


class QuietRunnerTest(unittest.TestCase):
    def run_q(self, d, *cmd):
        env = dict(os.environ, VERIFY_LOGS=d)
        return subprocess.run(["bash", str(HERE / "q.sh"), *cmd], env=env, capture_output=True, text=True)

    def test_output_stays_out_of_the_public_log(self):
        with tempfile.TemporaryDirectory() as d:
            ok = self.run_q(d, "say hi", "bash", "-c", "echo secret-out-42")
            bad = self.run_q(d, "fail now", "bash", "-c", "echo secret-err-42 >&2; exit 3")
            self.assertEqual(ok.returncode, 0)
            self.assertEqual(bad.returncode, 3)
            self.assertNotIn("secret-", ok.stdout + bad.stdout + ok.stderr + bad.stderr)
            self.assertIn("✓ say hi", ok.stdout)
            self.assertIn("exit code 3", bad.stdout)
            files = sorted(p.name for p in Path(d).iterdir())
            self.assertEqual(files, ["00-say-hi.log", "01-fail-now.failed"])
            self.assertIn("secret-err-42", Path(d, "01-fail-now.failed").read_text())


class VersionOrderTest(unittest.TestCase):
    def test_semver_precedence(self):
        ordered = ["0.4.1-beta.1", "0.5.0-beta.1", "0.5.0-beta.2", "0.5.0-beta.10",
                   "0.5.0-rc.1", "0.5.0", "0.5.1-beta.1", "1.0.0"]
        for older, newer in zip(ordered, ordered[1:]):
            self.assertTrue(update_channel.is_newer(newer, older), (newer, older))
            self.assertFalse(update_channel.is_newer(older, newer), (older, newer))
        self.assertFalse(update_channel.is_newer("0.5.0", "0.5.0"))

    def test_rejects_non_versions(self):
        with self.assertRaises(ValueError):
            update_channel.version_key("v0.5.0")


class FakeGh:
    """Stands in for the gh CLI, holding one channel release in memory."""

    def __init__(self, release=False, asset=None):
        self.release = release
        self.asset = asset
        self.calls = []

    def __call__(self, *args, check=True):
        self.calls.append(args[1:3])
        code = 0
        verb = args[2]
        if verb == "view":
            code = 0 if self.release else 1
        elif verb == "create":
            self.release = True
        elif verb == "download":
            if self.asset is None:
                code = 1
            else:
                Path(args[args.index("--dir") + 1], "latest.json").write_text(self.asset)
        elif verb == "upload":
            self.asset = Path(args[4]).read_text()
        if check and code:
            raise subprocess.CalledProcessError(code, args)
        return subprocess.CompletedProcess(args, code, "", "")


class UpdateChannelTest(unittest.TestCase):
    def manifest(self, d, version):
        path = Path(d, "latest.json")
        path.write_text(json.dumps({"version": version, "platforms": {}}))
        return path

    def test_first_release_creates_the_channel(self):
        gh = FakeGh()
        with tempfile.TemporaryDirectory() as d:
            update_channel.publish(self.manifest(d, "0.5.0-beta.3"), "o/r", gh)
        self.assertIn(("release", "create"), gh.calls)
        self.assertEqual(json.loads(gh.asset)["version"], "0.5.0-beta.3")

    def test_newer_version_replaces_the_manifest(self):
        gh = FakeGh(release=True, asset=json.dumps({"version": "0.5.0-beta.3"}))
        with tempfile.TemporaryDirectory() as d:
            update_channel.publish(self.manifest(d, "0.5.0"), "o/r", gh)
        self.assertNotIn(("release", "create"), gh.calls)
        self.assertEqual(json.loads(gh.asset)["version"], "0.5.0")

    def test_older_or_same_version_is_kept_out(self):
        for version in ("0.5.0-beta.2", "0.5.0-beta.3"):
            gh = FakeGh(release=True, asset=json.dumps({"version": "0.5.0-beta.3"}))
            with tempfile.TemporaryDirectory() as d:
                message = update_channel.publish(self.manifest(d, version), "o/r", gh)
            self.assertNotIn(("release", "upload"), gh.calls)
            self.assertIn("kept", message)

    def test_channel_release_is_never_latest(self):
        gh = FakeGh()
        created = []
        def record(*args, check=True):
            if args[2] == "create":
                created.append(args)
            return gh(*args, check=check)
        with tempfile.TemporaryDirectory() as d:
            update_channel.publish(self.manifest(d, "0.5.0-beta.3"), "o/r", record)
        self.assertIn("--prerelease", created[0])
        self.assertIn("--latest=false", created[0])


if __name__ == "__main__":
    unittest.main()
