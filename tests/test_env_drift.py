"""Tests for env-drift. Run with: python -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "env_drift", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def fixture(*parts: str) -> str:
    return str(FIXTURES.joinpath(*parts))


class TestCleanPass(unittest.TestCase):
    def test_clean_exit_0(self) -> None:
        result = run(
            "check",
            fixture("clean", ".env.dev"),
            fixture("clean", ".env.staging"),
            fixture("clean", ".env.prod"),
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("clean: no drift", result.stdout)

    def test_compare_values_detects_intentional_difference(self) -> None:
        result = run(
            "check",
            fixture("clean", ".env.dev"),
            fixture("clean", ".env.staging"),
            "--compare-values",
            "DATABASE_URL",
            "--allow-missing",
            "NOPE",
        )
        # DATABASE_URL values differ on purpose across the clean fixtures
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("DATABASE_URL", result.stdout)
        self.assertIn("value", result.stdout)


class TestDrift(unittest.TestCase):
    def test_missing_key_exit_1(self) -> None:
        result = run(
            "check",
            fixture("drift", ".env.dev"),
            fixture("drift", ".env.staging"),
            fixture("drift", ".env.prod"),
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FEATURE_X", result.stdout)
        self.assertIn("missing in staging, prod", result.stdout)

    def test_shape_drift_warns_but_no_values_compared(self) -> None:
        result = run(
            "check",
            fixture("drift", ".env.dev"),
            fixture("drift", ".env.staging"),
            fixture("drift", ".env.prod"),
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("[warn] shape: value shape differs", result.stdout)
        # API_TIMEOUT: numeric in dev, quoted in staging -> drift reported
        self.assertIn("API_TIMEOUT", result.stdout)
        self.assertIn("quoted", result.stdout)
        # the secret-ish DATABASE_URL values must never be printed
        self.assertNotIn("postgres://", result.stdout)

    def test_compare_values_mismatch_is_error(self) -> None:
        result = run(
            "check",
            fixture("drift", ".env.dev"),
            fixture("drift", ".env.staging"),
            "--compare-values",
            "PUBLIC_URL",
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("PUBLIC_URL", result.stdout)
        self.assertIn("[error] value", result.stdout)
        self.assertIn("https://dev.example.com", result.stdout)
        self.assertIn("https://staging.example.com", result.stdout)

    def test_allow_missing_suppresses_missing_finding(self) -> None:
        result = run(
            "check",
            fixture("drift", ".env.dev"),
            fixture("drift", ".env.staging"),
            fixture("drift", ".env.prod"),
            "--json",
            "--allow-missing",
            "FEATURE_X",
        )
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        missing_keys = [
            f["key"] for f in payload["findings"] if f["kind"] == "missing"
        ]
        self.assertEqual(missing_keys, [])


class TestParseErrors(unittest.TestCase):
    def test_duplicate_key_exit_2(self) -> None:
        result = run(
            "check",
            fixture("duplicate", ".env.dev"),
            fixture("duplicate", ".env.staging"),
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("[error] duplicate", result.stdout)
        self.assertIn("lines 1 and 2", result.stdout)

    def test_malformed_line_exit_2_with_line_number(self) -> None:
        result = run(
            "check",
            fixture("malformed", ".env.dev"),
            fixture("malformed", ".env.staging"),
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("[error] malformed", result.stdout)
        self.assertIn("line 2", result.stdout)
        self.assertIn("this line is not KEY=VALUE", result.stdout)

    def test_missing_file_exit_2(self) -> None:
        result = run(
            "check",
            fixture("clean", ".env.dev"),
            fixture("clean", ".env.nope"),
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)

    def test_too_few_files_exit_2(self) -> None:
        result = run("check", fixture("clean", ".env.dev"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("at least 2 files", result.stderr)


class TestOutput(unittest.TestCase):
    def test_json_shape(self) -> None:
        result = run(
            "check",
            fixture("drift", ".env.dev"),
            fixture("drift", ".env.staging"),
            "--json",
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(
            set(payload), {"clean", "files", "compare_values", "findings"}
        )
        self.assertFalse(payload["clean"])
        self.assertEqual(len(payload["files"]), 2)
        self.assertEqual(
            [f["label"] for f in payload["files"]], ["dev", "staging"]
        )
        self.assertTrue(payload["findings"])
        for finding in payload["findings"]:
            self.assertEqual(
                set(finding),
                {"key", "severity", "kind", "message", "details"},
            )
            self.assertIn(finding["severity"], {"error", "warn"})

    def test_json_clean_shape(self) -> None:
        result = run(
            "check",
            fixture("clean", ".env.dev"),
            fixture("clean", ".env.staging"),
            fixture("clean", ".env.prod"),
            "--json",
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["clean"])
        self.assertEqual(payload["findings"], [])

    def test_diff_pair_and_labels(self) -> None:
        result = run(
            "diff",
            fixture("clean", ".env.dev"),
            fixture("clean", ".env.staging"),
            "--label",
            f"local={fixture('clean', '.env.dev')}",
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("local", result.stdout)


class TestShapeOf(unittest.TestCase):
    def test_shapes(self) -> None:
        from env_drift.checks import shape_of

        self.assertEqual(shape_of(""), "empty")
        self.assertEqual(shape_of(' "hi" '), "quoted")
        self.assertEqual(shape_of("True"), "boolean")
        self.assertEqual(shape_of("-3.5e2"), "numeric")
        self.assertEqual(shape_of("postgres://x"), "string")


if __name__ == "__main__":
    unittest.main()
