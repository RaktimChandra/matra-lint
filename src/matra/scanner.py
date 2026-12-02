"""Walk a tree, run the rules on each source line, and collect findings."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from .rules import RULES, Rule

EXTENSIONS = {
    ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js", ".mts": "js", ".cts": "js",
    ".py": "py",
    ".go": "go",
    ".rs": "rs",
}

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "target", ".venv", "venv", "__pycache__",
    ".next", ".nuxt", "vendor", "coverage", ".tox", ".mypy_cache", ".pytest_cache",
}

CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}

# `matra: ignore` or `matra: ignore[MAT003, MAT006]` in a comment on the line.
_IGNORE = re.compile(r"matra:\s*ignore(?:\[([A-Z0-9,\s]+)\])?")
_COMMENT_START = {"js": "//", "go": "//", "rs": "//", "py": "#"}
_MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Finding:
    rule: Rule
    path: str
    line: int
    column: int
    snippet: str
    language: str

    @property
    def fix(self) -> str:
        return self.rule.fix.get(self.language, next(iter(self.rule.fix.values())))


def language_of(path: Path) -> str | None:
    return EXTENSIONS.get(path.suffix.lower())


def iter_files(paths: Iterable[str | os.PathLike[str]]) -> Iterator[Path]:
    for root in paths:
        root = Path(root)
        if root.is_file():
            if language_of(root):
                yield root
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(filenames):
                p = Path(dirpath, name)
                if language_of(p) and not name.endswith((".min.js", ".d.ts")):
                    yield p


def _is_comment(line: str, language: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith(_COMMENT_START[language]) or (language != "py" and stripped.startswith("*"))


def _ignored(line: str, rule_id: str) -> bool:
    m = _IGNORE.search(line)
    if not m:
        return False
    listed = m.group(1)
    return listed is None or rule_id in {part.strip() for part in listed.split(",")}


def scan_text(text: str, path: str, language: str, rules: list[Rule] | None = None) -> list[Finding]:
    # `matra: ignore-file` in the first 10 lines skips the file (fixtures, rule data).
    if any("matra: ignore-file" in line for line in text.splitlines()[:10]):
        return []
    rules = [r for r in (rules or RULES) if language in r.languages]
    rules = [r for r in rules if r.unless_in_file is None or not r.unless_in_file.search(text)]
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if _is_comment(line, language):
            continue
        for rule in rules:
            m = rule.pattern.search(line)
            if not m:
                continue
            if rule.only_if_line is not None and not rule.only_if_line.search(line):
                continue
            if rule.unless_line is not None and rule.unless_line.search(line):
                continue
            if _ignored(line, rule.id):
                continue
            findings.append(Finding(rule, path, number, m.start() + 1, line.strip()[:200], language))
    return findings


def scan(paths: Iterable[str | os.PathLike[str]], select: set[str] | None = None,
         ignore: set[str] | None = None, min_confidence: str = "low") -> list[Finding]:
    floor = CONFIDENCE_ORDER[min_confidence]
    rules = [
        r for r in RULES
        if (not select or r.id in select)
        and r.id not in (ignore or set())
        and CONFIDENCE_ORDER[r.confidence] >= floor
    ]
    out: list[Finding] = []
    for file in iter_files(paths):
        try:
            if file.stat().st_size > _MAX_BYTES:
                continue
            text = file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.extend(scan_text(text, str(file), language_of(file) or "", rules))
    return out
