"""Tests for the one-question-at-a-time conversation manager."""
from src.conversation import REQUIRED_FIELDS, ConversationState, process


def test_full_message_is_ready_immediately():
    s = ConversationState()
    turn = process(s, "I'm a 21-year-old B.Tech student from Karnataka, OBC category, family income 3 lakh")
    assert turn.kind == "ready"


def test_asks_one_missing_field_at_a_time_in_order():
    s = ConversationState()
    turn = process(s, "I am a B.Tech student")
    asked = [turn.field]
    answers = {"state": "Karnataka", "category": "OBC", "family_income": "3 lakh", "age": "21"}
    while turn.kind == "question":
        turn = process(s, answers[turn.field])
        if turn.kind == "question":
            asked.append(turn.field)
    # "B.Tech student" already gave occupation + course level, so those are not asked
    assert asked == [f for f in REQUIRED_FIELDS if f != "occupation"]
    assert s.profile["age"] == 21 and s.profile["family_income"] == 300000


def test_never_assumes_missing_values():
    s = ConversationState()
    process(s, "hello")
    assert all(v is None for v in s.profile.values())


def test_skip_leaves_field_unknown_and_moves_on():
    s = ConversationState()
    turn = process(s, "B.Tech, Karnataka, OBC")
    assert turn.field == "family_income"
    turn = process(s, "skip")
    assert turn.field == "age" and s.profile["family_income"] is None


def test_hindi_skip_phrase():
    s = ConversationState()
    process(s, "बीटेक, कर्नाटक, ओबीसी")
    turn = process(s, "पता नहीं")
    assert turn.field == "age" and s.lang == "hi"


def test_not_understood_is_said_and_question_repeated():
    s = ConversationState()
    turn = process(s, "B.Tech, OBC, income 3 lakh, age 21")
    assert turn.field == "state"
    turn = process(s, "blah")
    assert turn.field == "state" and turn.text.startswith("Sorry")


def test_question_language_follows_user():
    s = ConversationState()
    turn = process(s, "मैं बीटेक का छात्र हूँ")
    assert turn.text.startswith("आप")          # Hindi question
    turn = process(s, "21")                     # digits only: language stays Hindi
    assert s.lang == "hi"


def test_user_can_correct_a_value():
    s = ConversationState()
    process(s, "I'm 21, B.Tech, Karnataka, OBC, income 3 lakh")
    turn = process(s, "sorry, my family income is 2 lakh")
    assert turn.kind == "ready" and s.profile["family_income"] == 200000


# --- regression: a new person's details must not merge with the previous answers ---
def test_new_introduction_after_results_starts_fresh():
    """Bug report: 'I am a 40 yr old farmer' was merged with the previous
    student's answers (Karnataka, General, 2 lakh, UG) and got a UG scheme."""
    s = ConversationState()
    assert process(s, "I am 20, B.Tech, Karnataka, general category, income 2 lakh").kind == "ready"
    turn = process(s, "I am a 40 yr old farmer")
    assert turn.kind == "question" and turn.notice            # told the user it started fresh
    assert s.profile["age"] == 40
    assert s.profile["state"] is None and s.profile["course_level"] is None   # old answers gone


def test_small_corrections_after_results_still_merge():
    s = ConversationState()
    process(s, "I am 21, B.Tech, Karnataka, OBC, income 2.5 lakh")
    assert process(s, "I got 80% in 12th").kind == "ready"
    assert s.profile["marks_percent"] == 80 and s.profile["course_level"] == "UG"   # UG kept
    assert process(s, "I am 22 actually").kind == "ready" and s.profile["state"] == "Karnataka"


def test_not_studying_flow_gives_no_student_schemes():
    from src.engine import NOT_ELIGIBLE, evaluate_all
    from src.loader import load_schemes
    s = ConversationState()
    process(s, "I am 40, from Karnataka, general category, income 2 lakh")
    turn = process(s, "x")                                   # still waiting on occupation
    assert turn.field == "occupation"
    assert process(s, "I am a farmer").kind == "ready"
    results = evaluate_all(s.profile, load_schemes(mode="dev").valid)
    student_schemes = [r for r in results if r.scheme.get("course_levels")]
    assert student_schemes and all(r.status == NOT_ELIGIBLE for r in student_schemes)
    farmer_schemes = [r for r in results if "Farmer" in (r.scheme.get("occupations_eligible") or [])]
    assert farmer_schemes and all(r.status != NOT_ELIGIBLE for r in farmer_schemes if r.scheme["id"] == "pm-kisan")


def test_followup_asks_the_most_useful_missing_fact_once():
    from src.conversation import plan_followup
    from src.engine import evaluate_all
    from src.loader import load_schemes
    schemes = load_schemes(mode="dev").valid
    s = ConversationState()
    assert process(s, "I am a 35 year old farmer from Karnataka, OBC, income 1 lakh").kind == "ready"
    q1 = plan_followup(s, evaluate_all(s.profile, schemes))
    assert q1 and s.pending_field
    first = s.pending_field
    assert process(s, "yes").kind == "ready"                 # answer is understood...
    assert s.profile[first] is True                          # ...as yes for that fact
    plan_followup(s, evaluate_all(s.profile, schemes))
    assert s.pending_field != first                          # never asks the same thing twice


def test_answer_to_followup_is_not_mistaken_for_new_person():
    from src.conversation import plan_followup
    from src.engine import evaluate_all
    from src.loader import load_schemes
    s = ConversationState()
    process(s, "I am 30, Karnataka, general, income 2 lakh, homemaker")
    plan_followup(s, evaluate_all(s.profile, load_schemes(mode="dev").valid))
    s.pending_field = "gender"
    process(s, "I am a woman")
    assert s.profile["state"] == "Karnataka" and s.profile["gender"] == "Female"
