"""Every user-facing string must exist in every language, and placeholders must match."""
import re
import string

import pytest

from src import i18n
from src.engine import REQUIREMENT_KEYS

TABLES = ["STRINGS", "QUESTIONS", "FIELD_LABELS", "VALUE_LABELS", "OCCUPATION_LABELS",
          "FOLLOWUP_QUESTIONS", "REASONS", "AGE_RANGE"]


def _fields(text):
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


@pytest.mark.parametrize("table", TABLES)
def test_every_string_in_every_language(table):
    for key, by_lang in getattr(i18n, table).items():
        for lang in i18n.LANGS:
            assert by_lang.get(lang), f"{table}.{key} missing '{lang}'"
            # {placeholders} must be identical to English, or .format() breaks
            assert _fields(by_lang[lang]) == _fields(by_lang["en"]), f"{table}.{key} [{lang}] placeholders differ"


def test_requirements_complete():
    assert set(i18n.REQUIREMENTS) == set(REQUIREMENT_KEYS)
    for key, parts in i18n.REQUIREMENTS.items():
        for part in ("yes", "no", "q"):
            assert all(parts[part].get(lang) for lang in i18n.LANGS), (key, part)


def test_notice_in_every_language():
    assert all(i18n.NOTICE.get(lang) for lang in i18n.LANGS)


@pytest.mark.parametrize("text,lang", [
    ("I am a farmer", "en"), ("मैं किसान हूँ", "hi"), ("ನಾನು ರೈತ", "kn"),
    ("నేను రైతు", "te"), ("நான் விவசாயி", "ta"), ("21", "te"),   # digits only keep the previous language
])
def test_detect_language(text, lang):
    assert i18n.detect_language(text, default="te") == lang


def test_translations_are_in_the_right_script():
    """Catch copy-paste slips such as a Tamil word inside the Telugu file."""
    for lang in ("te", "ta"):
        lo, hi = i18n.SCRIPTS[lang]
        for table in TABLES:
            for key, by_lang in getattr(i18n, table).items():
                for ch in re.findall(r"[ऀ-෿]", by_lang[lang]):
                    assert lo <= ord(ch) <= hi, f"{table}.{key} [{lang}] contains a letter from another script"
