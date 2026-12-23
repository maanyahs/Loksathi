"""LokSathi - Streamlit app (tap, speak and listen; reading is optional).

Run:   streamlit run app.py
Env:   SARVAM_API_KEY      optional; best voice input for Indian languages/accents
                           (or put it in .streamlit/secrets.toml)
       ANTHROPIC_API_KEY   optional; enables LLM understanding (+ optional rephrasing)
       LOKSATHI_ENV        "production" blocks unverified records (default: dev)
       LOKSATHI_DEMO=1     load example- placeholder records (dev only)
       LOKSATHI_MODEL      Claude model name (default: claude-sonnet-5-5)

Designed for people who cannot read long instructions:
  * pick a language with big buttons in its own script;
  * every question is read aloud, and answered by tapping a picture button
    (or by speaking, or typing);
  * what the microphone heard is read back with "Yes, that's right" / "Say again";
  * results are short cards with a Listen button; full details sit in a
    "for a helper" section.

Privacy: the profile lives only in st.session_state (this browser tab's
memory). Nothing is written to disk or a database. Voice recordings and the
text read aloud are sent to the speech services and not stored by LokSathi.
"""
from __future__ import annotations

import hashlib
import io
import os

import streamlit as st

# A key in .streamlit/secrets.toml works the same as `export SARVAM_API_KEY=...`.
for _name in ("SARVAM_API_KEY", "ANTHROPIC_API_KEY"):
    if not os.environ.get(_name):
        try:
            if _name in st.secrets:
                os.environ[_name] = str(st.secrets[_name])
        except Exception:          # no secrets.toml: that's fine
            pass

from src import i18n, speech  # noqa: E402
from src.conversation import SKIP, ConversationState, answer, plan_followup, process, start  # noqa: E402
from src.engine import evaluate_all  # noqa: E402
from src.explainer import explain, scheme_cards, speech_summary  # noqa: E402
from src.extractor import extract, llm_available  # noqa: E402
from src.loader import get_mode, load_official_portals, load_schemes  # noqa: E402
from src.ui_text import (ALL_STATES, LANGUAGE_BUTTONS, NUMBER_FIELDS, choices_for, for_speaking,  # noqa: E402
                         option_label, state_label, ui)

st.set_page_config(page_title="LokSathi", layout="centered")

MODE = get_mode()
DEMO = os.environ.get("LOKSATHI_DEMO") == "1" and MODE != "production"
GTTS_LANG = {"en": ("en", "co.in"), "hi": ("hi", "com"), "kn": ("kn", "com"), "te": ("te", "com"), "ta": ("ta", "com")}


# ------------------------------------------------------------------ state
def reset_all():
    st.session_state.conv = ConversationState()
    st.session_state.messages = []
    st.session_state.lang_chosen = False
    st.session_state.autoplayed = set()
    st.session_state.msg_counter = 0
    st.session_state.voice_round = st.session_state.get("voice_round", 0) + 1
    st.session_state.pop("voice_result", None)
    st.session_state.pop("voice_hash", None)


if "conv" not in st.session_state:
    reset_all()
st.session_state.setdefault("big_text", False)

conv: ConversationState = st.session_state.conv
LANG = conv.lang


@st.cache_resource
def get_data(mode: str, demo: bool):
    """Validated schemes, loaded once per server process."""
    return load_schemes(mode=mode, demo=demo), load_official_portals()


report, portals = get_data(MODE, DEMO)
have_llm = llm_available()

# ------------------------------------------------------------------ styling
base_size = "20px" if st.session_state.big_text else "17px"
st.markdown(f"""
<style>
  html, body, [class*="css"] {{font-size: {base_size};}}
  .block-container {{max-width: 820px; padding-top: 1.6rem; padding-bottom: 7rem;}}
  h1 {{font-weight: 650; letter-spacing: -0.02em; margin-bottom: 0;}}
  .ls-sub {{color: #5B6670; margin: 0.1rem 0 0.4rem 0;}}
  .ls-fine {{color: #6B7680; font-size: 0.85em;}}
  .ls-q {{font-size: 1.25em; font-weight: 600; line-height: 1.4;}}
  .ls-heard {{font-size: 1.3em; font-weight: 600; padding: 0.2rem 0;}}
  div.stButton > button {{min-height: 3.1rem; font-size: 1.05em; border-radius: 14px;}}
  div[data-testid="stChatMessage"] {{padding: 0.5rem 0.2rem;}}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ audio
@st.cache_data(show_spinner=False, max_entries=300)
def tts_bytes(text: str, lang: str) -> bytes | None:
    """MP3 of `text` in `lang` via gTTS (needs internet). None if unavailable."""
    try:
        from gtts import gTTS
        code, tld = GTTS_LANG.get(lang, ("en", "co.in"))
        buf = io.BytesIO()
        gTTS(text=text, lang=code, tld=tld).write_to_fp(buf)
        return buf.getvalue()
    except Exception:
        return None


def play(text: str, lang: str, autoplay: bool = False):
    audio = tts_bytes(for_speaking(text), lang) if text else None
    if audio:
        st.audio(audio, format="audio/mp3", autoplay=autoplay)


def speak_once(msg_id: int, text: str, lang: str):
    """Read the newest message aloud once; afterwards a Listen button replays it."""
    if msg_id not in st.session_state.autoplayed:
        st.session_state.autoplayed.add(msg_id)
        play(text, lang, autoplay=True)
    elif st.button(f"🔊 {ui('listen', lang)}", key=f"listen-{msg_id}"):
        play(text, lang, autoplay=True)


def without_typing_hint(text: str, lang: str) -> str:
    """There is a Skip button, so drop "(reply 'skip' ...)" from the question."""
    return text.replace(" " + i18n.t("skip_hint", lang), "").replace(i18n.t("skip_hint", lang), "")


def add_message(**msg):
    st.session_state.msg_counter += 1
    msg["id"] = st.session_state.msg_counter
    st.session_state.messages.append(msg)


# ------------------------------------------------------------------ sidebar (for helpers / developers)
with st.sidebar:
    st.markdown("### LokSathi")
    st.caption("A student project that matches people to central and Karnataka government schemes "
               "using rules written from official sources.")
    st.markdown("**This is not an official government service.** Results say *likely eligible*, never "
                "*eligible*. Always confirm on the official portal before applying.")
    st.caption("Privacy: answers stay in this browser tab's memory and are never saved. Voice recordings "
               "and read-aloud text go to the speech services only to convert them.")
    st.divider()
    st.markdown("**Settings for helpers**")
    use_llm_extract = st.toggle("Use Claude to understand messages", value=have_llm, disabled=not have_llm,
                                help="Needs ANTHROPIC_API_KEY. Otherwise the offline parser is used.")
    use_llm_rephrase = st.toggle("Let Claude rephrase answers (fact-checked)", value=False, disabled=not have_llm,
                                 help="Rephrased text is thrown away if it adds any fact not in the engine output.")
    voice_engine = speech.engine_name()
    key_help = {
        "ok": "Sarvam key found.",
        "missing": "No SARVAM_API_KEY set, so the free engine is used.",
        "placeholder": "SARVAM_API_KEY is still placeholder text. Paste your real key from the Sarvam dashboard.",
        "rejected": "Sarvam refused the key or has no credits, so the free engine is used. "
                    "Fix the key, then restart the app.",
    }[speech.sarvam_key_status()]
    st.caption(f"Voice: {voice_engine or 'not available'}. {key_help}")
    with st.expander("Data status"):
        st.write(f"Mode: **{MODE}**{' (demo data)' if DEMO else ''}")
        st.write(f"Schemes loaded: **{len(report.valid)}** · rejected: **{len(report.rejected_ids)}**")
        for issue in report.issues:
            st.text(str(issue))

# ------------------------------------------------------------------ header
head, b1, b2 = st.columns([5, 1, 1])
head.markdown("<h1>LokSathi</h1><p class='ls-sub'>लोकसाथी · ಲೋಕಸಾಥಿ · లోకసాథి · லோக்சாதி</p>",
              unsafe_allow_html=True)
if b1.button("🔠", help=ui("bigger_text", LANG), use_container_width=True):
    st.session_state.big_text = not st.session_state.big_text
    st.rerun()
if b2.button("🔄", help=ui("start_over", LANG), use_container_width=True):
    reset_all()
    st.rerun()
if DEMO:
    st.warning("Example data, not real.")
elif not report.valid:
    st.error("No verified schemes are loaded. Add records to data/schemes.json and run scripts/validate_data.py.")


# ------------------------------------------------------------------ step 1: language
def choose_language():
    title = " · ".join(ui("choose_language", code) for code, _ in LANGUAGE_BUTTONS)
    st.markdown(f"<p class='ls-q'>🗣️ {title}</p>", unsafe_allow_html=True)
    cols = st.columns(2)
    for n, (code, name) in enumerate(LANGUAGE_BUTTONS):
        if cols[n % 2].button(name, key=f"lang-{code}", use_container_width=True):
            begin(code, voice="auto" if code == "en" else speech.APP_LANG_TO_CODE[code])
    if cols[1].button("🌐 मराठी · বাংলা · മലയാളം · ગુજરાતી …", key="lang-other", use_container_width=True):
        begin("en", voice="auto")          # speech is translated to English; replies in English
    st.markdown(f"<p class='ls-fine'>{ui('not_official', 'en')}</p>", unsafe_allow_html=True)


def begin(code: str, voice: str):
    conv.lang, conv.lang_locked = code, True
    st.session_state.voice_lang = voice
    st.session_state.lang_chosen = True
    turn = start(conv)
    add_message(role="assistant", kind="text",
                content=ui("intro", code) + "\n\n" + without_typing_hint(turn.text, code), lang=code)
    st.rerun()


if not st.session_state.lang_chosen:
    choose_language()
    st.stop()


# ------------------------------------------------------------------ messages
def show_card(card: dict, msg_id: int, lang: str):
    with st.container(border=True):
        icon = "✅" if card["likely"] else "❓"
        st.markdown(f"**{icon} {card['name']}**")
        badge = "green" if card["likely"] else "orange"
        st.markdown(f":{badge}-background[{card['status']}]")
        st.markdown(card["benefit"])
        if card["missing"]:
            st.caption(f"{i18n.t('label_missing', lang)}: {', '.join(card['missing'])}")
        c1, c2 = st.columns([1, 3])
        if c1.button(f"🔊 {ui('listen', lang)}", key=f"card-{msg_id}-{card['id']}"):
            play(card["spoken"], lang, autoplay=True)
        with c2.expander(ui("details_for_helper", lang)):
            st.markdown(card["details"])


def render_results(msg: dict, latest: bool):
    lang = msg["lang"]
    if not latest:
        # Older results stay available but folded, so the newest answer is what people see.
        likely = sum(c["likely"] for c in msg["cards"])
        with st.expander(f"✅ {i18n.t('section_likely', lang, n=likely)}"):
            for card in msg["cards"]:
                if card["likely"]:
                    st.markdown(f"- {card['name']}")
        return
    if msg.get("notice_prefix"):
        st.caption(msg["notice_prefix"])
    if latest:
        speak_once(msg["id"], msg["speech"], lang)
    elif st.button(f"🔊 {ui('listen', lang)}", key=f"listen-{msg['id']}"):
        play(msg["speech"], lang, autoplay=True)
    if msg.get("plain"):                       # fact-checked LLM rephrasing: one block
        st.markdown(msg["plain"])
    likely = [c for c in msg["cards"] if c["likely"]]
    maybe = [c for c in msg["cards"] if not c["likely"]]
    if not likely:
        st.info(msg["no_match_text"])
    for card in likely:
        show_card(card, msg["id"], lang)
    if maybe:
        # Answering the questions below turns these into clear yes/no results.
        with st.expander(f"❓ {i18n.t('section_more', lang, n=len(maybe))}"):
            for card in maybe:
                show_card(card, msg["id"], lang)
    if msg.get("not_eligible"):
        with st.expander(i18n.t("section_not", lang, n=msg["not_eligible_count"])):
            st.markdown(msg["not_eligible"])
    st.markdown(f"<div class='ls-fine'>🏢 {ui('help_center', lang)}</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='ls-fine'>{msg['notice']}</div>", unsafe_allow_html=True)
    if msg.get("followup"):
        st.markdown(f"<p class='ls-q'>{msg['followup']}</p>", unsafe_allow_html=True)


messages = st.session_state.messages
last_assistant = max((m["id"] for m in messages if m["role"] == "assistant"), default=None)
for msg in messages:
    with st.chat_message(msg["role"]):
        latest = msg["id"] == last_assistant
        if msg.get("kind") == "results":
            render_results(msg, latest)
        elif msg["role"] == "assistant":
            st.markdown(f"<p class='ls-q'>{msg['content']}</p>".replace("\n\n", "<br>"), unsafe_allow_html=True)
            if latest:
                speak_once(msg["id"], msg["content"], msg["lang"])
        else:
            st.markdown(msg["content"])


# ------------------------------------------------------------------ turn handling
def post_turn(turn):
    """Show the next question, or run the engine and show results."""
    lang = conv.lang
    if turn.kind == "question":
        prefix = f"_{turn.notice}_\n\n" if turn.notice else ""
        add_message(role="assistant", kind="text", content=prefix + without_typing_hint(turn.text, lang), lang=lang)
        return
    results = evaluate_all(conv.profile, report.valid)                # deterministic, no LLM
    ex = explain(results, conv.profile, lang, all_schemes=report.valid,
                 use_llm=use_llm_rephrase, portals=portals, demo=DEMO)
    followup = plan_followup(conv, results)                           # ONE more question, if useful
    followup = without_typing_hint(followup, lang) if followup else followup
    spoken = speech_summary(results, lang) if results else ex.no_match_text
    if followup:
        spoken += " " + followup
    notice = turn.notice
    if ex.guard_problems and not ex.used_llm and use_llm_rephrase:
        notice = (notice + " " if notice else "") + \
            "Rephrasing was rejected by the fact check, so the exact engine wording is shown."
    add_message(role="assistant", kind="results", lang=lang, notice_prefix=notice,
                plain=ex.text if ex.used_llm else "", cards=scheme_cards(results, lang, DEMO),
                no_match_text=ex.no_match_text or i18n.t("no_match", lang), notice=ex.notice,
                not_eligible=ex.not_eligible_text, not_eligible_count=ex.not_eligible_count,
                followup=followup, speech=spoken)


def handle_text(text: str):
    add_message(role="user", kind="text", content=text)

    def extract_fn(t, expected_field=None):
        return extract(t, expected_field=expected_field, use_llm=use_llm_extract)

    post_turn(process(conv, text, extract_fn=extract_fn))


def handle_tap(field_name: str, value, label: str):
    add_message(role="user", kind="text", content=label)
    post_turn(answer(conv, field_name, value))


# ------------------------------------------------------------------ answer buttons
def answer_panel():
    """Big buttons for the question that is waiting for an answer."""
    f = conv.pending_field
    if not f:
        return None
    lang = conv.lang
    key = f"ans-{st.session_state.msg_counter}"
    options = choices_for(f, lang)

    if f == "family_income":
        st.caption(ui("income_hint", lang))
    if options:
        ncols = 2 if f in ("category", "state", "course_level", "occupation") else 3
        if len(options) == 2:
            ncols = 2
        cols = st.columns(ncols)
        for n, value in enumerate(options):
            label = option_label(f, value, lang)
            if cols[n % ncols].button(label, key=f"{key}-{n}", use_container_width=True):
                return f, value, label

    if f == "state":
        other = st.selectbox(ui("other_state", lang), ["—"] + ALL_STATES,
                             format_func=lambda s: s if s == "—" else state_label(s, lang), key=f"{key}-sel")
        if other != "—":
            return f, other, state_label(other, lang)
    if f == "family_income":
        c1, c2 = st.columns([3, 1])
        amount = c1.number_input(ui("exact_amount", lang), min_value=0, max_value=10_00_00_000, value=None,
                                 step=10_000, key=f"{key}-num")
        if c2.button(ui("ok", lang), key=f"{key}-ok", use_container_width=True) and amount is not None:
            return f, int(amount), i18n.format_inr(int(amount))
    if f in NUMBER_FIELDS:
        lo, hi, default = NUMBER_FIELDS[f]
        unit = ui("years" if f == "age" else "percent", lang)
        c1, c2 = st.columns([3, 1])
        num = c1.number_input(unit, min_value=lo, max_value=hi, value=default, step=1, key=f"{key}-num")
        if c2.button(f"✅ {ui('ok', lang)}", key=f"{key}-ok", use_container_width=True, type="primary"):
            num = int(num)
            return f, num, f"{num} {unit}"

    if st.button(f"⏭️ {ui('skip', lang)}", key=f"{key}-skip"):
        return f, SKIP, f"⏭️ {ui('skip', lang)}"
    return None


# ------------------------------------------------------------------ voice
def voice_panel():
    """Record -> transcribe -> read it back -> 'Yes, that's right' / 'Say again'."""
    lang = conv.lang
    if not speech.engine_name():
        return None
    round_ = st.session_state.voice_round
    audio = st.audio_input(f"🎤 {ui('speak', lang)}", key=f"voice-{round_}")
    if audio is None:
        return None
    data = audio.getvalue()
    vlang = st.session_state.get("voice_lang", "auto")
    digest = hashlib.sha1(data + vlang.encode()).hexdigest()
    if st.session_state.get("voice_hash") != digest:               # transcribe each recording once
        with st.spinner(ui("listening", lang)):
            st.session_state.voice_result = speech.transcribe(data, vlang)
        st.session_state.voice_hash = digest
    result: speech.Transcript = st.session_state.voice_result
    if result.error:
        st.warning(f"{ui('voice_off', lang)}\n\n{result.error}")
        if st.button(f"🔁 {ui('say_again', lang)}", key=f"again-err-{round_}"):
            st.session_state.voice_round += 1
            st.rerun()
        return None

    st.markdown(f"{ui('heard', lang)}<div class='ls-heard'>“{result.text}”</div>", unsafe_allow_html=True)
    heard_lang = lang if not result.translated else "en"
    if st.session_state.get("heard_played") != digest:            # read it back once
        st.session_state.heard_played = digest
        play(f"{ui('heard', lang)} {result.text}", heard_lang, autoplay=True)
    if result.note:
        st.caption(result.note)
    with st.expander(f"✏️ {ui('change_words', lang)}"):
        edited = st.text_area(ui("change_words", lang), value=result.text, key=f"voice-text-{round_}",
                              label_visibility="collapsed")
    ok, again = st.columns(2)
    if again.button(f"🔁 {ui('say_again', lang)}", key=f"again-{round_}", use_container_width=True):
        st.session_state.voice_round += 1
        st.rerun()
    if ok.button(f"✅ {ui('correct', lang)}", key=f"ok-{round_}", type="primary", use_container_width=True):
        text = (edited or result.text).strip()
        if text:
            st.session_state.voice_round += 1                       # clears the recorder
            return text
    return None


tapped = answer_panel()
with st.container(border=True):
    voice_text = voice_panel()
typed = st.chat_input(ui("type_here", conv.lang))

if tapped:
    handle_tap(*tapped)
    st.rerun()
user_text = typed or voice_text
if user_text:
    handle_text(user_text)
    st.rerun()

st.markdown(f"<p class='ls-fine'>{ui('not_official', conv.lang)}"
            + (f"<br>{ui('not_official', 'en')}" if conv.lang != "en" else "") + "</p>", unsafe_allow_html=True)
