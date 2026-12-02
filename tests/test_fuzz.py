import re

import regex

from matra.fuzz import check_tokenize, check_truncate, check_validator, graphemes


def naive_truncate(text, n):
    return text[:n]


def safe_truncate(text, n):
    return "".join(graphemes(text)[:n])


def naive_tokenize(text):
    return re.findall(r"\w+", text)


def safe_tokenize(text):
    return regex.findall(r"[\p{L}\p{M}\p{N}_]+", text)


def naive_valid_name(name):
    return name.replace(" ", "").isalpha()


def safe_valid_name(name):
    return regex.fullmatch(r"[\p{L}\p{M} .'-]+", name) is not None


def test_naive_functions_are_caught():
    assert check_truncate(naive_truncate)
    assert check_tokenize(naive_tokenize)
    assert len(check_validator(naive_valid_name)) == 9  # every Indian-script name is rejected


def test_correct_functions_pass():
    assert check_truncate(safe_truncate) == []
    assert check_tokenize(safe_tokenize) == []
    assert check_validator(safe_valid_name) == []


def test_a_crash_is_reported_not_raised():
    def boom(text, n):
        raise ValueError("no")

    problems = check_truncate(boom, words=["हिंदी"])
    assert problems and "ValueError" in str(problems[0].output)


def test_conjunct_is_one_cluster():
    assert graphemes("क्षमा") == ["क्ष", "मा"]
