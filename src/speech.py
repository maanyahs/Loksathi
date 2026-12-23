"""Voice input: speech -> text, for Indian languages and accents.

Two engines, tried in this order:

1. Sarvam AI speech-to-text (model saaras:v4), used when SARVAM_API_KEY is set.
   Built for Indian languages: it auto-detects the language, handles regional
   accents and Hindi/English mixing. We use:
     * mode "codemix" for English, Hindi, Kannada, Telugu and Tamil, so English
       words people mix in ("B.Tech", "OBC", "lakh") stay in Latin script, which
       the extractor already understands;
     * mode "translate" for any other Indian language (Malayalam, Marathi,
       Bengali...), which returns English text;
     * "keyterms" to bias recognition towards words this app cares about.
   REST limit: recordings under 30 seconds.

2. Free Google Web Speech (via the SpeechRecognition package) as a fallback when
   no Sarvam key is set. It needs the language chosen in advance (no
   auto-detect) and cannot translate, and is weaker on strong accents.

Speech recognition is never 100% right, so the app always shows the transcript
in an editable box and the user confirms it before anything is checked.
Audio is sent to the chosen service for transcription and is not stored by LokSathi.
"""
from __future__ import annotations

import io
import json
import os
import wave
from dataclasses import dataclass

SARVAM_URL = "https://api.sarvam.ai/speech-to-text"
DEFAULT_SARVAM_MODEL = "saaras:v4"
FALLBACK_SARVAM_MODEL = "saaras:v3"   # used once if the account refuses v4
MAX_SECONDS = 30            # Sarvam REST endpoint is for audio under 30 seconds

# What the user can pick in the app. "auto" = let Sarvam detect it.
VOICE_LANGUAGES = {
    "auto": "Auto-detect",
    "en-IN": "English",
    "hi-IN": "हिन्दी · Hindi",
    "kn-IN": "ಕನ್ನಡ · Kannada",
    "te-IN": "తెలుగు · Telugu",
    "ta-IN": "தமிழ் · Tamil",
    "ml-IN": "മലയാളം · Malayalam",
    "mr-IN": "मराठी · Marathi",
    "bn-IN": "বাংলা · Bengali",
    "gu-IN": "ગુજરાતી · Gujarati",
    "pa-IN": "ਪੰਜਾਬੀ · Punjabi",
    "od-IN": "ଓଡ଼ିଆ · Odia",
    "ur-IN": "اردو · Urdu",
}
# Languages the rest of LokSathi can read and reply in.
FULLY_SUPPORTED = {"en-IN", "hi-IN", "kn-IN", "te-IN", "ta-IN"}
APP_LANG_TO_CODE = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN", "te": "te-IN", "ta": "ta-IN"}

# Words to bias recognition towards (Sarvam saaras:v4 accepts up to 50).
KEYTERMS = [
    "OBC", "SC", "ST", "EWS", "BPL", "APL", "Antyodaya", "B.Tech", "B.E.", "B.Sc", "B.Com", "BA", "MBA",
    "M.Tech", "PhD", "PUC", "diploma", "ITI", "lakh", "crore", "PM-KISAN", "e-Shram", "Ujjwala",
    "Ayushman", "Gruha Lakshmi", "Yuva Nidhi", "Shakti", "Karnataka", "Telangana", "Andhra Pradesh",
    "Tamil Nadu", "Kerala", "EPFO", "ESIC", "PF", "acre", "hectare", "gunta",
]


@dataclass
class Transcript:
    text: str = ""
    language_code: str | None = None     # e.g. "te-IN"
    engine: str = ""                     # "sarvam" or "google"
    translated: bool = False             # True if the text was translated to English
    error: str = ""                      # user-friendly message when it failed
    note: str = ""                       # extra info to show the user


_PLACEHOLDER_HINTS = ("paste", "your-key", "your_key", "yourkey", "api-key-here", "xxxx", "<", ">")
_sarvam_rejected = False         # set after Sarvam refuses the key, so we stop retrying it


def sarvam_key() -> str:
    """The key from SARVAM_API_KEY, cleaned of stray quotes/spaces. Empty if missing
    or still a placeholder such as "paste-your-key-here"."""
    key = os.environ.get("SARVAM_API_KEY", "").strip().strip("'\"").strip()
    if not key or " " in key or any(h in key.lower() for h in _PLACEHOLDER_HINTS):
        return ""
    return key


def sarvam_key_status() -> str:
    """For the sidebar: 'missing', 'placeholder', 'rejected' or 'ok'."""
    raw = os.environ.get("SARVAM_API_KEY", "").strip()
    if not raw:
        return "missing"
    if not sarvam_key():
        return "placeholder"
    return "rejected" if _sarvam_rejected else "ok"


def reset_sarvam_rejection() -> None:
    """Forget a rejected key (e.g. after the user fixes SARVAM_API_KEY and restarts)."""
    global _sarvam_rejected
    _sarvam_rejected = False


def sarvam_available() -> bool:
    return bool(sarvam_key()) and not _sarvam_rejected


def google_available() -> bool:
    try:
        import speech_recognition  # noqa: F401
    except ImportError:
        return False
    return True


def engine_name() -> str:
    if sarvam_available():
        return "Sarvam AI (saaras)"
    if google_available():
        return "Google Web Speech (free)"
    return ""


def wav_seconds(wav_bytes: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError):
        return None


# ---------------------------------------------------------------- Sarvam
class SarvamError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}" + (f": {message}" if message else ""))
        self.status, self.message = status, message


def _error_message(resp) -> str:
    """Pull Sarvam's own explanation out of an error response, if there is one."""
    try:
        body = resp.json()
    except Exception:
        return (getattr(resp, "text", "") or "")[:200]
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")[:200]
        return str(err or body.get("message") or body.get("detail") or "")[:200]
    return ""


def _sarvam_call(wav_bytes, language_code, mode, http_post, model=None):
    model = model or os.environ.get("LOKSATHI_STT_MODEL", DEFAULT_SARVAM_MODEL)
    data = {"model": model, "mode": mode, "language_code": language_code}
    if model.startswith("saaras:v4"):
        data["keyterms"] = json.dumps(KEYTERMS)
    resp = http_post(
        SARVAM_URL,
        headers={"api-subscription-key": sarvam_key()},
        files={"file": ("speech.wav", wav_bytes, "audio/wav")},
        data=data,
        timeout=30,
    )
    if resp.status_code != 200:
        raise SarvamError(resp.status_code, _error_message(resp))
    body = resp.json()
    return (body.get("transcript") or "").strip(), body.get("language_code")


def _transcribe_sarvam_once(wav_bytes, language, http_post, model=None) -> Transcript:
    note_tr = "Translated to English, because LokSathi replies in English, Hindi, Kannada, Telugu or Tamil."
    if language != "auto" and language not in FULLY_SUPPORTED:
        # A language LokSathi can't read yet: ask Sarvam for English directly.
        text, detected = _sarvam_call(wav_bytes, language, "translate", http_post, model)
        return Transcript(text=text, language_code=detected or language, engine="sarvam", translated=True, note=note_tr)
    code = "unknown" if language == "auto" else language
    text, detected = _sarvam_call(wav_bytes, code, "codemix", http_post, model)
    if language == "auto" and detected and detected not in FULLY_SUPPORTED:
        # Auto-detected a language we can't read: get an English version instead.
        text, _ = _sarvam_call(wav_bytes, detected, "translate", http_post, model)
        return Transcript(text=text, language_code=detected, engine="sarvam", translated=True, note=note_tr)
    return Transcript(text=text, language_code=detected or (None if code == "unknown" else code), engine="sarvam")


def transcribe_sarvam(wav_bytes: bytes, language: str = "auto", http_post=None) -> Transcript:
    global _sarvam_rejected
    if http_post is None:
        import requests            # installed with Streamlit
        http_post = requests.post
    try:
        try:
            return _transcribe_sarvam_once(wav_bytes, language, http_post)
        except SarvamError as exc:
            # 400/422: the request shape (newer model, keyterms) may not be allowed on
            # this account -> try once more with the older model and no keyterms.
            if exc.status in (400, 422) and not os.environ.get("LOKSATHI_STT_MODEL"):
                return _transcribe_sarvam_once(wav_bytes, language, http_post, model=FALLBACK_SARVAM_MODEL)
            raise
    except SarvamError as exc:
        if exc.status == 402:
            _sarvam_rejected = True
            return Transcript(engine="sarvam", error=(
                "Your Sarvam credits are used up. Add credits in the Sarvam dashboard; until then the free engine is used."))
        if exc.status in (401, 403):
            _sarvam_rejected = True
            return Transcript(engine="sarvam", error=(
                f"Sarvam rejected the API key ({exc}). Check that SARVAM_API_KEY is your real key from the "
                "Sarvam dashboard, with no quotes or spaces, and that your free credits haven't run out."))
        if exc.status == 429:
            return Transcript(engine="sarvam", error="Sarvam's rate limit was reached. Wait a minute and try again.")
        return Transcript(engine="sarvam", error=f"Sarvam voice service error ({exc}). Please try again or type instead.")
    except Exception as exc:          # network, bad JSON...
        return Transcript(engine="sarvam", error=f"Couldn't reach Sarvam ({type(exc).__name__}). Check your internet, or type instead.")


# ---------------------------------------------------------------- Google (free fallback)
def transcribe_google(wav_bytes: bytes, language: str = "en-IN", recognizer=None) -> Transcript:
    try:
        import speech_recognition as sr
    except ImportError:
        return Transcript(engine="google", error="Voice input needs the 'SpeechRecognition' package or a SARVAM_API_KEY.")
    note = ""
    if language == "auto":
        language = "en-IN"
        note = "The free engine can't detect the language, so English was assumed. Pick your language for better results."
    elif language not in FULLY_SUPPORTED:
        note = "The free engine can't translate, and LokSathi reads English, Hindi, Kannada, Telugu and Tamil. A Sarvam key adds translation."
    r = recognizer or sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
            audio = r.record(source)
        text = r.recognize_google(audio, language=language)
        return Transcript(text=text.strip(), language_code=language, engine="google", note=note)
    except sr.UnknownValueError:
        return Transcript(engine="google", error="I couldn't make out the words. Please speak a little slower, closer to the mic.")
    except sr.RequestError as exc:
        return Transcript(engine="google", error=f"The free voice service is unreachable ({exc}). Please type instead.")


# ---------------------------------------------------------------- entry point
def transcribe(wav_bytes: bytes, language: str = "auto", http_post=None, recognizer=None) -> Transcript:
    """Speech -> Transcript. `language` is a key of VOICE_LANGUAGES."""
    seconds = wav_seconds(wav_bytes)
    if seconds is not None and seconds > MAX_SECONDS:
        return Transcript(error=f"Please keep voice messages under {MAX_SECONDS} seconds (this one was {seconds:.0f}s).")
    if seconds is not None and seconds < 0.3:
        return Transcript(error="The recording was empty. Please try again.")
    if sarvam_available():
        result = transcribe_sarvam(wav_bytes, language, http_post)
        if not result.error or not google_available():
            return result
        # Sarvam failed: try the free engine so voice still works, and say why.
        fallback = transcribe_google(wav_bytes, language, recognizer)
        if fallback.error:
            fallback.error = result.error
            return fallback
        fallback.note = (result.error + " Used the free engine instead. " + fallback.note).strip()
        return fallback
    return transcribe_google(wav_bytes, language, recognizer)
