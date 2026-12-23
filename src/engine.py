"""Deterministic eligibility engine. No LLM is involved anywhere in this file.

How it works
------------
Each scheme is checked against the user profile, one criterion at a time.
Every check returns a Reason with an outcome:
    "pass"    - the user meets this criterion
    "fail"    - the user clearly does not meet it
    "unknown" - the scheme has a rule but we don't know the user's value
A check returns None when the scheme has no restriction on that criterion
(a null limit, "All-India", "Any" category/gender), so it is not mentioned.

Final status for a scheme:
    any "fail"               -> "Not eligible"
    else any "unknown"       -> "Need more info"
    else (all pass)          -> "Likely eligible"

Two kinds of "nothing" are kept separate on purpose:
    scheme limit is None  -> no restriction  (the rule is skipped)
    user value is None    -> we don't know   (outcome "unknown", never a pass)
"""
from __future__ import annotations

from dataclasses import dataclass, field

LIKELY = "Likely eligible"
NOT_ELIGIBLE = "Not eligible"
NEED_INFO = "Need more info"
STATUS_ORDER = {LIKELY: 0, NEED_INFO: 1, NOT_ELIGIBLE: 2}

# What the person does. "Student" unlocks the course-level questions.
OCCUPATIONS = ["Student", "Farmer", "Unorganised worker", "Salaried", "Self-employed",
               "Homemaker", "Unemployed", "Retired"]

# Yes/no facts that some schemes depend on. A scheme lists the ones it needs
# in "requires", e.g. {"owns_farmland": true, "is_income_tax_payer": false}.
# Each key has a question and wording in src/i18n.py (REQUIREMENTS).
REQUIREMENT_KEYS = [
    "owns_farmland", "landholding_up_to_2_hectares", "is_income_tax_payer",
    "is_epfo_esic_nps_member", "has_bank_account", "has_bpl_card",
    "is_pregnant_or_lactating", "has_daughter_under_10", "household_has_lpg",
    "owns_pucca_house", "lives_in_urban_area", "is_woman_head_of_household",
    "recent_graduate_or_diploma",
]

# Core fields first (these are what the evaluation scores the extractor on).
CORE_FIELDS = ["age", "state", "category", "gender", "family_income", "occupation",
               "course_level", "marks_percent", "disability"]
PROFILE_FIELDS = CORE_FIELDS + REQUIREMENT_KEYS

ALL_INDIA = {"all-india", "all india", "any", "all"}


@dataclass(frozen=True)
class Reason:
    field: str          # which profile field this is about
    outcome: str        # "pass" | "fail" | "unknown"
    code: str           # template key in src/i18n.py REASONS
    params: dict = field(default_factory=dict, hash=False, compare=False)

    @property
    def text(self) -> str:
        """English sentence (handy for tests and the CLI)."""
        from .i18n import render_reason
        return render_reason(self, "en")


@dataclass
class SchemeResult:
    scheme: dict
    status: str
    reasons: list

    @property
    def scheme_id(self) -> str:
        return self.scheme["id"]

    @property
    def missing_fields(self) -> list:
        return [r.field for r in self.reasons if r.outcome == "unknown"]


def empty_profile() -> dict:
    return {f: None for f in PROFILE_FIELDS}


def _norm(text) -> str:
    return " ".join(str(text).lower().replace("&", "and").split())


# ------------------------------------------------------------------- checks
def check_state(profile, scheme):
    scheme_state = scheme.get("state") or "All-India"
    if _norm(scheme_state) in ALL_INDIA:
        return None
    user = profile.get("state")
    params = {"scheme_state": scheme_state, "user_state": user}
    if user is None:
        return Reason("state", "unknown", "state_unknown", params)
    if _norm(user) == _norm(scheme_state):
        return Reason("state", "pass", "state_match", params)
    return Reason("state", "fail", "state_mismatch", params)


def check_category(profile, scheme):
    allowed = scheme.get("category_eligible") or ["Any"]
    if "Any" in allowed:
        return None
    user = profile.get("category")
    params = {"allowed": ", ".join(allowed), "user_category": user}
    if user is None:
        return Reason("category", "unknown", "category_unknown", params)
    if user in allowed:
        return Reason("category", "pass", "category_match", params)
    return Reason("category", "fail", "category_mismatch", params)


def check_gender(profile, scheme):
    required = scheme.get("gender") or "Any"
    if required == "Any":
        return None
    user = profile.get("gender")
    params = {"scheme_gender": required}
    if user is None:
        return Reason("gender", "unknown", "gender_unknown", params)
    if user == required:
        return Reason("gender", "pass", "gender_match", params)
    return Reason("gender", "fail", "gender_mismatch", params)


def check_age(profile, scheme):
    lo, hi = scheme.get("min_age"), scheme.get("max_age")
    if lo is None and hi is None:
        return None
    age = profile.get("age")
    params = {"age": age, "age_min": lo, "age_max": hi, "min": lo, "max": hi}
    if age is None:
        return Reason("age", "unknown", "age_unknown", params)
    if lo is not None and age < lo:
        return Reason("age", "fail", "age_below_min", params)
    if hi is not None and age > hi:
        return Reason("age", "fail", "age_above_max", params)
    return Reason("age", "pass", "age_ok", params)   # both limits are inclusive


def check_income(profile, scheme):
    limit = scheme.get("max_family_income_per_year")
    if limit is None:
        return None
    income = profile.get("family_income")
    params = {"income": income, "limit": limit}
    if income is None:
        return Reason("family_income", "unknown", "income_unknown", params)
    # "not exceeding X" (inclusive, the default) vs "less than X" (exclusive)
    inclusive = scheme.get("income_limit_inclusive", True)
    if income < limit or (inclusive and income == limit):
        return Reason("family_income", "pass", "income_within", params)
    if income == limit:  # exclusive limit and exactly at it
        return Reason("family_income", "fail", "income_at_limit_excluded", params)
    return Reason("family_income", "fail", "income_exceeds", params)


def check_occupation(profile, scheme):
    allowed = scheme.get("occupations_eligible") or []
    if not allowed:
        return None
    user = profile.get("occupation")
    params = {"allowed": allowed, "user_occupation": user}
    if user is None:
        return Reason("occupation", "unknown", "occupation_unknown", params)
    if user in allowed:
        return Reason("occupation", "pass", "occupation_match", params)
    return Reason("occupation", "fail", "occupation_mismatch", params)


def check_course(profile, scheme):
    levels = scheme.get("course_levels") or []
    if not levels:
        return None
    user = profile.get("course_level")
    occupation = profile.get("occupation")
    params = {"allowed": ", ".join(levels), "user_level": user}
    # Someone who told us they are a farmer, worker, etc. is not currently studying.
    if user is None and occupation is not None and occupation != "Student":
        user = "Not studying"
    if user is None:
        return Reason("course_level", "unknown", "course_unknown", params)
    if user == "Not studying":
        return Reason("course_level", "fail", "not_studying", params)
    if user in levels:
        return Reason("course_level", "pass", "course_match", params)
    return Reason("course_level", "fail", "course_mismatch", params)


def check_marks(profile, scheme):
    minimum = scheme.get("min_previous_marks_percent")
    if minimum is None:
        return None
    marks = profile.get("marks_percent")
    params = {"marks": marks, "min": minimum}
    if marks is None:
        return Reason("marks_percent", "unknown", "marks_unknown", params)
    if marks >= minimum:
        return Reason("marks_percent", "pass", "marks_ok", params)
    return Reason("marks_percent", "fail", "marks_below", params)


def check_disability(profile, scheme):
    if not scheme.get("disability_required"):
        return None
    has = profile.get("disability")
    if has is None:
        return Reason("disability", "unknown", "disability_unknown", {})
    if has:
        return Reason("disability", "pass", "disability_ok", {})
    return Reason("disability", "fail", "disability_required_no", {})


def check_requirements(profile, scheme):
    """Yes/no conditions. Returns a list (one Reason per required fact)."""
    reasons = []
    for key, required in (scheme.get("requires") or {}).items():
        value = profile.get(key)
        params = {"key": key, "required": required}
        if value is None:
            reasons.append(Reason(key, "unknown", "req_unknown", params))
        elif value == required:
            reasons.append(Reason(key, "pass", "req_ok", params))
        else:
            reasons.append(Reason(key, "fail", "req_fail", params))
    return reasons


CHECKS = [check_state, check_category, check_gender, check_age, check_income,
          check_occupation, check_course, check_marks, check_disability]


# ------------------------------------------------------------------ public API
def evaluate_scheme(profile: dict, scheme: dict) -> SchemeResult:
    reasons = [r for r in (check(profile, scheme) for check in CHECKS) if r is not None]
    reasons += check_requirements(profile, scheme)
    outcomes = {r.outcome for r in reasons}
    if "fail" in outcomes:
        status = NOT_ELIGIBLE
    elif "unknown" in outcomes:
        status = NEED_INFO
    else:
        status = LIKELY
    return SchemeResult(scheme=scheme, status=status, reasons=reasons)


def evaluate_all(profile: dict, schemes: list) -> list:
    """Evaluate every scheme; sort Likely -> Need more info -> Not eligible, then by name."""
    results = [evaluate_scheme(profile, s) for s in schemes]
    return sorted(results, key=lambda r: (STATUS_ORDER[r.status], r.scheme.get("name", "")))
