"""Checks the evaluation maths on a tiny hand-computed example, and the shipped template."""
import json
from pathlib import Path

from evaluation.run_eval import evaluate, load_profiles
from src.engine import empty_profile


def scheme(sid, **kw):
    s = {"id": sid, "name": sid, "state": "All-India", "category_eligible": ["Any"], "gender": "Any",
         "min_age": None, "max_age": None, "max_family_income_per_year": None, "course_levels": [],
         "min_previous_marks_percent": None, "disability_required": False}
    s.update(kw)
    return s


def test_metrics_hand_computed():
    schemes = [scheme("a"), scheme("b", category_eligible=["SC"]), scheme("c", category_eligible=["OBC"])]
    p1 = empty_profile() | {"category": "SC"}      # engine predicts {a, b}
    p2 = empty_profile() | {"category": "OBC"}     # engine predicts {a, c}
    profiles = [
        {"id": "1", "description": "", "profile": p1, "expected_schemes": ["a", "b"]},  # exact
        {"id": "2", "description": "", "profile": p2, "expected_schemes": ["c"]},       # 1 FP (a)
        {"id": "3", "description": "", "profile": p2, "expected_schemes": None},        # unlabelled
    ]
    r = evaluate(profiles, schemes)
    assert r["profiles_labelled"] == 2
    assert r["confusion"] == {"tp": 3, "fp": 1, "fn": 0, "tn": 2}
    assert r["precision"] == 0.75 and r["recall"] == 1.0
    assert r["pair_accuracy"] == 5 / 6 and r["exact_match"] == 0.5
    assert [f["id"] for f in r["failures"]] == ["2"]


def test_shipped_template_has_50_unlabelled_profiles():
    from src.engine import PROFILE_FIELDS
    profiles = load_profiles(Path(__file__).parent.parent / "evaluation" / "test_profiles.json")
    assert len(profiles) == 50
    assert all(p["expected_schemes"] is None for p in profiles)
    assert len({p["id"] for p in profiles}) == 50
    assert all(set(p["profile"]) == set(PROFILE_FIELDS) for p in profiles)
