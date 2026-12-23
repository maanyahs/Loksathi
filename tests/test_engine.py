"""Unit tests for every rule and edge case in src/engine.py."""
import pytest

from src.engine import LIKELY, NEED_INFO, NOT_ELIGIBLE, empty_profile, evaluate_all, evaluate_scheme


def scheme(**overrides):
    """A test scheme with no restrictions, so each test switches on one rule."""
    s = {
        "id": "s", "name": "Test Scheme", "state": "All-India",
        "category_eligible": ["Any"], "gender": "Any",
        "min_age": None, "max_age": None, "max_family_income_per_year": None,
        "course_levels": [], "min_previous_marks_percent": None,
        "disability_required": False,
    }
    s.update(overrides)
    return s


def profile(**values):
    p = empty_profile()
    p.update(values)
    return p


def status(p, s):
    return evaluate_scheme(p, s).status


# --- no restrictions -------------------------------------------------------
def test_unrestricted_scheme_is_likely_even_with_empty_profile():
    r = evaluate_scheme(profile(), scheme())
    assert r.status == LIKELY and r.reasons == []


# --- income ----------------------------------------------------------------
def test_income_below_limit():
    assert status(profile(family_income=200000), scheme(max_family_income_per_year=250000)) == LIKELY


def test_income_above_limit_reason_text():
    r = evaluate_scheme(profile(family_income=300000), scheme(max_family_income_per_year=250000))
    assert r.status == NOT_ELIGIBLE
    assert r.reasons[0].text == "Your family income Rs 3,00,000 exceeds the limit of Rs 2,50,000."


def test_income_exactly_at_inclusive_limit_is_eligible():
    assert status(profile(family_income=250000), scheme(max_family_income_per_year=250000)) == LIKELY


def test_income_exactly_at_exclusive_limit_is_not_eligible():
    s = scheme(max_family_income_per_year=250000, income_limit_inclusive=False)
    r = evaluate_scheme(profile(family_income=250000), s)
    assert r.status == NOT_ELIGIBLE and r.reasons[0].code == "income_at_limit_excluded"


def test_income_unknown_needs_more_info():
    r = evaluate_scheme(profile(), scheme(max_family_income_per_year=250000))
    assert r.status == NEED_INFO and r.missing_fields == ["family_income"]


def test_zero_income_is_not_treated_as_unknown():
    assert status(profile(family_income=0), scheme(max_family_income_per_year=250000)) == LIKELY


def test_null_limit_is_no_restriction():
    assert status(profile(family_income=10**9), scheme(max_family_income_per_year=None)) == LIKELY


# --- category --------------------------------------------------------------
def test_category_any_matches_everyone():
    assert status(profile(category="General"), scheme(category_eligible=["Any"])) == LIKELY


def test_category_in_multiple_list():
    s = scheme(category_eligible=["SC", "ST", "OBC"])
    assert status(profile(category="OBC"), s) == LIKELY
    assert status(profile(category="General"), s) == NOT_ELIGIBLE


def test_category_mismatch_reason_lists_allowed():
    r = evaluate_scheme(profile(category="General"), scheme(category_eligible=["SC", "ST"]))
    assert "SC, ST" in r.reasons[0].text


def test_ews_is_not_treated_as_general():
    assert status(profile(category="EWS"), scheme(category_eligible=["General"])) == NOT_ELIGIBLE


def test_category_unknown():
    assert status(profile(), scheme(category_eligible=["SC"])) == NEED_INFO


# --- age -------------------------------------------------------------------
@pytest.mark.parametrize("age,expected", [
    (16, NOT_ELIGIBLE), (17, LIKELY), (21, LIKELY), (25, LIKELY), (26, NOT_ELIGIBLE),
])
def test_age_limits_are_inclusive(age, expected):
    assert status(profile(age=age), scheme(min_age=17, max_age=25)) == expected


def test_only_max_age():
    assert status(profile(age=40), scheme(max_age=30)) == NOT_ELIGIBLE
    assert status(profile(age=5), scheme(max_age=30)) == LIKELY


def test_age_unknown():
    assert status(profile(), scheme(min_age=17)) == NEED_INFO


# --- state -----------------------------------------------------------------
def test_state_match_is_case_insensitive():
    assert status(profile(state="karnataka"), scheme(state="Karnataka")) == LIKELY


def test_state_mismatch():
    assert status(profile(state="Kerala"), scheme(state="Karnataka")) == NOT_ELIGIBLE


def test_all_india_ignores_state():
    assert status(profile(), scheme(state="All-India")) == LIKELY


def test_and_ampersand_states_match():
    assert status(profile(state="Jammu and Kashmir"), scheme(state="Jammu & Kashmir")) == LIKELY


# --- gender / course / marks / disability ------------------------------------
def test_gender_rules():
    s = scheme(gender="Female")
    assert status(profile(gender="Female"), s) == LIKELY
    assert status(profile(gender="Male"), s) == NOT_ELIGIBLE
    assert status(profile(), s) == NEED_INFO


def test_course_level_rules():
    s = scheme(course_levels=["UG", "PG"])
    assert status(profile(course_level="PG"), s) == LIKELY
    assert status(profile(course_level="School"), s) == NOT_ELIGIBLE
    assert status(profile(), s) == NEED_INFO


def test_not_studying_fails_every_course_rule():
    r = evaluate_scheme(profile(course_level="Not studying"), scheme(course_levels=["UG", "PG"]))
    assert r.status == NOT_ELIGIBLE and r.reasons[0].code == "not_studying"


def test_marks_rules_boundary():
    s = scheme(min_previous_marks_percent=75)
    assert status(profile(marks_percent=75), s) == LIKELY
    assert status(profile(marks_percent=74.9), s) == NOT_ELIGIBLE
    assert status(profile(), s) == NEED_INFO


def test_disability_rules():
    s = scheme(disability_required=True)
    assert status(profile(disability=True), s) == LIKELY
    assert status(profile(disability=False), s) == NOT_ELIGIBLE
    assert status(profile(), s) == NEED_INFO
    # a scheme that does not require disability never asks about it
    assert status(profile(disability=True), scheme()) == LIKELY


# --- combinations ----------------------------------------------------------
def test_fail_beats_unknown():
    s = scheme(category_eligible=["SC"], max_family_income_per_year=250000)
    r = evaluate_scheme(profile(category="General"), s)   # income unknown, category fails
    assert r.status == NOT_ELIGIBLE


def test_all_reasons_reported():
    s = scheme(state="Karnataka", category_eligible=["OBC"], max_family_income_per_year=250000)
    r = evaluate_scheme(profile(state="Karnataka", category="OBC", family_income=300000), s)
    assert [x.outcome for x in r.reasons] == ["pass", "pass", "fail"]


def test_evaluate_all_sorting_and_no_invented_ids():
    schemes = [
        scheme(id="b", name="B", category_eligible=["SC"]),
        scheme(id="a", name="A"),
        scheme(id="c", name="C", max_family_income_per_year=1),
    ]
    results = evaluate_all(profile(category="SC"), schemes)
    assert [r.status for r in results] == [LIKELY, LIKELY, NEED_INFO]
    assert {r.scheme_id for r in results} == {"a", "b", "c"}


# --- occupation and yes/no requirements (general-public schemes) -------------------
def test_occupation_rules():
    s = scheme(occupations_eligible=["Farmer"])
    assert status(profile(occupation="Farmer"), s) == LIKELY
    assert status(profile(occupation="Salaried"), s) == NOT_ELIGIBLE
    assert status(profile(), s) == NEED_INFO


def test_non_student_occupation_fails_student_schemes():
    r = evaluate_scheme(profile(occupation="Farmer"), scheme(course_levels=["UG"]))
    assert r.status == NOT_ELIGIBLE and r.reasons[0].code == "not_studying"
    # a student whose course level is not known yet still needs more info
    assert status(profile(occupation="Student"), scheme(course_levels=["UG"])) == NEED_INFO


def test_requirement_true_false_unknown():
    s = scheme(requires={"owns_farmland": True, "is_income_tax_payer": False})
    assert status(profile(owns_farmland=True, is_income_tax_payer=False), s) == LIKELY
    assert status(profile(owns_farmland=True, is_income_tax_payer=True), s) == NOT_ELIGIBLE
    r = evaluate_scheme(profile(owns_farmland=True), s)
    assert r.status == NEED_INFO and r.missing_fields == ["is_income_tax_payer"]


def test_requirement_reason_text_reads_naturally():
    r = evaluate_scheme(profile(is_income_tax_payer=True), scheme(requires={"is_income_tax_payer": False}))
    assert r.reasons[0].text == "This scheme requires that you do not pay income tax."


def test_requirement_reasons_render_in_all_languages():
    from src.i18n import render_reason
    r = evaluate_scheme(profile(), scheme(requires={"has_bpl_card": True}, occupations_eligible=["Farmer"]))
    for lang in ("en", "hi", "kn"):
        assert all(render_reason(x, lang) for x in r.reasons)


def test_min_age_only_scheme():
    s = scheme(min_age=70)
    assert status(profile(age=70), s) == LIKELY
    assert status(profile(age=69), s) == NOT_ELIGIBLE
