"""matra: find code that breaks text written in Indian scripts.

    matra check [PATH ...] [--format text|json|sarif|github] [--select MAT003,...]
                [--ignore ...] [--min-confidence low|medium|high] [--exit-zero]
                [--baseline FILE | --write-baseline FILE] [--no-config]
    matra rules
    matra explain MAT003
    matra demo          # see the failures happen, live, in this Python
    matra fuzz MODULE:FUNCTION --kind truncate|tokenize|validate
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from collections import Counter
from pathlib import Path, PurePosixPath

from . import __version__
from .config import ConfigError, Settings, find_settings, load_baseline, new_findings, write_baseline
from .rules import BY_ID, RULES
from .scanner import scan

RULES_URL = "https://github.com/RaktimChandra/matra-lint#rules"


def _csv(value: str | None) -> set[str]:
    return {v.strip().upper() for v in (value or "").split(",") if v.strip()}


def _sarif(findings) -> dict:
    used = sorted({f.rule.id for f in findings})
    level = {"high": "error", "medium": "warning", "low": "note"}
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "matra", "version": __version__, "informationUri": RULES_URL,
                "rules": [{
                    "id": BY_ID[i].id, "name": BY_ID[i].name,
                    "shortDescription": {"text": BY_ID[i].message},
                    "fullDescription": {"text": f"{BY_ID[i].message} Evidence: {BY_ID[i].evidence}"},
                    "help": {"text": " ".join(f"{k}: {v}" for k, v in BY_ID[i].fix.items())},
                    "defaultConfiguration": {"level": level[BY_ID[i].confidence]},
                } for i in used],
            }},
            "results": [{
                "ruleId": f.rule.id,
                "level": level[f.confidence],
                "message": {"text": f"{f.rule.message} Fix: {f.fix}"},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": PurePosixPath(f.path.replace("\\", "/")).as_posix()},
                    "region": {"startLine": f.line, "startColumn": f.column},
                }}],
            } for f in findings],
        }],
    }


def _github(findings) -> str:
    level = {"high": "error", "medium": "warning", "low": "notice"}

    def esc(text: str, prop: bool = False) -> str:
        text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        return text.replace(":", "%3A").replace(",", "%2C") if prop else text

    return "\n".join(
        f"::{level[f.confidence]} file={esc(f.path.replace(chr(92), '/'), True)},line={f.line},col={f.column},"
        f"title={esc(f.rule.id + ' ' + f.rule.name, True)}::{esc(f.rule.message + ' Fix: ' + f.fix)}"
        for f in findings
    )


def _settings(args) -> Settings:
    settings = Settings() if args.no_config else find_settings(Path(args.paths[0]) if args.paths else None)
    if args.select:
        settings.select = _csv(args.select)
    if args.ignore:
        settings.ignore = _csv(args.ignore)
    if args.min_confidence:
        settings.min_confidence = args.min_confidence
    if args.baseline:
        settings.baseline = args.baseline
    unknown = sorted((settings.select | settings.ignore) - set(BY_ID))
    if unknown:
        raise ConfigError(f"unknown rule id(s) {', '.join(unknown)}; run `matra rules` for the list")
    return settings


def cmd_check(args) -> int:
    try:
        settings = _settings(args)
    except ConfigError as exc:
        print(f"matra: {exc}", file=sys.stderr)
        return 2
    root = settings.source.parent if settings.source else Path.cwd()
    exclude = (lambda p: settings.excluded(p, root)) if settings.exclude else None
    findings = scan(args.paths or ["."], settings.select, settings.ignore, settings.min_confidence, exclude)
    if args.write_baseline:
        count = write_baseline(findings, Path(args.write_baseline))
        print(f"matra: wrote {count} finding(s) to {args.write_baseline}", file=sys.stderr)
        return 0
    known = 0
    if settings.baseline:
        try:
            baseline = load_baseline(Path(settings.baseline))
        except ConfigError as exc:
            print(f"matra: {exc}", file=sys.stderr)
            return 2
        before = len(findings)
        findings = new_findings(findings, baseline)
        known = before - len(findings)
    if args.format == "json":
        print(json.dumps([{
            "rule": f.rule.id, "name": f.rule.name, "confidence": f.confidence,
            "path": f.path, "line": f.line, "column": f.column, "code": f.snippet,
            "message": f.rule.message, "evidence": f.rule.evidence, "fix": f.fix,
        } for f in findings], ensure_ascii=False, indent=2))
    elif args.format == "sarif":
        print(json.dumps(_sarif(findings), ensure_ascii=False, indent=2))
    elif args.format == "github":
        if findings:
            print(_github(findings))
    else:
        for f in findings:
            print(f"{f.path}:{f.line}:{f.column}: {f.rule.id} [{f.confidence}] {f.rule.message}")
            print(f"    {f.snippet}")
            print(f"    fix: {f.fix}")
        counts = Counter(f.rule.id for f in findings)
        summary = ", ".join(f"{k} x{v}" for k, v in sorted(counts.items())) or "none"
        tail = f" ({known} known, in the baseline)" if known else ""
        print(f"\n{len(findings)} finding(s): {summary}{tail}", file=sys.stderr)
    return 0 if args.exit_zero or not findings else 1


def cmd_rules(_args) -> int:
    for r in RULES:
        print(f"{r.id}  {r.name}  [{r.confidence}]  ({', '.join(sorted(r.languages))})")
        print(f"    {r.message}")
        print(f"    evidence: {r.evidence}\n")
    return 0


def cmd_explain(args) -> int:
    rule = BY_ID.get(args.rule.strip().upper())
    if rule is None:
        print(f"matra: no rule {args.rule}; run `matra rules` for the list", file=sys.stderr)
        return 2
    print(f"{rule.id} {rule.name}  [{rule.confidence}]  languages: {', '.join(sorted(rule.languages))}\n")
    print(rule.message + "\n")
    print(f"Evidence: {rule.evidence}\n")
    print("Fix:")
    for lang, fix in sorted(rule.fix.items()):
        print(f"  {lang}: {fix}")
    print(f"\nSilence one line with `matra: ignore[{rule.id}]` in a comment on it.")
    return 0


def cmd_demo(_args) -> int:
    word, name = "हिंदी", "प्रिया"
    rows = [
        ("re.findall(r'\\w+', 'हिंदी')", re.findall(r"\w+", word)),  # matra: ignore
        ("'हिंदी'.isalpha()", word.isalpha()),  # matra: ignore
        ("re.fullmatch(r'[A-Za-z ]+', 'प्रिया')", re.fullmatch(r"[A-Za-z ]+", name)),  # matra: ignore
        ("'क्षमा'[:2]", "क्षमा"[:2]),
        ("'हिंदी'[::-1]", word[::-1]),  # matra: ignore
    ]
    print("What ASCII-minded Python does to Indian-script text:\n")
    for expr, got in rows:
        print(f"  {expr:<42} -> {got!r}")
    try:
        import regex
        print("\nWith grapheme- and mark-aware code (the `regex` module):\n")
        fixed = [
            (r"regex.findall(r'[\p{L}\p{M}\p{N}_]+', 'हिंदी')", regex.findall(r"[\p{L}\p{M}\p{N}_]+", word)),
            (r"regex.findall(r'\X', 'क्षमा')[:1]", regex.findall(r"\X", "क्षमा")[:1]),
        ]
        for expr, got in fixed:
            print(f"  {expr:<42} -> {got!r}")
    except ImportError:
        pass
    return 0


def cmd_fuzz(args) -> int:
    from . import fuzz
    module_name, _, attr = args.target.partition(":")
    if not attr:
        print("target must be MODULE:FUNCTION", file=sys.stderr)
        return 2
    sys.path.insert(0, ".")
    fn = getattr(importlib.import_module(module_name), attr)
    check = {"truncate": fuzz.check_truncate, "tokenize": fuzz.check_tokenize, "validate": fuzz.check_validator}[args.kind]
    problems = check(fn)
    for p in problems:
        print(p)
    print(f"\n{len(problems)} problem(s) in {args.target} ({args.kind})", file=sys.stderr)
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="matra", description="Find code that breaks text written in Indian scripts.")
    parser.add_argument("--version", action="version", version=f"matra {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="scan source files")
    p.add_argument("paths", nargs="*")
    p.add_argument("--format", choices=["text", "json", "sarif", "github"], default="text",
                   help="github: workflow-command annotations for GitHub Actions")
    p.add_argument("--select", help="only these rule ids, comma separated")
    p.add_argument("--ignore", help="skip these rule ids, comma separated")
    p.add_argument("--min-confidence", choices=["low", "medium", "high"], default=None,
                   help="default: low, or the config file's value")
    p.add_argument("--exit-zero", action="store_true", help="exit 0 even with findings")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--baseline", metavar="FILE", help="report only findings not recorded in FILE")
    group.add_argument("--write-baseline", metavar="FILE", help="record every current finding in FILE and exit 0")
    p.add_argument("--no-config", action="store_true", help="ignore pyproject.toml / .matra.toml")
    p.set_defaults(func=cmd_check)

    sub.add_parser("rules", help="list the rules with their evidence").set_defaults(func=cmd_rules)
    p = sub.add_parser("explain", help="one rule in full: evidence and fix for each language")
    p.add_argument("rule", help="a rule id, like MAT003")
    p.set_defaults(func=cmd_explain)
    sub.add_parser("demo", help="show the failures live").set_defaults(func=cmd_demo)

    p = sub.add_parser("fuzz", help="run your function on real Indian-script words")
    p.add_argument("target", help="MODULE:FUNCTION")
    p.add_argument("--kind", choices=["truncate", "tokenize", "validate"], required=True)
    p.set_defaults(func=cmd_fuzz)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
