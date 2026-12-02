import json
import re

import pytest

from matra.cli import _sarif, main
from matra.scanner import scan, scan_text


def ids(code: str, lang: str) -> list[str]:
    return [f.rule.id for f in scan_text(code, "x", lang)]


# (rule, language, code that must be flagged, code that must not be)
CASES = [
    ("MAT001", "py", r"words = re.findall(r'\w+', text)", r"words = regex.findall(r'[\p{L}\p{M}\p{N}_]+', text)"),
    ("MAT001", "js", r"const words = text.match(/\w+/gu);", r"const words = text.match(/[\p{L}\p{M}\p{N}_]+/gu);"),
    ("MAT001", "js", r"const re = new RegExp('\\b\\w+\\b', 'g');", r"const re = new RegExp('\\bfoo\\b');"),
    ("MAT001", "go", r'var word = regexp.MustCompile(`\w+`)', r'var word = regexp.MustCompile(`[\p{L}\p{M}\p{N}_]+`)'),
    ("MAT002", "js", r"const runs = s.match(/[\p{L}]+/gu);", r"const runs = s.match(/[\p{L}\p{M}]+/gu);"),
    ("MAT002", "rs", 'let re = Regex::new(r"[\\p{L}\\p{N}]+").unwrap();', 'let re = Regex::new(r"[\\p{L}\\p{M}\\p{N}]+").unwrap();'),
    ("MAT003", "py", "if not name.isalpha():", "if not name.isdigit():"),
    ("MAT005", "js", "if (!/^[a-zA-Z ]+$/.test(firstName)) throw err;", "if (!/^[0-9]+$/.test(pin)) throw err;"),
    ("MAT005", "py", "NAME_RE = re.compile(r'^[A-Za-z .]+$')", "PIN_RE = re.compile(r'^[0-9]{6}$')"),
    ("MAT006", "js", "const short = title.slice(0, 40);", "const firstTwo = items.slice(0, 2);"),
    ("MAT006", "py", "preview = description[:120]", "head = rows[:120]"),
    ("MAT006", "rs", "let s = &name[..max_len];", "let s = &bytes[..max_len];"),
    ("MAT007", "py", "mirrored = word[::-1]", "mirrored = list(reversed(items))"),
    ("MAT007", "js", "const r = s.split('').reverse().join('');", "const r = arr.reverse();"),
    ("MAT008", "rs", "let core = word.trim_matches(|c: char| !c.is_alphanumeric());", "let ok = word.chars().any(char::is_alphanumeric);"),
    ("MAT008", "rs", "let end = raw.rfind(|c: char| c.is_alphanumeric());", "let end = raw.rfind(' ');"),
    ("MAT008", "rs", "text.split(|c: char| !c.is_alphanumeric())", "text.split_whitespace()"),
    ("MAT002", "js", r'const key = mode.replace(/[^\p{L}\p{N}_-]/gu, "");', r'const key = mode.replace(/[^\p{L}\p{M}\p{N}_-]/gu, "");'),
    ("MAT001", "java", r'Pattern p = Pattern.compile("\\w+");', r'Pattern p = Pattern.compile("[\\p{L}\\p{M}\\p{N}_]+");'),
    ("MAT001", "java", r'val words = text.split(Regex("""\W+"""))', r'val parts = path.split("/")'),
    ("MAT001", "java", r'val r = "\\w+".toRegex()', r'val r = "[0-9]+".toRegex()'),
    ("MAT005", "java", 'if (!firstName.matches("[a-zA-Z ]+")) throw e;', 'if (!pin.matches("[0-9]{6}")) throw e;'),
    ("MAT006", "java", "String s = title.substring(0, 40);", "String s = items.subList(0, 4);"),
    ("MAT006", "java", "val short = title.take(40)", "val firstTwo = items.take(2)"),
    ("MAT007", "java", "String r = new StringBuilder(name).reverse().toString();", "Collections.reverse(list);"),
    ("MAT007", "java", "val r = name.reversed()", "val r = items.reversed()"),
    ("MAT009", "java", "boolean ok = Character.isLetter(c);", "boolean ok = Character.isDigit(c);"),
    ("MAT009", "java", "val ok = name.all { it.isLetter() }", "val ok = pin.all { it.isDigit() }"),
    ("MAT001", "cs", r'var words = Regex.Matches(title, @"\w+");', r'var words = Regex.Matches(title, @"[\p{L}\p{M}\p{Nd}_]+");'),
    ("MAT005", "cs", r'if (!Regex.IsMatch(firstName, "^[a-zA-Z ]+$")) return;', r'if (!Regex.IsMatch(pin, "^[0-9]{6}$")) return;'),
    ("MAT006", "cs", "var s = title.Substring(0, 40);", "var s = items.GetRange(0, 4);"),
    ("MAT009", "cs", "bool ok = char.IsLetter(c);", "bool ok = char.IsDigit(c);"),
]


@pytest.mark.parametrize("rule,lang,bad,good", CASES)
def test_rule_flags_bad_and_spares_good(rule, lang, bad, good):
    assert rule in ids(bad, lang), bad
    assert rule not in ids(good, lang), good


def test_rust_word_class_is_not_flagged_because_rust_w_includes_marks():
    assert "MAT001" not in ids('let re = Regex::new(r"\\w+").unwrap();', "rs")


def test_go_isletter_is_flagged_unless_the_file_also_checks_marks():
    bad = "func ok(r rune) bool { return unicode.IsLetter(r) }"
    assert "MAT004" in ids(bad, "go")
    assert "MAT004" not in ids(bad + "\nfunc m(r rune) bool { return unicode.IsMark(r) }", "go")


def test_comments_and_inline_ignores_are_skipped():
    assert ids("# name.isalpha() is wrong here", "py") == []
    assert ids("ok = name.isalpha()  # matra: ignore", "py") == []
    assert ids("ok = name.isalpha()  # matra: ignore[MAT003]", "py") == []
    assert ids("ok = name.isalpha()  # matra: ignore[MAT006]", "py") == ["MAT003"]


def test_the_evidence_in_the_rules_is_true():
    # The rules' claims, checked against this Python.
    assert re.findall(r"\w+", "हिंदी") == ["ह", "द"]
    assert not "हिंदी".isalpha() and not "தமிழ்".isalpha() and not "বাংলা".isalpha() and not "ਪੰਜਾਬੀ".isalpha()
    assert "क्षमा"[:2] == "क््"[:2]
    assert "हिंदी"[::-1] == "ीदंिह"
    assert re.fullmatch(r"[a-zA-Z ]+", "प्रिया") is None


def test_scan_walks_a_tree_and_skips_vendored_dirs(tmp_path):
    (tmp_path / "app.py").write_text("ok = name.isalpha()\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("x.match(/\\w+/)\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("name.isalpha()\n", encoding="utf-8")
    found = scan([tmp_path])
    assert [(f.rule.id, f.path.endswith("app.py")) for f in found] == [("MAT003", True)]


def test_min_confidence_and_select_filter(tmp_path):
    (tmp_path / "a.py").write_text("ok = name.isalpha()\npreview = title[:10]\n", encoding="utf-8")
    assert {f.rule.id for f in scan([tmp_path])} == {"MAT003", "MAT006"}
    assert {f.rule.id for f in scan([tmp_path], min_confidence="medium")} == {"MAT003"}
    assert {f.rule.id for f in scan([tmp_path], select={"MAT006"})} == {"MAT006"}


def test_sarif_is_well_formed(tmp_path):
    (tmp_path / "a.py").write_text("ok = name.isalpha()\n", encoding="utf-8")
    doc = _sarif(scan([tmp_path]))
    run = doc["runs"][0]
    assert doc["version"] == "2.1.0"
    assert run["tool"]["driver"]["rules"][0]["id"] == "MAT003"
    assert run["results"][0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 1
    json.dumps(doc)


def test_cli_exit_codes(tmp_path, capsys):
    (tmp_path / "a.py").write_text("ok = name.isalpha()\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 1
    assert main(["check", str(tmp_path), "--exit-zero"]) == 0
    assert main(["check", str(tmp_path), "--ignore", "MAT003"]) == 0
    assert main(["demo"]) == 0
    assert "हिंदी" in capsys.readouterr().out


# Precision: patterns seen in real projects that are ASCII by design.
NOT_FLAGGED = [
    ("py", r"vpas = re.findall(r'\b[\w.\-]+@[\w]+\b', page)"),  # UPI IDs are ASCII
    ("js", r'return text.replace(/\bClipy\b(?! Local)/g, "Clipy Local");'),  # a fixed word
    ("js", r"if (/^DirectShow audio devices\b/i.test(body)) {"),  # tool output
    ("js", r"const select = markup.match(/<select\b[^>]*>/)?.[0];"),  # markup
    ("py", "return len(g) == 15 and g[:14].isalnum()"),  # a GSTIN, ASCII by spec
]


@pytest.mark.parametrize("lang,code", NOT_FLAGGED)
def test_ascii_by_design_patterns_are_not_flagged(lang, code):
    assert [i for i in ids(code, lang) if i in {"MAT001", "MAT003"}] == []


def test_list_reversal_and_key_patterns_are_not_flagged():
    assert "MAT007" not in ids("for i, o in enumerate(ops[::-1]):", "py")
    assert "MAT007" in ids("backwards = title[::-1]", "py")
    assert "MAT005" not in ids("const SECRET_KEY_FRAGMENT = `[A-Za-z0-9_-]*(?:${SECRET_KEY_NAMES})`;", "js")


def test_ignore_file_directive():
    assert ids("# matra: ignore-file\nok = name.isalpha()\n", "py") == []


def test_java_unicode_flag_and_mark_checks_silence_the_jvm_rules():
    assert "MAT001" not in ids('Pattern p = Pattern.compile("\\\\w+", Pattern.UNICODE_CHARACTER_CLASS);', "java")
    assert "MAT001" not in ids('val r = Regex("(?U)\\\\w+")', "java")
    ok = "boolean ok = Character.isLetter(c) || Character.getType(c) == Character.NON_SPACING_MARK;"
    assert "MAT009" not in ids(ok, "java")


def test_mat008_flags_the_end_of_a_word_not_its_start():
    assert "MAT008" not in ids("let start = raw.find(|c: char| c.is_alphanumeric()).unwrap_or(0);", "rs")
    assert "MAT008" not in ids("if let Some(first) = name.chars().find(|c| c.is_alphabetic()) {", "rs")
    chain = "let end = token\n    .char_indices()\n    .rev()\n    .find(|(_, c)| c.is_alphanumeric())\n"
    assert ids(chain, "rs") == ["MAT008"]
    assert "MAT008" in ids("let end = raw.rfind(|c: char| c.is_alphanumeric());", "rs")


def confidences(code: str, lang: str) -> dict[str, str]:
    return {f.rule.id: f.confidence for f in scan_text(code, "x", lang)}


# Real lines (from frappe and clipy) that use the pattern on identifiers, not
# human text: still reported, but at low confidence so `--min-confidence
# medium` (the Action's default) stays quiet.
IDENTIFIER_LINES = [
    ("js", r"const marker = /#\[tauri::command\][^\n]*\n\s*(fn\s+(\w+))/g;", "MAT001"),
    ("py", r'_LITELLM_WRAPPING = re.compile(r"^litellm\.(\w+):\s*")', "MAT001"),
    ("py", r'if not re.fullmatch(r"\w+", column):', "MAT001"),
    ("js", r"validFor: /^\w*$/,", "MAT001"),
    ("js", r"const matches = text.match(/([\w]+(?:\.[\w]+)*)\.$/)", "MAT001"),
    ("py", r'SITE_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9._-]+$")', "MAT005"),
    ("js", r"return /^[A-Za-z_$][\w$]*$/.test(name) ? name : JSON.stringify(name)", "MAT005"),
    ("py", 'ok = potential_parent_fieldname.replace("_", "").isalnum()', "MAT003"),
]


@pytest.mark.parametrize("lang,code,rule", IDENTIFIER_LINES)
def test_identifier_patterns_are_low_confidence(lang, code, rule):
    assert confidences(code, lang).get(rule) == "low"


# Real lines that do handle human text keep their confidence.
TEXT_LINES = [
    ("py", r'word_regex = re.compile(r"\w+")', "MAT001", "medium"),
    ("py", r'title_tokens = set(re.findall(r"\w+", original_title))', "MAT001", "medium"),
    ("py", r"EMAIL_NAME_PATTERN = re.compile(r\"[^A-Za-z0-9À-ɏ\/\_\' ]+\")", "MAT005", "medium"),
    ("py", "if len(word) > 2 and word.isalpha():", "MAT003", "high"),
]


@pytest.mark.parametrize("lang,code,rule,level", TEXT_LINES)
def test_text_patterns_keep_their_confidence(lang, code, rule, level):
    assert confidences(code, lang).get(rule) == level


def test_min_confidence_filters_downgraded_findings(tmp_path):
    (tmp_path / "a.py").write_text('ok = re.fullmatch(r"\\w+", column)\nwords = re.findall(r"\\w+", text)\n', encoding="utf-8")
    assert [f.line for f in scan([tmp_path], min_confidence="medium")] == [2]
    assert [f.line for f in scan([tmp_path])] == [1, 2]


def test_mat002_leading_strip_is_low():
    assert confidences(r'.replace(/^[^_a-zA-Z\p{L}]+/u, "")', "js").get("MAT002") == "low"


def test_csharp_mark_check_silences_mat009_and_verbatim_strings_are_scanned():
    ok = "bool ok = char.IsLetter(c) || CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.SpacingCombiningMark;"
    assert "MAT009" not in ids(ok, "cs")
    assert "MAT001" not in ids(r'var email = new Regex(@"^[\w.]+@[\w.]+$");', "cs")
