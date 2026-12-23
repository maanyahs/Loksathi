"""Tests for src/loader.py and scripts/validate_data.py."""
import copy
import json
from datetime import date

import pytest

from scripts.validate_data import main as validate_main
from src.loader import domain_allowed, load_schemes, validate_dataset, validate_record

TODAY = date(2026, 12, 12)
DOMAINS = ["gov.in", "nic.in"]


def good_record(**overrides):
    rec = {
        "id": "test-scheme",
        "name": "Test Scheme",
        "provider": "Central",
        "state": "All-India",
        "category_eligible": ["OBC"],
        "gender": "Any",
        "min_age": None, "max_age": None,
        "max_family_income_per_year": 250000,
        "course_levels": ["UG"],
        "min_previous_marks_percent": None,
        "disability_required": False,
        "benefit_summary": "Test benefit",
        "documents_required": ["Doc A"],
        "application_deadline": "Rolling",
        "application_url": "https://portal.test.gov.in/apply",
        "source_url": "https://portal.test.gov.in/rules",
        "last_verified": "2026-11-01",
        "verified": True,
        "notes": "",
    }
    rec.update(overrides)
    return rec


def levels(issues):
    return [i.level for i in issues]


def test_good_record_has_no_issues():
    assert validate_record(good_record(), DOMAINS, today=TODAY) == []


@pytest.mark.parametrize("url,ok", [
    ("https://scholarships.gov.in/x", True),
    ("https://gov.in/x", True),
    ("https://abc.nic.in", True),
    ("http://scholarships.gov.in/x", False),        # must be https
    ("https://gov.in.evil.com/x", False),           # suffix trick
    ("https://fakegov.in/x", False),                # not a dot boundary
    ("https://gov.in@evil.com/x", False),           # userinfo trick
    ("TODO", False),
    ("", False),
])
def test_domain_allowlist(url, ok):
    assert domain_allowed(url, DOMAINS) is ok


def test_bad_source_domain_is_error():
    issues = validate_record(good_record(source_url="https://example.com/x"), DOMAINS, today=TODAY)
    assert "error" in levels(issues)


def test_missing_required_field_is_error():
    rec = good_record()
    del rec["benefit_summary"]
    assert any("benefit_summary" in i.message for i in validate_record(rec, DOMAINS, today=TODAY))


def test_nullable_field_must_exist_but_may_be_null():
    rec = good_record()
    del rec["min_age"]
    assert "error" in levels(validate_record(rec, DOMAINS, today=TODAY))


def test_unverified_warns_in_dev_and_blocks_in_production():
    rec = good_record(verified=False)
    assert levels(validate_record(rec, DOMAINS, mode="dev", today=TODAY)) == ["warning"]
    assert "error" in levels(validate_record(rec, DOMAINS, mode="production", today=TODAY))


def test_stale_date_warns():
    issues = validate_record(good_record(last_verified="2026-01-01"), DOMAINS, today=TODAY)
    assert levels(issues) == ["warning"] and "180" in issues[0].message


def test_future_and_malformed_dates_are_errors():
    assert "error" in levels(validate_record(good_record(last_verified="2027-01-01"), DOMAINS, today=TODAY))
    assert "error" in levels(validate_record(good_record(last_verified="01/02/2026"), DOMAINS, today=TODAY))


def test_occupations_and_requirements_are_validated():
    assert validate_record(good_record(occupations_eligible=["Farmer"], requires={"owns_farmland": True}),
                           DOMAINS, today=TODAY) == []
    assert "error" in levels(validate_record(good_record(occupations_eligible=["Pilot"]), DOMAINS, today=TODAY))
    assert "error" in levels(validate_record(good_record(requires={"owns_car": True}), DOMAINS, today=TODAY))
    assert "error" in levels(validate_record(good_record(requires={"owns_farmland": "yes"}), DOMAINS, today=TODAY))


def test_course_levels_may_be_empty_but_must_exist():
    assert validate_record(good_record(course_levels=[]), DOMAINS, today=TODAY) == []
    rec = good_record()
    del rec["course_levels"]
    assert "error" in levels(validate_record(rec, DOMAINS, today=TODAY))


def test_unknown_category_and_course_level_are_errors():
    assert "error" in levels(validate_record(good_record(category_eligible=["BC"]), DOMAINS, today=TODAY))
    assert "error" in levels(validate_record(good_record(course_levels=["B.Tech"]), DOMAINS, today=TODAY))


def test_duplicate_ids_rejected():
    report = validate_dataset([good_record(), good_record()], DOMAINS, today=TODAY)
    assert len(report.valid) == 1 and report.rejected_ids


def test_shipped_data_passes_dev_but_is_blocked_in_production_until_verified():
    dev = load_schemes(mode="dev")                      # real "today": shipped dates must not be in the future
    assert dev.valid and not dev.errors                 # every record is structurally valid
    assert all(not s["verified"] for s in dev.valid)    # ...but still awaiting human verification
    assert load_schemes(mode="production").valid == []


def test_example_records_need_demo_and_never_pass_production(tmp_path):
    ex = good_record(id="example-x", source_url="TODO", application_url="TODO", last_verified="TODO", verified=False)
    f = tmp_path / "ex.json"
    f.write_text(json.dumps([ex]))
    assert load_schemes(f, mode="dev", today=TODAY).valid == []
    assert len(load_schemes(f, mode="dev", demo=True, today=TODAY).valid) == 1
    assert load_schemes(f, mode="production", demo=True, today=TODAY).valid == []


def test_cli_exit_codes(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps([good_record()]))
    assert validate_main(["--file", str(good), "--mode", "production"]) == 0
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([good_record(source_url="https://example.com")]))
    assert validate_main(["--file", str(bad)]) == 1
    # shipped data: passes in dev (unverified = warning), fails in production
    assert validate_main([]) == 0
    assert validate_main(["--mode", "production"]) == 1
