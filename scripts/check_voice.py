"""Check that voice input is set up correctly.

Usage:  python scripts/check_voice.py

Sends one second of silence to Sarvam to test the API key (costs almost
nothing) and checks whether the free fallback engine is installed.
"""
from __future__ import annotations

import io
import os
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import speech  # noqa: E402


def silent_wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def main() -> int:
    print(f"Free fallback engine (SpeechRecognition) installed: {'yes' if speech.google_available() else 'NO'}")
    status = speech.sarvam_key_status()
    raw = os.environ.get("SARVAM_API_KEY", "").strip()
    if status == "missing":
        print("SARVAM_API_KEY: not set. Voice will use the free engine.")
        return 0
    if status == "placeholder":
        print(f"PROBLEM: SARVAM_API_KEY is set to '{raw[:30]}', which is placeholder text, not a real key.")
        print("Copy your real key from the Sarvam dashboard and set it again.")
        return 1
    key = speech.sarvam_key()
    print(f"SARVAM_API_KEY: found ({key[:4]}...{key[-4:]}, {len(key)} characters)")
    result = speech.transcribe_sarvam(silent_wav(), "en-IN")
    if result.error:
        print("PROBLEM:", result.error)
        return 1
    print("OK: Sarvam accepted the key. Voice input will use Sarvam.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
