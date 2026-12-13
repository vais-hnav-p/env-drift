"""Command line interface for env-drift."""
from __future__ import annotations

import argparse
import sys

from .checks import run_checks
from .parser import ParsedFile, derive_label, parse_file
from .report import render_human, render_json


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="env-drift",
        description=(
            "Diff .env files across environments and fail CI on key drift. "
            "Exit codes: 0 clean, 1 drift found, 2 usage/parse error."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser(
        "check", help="check 2 or more .env files for drift"
    )
    check.add_argument("files", nargs="+", metavar="FILE")
    check.set_defaults(min_files=2)

    diff = sub.add_parser("diff", help="pairwise check of exactly 2 files")
    diff.add_argument("files", nargs=2, metavar="FILE")
    diff.set_defaults(min_files=2)

    for cmd in (check, diff):
        cmd.add_argument(
            "--label",
            action="append",
            default=[],
            metavar="NAME=PATH",
            help="override the derived label for a file (repeatable)",
        )
        cmd.add_argument("--json", action="store_true", help="machine output")
        cmd.add_argument(
            "--compare-values",
            action="append",
            default=[],
            metavar="KEY",
            help="key whose value must be identical across files (repeatable)",
        )
        cmd.add_argument(
            "--allow-missing",
            action="append",
            default=[],
            metavar="KEY",
            help="suppress missing-key findings for this key (repeatable)",
        )
    return parser


def _resolve_labels(
    paths: list[str], labels: list[str], parser: argparse.ArgumentParser
) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for spec in labels:
        name, sep, path = spec.partition("=")
        if not sep or not name or not path:
            parser.error(f"--label expects NAME=PATH, got {spec!r}")
        if path in overrides:
            parser.error(f"--label given twice for {path!r}")
        overrides[path] = name
    return overrides


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if len(args.files) < args.min_files:
        parser.error(
            f"{args.command} needs at least {args.min_files} files, "
            f"got {len(args.files)}"
        )
    overrides = _resolve_labels(args.files, args.label, parser)

    parsed: list[ParsedFile] = []
    for path in args.files:
        label = overrides.get(path) or derive_label(path)
        try:
            parsed.append(parse_file(path, label))
        except OSError as exc:
            print(f"env-drift: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        except UnicodeDecodeError:
            print(f"env-drift: {path} is not valid UTF-8 text", file=sys.stderr)
            return 2

    findings = run_checks(
        parsed, compare_values=args.compare_values,
        allow_missing=args.allow_missing,
    )
    if args.json:
        print(render_json(findings, parsed, args.compare_values))
    else:
        print(render_human(findings, parsed, args.compare_values))

    if any(f.is_parse_error for f in findings):
        return 2
    return 1 if findings else 0
