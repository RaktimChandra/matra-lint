"""Every rule's evidence, measured in the runtime it is about.

The Python claims are checked in test_rules.py. These run the JavaScript,
Java, Go, Rust and C# claims in node, java, go, rustc and dotnet when they are
installed, and are skipped otherwise (CI installs all five).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import textwrap
from pathlib import Path

import os

import pytest

# CI sets MATRA_REQUIRE_RUNTIMES=1 so a missing runtime fails instead of skipping.
_REQUIRED = os.environ.get("MATRA_REQUIRE_RUNTIMES") == "1"


def _missing(*tools: str) -> bool:
    missing = [t for t in tools if shutil.which(t) is None]
    if missing and _REQUIRED:
        raise RuntimeError(f"MATRA_REQUIRE_RUNTIMES=1 but {', '.join(missing)} not on PATH")
    return bool(missing)


def _run(cmd: list[str], cwd: Path, timeout: int = 120) -> str:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.skipif(_missing("node"), reason="node not installed")
def test_javascript_claims(tmp_path):
    script = textwrap.dedent(
        r"""
        const out = {
          w: "हिंदी".match(/\w+/gu),
          letters: "हिंदी".match(/[\p{L}]+/gu),
          tamil: "தமிழ்".match(/[\p{L}]+/gu),
          boundary: /\bதமிழ்\b/u.test("தமிழ்"),
          fixed: "हिंदी".match(/[\p{L}\p{M}\p{N}_]+/gu),
          stripped: "कार्ड".replace(/[^\p{L}\p{N}_-]/gu, ""),
        };
        console.log(JSON.stringify(out));
        """
    )
    (tmp_path / "e.mjs").write_text(script, encoding="utf-8")
    got = json.loads(_run(["node", "e.mjs"], tmp_path))
    assert got["w"] is None  # MAT001
    assert got["letters"] == ["ह", "द"]  # MAT002
    assert got["tamil"] == ["தம", "ழ"]  # MAT002
    assert got["boundary"] is False  # MAT001: no \b in a Tamil word
    assert got["fixed"] == ["हिंदी"]  # the suggested fix works
    assert got["stripped"] == "करड"  # MAT002: a negated class deletes the marks


@pytest.mark.skipif(_missing("javac", "java"), reason="JDK not installed")
def test_java_claims(tmp_path):
    source = textwrap.dedent(
        r"""
        import java.util.regex.*;
        public class E {
          static int count(String regex, int flags, String s) {
            Matcher m = Pattern.compile(regex, flags).matcher(s);
            int n = 0;
            while (m.find()) n++;
            return n;
          }
          public static void main(String[] a) {
            String w = "हिंदी"; // हिंदी
            System.out.println(count("\\w+", 0, w));
            System.out.println(count("\\w+", Pattern.UNICODE_CHARACTER_CLASS, w));
            System.out.println(Character.isLetter('ि'));
            System.out.println(Character.isLetterOrDigit('्'));
            System.out.println("प्रिया".matches("[a-zA-Z ]+")); // प्रिया
          }
        }
        """
    )
    (tmp_path / "E.java").write_text(source, encoding="utf-8")
    _run(["javac", "E.java"], tmp_path)
    lines = _run(["java", "-cp", ".", "E"], tmp_path).split()
    assert lines == ["0", "1", "false", "false", "false"]  # MAT001, its fix, MAT009 x2, MAT005


@pytest.mark.skipif(_missing("go"), reason="go not installed")
def test_go_claims(tmp_path):
    source = textwrap.dedent(
        """
        package main

        import (
        \t"fmt"
        \t"strings"
        \t"unicode"
        )

        func main() {
        \tfmt.Println(unicode.IsLetter('\\u093F'))
        \tfmt.Println(len(strings.FieldsFunc("हिंदी", func(r rune) bool { return !unicode.IsLetter(r) })))
        \tfmt.Println(len(strings.FieldsFunc("हिंदी", func(r rune) bool { return !unicode.IsLetter(r) && !unicode.IsMark(r) })))
        }
        """
    )
    (tmp_path / "main.go").write_text(source, encoding="utf-8")
    lines = _run(["go", "run", "main.go"], tmp_path).split()
    assert lines == ["false", "2", "1"]  # MAT004 and its fix


@pytest.mark.skipif(_missing("rustc"), reason="rustc not installed")
def test_rust_claims(tmp_path):
    source = textwrap.dedent(
        """
        fn main() {
            println!("{}", '\\u{0BCD}'.is_alphanumeric());
            println!("{}", "தமிழ்".trim_matches(|c: char| !c.is_alphanumeric()));
            println!("{}", std::panic::catch_unwind(|| "हिंदी"[..4].len()).is_err());
        }
        """
    )
    (tmp_path / "e.rs").write_text(source, encoding="utf-8")
    _run(["rustc", "-O", "e.rs"], tmp_path)
    lines = _run([str(tmp_path / "e")], tmp_path).split()
    assert lines == ["false", "தமிழ", "true"]  # MAT008 x2, MAT006's panic


@pytest.mark.skipif(_missing("dotnet"), reason=".NET SDK not installed")
def test_csharp_claims(tmp_path):
    (tmp_path / "e.csproj").write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        "<TargetFramework>net8.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings>"
        "</PropertyGroup></Project>",
        encoding="utf-8",
    )
    source = textwrap.dedent(
        r"""
        using System.Text.RegularExpressions;
        var w = "\u0939\u093F\u0902\u0926\u0940"; // हिंदी
        Console.WriteLine(Regex.Matches(w, @"\w+").Count);
        Console.WriteLine(Regex.Matches(w, @"[\p{L}\p{M}\p{Nd}_]+").Count);
        Console.WriteLine(char.IsLetter('\u093F'));
        Console.WriteLine(char.IsLetterOrDigit('\u094D'));
        """
    )
    (tmp_path / "Program.cs").write_text(source, encoding="utf-8")
    lines = _run(["dotnet", "run", "--nologo"], tmp_path, timeout=600).split()
    # \w splits the word at the spacing vowel signs; the suggested class keeps it whole.
    assert lines == ["2", "1", "False", "False"]  # MAT001, its fix, MAT009 x2
