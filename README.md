# matra

**Find code that breaks text written in Indian scripts.**

Most text code is written and tested in English. Run it on Hindi, Bengali, Tamil or any of India's scripts and it fails quietly: words fall apart, real names are rejected, and truncated text ends in half a syllable. The cause is almost always the same. Indian scripts write vowels as **combining marks** (matras) attached to consonants, and ASCII-minded code does not count those marks as letters.

`matra` finds that code in JavaScript/TypeScript, Python, Go, Rust, Java, Kotlin and C#, shows the word it breaks, and gives the fix. `matra fuzz` then proves it by running your own functions on real words in 11 scripts. Every claim a rule makes is measured by the test suite in the runtime it is about: Python, node, java, go, rustc and dotnet.

```
$ matra demo
What ASCII-minded Python does to Indian-script text:

  re.findall(r'\w+', 'हिंदी')                -> ['ह', 'द']
  'हिंदी'.isalpha()                         -> False
  re.fullmatch(r'[A-Za-z ]+', 'प्रिया')        -> None
  'क्षमा'[:2]                               -> 'क्'
  'हिंदी'[::-1]                             -> 'ीदंिह'
```

None of these is exotic. `'हिंदी'.isalpha()` is `False`, and so is `isalpha()` for every word with a vowel sign in Tamil, Bengali, Telugu, Punjabi and the rest. So a name check built on it rejects every name written in an Indian script. In JavaScript, `/\w+/u` matches nothing at all in `'हिंदी'`, and `\b` finds no word boundary in `'தமிழ்'`.

Read more: [Your code works in English. Here's how it breaks Hindi, Tamil and Bengali — and a linter that finds it](https://medium.com/@raktimchandra26/your-code-works-in-english-heres-how-it-breaks-hindi-tamil-and-bengali-4f186aab2623) (Medium).

## Install

```
pip install matra-lint
```

## Use

```
matra check .                       # scan a project
matra check src --min-confidence medium
matra check . --format sarif > matra.sarif   # GitHub code scanning
matra check . --format github      # annotations in a GitHub Actions log
matra rules                         # every rule with its evidence
matra explain MAT003                # one rule: evidence and the fix per language
matra fuzz myapp.text:truncate --kind truncate
```

`check` exits with 1 when it finds something, 2 on a usage or settings error, so it can gate CI. Silence a line with `# matra: ignore` or `// matra: ignore[MAT006]`, or a whole file (fixtures, test data) with `matra: ignore-file` in its first 10 lines.

### Settings

In `pyproject.toml` (or the top level of `.matra.toml`), found from the scanned path upwards. Flags win over the file.

```toml
[tool.matra]
min-confidence = "medium"
ignore = ["MAT006"]
exclude = ["tests/fixtures/**", "**/*_pb2.py"]
baseline = "matra-baseline.json"
```

Unknown settings and rule ids are errors, not silent no-ops.

### Adopting it on an existing codebase

```
matra check . --write-baseline matra-baseline.json   # record what is there today
matra check . --baseline matra-baseline.json          # from now on, only new findings fail
```

Baseline entries are keyed by rule, file and the code on the line, not the line number, so editing elsewhere in a file does not resurface a known finding. A second copy of the same bad line is still reported.

### Confidence

Each finding has a confidence. A rule can report below its own level when the line does not look like it handles human text: `re.fullmatch(r"\w+", column)` or `[A-Za-z0-9_-]+` for a package name are ASCII by design, so they are `low`, while `re.findall(r"\w+", title)` stays `medium`. `--min-confidence medium` (the Action's default) shows only the findings worth reading first.

## Rules

Every rule's evidence is checked by the test suite against the real runtime, not assumed.

| Rule | Languages | Confidence | Flags | Breaks because |
| --- | --- | --- | --- | --- |
| MAT001 ascii-word-class | JS/TS, Python, Go | medium | `\w`, `\b` in a regex | `re.findall(r'\w+', 'हिंदी') == ['ह', 'द']`; in JS `/\w+/u` finds nothing |
| MAT002 letters-without-marks | all | high | `[\p{L}...]+` with no `\p{M}` | `'हिंदी'.match(/[\p{L}]+/gu)` gives `['ह', 'द']` |
| MAT003 isalpha-rejects-indic | Python | high | `.isalpha()`, `.isalnum()` | `False` for every word with a vowel sign |
| MAT004 go-isletter-without-ismark | Go | medium | `unicode.IsLetter` with no `IsMark` in the file | vowel signs are category M, not L |
| MAT005 ascii-only-name-pattern | all | medium | `[A-Za-z]` on a name, city or address | rejects `प्रिया` |
| MAT006 truncation-splits-syllables | all | low | `title.slice(0, n)`, `text[:n]`, `&name[..n]` | `'क्षमा'[:2] == 'क्'`; in Rust a byte cut can panic |
| MAT007 per-character-reversal | all | low | `s[::-1]`, `.split('').reverse()` | `'हिंदी'[::-1]` starts with an orphan vowel sign |
| MAT008 alphanumeric-word-edge-drops-marks | Rust | medium | `trim_matches(\|c\| !c.is_alphanumeric())`, `rfind(...)`, `.rev().find(...)` | `"தமிழ்"` trims to `"தமிழ"`: the pulli is not alphanumeric |
| MAT009 isletter-without-mark | Java, Kotlin, C# | medium | `Character.isLetter`, `isLetterOrDigit()`, `char.IsLetter` with no mark check in the file | `Character.isLetter('ि')` and `char.IsLetter('ि')` are false |

MAT001 also covers Java and Kotlin, where `\w` is ASCII-only unless the pattern uses `Pattern.UNICODE_CHARACTER_CLASS` or `(?U)`: `Pattern.compile("\\w+")` finds no word in `हिंदी`. In C#, .NET's `\w` includes nonspacing marks but not spacing ones, so `Regex.Matches("हिंदी", @"\w+")` finds two pieces; MAT001 covers `Regex(...)` and `Regex.Matches/Split/IsMatch(...)` too. Rust's `\w` already includes marks, so MAT001 skips Rust.

## Fuzz your own functions

Static rules can only guess. The fuzz checks run your function on real words and report exactly which word broke:

```python
from matra.fuzz import check_truncate, check_tokenize, check_validator

check_truncate(my_truncate)     # my_truncate(text, n) -> str: must end on a grapheme boundary
check_tokenize(my_tokenize)     # my_tokenize(text) -> list[str]: must keep words whole
check_validator(is_valid_name)  # is_valid_name(name) -> bool: must accept real names
```

Grapheme boundaries come from Unicode's own rules (UAX #29, including the conjunct rules added in Unicode 15.1), via the `regex` module.

## In CI

```yaml
permissions:
  contents: read
  security-events: write   # for the Security tab
steps:
  - uses: actions/checkout@v4
  - uses: RaktimChandra/matra-lint@main
    with:
      min-confidence: medium            # default
      baseline: matra-baseline.json     # optional: fail only on new findings
```

Findings are annotated on the pull request's changed lines and uploaded to code scanning. Set `upload-sarif: "false"` to skip the upload, or `fail-on-findings: "false"` to report without failing.

### pre-commit

```yaml
repos:
  - repo: https://github.com/RaktimChandra/matra-lint
    rev: 0c81c6c9ecb8ad6e79b259dceadef296af8b5315  # 0.4.0
    hooks:
      - id: matra
```

## Found in the wild

Bugs found with matra or while building its rules, each reported with a failing test and a fix. The rule that now catches each one is in brackets.

- [Clipy #986](https://github.com/clipy-recorder/clipy/issues/986) (MAT008, written from this bug): the transcription dictionary cut the final pulli, nukta or virama off Tamil and Hindi words, so `தமிழ்` could not be added and learning saved the misspelling `முருகன`.
- [Clipy #985](https://github.com/clipy-recorder/clipy/issues/985) (MAT006): moment captions were cut at a fixed UTF-16 index, ending Hindi narration on a dangling virama (`…रिकॉर्`).
- [Clipy #987](https://github.com/clipy-recorder/clipy/issues/987) (no rule; found by reading the sentence-end code): transcripts never broke at a danda (`।`), `؟` or `۔`.
- [Clipy #982](https://github.com/clipy-recorder/clipy/issues/982) (no rule; found by differential fuzzing of the TypeScript and Rust ports): a transcript grouper split `कि` into two segments when the vowel sign arrived as its own token.
- Frappe [#48837](https://github.com/frappe/frappe/issues/48837) (MAT002): users with Hindi or Tamil names cannot be @-mentioned. [#48838](https://github.com/frappe/frappe/issues/48838) (MAT005): email display names in Indian scripts are erased. [#48839](https://github.com/frappe/frappe/issues/48839) (MAT001, MAT003): search ranking and spelling vocabulary split Hindi words into fragments. [#48840](https://github.com/frappe/frappe/issues/48840) (MAT003): a Custom Field labelled `काम` is saved as `custom_कम` and collides with `कम`.
- A hotel-booking app's `validate_name` used `^[A-Za-z]+...$`. `matra fuzz --kind validate` showed it rejected all 9 real names in 9 scripts (राकेश, முருகன், সৌরভ, ...).

## Precision

Measured by hand-labelling every `--min-confidence medium` finding on real code (December 2026). A finding counts as a true positive when the code would mishandle Indian-script text that reaches it.

| Codebase | Files scanned | Findings | True positives | Time |
| --- | ---: | ---: | ---: | ---: |
| Clipy (Rust, TypeScript) | 399 | 13 | 13 | 0.3 s |
| Frappe (Python, JavaScript) | 3,708 | 10 | 7 | 2.6 s |
| ERPNext (Python, JavaScript) | 4,045 | 1 | 1 | 1.2 s |
| Frappe HR | 970 | 0 | — | 0.2 s |
| Hasgeek Funnel (Python) | 642 | 2 | 2 | 0.2 s |
| indic_nlp_library, IndicTrans2, indic-trans | 89 | 0 | — | 0.4 s |
| **Total** | 9,853 | 26 | 23 (88%) | |

The three false positives match IMAP flags and SQL keywords with `\w+`, and build an identifier with `isalnum()`. One Clipy finding is in test code. The ERPNext one mangles payment-mode keys consistently (`कार्ड` becomes `करड`), so it matters only when two modes differ by a vowel sign. Each line that taught a heuristic is a regression test in `tests/test_rules.py`.

## Limits

This is a line-based scanner, not a type checker. It cannot know whether a given `title[:40]` ever sees Indian-script text, which is why truncation and reversal are marked low confidence. A pattern built across several lines or variables is not seen. The precision figures above come from one person labelling four codebases; treat them as an indication, not a guarantee.

## License

MIT
