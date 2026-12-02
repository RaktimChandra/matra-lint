# Changelog

## 0.4.0

- **C#.** MAT001 covers `Regex(...)` and `Regex.Matches/Split/IsMatch(...)`, because .NET's `\w` includes nonspacing marks but not spacing ones like `ि`. MAT009 (renamed `isletter-without-mark`) covers `char.IsLetter` / `IsLetterOrDigit`. MAT005 and MAT006 (`Substring(0, n)`) apply too. The claims are measured with dotnet in CI.
- **MAT002** also flags a negated class that deletes marks, `replace(/[^\p{L}\p{N}]/gu, "")` (`कार्ड` becomes `करड`). Stripping only at the start of a string (`/^[^\p{L}]+/`) is reported at low confidence, because a word cannot start with a mark.
- MAT001 no longer treats the `@` of a C# verbatim string as an email pattern.
- Precision table extended to ERPNext, Frappe HR, Hasgeek Funnel and indic-trans: 23 of 26 findings real across 9,853 files.

## 0.3.0

- **Java and Kotlin.** MAT001 now covers `Pattern.compile("\\w+")`, `Regex("""\W+""")` and `"\\w+".toRegex()` (ASCII-only `\w` unless `UNICODE_CHARACTER_CLASS` or `(?U)`). The new MAT009 flags `Character.isLetter` / `isLetterOrDigit()` with no mark check. MAT005, MAT006 (`substring(0, n)`, `take(n)`) and MAT007 (`StringBuilder(s).reverse()`, `reversed()`) apply too.
- **Per-finding confidence.** A finding on a line that does not look like it handles human text is reported at `low`, for example a `\w+` that matches field names, SQL columns or dotted identifiers, or `[A-Za-z0-9_-]` for a package name. On Frappe this took `--min-confidence medium` from 74 findings to 10, with 7 of them real.
- **MAT008** no longer flags a forward `find` of a word's first letter, because a word cannot start with a mark. It now does flag `.rev()` followed by `.find(...)`.
- **Settings** from `[tool.matra]` in pyproject.toml or `.matra.toml`: `select`, `ignore`, `min-confidence`, `exclude` globs and `baseline`. Unknown settings and rule ids exit 2 with the reason.
- **Baselines:** `--write-baseline FILE` and `--baseline FILE`, keyed by rule, file and code rather than line number.
- `--format github` emits workflow-command annotations. The Action uses it, gains `baseline` and `fail-on-findings` inputs, and passes its inputs through the environment rather than interpolating them into the script.
- `matra explain MAT003`.
- A pre-commit hook (`.pre-commit-hooks.yaml`).
- Every rule's evidence is now measured in node, java, go and rustc as well as Python. CI runs those runtimes and fails rather than skips when one is missing.
- Fixed: SARIF locations for paths starting with a dot directory (`.github/...`) lost the dot.

## 0.2.0

- MAT008: Rust word edges found with `is_alphanumeric` drop combining marks (found Clipy #986).

## 0.1.0

- First release: MAT001–MAT007, `check` / `rules` / `demo` / `fuzz`, SARIF output and a GitHub Action.
