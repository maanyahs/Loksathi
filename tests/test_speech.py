"""Voice input tests. No network: Sarvam's HTTP call and Google's recogniser are faked."""
import io
import json
import sys
import types
import wave

import pytest

from src import speech


def make_wav(seconds=2.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakePost:
    """Records every request; replies from a queue of (status, body)."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, headers, files, data, timeout):
        self.calls.append({"url": url, "headers": headers, "data": dict(data), "files": files})
        return FakeResponse(*self.replies.pop(0))


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(speech, "_sarvam_rejected", False)


@pytest.fixture
def sarvam(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_123abc")
    monkeypatch.delenv("LOKSATHI_STT_MODEL", raising=False)
    monkeypatch.setitem(sys.modules, "speech_recognition", None)   # no free fallback unless a test adds it


# --- Sarvam --------------------------------------------------------------------------
def test_sarvam_auto_detect_supported_language(sarvam):
    post = FakePost((200, {"transcript": "నేను రైతు", "language_code": "te-IN"}))
    t = speech.transcribe(make_wav(), "auto", http_post=post)
    assert (t.text, t.language_code, t.translated, t.error) == ("నేను రైతు", "te-IN", False, "")
    call = post.calls[0]
    assert call["url"] == speech.SARVAM_URL
    assert call["headers"] == {"api-subscription-key": "sk_test_123abc"}
    assert call["data"]["language_code"] == "unknown"          # auto-detect
    assert call["data"]["mode"] == "codemix"                   # keeps "B.Tech", "OBC" in Latin script
    assert call["data"]["model"] == "saaras:v4"
    assert "OBC" in json.loads(call["data"]["keyterms"])       # bias towards scheme words


def test_sarvam_auto_detect_unsupported_language_is_translated(sarvam):
    post = FakePost((200, {"transcript": "ഞാൻ ഒരു കർഷകനാണ്", "language_code": "ml-IN"}),
                    (200, {"transcript": "I am a farmer", "language_code": "ml-IN"}))
    t = speech.transcribe(make_wav(), "auto", http_post=post)
    assert t.text == "I am a farmer" and t.translated and t.language_code == "ml-IN"
    assert [c["data"]["mode"] for c in post.calls] == ["codemix", "translate"]


def test_sarvam_chosen_unsupported_language_goes_straight_to_translate(sarvam):
    post = FakePost((200, {"transcript": "I am a student", "language_code": "mr-IN"}))
    t = speech.transcribe(make_wav(), "mr-IN", http_post=post)
    assert t.translated and len(post.calls) == 1 and post.calls[0]["data"]["mode"] == "translate"


def test_sarvam_chosen_supported_language_is_passed_through(sarvam):
    post = FakePost((200, {"transcript": "ನಾನು ರೈತ", "language_code": "kn-IN"}))
    speech.transcribe(make_wav(), "kn-IN", http_post=post)
    assert post.calls[0]["data"]["language_code"] == "kn-IN"


def test_sarvam_rejected_key_explains_what_to_check(sarvam):
    t = speech.transcribe(make_wav(), "auto", http_post=FakePost((403, {"error": {"message": "Invalid API key"}})))
    assert t.text == "" and "403" in t.error and "Invalid API key" in t.error and "SARVAM_API_KEY" in t.error
    assert speech.sarvam_key_status() == "rejected"          # stop calling Sarvam with a bad key
    assert not speech.sarvam_available()


def test_rejected_key_falls_back_to_free_engine(sarvam, fake_sr):
    t = speech.transcribe(make_wav(), "kn-IN", http_post=FakePost((403, {})))
    assert t.engine == "google" and t.text == "I am a farmer" and not t.error
    assert "rejected" in t.note and fake_sr.Recognizer.last_language == "kn-IN"


def test_400_retries_once_with_older_model(sarvam):
    post = FakePost((400, {"error": {"message": "keyterms not allowed"}}),
                    (200, {"transcript": "ನಾನು ರೈತ", "language_code": "kn-IN"}))
    t = speech.transcribe(make_wav(), "kn-IN", http_post=post)
    assert t.text == "ನಾನು ರೈತ"
    assert post.calls[1]["data"]["model"] == speech.FALLBACK_SARVAM_MODEL and "keyterms" not in post.calls[1]["data"]


def test_rate_limit_message(sarvam):
    assert "rate limit" in speech.transcribe(make_wav(), "auto", http_post=FakePost((429, {}))).error


@pytest.mark.parametrize("value,status", [
    ("", "missing"), ("paste-your-key-here", "placeholder"), ("your-key", "placeholder"),
    ("<your key>", "placeholder"), ("sk_live_abc123", "ok"), ('"sk_live_abc123"', "ok"),
])
def test_key_status(monkeypatch, value, status):
    monkeypatch.setenv("SARVAM_API_KEY", value)
    assert speech.sarvam_key_status() == status


def test_quotes_and_spaces_around_key_are_removed(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", '  "sk_live_abc123"  ')
    assert speech.sarvam_key() == "sk_live_abc123"


def test_keyterms_only_sent_to_models_that_support_them(sarvam, monkeypatch):
    monkeypatch.setenv("LOKSATHI_STT_MODEL", "saaras:v3")
    post = FakePost((200, {"transcript": "hi", "language_code": "en-IN"}))
    speech.transcribe(make_wav(), "auto", http_post=post)
    assert "keyterms" not in post.calls[0]["data"]


def test_keyterms_within_api_limits():
    assert len(speech.KEYTERMS) <= 50 and all(len(k) <= 64 for k in speech.KEYTERMS)


# --- recording checks -------------------------------------------------------------------
def test_too_long_or_empty_recordings_are_rejected(sarvam):
    post = FakePost()
    assert "30 seconds" in speech.transcribe(make_wav(31), "auto", http_post=post).error
    assert "empty" in speech.transcribe(make_wav(0.1), "auto", http_post=post).error
    assert post.calls == []                                     # nothing sent to the service


# --- Google fallback (fake module) ------------------------------------------------------
@pytest.fixture
def fake_sr(monkeypatch):
    mod = types.ModuleType("speech_recognition")

    class UnknownValueError(Exception):
        pass

    class RequestError(Exception):
        pass

    class AudioFile:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Recognizer:
        reply = "I am a farmer"
        last_language = None

        def record(self, source):
            return b"audio"

        def recognize_google(self, audio, language):
            Recognizer.last_language = language
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply

    mod.UnknownValueError, mod.RequestError = UnknownValueError, RequestError
    mod.AudioFile, mod.Recognizer = AudioFile, Recognizer
    monkeypatch.setitem(sys.modules, "speech_recognition", mod)
    return mod


@pytest.fixture
def no_sarvam(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)


def test_google_fallback_uses_chosen_language(no_sarvam, fake_sr):
    t = speech.transcribe(make_wav(), "ta-IN")
    assert t.engine == "google" and t.text == "I am a farmer" and fake_sr.Recognizer.last_language == "ta-IN"


def test_google_fallback_auto_assumes_english_and_says_so(no_sarvam, fake_sr):
    t = speech.transcribe(make_wav(), "auto")
    assert fake_sr.Recognizer.last_language == "en-IN" and "detect" in t.note


def test_google_unclear_speech_gives_friendly_error(no_sarvam, fake_sr):
    fake_sr.Recognizer.reply = fake_sr.UnknownValueError()
    t = speech.transcribe(make_wav(), "hi-IN")
    assert t.error and t.text == ""


def test_no_engine_installed(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setitem(sys.modules, "speech_recognition", None)   # import fails
    t = speech.transcribe(make_wav(), "en-IN")
    assert "SpeechRecognition" in t.error


# --- end to end: voice text goes through the normal pipeline ------------------------------
def test_transcript_flows_into_conversation(sarvam):
    from src.conversation import ConversationState, process
    post = FakePost((200, {"transcript": "నేను తెలంగాణ రైతు, వయస్సు 45, బీసీ, ఆదాయం 1 లక్ష", "language_code": "te-IN"}))
    t = speech.transcribe(make_wav(), "auto", http_post=post)
    s = ConversationState()
    assert process(s, t.text).kind == "ready"
    assert s.lang == "te" and s.profile["occupation"] == "Farmer" and s.profile["state"] == "Telangana"


def test_credits_used_up_is_explained_and_stops_further_calls(sarvam):
    t = speech.transcribe(make_wav(), "auto", http_post=FakePost((402, {"error": {"code": "insufficient_credits"}})))
    assert "credits" in t.error.lower()
    assert speech.sarvam_key_status() == "rejected" and not speech.sarvam_available()


def test_placeholder_key_never_reaches_sarvam(monkeypatch, fake_sr):
    monkeypatch.setenv("SARVAM_API_KEY", "paste-your-key-here")
    post = FakePost()
    t = speech.transcribe(make_wav(), "kn-IN", http_post=post)
    assert post.calls == [] and t.engine == "google"          # free engine used instead


def test_check_voice_script_flags_placeholder(monkeypatch, capsys):
    from scripts.check_voice import main
    monkeypatch.setenv("SARVAM_API_KEY", "paste-your-key-here")
    assert main() == 1
    assert "placeholder" in capsys.readouterr().out
