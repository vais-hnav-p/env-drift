"""Human-readable and JSON rendering of findings."""
from __future__ import annotations

import json

from .checks import Finding
from .parser import ParsedFile


def render_human(
    findings: list[Finding],
    files: list[ParsedFile],
    compare_values: list[str] | tuple[str, ...] = (),
) -> str:
    lines: list[str] = []
    listed = ", ".join(f"{pf.label} ({pf.path})" for pf in files)
    lines.append("env-drift report")
    lines.append(f"files: {listed}")
    if compare_values:
        lines.append(f"exact-value keys: {', '.join(compare_values)}")

    current_key: object = object()
    for finding in findings:
        if finding.key != current_key:
            current_key = finding.key
            lines.append("")
            lines.append(f"{finding.key or '(file)'}")
        lines.append(f"  [{finding.severity}] {finding.kind}: {finding.message}")
        for label, detail in finding.details.items():
            lines.append(f"      {label}: {detail}")

    errors = sum(1 for f in findings if f.severity == "error")
    warns = len(findings) - errors
    lines.append("")
    if not findings:
        lines.append(f"clean: no drift across {len(files)} files.")
    else:
        lines.append(
            f"{len(findings)} finding(s): {errors} error(s), {warns} warning(s)."
        )
    return "\n".join(lines)


def render_json(
    findings: list[Finding],
    files: list[ParsedFile],
    compare_values: list[str] | tuple[str, ...] = (),
) -> str:
    payload = {
        "clean": not findings,
        "files": [
            {"label": pf.label, "path": pf.path, "keys": pf.key_count}
            for pf in files
        ],
        "compare_values": list(compare_values),
        "findings": [
            {
                "key": f.key,
                "severity": f.severity,
                "kind": f.kind,
                "message": f.message,
                "details": f.details,
            }
            for f in findings
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=False)
