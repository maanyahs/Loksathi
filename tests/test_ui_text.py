"""Tests for the tap-and-listen interface text and answer buttons."""
import re

import pytest

from src import i18n, ui_text
from src.conversation import SKIP, ConversationState, answer, process, start
from src.engine import OCCUPATIONS, empty_profile, evaluate_all
from src.explainer import scheme_cards
from src.extractor import CATEGORIES, COURSE_LEVELS, NOT_STUDYING, STATES
from src.loader import load_schemes

INDIC = r"[ऀ-෿]"


@pytest.mark.parametrize("table", ["UI", "CATEGORY_LABELS", "COURSE_LABELS"])
def test_every_label_exists_in_every_language_and_script(table):
    for key, by_lang in getattr(ui_text, table).items():
        for lang in ui_text.LANGS:
            assert by_lang.get(lang), f"{table}.{key} missing [{lang}]"
            if lang != "en":
                lo, hi = i18n.SCRIPTS[lang]
                for ch in re.findall(INDIC, by_lang[lang]):
                    assert lo <= ord(ch) <= hi, f"{table}.{key} [{lang}] has a letter from another script"
            else:
                assert not re.search(INDIC, by_lang[lang]), f"{table}.{key} [en] has Indian script"


def test_placeholders_match_across_languages():
    for key, by_lang in ui_text.UI.items():
        want = set(re.findall(r"{\w+}", by_lang["en"]))
        for lang in ui_text.LANGS:
            assert set(re.findall(r"{\w+}", by_lang[lang])) == want, (key, lang)


def test_button_values_are_values_the_engine_understands():
    assert ui_text.choices_for("occupation", "en") == OCCUPATIONS
    assert set(ui_text.choices_for("category", "hi")) == set(CATEGORIES)
    assert ui_text.choices_for("course_level", "kn") == COURSE_LEVELS + [NOT_STUDYING]
    assert ui_text.choices_for("gender", "te") == ["Female", "Male"]
    assert ui_text.choices_for("has_bpl_card", "ta") == [True, False]
    for lang in ui_text.LANGS:
        assert all(s in STATES for s in ui_text.choices_for("state", lang))
    assert set(ui_text.ALL_STATES) == set(STATES)


def test_every_button_has_a_label_in_every_language():
    for lang in ui_text.LANGS:
        for f in ["occupation", "category", "course_level", "gender", "state", "family_income", "disability"]:
            for v in ui_text.choices_for(f, lang):
                label = ui_text.option_label(f, v, lang)
                assert label and "None" not in label


def test_state_names_in_the_persons_script():
    assert ui_text.state_label("Karnataka", "kn") == "ಕರ್ನಾಟಕ · Karnataka"
    assert ui_text.state_label("Tamil Nadu", "ta") == "தமிழ்நாடு · Tamil Nadu"
    assert ui_text.state_label("Telangana", "te").startswith("తెలంగాణ")
    assert ui_text.state_label("Karnataka", "en") == "Karnataka"
    assert ui_text.state_label("Sikkim", "ta") == "Sikkim"      # no Tamil name known: English only


def test_income_labels_read_like_people_say_them():
    assert ui_text.income_label(50_000, "en") == "₹50,000"
    assert ui_text.income_label(250_000, "hi") == "₹2.5 लाख"
    assert ui_text.income_label(1_000_000, "ta") == "₹10 லட்சம்"


def test_spoken_text_drops_brackets_and_markdown():
    assert ui_text.for_speaking("**How old** are you? (Reply 'skip')") == "How old are you?"


# --- tapping answers ----------------------------------------------------------------
def test_tapping_through_every_question_reaches_results():
    s = ConversationState(lang="kn", lang_locked=True)
    turn = start(s)
    taps = {"state": "Karnataka", "occupation": "Farmer", "category": "SC", "family_income": 150_000, "age": 45}
    seen = []
    while turn.kind == "question":
        seen.append(turn.field)
        turn = answer(s, turn.field, taps[turn.field])
    assert seen == ["state", "occupation", "category", "family_income", "age"]
    assert s.profile["occupation"] == "Farmer" and s.lang == "kn"


def test_skip_button_marks_field_unknown_and_moves_on():
    s = ConversationState()
    turn = start(s)
    turn = answer(s, "state", SKIP)
    assert "state" in s.skipped and s.profile["state"] is None and turn.field == "occupation"


def test_student_tap_leads_to_course_question():
    s = ConversationState()
    start(s)
    for f, v in [("state", "Kerala"), ("occupation", "Student"), ("category", "OBC"),
                 ("family_income", 300_000), ("age", 20)]:
        turn = answer(s, f, v)
    assert turn.field == "course_level"
    assert answer(s, "course_level", "UG").kind == "ready"


def test_pregnant_yes_implies_female():
    s = ConversationState()
    answer(s, "is_pregnant_or_lactating", True)
    assert s.profile["gender"] == "Female"


def test_chosen_language_is_kept_for_short_english_replies():
    s = ConversationState(lang="ta", lang_locked=True)
    start(s)
    process(s, "Karnataka")
    assert s.lang == "ta"
    process(s, "நான் ஒரு விவசாயி")
    assert s.lang == "ta"


def test_unlocked_language_still_follows_the_text():
    s = ConversationState(lang="ta")
    process(s, "Karnataka")
    assert s.lang == "en"


# --- result cards -------------------------------------------------------------------
def test_cards_use_only_dataset_facts():
    schemes = load_schemes(mode="dev").valid
    p = empty_profile()
    p.update(state="Karnataka", occupation="Student", category="OBC", family_income=300_000, age=21,
             course_level="UG", gender="Male")
    results = evaluate_all(p, schemes)
    cards = scheme_cards(results, "hi")
    by_id = {s["id"]: s for s in schemes}
    assert cards and cards[0]["likely"]
    for c in cards:
        s = by_id[c["id"]]
        assert c["name"] == s["name"] and c["benefit"] == s["benefit_summary"]
        assert s["source_url"] in c["details"] and s["last_verified"] in c["details"]
    assert all(r.status != "Not eligible" or r.scheme_id not in {c["id"] for c in cards} for r in results)
