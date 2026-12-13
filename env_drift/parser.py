"""Parsing of .env files: keys, values and structural errors.

Inline comments are NOT stripped (a trailing "# ..." is part of the value);
only whole-line comments and blank lines are ignored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


@dataclass
class Entry:
    key: str
    value: str
    line: int


@dataclass
class ParsedFile:
    path: str
    label: str
    entries: dict[str, Entry] = field(default_factory=dict)
    duplicates: list[tuple[str, int]] = field(default_factory=list)  # key, line
    malformed: list[tuple[int, str]] = field(default_factory=list)  # line, text

    @property
    def key_count(self) -> int:
        return len(self.entries)


def derive_label(path: str) -> str:
    """`.env.dev` -> `dev`, `.env` -> `env`, otherwise the file name."""
    name = Path(path).name
    if name.startswith(".env"):
        rest = name[4:].lstrip(".")
        if rest:
            return rest
        return name.lstrip(".") or name
    return name


def parse_file(path: str, label: str) -> ParsedFile:
    text = Path(path).read_text(encoding="utf-8")
    parsed = ParsedFile(path=path, label=label)
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = LINE_RE.match(line)
        if not match:
            parsed.malformed.append((lineno, raw))
            continue
        key, value = match.group(1), match.group(2).strip()
        if key in parsed.entries:
            parsed.duplicates.append((key, lineno))
            continue
        parsed.entries[key] = Entry(key=key, value=value, line=lineno)
    return parsed
