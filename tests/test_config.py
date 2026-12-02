import json
from pathlib import Path

import pytest

from matra.cli import _github, _sarif, main
from matra.config import ConfigError, find_settings, fingerprint
from matra.scanner import scan


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_pyproject_settings_are_read_and_flags_win(tmp_path, monkeypatch, capsys):
    write(tmp_path / "pyproject.toml", '[tool.matra]\nignore = ["MAT003"]\nmin-confidence = "medium"\n')
    write(tmp_path / "a.py", "ok = name.isalpha()\npreview = title[:10]\n")
    monkeypatch.chdir(tmp_path)
    assert main(["check", "."]) == 0  # MAT003 ignored, MAT006 is below medium
    assert main(["check", ".", "--min-confidence", "low"]) == 1  # the flag wins
    assert "MAT006" in capsys.readouterr().out
    assert main(["check", ".", "--no-config"]) == 1


def test_dotfile_wins_over_pyproject_and_is_found_from_a_subdirectory(tmp_path):
    write(tmp_path / "pyproject.toml", '[tool.matra]\nselect = ["MAT003"]\n')
    write(tmp_path / ".matra.toml", 'select = ["MAT006"]\n')
    (tmp_path / "src").mkdir()
    settings = find_settings(tmp_path / "src")
    assert settings.select == {"MAT006"} and settings.source == (tmp_path / ".matra.toml").resolve()


@pytest.mark.parametrize("body,message", [
    ('[tool.matra]\nselectt = ["MAT001"]\n', "unknown setting"),
    ('[tool.matra]\nmin-confidence = "huge"\n', "min-confidence"),
    ('[tool.matra]\nselect = "MAT001"\n', "list of rule ids"),
    ("[tool.matra\n", "not valid TOML"),
])
def test_bad_settings_are_explained(tmp_path, body, message):
    write(tmp_path / "pyproject.toml", body)
    with pytest.raises(ConfigError, match=message):
        find_settings(tmp_path)


def test_unknown_rule_ids_exit_2(tmp_path, capsys):
    write(tmp_path / "a.py", "x = 1\n")
    assert main(["check", str(tmp_path), "--select", "MAT999", "--no-config"]) == 2
    assert "MAT999" in capsys.readouterr().err


def test_exclude_globs(tmp_path, monkeypatch):
    write(tmp_path / ".matra.toml", 'exclude = ["tests/fixtures/**", "**/*_gen.py"]\n')
    write(tmp_path / "app.py", "ok = name.isalpha()\n")
    write(tmp_path / "tests/fixtures/bad.py", "ok = name.isalpha()\n")
    write(tmp_path / "pkg/x_gen.py", "ok = name.isalpha()\n")
    settings = find_settings(tmp_path)
    found = scan([tmp_path], exclude=lambda p: settings.excluded(p, tmp_path))
    assert [Path(f.path).name for f in found] == ["app.py"]


def test_baseline_reports_only_new_findings_and_survives_line_moves(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "a.py", "ok = name.isalpha()\n")
    assert main(["check", ".", "--no-config", "--write-baseline", "base.json"]) == 0
    doc = json.loads((tmp_path / "base.json").read_text(encoding="utf-8"))
    assert doc["version"] == 1 and len(doc["findings"]) == 1

    # Lines added above do not make the known finding new.
    write(tmp_path / "a.py", "import re\n\n\nok = name.isalpha()\n")
    assert main(["check", ".", "--no-config", "--baseline", "base.json"]) == 0

    # A second, new occurrence of the same code is reported.
    write(tmp_path / "a.py", "ok = name.isalpha()\nok = name.isalpha()\n")
    assert main(["check", ".", "--no-config", "--baseline", "base.json"]) == 1
    assert "1 known" in capsys.readouterr().err


def test_missing_baseline_exits_2(tmp_path, capsys):
    write(tmp_path / "a.py", "x = 1\n")
    assert main(["check", str(tmp_path), "--no-config", "--baseline", str(tmp_path / "nope.json")]) == 2
    assert "--write-baseline" in capsys.readouterr().err


def test_fingerprint_ignores_whitespace_and_dot_slash():
    assert fingerprint("MAT003", "./a.py", "ok =  name.isalpha()") == fingerprint("MAT003", "a.py", "ok = name.isalpha()")
    assert fingerprint("MAT003", "a.py", "x") != fingerprint("MAT006", "a.py", "x")


def test_github_annotations_escape_properties(tmp_path):
    write(tmp_path / "a,b.py", "ok = name.isalpha()\n")
    out = _github(scan([tmp_path]))
    assert out.startswith("::error file=") and "a%2Cb.py" in out and ",line=1,col=" in out


def test_sarif_uri_keeps_dot_directories(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / ".github/scripts/a.py", "ok = name.isalpha()\n")
    doc = _sarif(scan(["./.github/scripts/a.py"]))
    uri = doc["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == ".github/scripts/a.py"


def test_explain(capsys):
    assert main(["explain", "mat009"]) == 0
    out = capsys.readouterr().out
    assert "MAT009" in out and "NON_SPACING_MARK" in out
    assert main(["explain", "MAT999"]) == 2
