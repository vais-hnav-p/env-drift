"""Drift checks: missing keys, shape drift, value equality, parse errors."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .parser import ParsedFile

NUMERIC_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
BOOLS = {"true", "false", "yes", "no", "on", "off"}


def shape_of(value: str) -> str:
    """Classify a value's *kind* without ever comparing the value itself."""
    v = value.strip()
    if not v:
        return "empty"
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return "quoted"
    if v.lower() in BOOLS:
        return "boolean"
    if NUMERIC_RE.match(v):
        return "numeric"
    return "string"


@dataclass
class Finding:
    key: str
    severity: str  # "error" | "warn"
    kind: str      # missing | shape | value | duplicate | malformed
    message: str
    details: dict[str, str] = field(default_factory=dict)  # label -> detail

    @property
    def is_parse_error(self) -> bool:
        return self.kind in ("malformed", "duplicate")


def run_checks(
    files: list[ParsedFile],
    compare_values: list[str] | tuple[str, ...] = (),
    allow_missing: list[str] | tuple[str, ...] = (),
) -> list[Finding]:
    findings: list[Finding] = []

    for pf in files:
        for lineno, text in pf.malformed:
            findings.append(
                Finding(
                    key="",
                    severity="error",
                    kind="malformed",
                    message=(
                        f"{pf.label} line {lineno}: {text.strip()!r} "
                        "(expected KEY=VALUE, a comment or a blank line)"
                    ),
                    details={pf.label: pf.path},
                )
            )
        for key, lineno in pf.duplicates:
            first = pf.entries[key].line
            findings.append(
                Finding(
                    key=key,
                    severity="error",
                    kind="duplicate",
                    message=f"duplicate key defined on lines {first} and {lineno}",
                    details={pf.label: pf.path},
                )
            )

    by_label = {pf.label: pf for pf in files}
    all_keys = sorted({k for pf in files for k in pf.entries})

    for key in all_keys:
        missing = [pf.label for pf in files if key not in pf.entries]
        if missing and key not in allow_missing:
            present = [pf.label for pf in files if key in pf.entries]
            findings.append(
                Finding(
                    key=key,
                    severity="error",
                    kind="missing",
                    message=f"present in {', '.join(present)}; "
                    f"missing in {', '.join(missing)}",
                    details={lbl: "present" for lbl in present},
                )
            )

        shapes = {
            pf.label: shape_of(pf.entries[key].value)
            for pf in files
            if key in pf.entries
        }
        if len(set(shapes.values())) > 1:
            findings.append(
                Finding(
                    key=key,
                    severity="warn",
                    kind="shape",
                    message="value shape differs across environments "
                    "(values themselves are not compared)",
                    details=shapes,
                )
            )

    for key in compare_values:
        values = {
            pf.label: pf.entries[key].value
            for pf in files
            if key in pf.entries
        }
        if len(values) > 1 and len(set(values.values())) > 1:
            findings.append(
                Finding(
                    key=key,
                    severity="error",
                    kind="value",
                    message="value must be identical across environments "
                    "(--compare-values)",
                    details=values,
                )
            )

    # group by key: parse-level findings first, then errors before warns
    findings.sort(
        key=lambda f: (
            1 if f.key else 0,
            f.key,
            0 if f.severity == "error" else 1,
            f.kind,
        )
    )
    return findings
