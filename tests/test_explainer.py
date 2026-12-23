"""Explainer tests, including the fact guard and the hallucination check."""
import itertools
import re

import pytest

from src import i18n
from src.engine import empty_profile, evaluate_all
from src.explainer import build_answer, explain, fact_guard, speech_summary
from src.loader import load_schemes


def make_scheme(i, **kw):
    s = {
        "id": f"fixture-{i}", "name": f"Fixture Scholarship Number {chr(65 + i)}",
        "provider": "Central", "state": "All-India", "category_eligible": ["Any"], "gender": "Any",
        "min_age": None, "max_age": None, "max_family_income_per_year": None,
        "course_levels": ["UG"], "min_previous_marks_percent": None, "disability_required": False,
        "benefit_summary": "Fixture benefit", "documents_required": ["Fixture doc"],
        "application_deadline": "Rolling", "application_url": f"https://fixture{i}.gov.in/apply",
        "source_url": f"https://fixture{i}.gov.in/rules", "last_verified": "2026-11-01",
        "verified": True, "notes": "",
    }
    s.update(kw)
    return s


SCHEMES = [
    make_scheme(0, max_family_income_per_year=250000, category_eligible=["OBC", "SC"]),
    make_scheme(1, state="Karnataka", min_age=17, max_age=25),
    make_scheme(2, gender="Female", course_levels=["PG"]),
    make_scheme(3, disability_required=True),
    make_scheme(4, min_previous_marks_percent=80, income_limit_inclusive=False,
                max_family_income_per_year=600000),
]
NAMES = [s["name"] for s in SCHEMES]


def profile(**kw):
    p = empty_profile()
    p.update(kw)
    return p


SAMPLE = profile(state="Karnataka", category="OBC", family_income=200000, course_level="UG", age=21)


# --- template answers ------------------------------------------------------------
@pytest.mark.parametrize("lang", ["en", "hi", "kn", "te", "ta"])
def test_every_shown_scheme_has_source_date_and_notice(lang):
    results = evaluate_all(SAMPLE, SCHEMES)
    ans = build_answer(results, SAMPLE, lang)
    assert i18n.NOTICE_EN in ans.text                       # English notice always present
    if lang != "en":
        assert i18n.NOTICE[lang] in ans.text                # plus the translation
    for r in results:
        if r.status != "Not eligible":
            assert r.scheme["source_url"] in ans.text
            assert r.scheme["last_verified"] in ans.text


@pytest.mark.parametrize("lang", ["hi", "kn", "te", "ta"])
def test_names_and_urls_are_never_translated(lang):
    results = evaluate_all(SAMPLE, SCHEMES)
    ans = build_answer(results, SAMPLE, lang)
    for r in results:
        assert r.scheme["name"] in ans.text + ans.not_eligible_text


def test_no_match_says_so_without_padding():
    p = profile(state="Kerala", category="General", family_income=10**7, course_level="School", age=60)
    results = evaluate_all(p, SCHEMES)
    ans = build_answer(results, p, "en")
    assert "could not find any scheme" in ans.text
    assert "### Schemes you are likely eligible for" not in ans.text


def test_no_data_message():
    assert "No verified schemes" in build_answer([], SAMPLE, "en").text


def test_wording_is_never_definitive():
    for lang in ("en", "hi", "kn", "te", "ta"):
        text = build_answer(evaluate_all(SAMPLE, SCHEMES), SAMPLE, lang).text
        assert not re.search(r"\byou are eligible\b|guarantee", text, re.IGNORECASE)


def test_speech_summary():
    text = speech_summary(evaluate_all(SAMPLE, SCHEMES), "hi")
    assert i18n.NOTICE["hi"] in text


# --- fact guard ------------------------------------------------------------------
REFERENCE = build_answer(evaluate_all(SAMPLE, SCHEMES), SAMPLE, "en").text


def test_guard_accepts_pure_rewording():
    candidate = REFERENCE.replace("Based on what you told me", "Here is what I understood")
    assert fact_guard(candidate, REFERENCE, NAMES) == []


def test_guard_rejects_new_number():
    candidate = REFERENCE + "\nYou will receive Rs 50,000 per year."
    assert any("numbers" in p for p in fact_guard(candidate, REFERENCE, NAMES))


def test_guard_rejects_new_url():
    candidate = REFERENCE + "\nMore at https://scholarship-help.example.com"
    assert any("URLs" in p for p in fact_guard(candidate, REFERENCE, NAMES))


def test_guard_rejects_invented_scheme_name():
    candidate = REFERENCE + "\nYou could also try the Pradhan Mantri Super Student Yojana."
    assert any("invented" in p for p in fact_guard(candidate, REFERENCE, NAMES))


def test_guard_rejects_missing_notice():
    candidate = REFERENCE.replace(i18n.NOTICE_EN, "")
    assert any("notice" in p for p in fact_guard(candidate, REFERENCE, NAMES))


def test_explain_falls_back_when_llm_adds_facts():
    bad_llm = lambda prompt: REFERENCE + "\nAlso apply to the Imaginary Genius Fellowship."  # noqa: E731
    ex = explain(evaluate_all(SAMPLE, SCHEMES), SAMPLE, "en", SCHEMES, use_llm=True, llm_fn=bad_llm)
    assert not ex.used_llm and ex.guard_problems and ex.text == REFERENCE


def test_explain_uses_llm_text_when_it_passes():
    good_llm = lambda prompt: REFERENCE.replace("Based on what you told me", "From your details")  # noqa: E731
    ex = explain(evaluate_all(SAMPLE, SCHEMES), SAMPLE, "en", SCHEMES, use_llm=True, llm_fn=good_llm)
    assert ex.used_llm and "From your details" in ex.text


def test_explain_survives_llm_error():
    def broken(prompt):
        raise TimeoutError
    ex = explain(evaluate_all(SAMPLE, SCHEMES), SAMPLE, "en", SCHEMES, use_llm=True, llm_fn=broken)
    assert not ex.used_llm and ex.text == REFERENCE


# --- hallucination check -----------------------------------------------------------
def _profiles_grid():
    """Many combinations of profile values, including unknowns."""
    grid = itertools.product(
        [None, "Karnataka", "Kerala"], [None, "OBC", "General", "SC"],
        [None, 0, 250000, 600000, 10**7], [None, "UG", "PG", "School"],
        [None, 16, 21, 40], [None, "Female", "Male"],
    )
    for state, cat, inc, lvl, age, gender in grid:
        yield profile(state=state, category=cat, family_income=inc, course_level=lvl, age=age,
                      gender=gender, marks_percent=85, disability=None)


def _scheme_names_in_answer(ans):
    """Every scheme name the answer shows: '#### name' headings in the main text,
    plus the '- name: reason' bullets of the (collapsed) not-eligible list."""
    names = re.findall(r"^#### (.+)$", ans.text, re.MULTILINE)                 # likely eligible
    names += re.findall(r"^- \*\*(.+?)\*\*: ", ans.text, re.MULTILINE)          # need more info
    names += [line[2:].split(": ", 1)[0] for line in ans.not_eligible_text.splitlines() if line.startswith("- ")]
    return names


@pytest.mark.parametrize("dataset", ["fixtures", "shipped_data"])
def test_bot_never_outputs_a_scheme_not_in_dataset(dataset):
    if dataset == "fixtures":
        schemes = SCHEMES
    else:
        schemes = load_schemes(mode="dev").valid
        assert schemes, "shipped data should load in dev mode"
    known_ids = {s["id"] for s in schemes}
    known_names = {s["name"] for s in schemes}
    checked = 0
    for p in _profiles_grid():
        results = evaluate_all(p, schemes)
        assert {r.scheme_id for r in results} <= known_ids
        for lang in ("en", "hi", "kn", "te", "ta"):
            ans = build_answer(results, p, lang, demo=True)
            assert set(ans.shown_scheme_ids) <= known_ids
            shown = _scheme_names_in_answer(ans)
            assert shown, "every answer should name at least one scheme"
            unknown = set(shown) - known_names
            assert not unknown, f"scheme(s) not in dataset appeared in output: {unknown}"
            assert len(shown) == len(results)   # parser saw every scheme, so nothing slipped past
            checked += 1
    assert checked > 1000
