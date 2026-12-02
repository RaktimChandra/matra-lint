"""Project settings and baselines.

Settings come from `[tool.matra]` in pyproject.toml or the top level of
.matra.toml, found in the current directory or the nearest parent with one.
Command-line flags win over the file.

    [tool.matra]
    select = ["MAT001", "MAT003"]     # default: every rule
    ignore = ["MAT006"]
    min-confidence = "medium"         # low | medium | high
    exclude = ["tests/fixtures/**", "**/*_pb2.py"]
    baseline = "matra-baseline.json"

A baseline records the findings a project already has, so `matra check`
reports only new ones. Entries are keyed by rule, file and the code on the
line (not the line number), so unrelated edits above a finding do not make
it new again.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterable

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on 3.10 in CI
    import tomli as tomllib

CONFIDENCES = ("low", "medium", "high")
BASELINE_VERSION = 1


class ConfigError(ValueError):
    """A settings file that cannot be used, with the reason."""


@dataclass
class Settings:
    select: set[str] = field(default_factory=set)
    ignore: set[str] = field(default_factory=set)
    min_confidence: str = "low"
    exclude: list[str] = field(default_factory=list)
    baseline: str | None = None
    #: Where the settings came from, or None for the defaults.
    source: Path | None = None

    def excluded(self, path: Path, root: Path) -> bool:
        """Whether `path` matches an `exclude` glob, relative to `root`."""
        try:
            rel = PurePosixPath(path.resolve().relative_to(root.resolve()).as_posix())
        except ValueError:
            rel = PurePosixPath(path.as_posix())
        text = str(rel)
        for pattern in self.exclude:
            if fnmatch.fnmatchcase(text, pattern) or rel.match(pattern):
                return True
            # "dir/**" also covers the directory itself and everything below it.
            if pattern.endswith("/**") and (text == pattern[:-3] or text.startswith(pattern[:-2])):
                return True
        return False


def _ids(value: object, key: str, source: Path) -> set[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{source}: `{key}` must be a list of rule ids, like [\"MAT001\"]")
    return {v.strip().upper() for v in value if v.strip()}


def _parse(table: dict, source: Path) -> Settings:
    known = {"select", "ignore", "min-confidence", "exclude", "baseline"}
    unknown = sorted(set(table) - known)
    if unknown:
        raise ConfigError(f"{source}: unknown setting(s) {', '.join(unknown)}; known: {', '.join(sorted(known))}")
    settings = Settings(source=source)
    if "select" in table:
        settings.select = _ids(table["select"], "select", source)
    if "ignore" in table:
        settings.ignore = _ids(table["ignore"], "ignore", source)
    if "min-confidence" in table:
        level = table["min-confidence"]
        if level not in CONFIDENCES:
            raise ConfigError(f"{source}: `min-confidence` must be one of {', '.join(CONFIDENCES)}")
        settings.min_confidence = level
    if "exclude" in table:
        exclude = table["exclude"]
        if not isinstance(exclude, list) or not all(isinstance(v, str) for v in exclude):
            raise ConfigError(f"{source}: `exclude` must be a list of glob patterns")
        settings.exclude = list(exclude)
    if "baseline" in table:
        if not isinstance(table["baseline"], str):
            raise ConfigError(f"{source}: `baseline` must be a file path")
        settings.baseline = str((source.parent / table["baseline"]))
    return settings


def find_settings(start: Path | None = None) -> Settings:
    """The settings for the project around `start` (default: the current directory)."""
    here = (start or Path.cwd()).resolve()
    if here.is_file():
        here = here.parent
    for directory in (here, *here.parents):
        dotfile = directory / ".matra.toml"
        if dotfile.is_file():
            return _parse(_load(dotfile), dotfile)
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            table = _load(pyproject).get("tool", {}).get("matra")
            if table is not None:
                if not isinstance(table, dict):
                    raise ConfigError(f"{pyproject}: [tool.matra] must be a table")
                return _parse(table, pyproject)
    return Settings()


def _load(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: not valid TOML ({exc})") from exc


# ---------------------------------------------------------------------------
# Baselines


def fingerprint(rule_id: str, path: str, snippet: str) -> str:
    """A finding's identity that survives line moves: rule, file and the code."""
    normalized = " ".join(snippet.split())
    key = f"{rule_id}\x00{PurePosixPath(path.replace(chr(92), '/'))}\x00{normalized}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def write_baseline(findings: Iterable, path: Path) -> int:
    entries = sorted(
        (
            {"rule": f.rule.id, "path": f.path.replace("\\", "/"), "fingerprint": fingerprint(f.rule.id, f.path, f.snippet)}
            for f in findings
        ),
        key=lambda e: (e["path"], e["rule"], e["fingerprint"]),
    )
    path.write_text(
        json.dumps({"version": BASELINE_VERSION, "tool": "matra", "findings": entries}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(entries)


def load_baseline(path: Path) -> Counter:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"baseline {path} does not exist; create it with --write-baseline") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"baseline {path} is not valid JSON ({exc})") from exc
    if not isinstance(doc, dict) or doc.get("version") != BASELINE_VERSION or not isinstance(doc.get("findings"), list):
        raise ConfigError(f"baseline {path} is not a matra baseline (version {BASELINE_VERSION})")
    return Counter(e["fingerprint"] for e in doc["findings"] if isinstance(e, dict) and "fingerprint" in e)


def new_findings(findings: list, known: Counter) -> list:
    """The findings not in the baseline. A fingerprint listed twice covers two findings."""
    remaining = Counter(known)
    out = []
    for f in findings:
        key = fingerprint(f.rule.id, f.path, f.snippet)
        if remaining[key] > 0:
            remaining[key] -= 1
        else:
            out.append(f)
    return out
