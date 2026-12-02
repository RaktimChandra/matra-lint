"""Run your own text functions on real Indian-script words and report where
they break a syllable. Static rules guess; these prove.

    from matra.fuzz import check_truncate, check_tokenize, check_validator

    problems = check_truncate(my_truncate)          # my_truncate(text, n) -> str
    problems = check_tokenize(my_tokenize)          # my_tokenize(text) -> list[str]
    problems = check_validator(is_valid_name)       # is_valid_name(text) -> bool

Each returns a list of `Problem`; an empty list means every corpus word passed.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Callable, Iterable

import regex

from .corpus import NAMES, all_words


@dataclass(frozen=True)
class Problem:
    check: str
    input: str
    output: object
    why: str

    def __str__(self) -> str:
        return f"{self.check}: {self.input!r} -> {self.output!r}: {self.why}"


def graphemes(text: str) -> list[str]:
    """Extended grapheme clusters (Unicode UAX #29, with the Indic conjunct rules)."""
    return regex.findall(r"\X", text)


def _boundaries(text: str) -> set[int]:
    out, at = {0}, 0
    for g in graphemes(text):
        at += len(g)
        out.add(at)
    return out


def _starts_with_mark(s: str) -> bool:
    return bool(s) and unicodedata.category(s[0]).startswith("M")


def check_truncate(fn: Callable[[str, int], str], words: Iterable[str] | None = None,
                   max_len: int = 12) -> list[Problem]:
    """`fn(text, n)` should return a prefix of `text` that ends on a grapheme boundary."""
    problems = []
    for word in words or all_words():
        bounds = _boundaries(word)
        for n in range(1, min(max_len, len(word)) + 1):
            try:
                out = fn(word, n)
            except Exception as e:  # noqa: BLE001 - a crash is a finding
                problems.append(Problem("truncate", word, f"{type(e).__name__}: {e}", f"raised at n={n}"))
                break
            if not isinstance(out, str) or not word.startswith(out):
                problems.append(Problem("truncate", word, out, f"not a prefix of the input (n={n})"))
                break
            if len(out) not in bounds:
                problems.append(Problem("truncate", word, out, f"cuts through a syllable (n={n})"))
                break
    return problems


def check_tokenize(fn: Callable[[str], list[str]], words: Iterable[str] | None = None) -> list[Problem]:
    """`fn(text)` should keep each word whole and never start a token with a vowel sign."""
    problems = []
    for word in words or all_words():
        sentence = f"{word} {word}"
        try:
            tokens = list(fn(sentence))
        except Exception as e:  # noqa: BLE001
            problems.append(Problem("tokenize", sentence, f"{type(e).__name__}: {e}", "raised"))
            continue
        if any(_starts_with_mark(t) for t in tokens):
            problems.append(Problem("tokenize", sentence, tokens, "a token starts with a vowel sign"))
        elif word not in tokens:
            problems.append(Problem("tokenize", sentence, tokens, "the word was not kept whole"))
    return problems


def check_validator(fn: Callable[[str], bool], names: Iterable[str] | None = None) -> list[Problem]:
    """`fn(name)` should accept real names written in Indian scripts."""
    problems = []
    for name in names or NAMES:
        try:
            ok = fn(name)
        except Exception as e:  # noqa: BLE001
            problems.append(Problem("validate", name, f"{type(e).__name__}: {e}", "raised"))
            continue
        if not ok:
            problems.append(Problem("validate", name, ok, "a real name was rejected"))
    return problems
