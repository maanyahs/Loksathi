"""Explainer: turns engine results into plain-language text.

Default path (always available): fixed templates from src/i18n.py filled with
values from the engine and the dataset. Deterministic, so it cannot invent.

Optional path: an LLM may *rephrase* that template text for readability.
Its output is then checked by fact_guard(); if the LLM added any number, URL,
date or scheme name that is not in the template text, or dropped the official
notice, the LLM text is thrown away and the template text is used instead.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import i18n
from .engine import LIKELY, NEED_INFO, NOT_ELIGIBLE
from .extractor import DEFAULT_MODEL, normalize


@dataclass
class Explanation:
    text: str
    shown_scheme_ids: list
    used_llm: bool = False
    guard_problems: list = field(default_factory=list)
    # "Not eligible" list, kept separate so the app can show it collapsed.
    not_eligible_text: str = ""
    not_eligible_count: int = 0
    # Pieces for the app's layout (same facts as `text`, arranged as cards).
    summary: str = ""
    likely_heading: str = ""
    likely_cards: list = field(default_factory=list)
    more_heading: str = ""
    more_text: str = ""
    no_match_text: str = ""
    notice: str = ""


# ---------------------------------------------------------------- templates
def _profile_summary(profile: dict, lang: str) -> str:
    parts = []
    if profile.get("state"):
        parts.append(profile["state"])
    if profile.get("occupation"):
        parts.append(i18n.value_label(profile["occupation"], lang))
    if profile.get("category"):
        parts.append(profile["category"])
    if profile.get("family_income") is not None:
        parts.append(i18n.format_inr(profile["family_income"]))
    if profile.get("course_level"):
        parts.append(i18n.value_label(profile["course_level"], lang))
    if profile.get("age") is not None:
        parts.append(f"{i18n.field_label('age', lang)} {profile['age']}")
    if profile.get("gender"):
        parts.append(i18n.value_label(profile["gender"], lang))
    if profile.get("marks_percent") is not None:
        parts.append(f"{profile['marks_percent']}%")
    return " | ".join(parts) if parts else "-"


def _scheme_block(result, lang: str, demo: bool, badge: bool = False) -> str:
    """One scheme, as markdown. badge=True uses Streamlit's coloured-label syntax
    for the status (used for the cards in the app); the plain version is used
    for the text answer, the fact guard and tests."""
    s = result.scheme
    status_key = {LIKELY: "status_likely", NEED_INFO: "status_more", NOT_ELIGIBLE: "status_not"}[result.status]
    status = i18n.t(status_key, lang)
    status = f":green-background[{status}]" if badge else f"**{status}**"
    flag = ""
    if demo and str(s["id"]).startswith("example-"):
        flag = i18n.t("example_badge", lang)
    elif not s.get("verified"):
        flag = i18n.t("unverified_badge", lang)
    if flag:
        flag = f" :orange-background[{flag}]" if badge else f" · **{flag}**"
    lines = [f"#### {s['name']}",
             f"{status}{flag} · {i18n.t('label_provider', lang)}: {s['provider']} ({s['state']})",
             f"**{i18n.t('label_benefit', lang)}:** {s['benefit_summary']}"]
    if result.reasons:
        bullets = "\n".join(f"- {i18n.render_reason(r, lang)}" for r in result.reasons)
        lines.append(f"**{i18n.t('label_why', lang)}:**\n{bullets}")
    if result.status == NEED_INFO:
        missing = ", ".join(i18n.field_label(f, lang) for f in result.missing_fields)
        lines.append(f"**{i18n.t('label_missing', lang)}:** {missing}")
    if s.get("notes"):
        # Rules the engine cannot check (percentile, year of study...) - shown, never hidden.
        lines.append(f"**{i18n.t('label_notes', lang)}:** {s['notes']}")
    lines.append(f"**{i18n.t('label_documents', lang)}:** {', '.join(s['documents_required'])}")
    lines.append(f"**{i18n.t('label_deadline', lang)}:** {s['application_deadline']} · "
                 f"**{i18n.t('label_apply', lang)}:** {s['application_url']}")
    lines.append(f"**{i18n.t('label_source', lang)}:** {s['source_url']} · "
                 f"**{i18n.t('label_last_verified', lang)}:** {s['last_verified']}")
    return "\n\n".join(lines)


def _need_info_line(result, lang: str) -> str:
    s = result.scheme
    missing = ", ".join(i18n.field_label(f, lang) for f in result.missing_fields)
    return (f"- **{s['name']}**: {i18n.t('label_missing', lang)}: {missing}. "
            f"{i18n.t('label_source', lang)}: {s['source_url']} ({i18n.t('label_last_verified', lang)}: {s['last_verified']})")


def _notice(lang: str) -> str:
    if lang == "en":
        return f"_{i18n.NOTICE_EN}_"
    return f"_{i18n.NOTICE[lang]}_\n\n_{i18n.NOTICE_EN}_"


def build_answer(results: list, profile: dict, lang: str = "en", portals=None, demo: bool = False) -> Explanation:
    """Deterministic answer built only from engine output + dataset fields."""
    if not results:
        return Explanation(text=f"{i18n.t('no_data', lang)}\n\n{_notice(lang)}", shown_scheme_ids=[])

    likely = [r for r in results if r.status == LIKELY]
    more = [r for r in results if r.status == NEED_INFO]
    nope = [r for r in results if r.status == NOT_ELIGIBLE]

    parts = [f"**{i18n.t('profile_heading', lang)}:** {_profile_summary(profile, lang)}"]
    if likely:
        parts.append(f"### {i18n.t('section_likely', lang, n=len(likely))}")
        parts += [_scheme_block(r, lang, demo) for r in likely]
    else:
        # Say so honestly. No padding with loosely related schemes.
        parts.append(i18n.t("no_match", lang))
        if portals:
            parts.append(f"{i18n.t('portals_heading', lang)}:\n" + "\n".join(f"- {label}: {url}" for label, url in portals))
    if more:
        # One line each: the full details appear once the scheme becomes "likely eligible".
        parts.append(f"### {i18n.t('section_more', lang, n=len(more))}")
        parts.append("\n".join(_need_info_line(r, lang) for r in more))
    nope_lines = []
    for r in nope:
        first_fail = next(x for x in r.reasons if x.outcome == "fail")
        nope_lines.append(f"- {r.scheme['name']}: {i18n.render_reason(first_fail, lang)}")
    parts.append(_notice(lang))
    shown = [r.scheme_id for r in likely + more + nope]
    no_match = ""
    if not likely:
        no_match = i18n.t("no_match", lang)
        if portals:
            no_match += f"\n\n{i18n.t('portals_heading', lang)}:\n" + "\n".join(f"- {label}: {url}" for label, url in portals)
    return Explanation(
        text="\n\n".join(parts), shown_scheme_ids=shown,
        not_eligible_text="\n".join(nope_lines), not_eligible_count=len(nope),
        summary=f"**{i18n.t('profile_heading', lang)}:** {_profile_summary(profile, lang)}",
        likely_heading=i18n.t("section_likely", lang, n=len(likely)) if likely else "",
        likely_cards=[_scheme_block(r, lang, demo, badge=True) for r in likely],
        more_heading=i18n.t("section_more", lang, n=len(more)) if more else "",
        more_text="\n".join(_need_info_line(r, lang) for r in more),
        no_match_text=no_match, notice=_notice(lang))


def scheme_cards(results: list, lang: str = "en", demo: bool = False) -> list[dict]:
    """Simple cards for the tap-and-listen screen: likely-eligible first, then
    need-more-info. Every fact comes from the dataset or the engine; the full
    markdown block (links, documents, reasons) goes in `details` for a helper."""
    cards = []
    for r in results:
        if r.status not in (LIKELY, NEED_INFO):
            continue
        status_key = "status_likely" if r.status == LIKELY else "status_more"
        status = i18n.t(status_key, lang)
        cards.append({
            "id": r.scheme_id,
            "name": r.scheme["name"],
            "likely": r.status == LIKELY,
            "status": status,
            "benefit": r.scheme["benefit_summary"],
            "missing": [i18n.field_label(f, lang) for f in r.missing_fields],
            "details": _scheme_block(r, lang, demo, badge=True),
            "spoken": f"{r.scheme['name']}. {status}.",
        })
    return cards


def speech_summary(results: list, lang: str) -> str:
    """Short text for the text-to-speech button (names only, no URLs)."""
    likely = [r.scheme["name"] for r in results if r.status == LIKELY]
    if likely:
        text = i18n.t("speech_likely", lang, n=len(likely), names=", ".join(likely))
    else:
        text = i18n.t("speech_none", lang)
    return f"{text} {i18n.NOTICE[lang]}"


# ---------------------------------------------------------------- fact guard
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
_URL_RE = re.compile(r"https?://[^\s)\]>*_]+")
_SCHEME_WORDS = r"(?:Scholarships?|Schemes?|Yojanas?|Yojnas?|Fellowships?|Awards?|Grants?|Stipends?)"
_NAME_RE = re.compile(rf"((?:[A-Z][\w'&.-]*\s+){{1,6}}{_SCHEME_WORDS})\b")


def _numbers(text: str) -> set:
    out = set()
    for raw in _NUM_RE.findall(normalize(text)):
        raw = raw.replace(",", "")
        try:
            value = float(raw.rstrip("."))
        except ValueError:
            continue
        out.add(value)
    return out


def fact_guard(candidate: str, reference: str, known_scheme_names) -> list[str]:
    """Return a list of problems; an empty list means the candidate is safe.

    The candidate may only contain numbers, URLs and scheme names that are
    already in the reference (the template answer), and must keep the
    official-portal notice.
    """
    problems = []
    extra_numbers = _numbers(candidate) - _numbers(reference)
    if extra_numbers:
        problems.append(f"new numbers not in engine output: {sorted(extra_numbers)}")
    extra_urls = set(_URL_RE.findall(candidate)) - set(_URL_RE.findall(reference))
    if extra_urls:
        problems.append(f"new URLs not in engine output: {sorted(extra_urls)}")
    for name in known_scheme_names:
        if name in candidate and name not in reference:
            problems.append(f"mentions dataset scheme not in this answer: {name}")
    for phrase in _NAME_RE.findall(candidate):
        if phrase not in reference and not any(phrase in n or n in phrase for n in known_scheme_names if n in reference):
            problems.append(f"possible invented scheme name: {phrase!r}")
    if i18n.NOTICE_EN not in candidate:
        problems.append("official-portal notice is missing")
    return problems


REPHRASE_PROMPT = """Rewrite the following answer so it reads more naturally in {language}.
Strict rules:
- Do NOT add, remove or change any fact, number, amount, date, URL or scheme name.
- Keep every scheme name and URL exactly as written. Keep the markdown structure.
- Keep the sentence "{notice}" exactly as written.
- Say "likely eligible", never "eligible" or "guaranteed".
Return only the rewritten answer.

ANSWER:
{answer}"""


def _default_llm(prompt: str) -> str:
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=os.environ.get("LOKSATHI_MODEL", DEFAULT_MODEL),
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text


def explain(results, profile, lang="en", all_schemes=(), use_llm=False, llm_fn=None,
            portals=None, demo=False) -> Explanation:
    """Build the answer; optionally let an LLM rephrase it, guarded by fact_guard()."""
    base = build_answer(results, profile, lang, portals=portals, demo=demo)
    if not use_llm:
        return base
    llm_fn = llm_fn or _default_llm
    try:
        candidate = llm_fn(REPHRASE_PROMPT.format(language=i18n.LANG_NAMES[lang],
                                                  notice=i18n.NOTICE_EN, answer=base.text))
    except Exception as exc:
        base.guard_problems = [f"llm error: {type(exc).__name__}"]
        return base
    names = [s["name"] for s in all_schemes]
    problems = fact_guard(candidate, base.text, names)
    if problems:
        base.guard_problems = problems
        return base          # fall back to the safe template text
    return Explanation(text=candidate, shown_scheme_ids=base.shown_scheme_ids, used_llm=True,
                       not_eligible_text=base.not_eligible_text, not_eligible_count=base.not_eligible_count)
