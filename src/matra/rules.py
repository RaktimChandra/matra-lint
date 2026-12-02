"""matra: ignore-file (this file holds the bad patterns as examples)

The rules. Each one is a pattern of code that breaks text written in Indian
scripts, with the evidence that it does (measured, not assumed) and the fix.

Languages: js (JavaScript and TypeScript), py, go, rs, java (Java and Kotlin), cs (C#).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    languages: frozenset[str]
    pattern: re.Pattern[str]
    confidence: str  # "high" | "medium" | "low"
    message: str
    evidence: str
    fix: dict[str, str]
    #: The finding is dropped when the same file also matches this pattern
    #: (for example a mark test next to a letter test).
    unless_in_file: re.Pattern[str] | None = None
    #: The finding is dropped when the matched line also matches this.
    unless_line: re.Pattern[str] | None = None
    #: The finding is kept only when the matched line also matches this.
    only_if_line: re.Pattern[str] | None = None
    tags: tuple[str, ...] = field(default=())
    #: Per-language replacements for `pattern` and `unless_in_file`, for
    #: languages whose syntax or defaults differ (a Java regex is a string).
    lang_pattern: dict[str, re.Pattern[str]] = field(default_factory=dict)
    lang_unless_in_file: dict[str, re.Pattern[str]] = field(default_factory=dict)
    #: A second pattern that only counts when `context` matches the line or the
    #: line before it (for chains split over lines, like `.rev()` then `.find(`).
    pattern_in_context: re.Pattern[str] | None = None
    context: re.Pattern[str] | None = None
    #: A finding on a line that matches `downgrade_if`, or does not match
    #: `downgrade_unless`, is reported at low confidence instead: the pattern
    #: is right but the line does not look like it handles human text.
    downgrade_if: re.Pattern[str] | None = None
    downgrade_unless: re.Pattern[str] | None = None

    def confidence_on(self, line: str) -> str:
        if self.downgrade_if is not None and self.downgrade_if.search(line):
            return "low"
        if self.downgrade_unless is not None and not self.downgrade_unless.search(line):
            return "low"
        return self.confidence

    def pattern_for(self, language: str) -> re.Pattern[str]:
        return self.lang_pattern.get(language, self.pattern)

    def unless_in_file_for(self, language: str) -> re.Pattern[str] | None:
        return self.lang_unless_in_file.get(language, self.unless_in_file)


ALL = frozenset({"js", "py", "go", "rs", "java", "cs"})

# A generic word pattern (one that splits or matches human words, not a fixed
# token): \w+ or \W+ or \w*, a class of \w with ' or -, or \b next to \w.
_W = r"\\{1,2}"
_GENERIC_WORD = (
    r"(?:" + _W + r"[wW][+*]"
    r"|\[" + _W + r"w['\s\-]*\][+*]"
    r"|" + _W + r"b" + _W + r"w"
    r"|" + _W + r"w[+*]?" + _W + r"b)"
)

_RS_ALNUM_CLOSURE = r"(?:\|[^|]*\|\s*!?\s*\w+\.is_alpha(?:numeric|betic)\(\)|char::is_alpha(?:numeric|betic)\b)"

TEXTY = (
    r"(?:name|title|text|label|caption|summary|snippet|desc|description|message|msg|"
    r"comment|bio|address|city|content|body|preview|subject|headline|query|search)"
)

RULES: list[Rule] = [
    Rule(
        id="MAT001",
        name="ascii-word-class",
        languages=frozenset({"js", "py", "go", "java", "cs"}),
        pattern=re.compile(
            r"(?:/[^/\n]*" + _GENERIC_WORD + r"[^/\n]*/[a-z]*"  # JS regex literal
            r"|(?:RegExp|re\.\w+|regexp\.\w+|regex\.\w+)\s*\([^)\n]*" + _GENERIC_WORD + r")"
        ),
        # An address, handle or file-format pattern is ASCII by design.
        # Email, URL, file-extension and markup patterns are not about words.
        # (An @ that starts a C# verbatim string, @"...", does not count.)
        unless_line=re.compile(r"@(?!\$?\")|https?:|\\.\w{2,4}\b|<\\?/?"),
        confidence="medium",
        message=r"\w and \b do not count Indian-script vowel signs as word characters, so words are shattered or never matched.",
        evidence=(
            "Python: re.findall(r'\\w+', 'हिंदी') == ['ह', 'द']. "
            "JavaScript: 'हिंदी'.match(/\\w+/gu) is null, and \\b finds no boundary in 'தமிழ்'."
        ),
        fix={
            "py": r"Use the `regex` module with [\p{L}\p{M}\p{N}_]+ (and lookarounds instead of \b).",
            "js": r"Use /[\p{L}\p{M}\p{N}_]+/u, and (?<![\p{L}\p{M}\p{N}_]) instead of \b.",
            "go": r"Use [\p{L}\p{M}\p{N}_]+ instead of \w (RE2 supports \p classes).",
            "java": r"Compile with Pattern.UNICODE_CHARACTER_CLASS (or start the pattern with (?U), which also works in Kotlin).",
            "cs": r"Use [\p{L}\p{M}\p{Nd}_]+ instead of \w: .NET's \w includes nonspacing marks (Mn) but not spacing ones (Mc), such as the vowel sign ि.",
        },
        # Java and Kotlin patterns are string literals passed to the regex API;
        # \w is ASCII-only unless UNICODE_CHARACTER_CLASS or (?U) is used.
        lang_pattern={
            "java": re.compile(
                r"(?:Pattern\.(?:compile|matches)|\.(?:matches|split|replaceAll|replaceFirst)|\bRegex|\.toRegex)\s*\(?\s*"
                r'(?:"[^"\n]*' + _GENERIC_WORD + r'|"""[^\n]*' + _GENERIC_WORD + r")"
                r'|"[^"\n]*' + _GENERIC_WORD + r'[^"\n]*"\s*\.toRegex\('
            ),
            # C#: Regex(...) / Regex.Matches(s, ...) with a verbatim or normal string.
            "cs": re.compile(
                r"\bRegex(?:\.\w+)?\s*\((?:[^()\n]*,\s*)?\$?@?\$?\"[^\"\n]*" + _GENERIC_WORD
            ),
        },
        lang_unless_in_file={"java": re.compile(r"UNICODE_CHARACTER_CLASS|\(\?[a-zA-Z]*U")},
        # Most \w in real code matches identifiers (field names, SQL columns,
        # template placeholders), which are ASCII by design. Medium only when
        # the line is about words or human text; low otherwise.
        downgrade_unless=re.compile(r"(?i)" + TEXTY + r"|word|token|tokeni[sz]|keyword|sentence|search|initial|(?<!\\)\b(?:txt|str|s)\b"),
        downgrade_if=re.compile(
            r"(?i)field|column|\btab\b|table|identifier|selector|attr|class|route|url|path|"
            r"placeholder|template|sql|matchBefore|validFor|\bcode\b|%\\?\(|\\\{|"
            r"litellm|exception|error|\bcss\b|\bpx\b|\baction\b|propert|context\.|flag|"
            r"toUpperCase|toLocaleUpperCase|capitali[sz]e|title\(\)|"
            # a dotted name: \w+\.\w+, litellm\.\w+
            r"\\\.\(?\[?\\{1,2}w|\\{1,2}w[+*]?\)?\\\.|\bfunction\b"
        ),
        tags=("regex",),
    ),
    Rule(
        id="MAT002",
        name="letters-without-marks",
        languages=ALL,
        pattern=re.compile(
            r"\[[^\]\n]*\\\\?p\{(?:L|Letter|Lo|Lu|Ll)\}(?![^\]\n]*\\\\?p\{(?:M|Mark|Mn|Mc)\})[^\]\n]*\][+*]"
            # A negated class strips what is not a letter, marks included:
            # "कार्ड".replace(/[^\p{L}\p{N}]/gu, "") == "करड".
            r"|\[\^[^\]\n]*\\\\?p\{(?:L|Letter|Lo|Lu|Ll)\}(?![^\]\n]*\\\\?p\{(?:M|Mark|Mn|Mc)\})[^\]\n]*\]"
        ),
        # Stripping only at the start (/^[^\p{L}]+/) is safe: a word cannot
        # start with a mark.
        downgrade_if=re.compile(r"\^\[\^"),
        confidence="high",
        message=r"A run of \p{L} stops at every vowel sign (\p{M}), and a negated [^\p{L}] class deletes them, so words are split or mangled.",
        evidence="JavaScript: 'हिंदी'.match(/[\\p{L}]+/gu) == ['ह', 'द']; 'தமிழ்' gives ['தம', 'ழ'].",
        fix={lang: r"Add \p{M} to the class: [\p{L}\p{M}...]+." for lang in ALL},
        tags=("regex",),
    ),
    Rule(
        id="MAT003",
        name="isalpha-rejects-indic",
        languages=frozenset({"py"}),
        pattern=re.compile(r"\.(?:isalpha|isalnum)\(\)"),
        only_if_line=re.compile(r"(?i)" + TEXTY + r"|word|input|token|value|surname|\bs\b|\btext\b"),
        downgrade_if=re.compile(r"(?i)field|ident|extension|module|\bkey|\bvar|slug|class_?name|file_?name"),
        confidence="high",
        message="str.isalpha() and str.isalnum() are False for every word with a vowel sign, so validation rejects names written in Indian scripts.",
        evidence="'हिंदी'.isalpha(), 'தமிழ்'.isalpha(), 'বাংলা'.isalpha() and 'ਪੰਜਾਬੀ'.isalpha() are all False.",
        fix={"py": r"Test per grapheme, or use regex.fullmatch(r'[\p{L}\p{M}]+', s) for letters."},
        tags=("validation",),
    ),
    Rule(
        id="MAT004",
        name="go-isletter-without-ismark",
        languages=frozenset({"go"}),
        pattern=re.compile(r"unicode\.Is(?:Letter|L)\b"),
        confidence="medium",
        message="unicode.IsLetter is false for vowel signs; splitting or validating words with it breaks Indian-script words.",
        evidence="unicode.IsLetter('ि') is false (category Mc), so strings.FieldsFunc(s, notLetter) splits 'हिंदी' into 'ह' and 'द'.",
        fix={"go": "Treat unicode.IsMark(r) as part of a word: unicode.IsLetter(r) || unicode.IsMark(r)."},
        unless_in_file=re.compile(r"unicode\.(?:IsMark|M\b|Mn\b|Mc\b)"),
        tags=("validation",),
    ),
    Rule(
        id="MAT005",
        name="ascii-only-name-pattern",
        languages=ALL,
        pattern=re.compile(r"\[\^?(?:A-Za-z|a-zA-Z)[^\]\n]*\]"),
        only_if_line=re.compile(r"(?i)(?:first|last|full|user|display|person|customer)?_?name|city|address|state"),
        unless_line=re.compile(r"(?i)secret|token|key|hash|hex|uuid|slug|env|header|var_?name|file_?name|class_?name|tag_?name"),
        # Classes with digits ([A-Za-z0-9_-]) validate identifiers (site, package,
        # variable names), which are ASCII by design; low unless they also
        # admit accented letters, which shows the author meant human names.
        downgrade_if=re.compile(
            r"\[[^\]\n]*0-9(?![^\]\n]*(?:\\u00|\\x[cC]0|À))"
            r"|(?i:(?:site|icon|package|variable|module|host|app|table|column|doctype|field)_?name|\bcall_id\b|spdx|\bcode\b)"
            r"|_\$|\\w\$"  # $ in the class: a JavaScript identifier
        ),
        confidence="medium",
        message="An [A-Za-z] pattern on a name or place field rejects every name written in an Indian script.",
        evidence="/^[a-zA-Z ]+$/.test('प्रिया') is false.",
        fix={lang: r"Allow letters and marks from any script: ^[\p{L}\p{M} .'-]+$ (u flag in JS, `regex` in Python)." for lang in ALL},
        tags=("validation",),
    ),
    Rule(
        id="MAT006",
        name="truncation-splits-syllables",
        languages=ALL,
        pattern=re.compile(
            r"(?i)\b\w*" + TEXTY + r"\w*\s*(?:"
            r"\.(?:slice|substring|substr)\(\s*0\s*,"  # js
            r"|\[\s*:\s*[\w.]+\s*\]"  # py / go
            r"|\[\s*\.\.\s*[\w.]+\s*\]"  # rs
            r"|\.take\(\s*[\w.]+\s*\)"  # kotlin
            r")"
        ),
        confidence="low",
        message="Cutting text at a fixed index can split a syllable, leaving a dangling vowel sign or virama (and in Rust a byte index can panic).",
        evidence="Python: 'क्षमा'[:2] == 'क्' (half a conjunct). Rust: &\"हिंदी\"[..4] panics (not a char boundary).",
        fix={
            "py": r"Cut at grapheme clusters: ''.join(regex.findall(r'\X', s)[:n]).",
            "js": "Cut at grapheme clusters: [...new Intl.Segmenter().segment(s)].slice(0, n).map(x => x.segment).join('').",
            "go": "Cut at grapheme clusters (github.com/rivo/uniseg), never with s[:n] on a string.",
            "rs": "Cut at grapheme clusters with unicode-segmentation: s.graphemes(true).take(n).collect::<String>().",
            "java": "Cut at grapheme clusters with java.text.BreakIterator.getCharacterInstance() (ICU4J's is more current).",
            "cs": "Cut at text elements: System.Globalization.StringInfo (LengthInTextElements, SubstringByTextElements).",
        },
        tags=("truncation",),
    ),
    Rule(
        id="MAT007",
        name="per-character-reversal",
        languages=ALL,
        pattern=re.compile(
            r"""\.split\(\s*(["'])\1\s*\)\s*\.reverse\(\)"""
            r"|\[\.\.\.\w+\]\.reverse\(\)"
            r"|(?i:\b\w*" + TEXTY + r"\w*|\bword\w*|\bs\b|\bstring\w*)\[\s*::\s*-1\s*\]"
            r"|\.chars\(\)\s*\.rev\(\)"
            r"|StringBuilder\([^)\n]*\)\s*\.reverse\(\)"  # java: reverses code points
            r"|(?i:\b\w*" + TEXTY + r"\w*|\bword\w*)\.reversed\(\)"  # kotlin
        ),
        confidence="low",
        message="Reversing code points moves vowel signs onto the wrong consonant.",
        evidence="Python: 'हिंदी'[::-1] == 'ीदंिह', which starts with an orphan vowel sign.",
        fix={lang: "Reverse grapheme clusters, not code points." for lang in ALL},
        tags=("transform",),
    ),
    Rule(
        id="MAT008",
        name="alphanumeric-word-edge-drops-marks",
        languages=frozenset({"rs"}),
        # A word cannot start with a mark, so a forward find of its first letter
        # is safe; finding its end (rfind, trim, split, or .rev() then find) is not.
        pattern=re.compile(
            r"(?:trim(?:_end)?_matches|rfind|split|rposition)\(\s*" + _RS_ALNUM_CLOSURE
        ),
        pattern_in_context=re.compile(r"(?:find|position)\(\s*" + _RS_ALNUM_CLOSURE),
        context=re.compile(r"\.rev\(\)"),
        confidence="medium",
        message="char::is_alphanumeric is false for viramas, nuktas, the Tamil pulli and decomposed accents; using it to find a word's edges cuts the word's last mark off.",
        evidence="'\u0BCD'.is_alphanumeric() is false, so \"தமிழ்\".trim_matches(|c: char| !c.is_alphanumeric()) == \"தமிழ\".",
        fix={"rs": "Count marks as word characters: c.is_alphanumeric() || is_mark(c) (General_Category M, e.g. from a range table or regex \\p{M})."},
        unless_in_file=re.compile(r"is_mark|is_word_char|\\p\{M\}|unicode_segmentation|GraphemeCat"),
        tags=("tokenize",),
    ),
    Rule(
        id="MAT009",
        name="isletter-without-mark",
        languages=frozenset({"java", "cs"}),
        pattern=re.compile(r"Character\.isLetter(?:OrDigit)?\b|\.isLetter(?:OrDigit)?\(\)|::isLetter(?:OrDigit)?\b"),
        confidence="medium",
        message="Character.isLetter is false for vowel signs and viramas, so a word split or validated with it breaks Indian-script words.",
        evidence="Java: Character.isLetter('\u093F') (the vowel sign ि) and Character.isLetterOrDigit('\u094D') (the virama) are both false; so are C#'s char.IsLetter and char.IsLetterOrDigit.",
        fix={
            "java": "Count marks as part of a word: Character.isLetter(c) || Character.getType(c) == Character.NON_SPACING_MARK || ... == Character.COMBINING_SPACING_MARK (Kotlin: c.category in setOf(CharCategory.NON_SPACING_MARK, CharCategory.COMBINING_SPACING_MARK)).",
            "cs": "Count marks as part of a word: char.IsLetter(c) || CharUnicodeInfo.GetUnicodeCategory(c) is UnicodeCategory.NonSpacingMark or UnicodeCategory.SpacingCombiningMark.",
        },
        lang_pattern={"cs": re.compile(r"\b[cC]har\.IsLetter(?:OrDigit)?\b")},
        lang_unless_in_file={"cs": re.compile(r"NonSpacingMark|SpacingCombiningMark|EnclosingMark|\\p\{M")},
        unless_in_file=re.compile(r"NON_SPACING_MARK|COMBINING_SPACING_MARK|ENCLOSING_MARK|\\p\{M|isMark"),
        tags=("validation", "tokenize"),
    ),
]

BY_ID = {rule.id: rule for rule in RULES}
