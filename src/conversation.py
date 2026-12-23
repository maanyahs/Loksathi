"""Conversation manager: collects the required profile fields, ONE question at a time.

Required fields (in the order we ask): state, category, family income,
course level, age. We never assume a missing value. The user may reply
"skip" to a question; that field then stays unknown and the engine reports
"Need more info" for schemes that depend on it.

This module does not run the engine itself. process() returns either a
question to ask, or kind="ready" meaning the profile is complete enough to
evaluate. The app (or a test) then calls the engine and the explainer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import i18n
from .engine import empty_profile
from .extractor import extract, normalize

# Asked for everyone, in this order. Course level is asked only for students.
REQUIRED_FIELDS = ["state", "occupation", "category", "family_income", "age"]

SKIP_PATTERNS = [
    r"^\s*(?:skip|pass|next|don'?t\s+know|dont\s+know|not\s+sure|prefer\s+not\s+to\s+say|na|n/a)\s*[.!]*\s*$",
    r"पता\s*नहीं", r"नहीं\s*पता", r"छोड़ें", r"छोड़ो", r"ಗೊತ್ತಿಲ್ಲ", r"ಬಿಟ್ಟುಬಿಡಿ",
    r"తెలియదు", r"వదిలేయండి", r"தெரியாது", r"விடுங்கள்",
]


@dataclass
class ConversationState:
    profile: dict = field(default_factory=empty_profile)
    pending_field: str | None = None      # the field we last asked about
    skipped: set = field(default_factory=set)
    lang: str = "en"
    notes: list = field(default_factory=list)
    extraction_mode: str = "regex"
    has_results: bool = False             # results were already shown once
    asked_followups: set = field(default_factory=set)
    followup_retried: set = field(default_factory=set)
    lang_locked: bool = False             # language chosen with the big buttons


@dataclass
class Turn:
    kind: str                 # "question" or "ready"
    text: str = ""            # the question text (for kind="question")
    field: str | None = None  # which field is being asked about
    notice: str = ""          # e.g. "started a fresh profile" - shown before the reply


# "I am a 40 yr old farmer", "Hi, I'm an M.Tech student..." - a fresh self-introduction.
_INTRO_EN = re.compile(r"^\s*(?:(?:hi|hello|hey|namaste)[\s,!.]*)?(?:i\s+am|i'm|i’m|im|myself)\s+(?:a|an)\s", re.IGNORECASE)
_INTRO_INDIC = re.compile(r"^\s*(?:मैं|ನಾನು)\s")


def looks_like_new_profile(text: str, extracted: dict) -> bool:
    """After results were shown, decide whether a message describes a NEW person
    (start fresh) or corrects the current one (merge). Corrections such as
    "my income is 2 lakh" or "I got 80%" carry one or two facts; a new
    introduction starts with "I am a..." or restates several facts at once."""
    n = sum(v is not None for v in extracted.values())
    if n >= 3:
        return True
    if _INTRO_EN.match(text) and n >= 1:
        return True
    return bool(_INTRO_INDIC.match(normalize(text))) and n >= 2


def is_skip(text: str) -> bool:
    t = normalize(text).lower()
    return any(re.search(p, t, re.IGNORECASE) for p in SKIP_PATTERNS)


def next_missing_field(state: ConversationState) -> str | None:
    for f in REQUIRED_FIELDS:
        if state.profile.get(f) is None and f not in state.skipped:
            return f
    if (state.profile.get("occupation") == "Student" and state.profile.get("course_level") is None
            and "course_level" not in state.skipped):
        return "course_level"
    return None


def plan_followup(state: ConversationState, results) -> str | None:
    """After results are shown: pick the ONE missing fact that would settle the
    most "Need more info" schemes, ask it, and remember that we asked.
    Returns the question text, or None if there is nothing useful to ask."""
    counts: dict[str, int] = {}
    for r in results:
        if r.status != "Need more info":
            continue
        for f in r.missing_fields:
            if f not in state.skipped and f not in state.asked_followups:
                counts[f] = counts.get(f, 0) + 1
    if not counts:
        state.pending_field = None
        return None
    best = max(counts, key=lambda f: counts[f])      # ties: first seen wins
    state.asked_followups.add(best)
    state.pending_field = best
    return i18n.question(best, state.lang) + " " + i18n.t("skip_hint", state.lang)


def process(state: ConversationState, text: str, extract_fn=None) -> Turn:
    """Handle one user message. Mutates `state` and returns the next Turn."""
    extract_fn = extract_fn or extract
    detected = i18n.detect_language(text, default=state.lang)
    # Once a language was picked from the buttons, short English words ("yes", "skip", "21")
    # must not switch the replies back to English; speaking/typing an Indian script still does.
    if not (state.lang_locked and detected == "en"):
        state.lang = detected
    notice = ""

    if state.pending_field and is_skip(text):
        state.skipped.add(state.pending_field)
        learned = True
    else:
        result = extract_fn(text, expected_field=state.pending_field)
        answered_pending = bool(state.pending_field) and result.profile.get(state.pending_field) is not None
        if state.has_results and not answered_pending and looks_like_new_profile(text, result.profile):
            # Don't mix a new person's details with the previous person's answers.
            state.profile = empty_profile()
            state.skipped = set()
            state.asked_followups = set()
            state.notes = []
            notice = i18n.t("fresh_start", state.lang)
        state.notes.extend(result.notes)
        state.extraction_mode = result.mode
        learned = False
        for key, value in result.profile.items():
            if value is not None:          # new info overwrites old (lets users correct themselves)
                state.profile[key] = value
                state.skipped.discard(key)
                learned = True

    return _advance(state, learned, notice)


def start(state: ConversationState) -> Turn:
    """First question of the step-by-step flow (used after picking a language)."""
    return _advance(state, learned=False, notice="")


SKIP = object()     # pass as `value` to answer() when the person taps "Skip"


def answer(state: ConversationState, field_name: str, value) -> Turn:
    """Record an answer the person TAPPED (a button, a number box), so no text
    has to be understood. `value` must already be a valid profile value, or SKIP."""
    if value is SKIP:
        state.skipped.add(field_name)
    else:
        state.profile[field_name] = value
        state.skipped.discard(field_name)
        if field_name == "is_pregnant_or_lactating" and value is True and state.profile.get("gender") is None:
            state.profile["gender"] = "Female"          # same rule as the text extractor
    return _advance(state, learned=True, notice="")


def _advance(state: ConversationState, learned: bool, notice: str) -> Turn:
    """Decide the next step after an answer: ask another question or say we're ready."""
    asked_before = state.pending_field
    # A follow-up question (asked after results) that got no usable answer:
    # say so and ask again once, instead of silently re-showing the results.
    if (state.has_results and asked_before and next_missing_field(state) is None
            and state.profile.get(asked_before) is None and asked_before not in state.skipped
            and not learned):
        if asked_before not in state.followup_retried:
            state.followup_retried.add(asked_before)
            text_q = i18n.t("didnt_understand", state.lang) + " " + i18n.question(asked_before, state.lang)
            return Turn(kind="question", text=text_q, field=asked_before, notice=notice)
        state.skipped.add(asked_before)          # second miss: move on
    missing = next_missing_field(state)
    if missing is None:
        state.pending_field = None
        state.has_results = True
        return Turn(kind="ready", notice=notice)

    question = i18n.question(missing, state.lang)
    if missing in ("family_income", "category", "age", "occupation"):
        question += " " + i18n.t("skip_hint", state.lang)
    # We asked about this field already and understood nothing new: say so.
    if not learned and asked_before == missing:
        question = i18n.t("didnt_understand", state.lang) + " " + question
    state.pending_field = missing
    return Turn(kind="question", text=question, field=missing, notice=notice)
