"""Words and choices for the tap-and-listen interface.

Built for people who cannot read long text: every question has big answer
buttons with a picture and a short label in the person's language, and the
app speaks questions and results aloud. Nothing here decides eligibility;
it only turns a tap into a profile value the engine already understands.

Translations (hi, kn, te, ta) were drafted for this project and should be
reviewed by native speakers before real use.
"""
from __future__ import annotations

import re

from . import i18n
from .engine import OCCUPATIONS, REQUIREMENT_KEYS
from .extractor import CATEGORIES, COURSE_LEVELS, NOT_STUDYING, STATES

LANGS = ["en", "hi", "kn", "te", "ta"]

# Language picker: native name first, so people recognise their own script.
LANGUAGE_BUTTONS = [
    ("en", "English"),
    ("hi", "हिन्दी"),
    ("kn", "ಕನ್ನಡ"),
    ("te", "తెలుగు"),
    ("ta", "தமிழ்"),
]

UI = {
    "choose_language": {"en": "Choose your language", "hi": "अपनी भाषा चुनें", "kn": "ನಿಮ್ಮ ಭಾಷೆ ಆಯ್ಕೆಮಾಡಿ",
                        "te": "మీ భాషను ఎంచుకోండి", "ta": "உங்கள் மொழியைத் தேர்ந்தெடுங்கள்"},
    "intro": {"en": "I will ask a few short questions. Tap an answer, or press the microphone and speak.",
              "hi": "मैं कुछ छोटे सवाल पूछूँगा। जवाब पर टैप करें, या माइक दबाकर बोलें।",
              "kn": "ನಾನು ಕೆಲವು ಚಿಕ್ಕ ಪ್ರಶ್ನೆಗಳನ್ನು ಕೇಳುತ್ತೇನೆ. ಉತ್ತರದ ಮೇಲೆ ಒತ್ತಿ, ಅಥವಾ ಮೈಕ್ ಒತ್ತಿ ಮಾತನಾಡಿ.",
              "te": "నేను కొన్ని చిన్న ప్రశ్నలు అడుగుతాను. సమాధానంపై నొక్కండి, లేదా మైక్ నొక్కి మాట్లాడండి.",
              "ta": "நான் சில சிறிய கேள்விகள் கேட்பேன். பதிலைத் தொடுங்கள், அல்லது மைக்கை அழுத்திப் பேசுங்கள்."},
    "speak": {"en": "Press and speak", "hi": "दबाकर बोलें", "kn": "ಒತ್ತಿ ಮಾತನಾಡಿ", "te": "నొక్కి మాట్లాడండి", "ta": "அழுத்திப் பேசுங்கள்"},
    "listening": {"en": "Listening...", "hi": "सुन रहा हूँ...", "kn": "ಕೇಳುತ್ತಿದ್ದೇನೆ...", "te": "వింటున్నాను...", "ta": "கேட்கிறேன்..."},
    "heard": {"en": "I heard:", "hi": "मैंने सुना:", "kn": "ನಾನು ಕೇಳಿದ್ದು:", "te": "నేను విన్నది:", "ta": "நான் கேட்டது:"},
    "correct": {"en": "Yes, that's right", "hi": "हाँ, सही है", "kn": "ಹೌದು, ಸರಿ", "te": "అవును, సరైనది", "ta": "ஆம், சரி"},
    "say_again": {"en": "Say again", "hi": "फिर से बोलें", "kn": "ಮತ್ತೆ ಹೇಳಿ", "te": "మళ్ళీ చెప్పండి", "ta": "மீண்டும் சொல்லுங்கள்"},
    "change_words": {"en": "Change the words", "hi": "शब्द बदलें", "kn": "ಪದಗಳನ್ನು ಬದಲಿಸಿ", "te": "పదాలు మార్చండి", "ta": "சொற்களை மாற்றுங்கள்"},
    "skip": {"en": "Skip", "hi": "छोड़ें", "kn": "ಬಿಟ್ಟುಬಿಡಿ", "te": "వదిలేయండి", "ta": "தவிர்"},
    "yes": {"en": "Yes", "hi": "हाँ", "kn": "ಹೌದು", "te": "అవును", "ta": "ஆம்"},
    "no": {"en": "No", "hi": "नहीं", "kn": "ಇಲ್ಲ", "te": "కాదు", "ta": "இல்லை"},
    "listen": {"en": "Listen", "hi": "सुनें", "kn": "ಕೇಳಿ", "te": "వినండి", "ta": "கேளுங்கள்"},
    "ok": {"en": "OK", "hi": "ठीक है", "kn": "ಸರಿ", "te": "సరే", "ta": "சரி"},
    "other_state": {"en": "Another state", "hi": "दूसरा राज्य", "kn": "ಬೇರೆ ರಾಜ್ಯ", "te": "వేరే రాష్ట్రం", "ta": "வேறு மாநிலம்"},
    "income_hint": {"en": "Family income in one year. Tap the closest amount, or type the exact amount.",
                    "hi": "एक साल की पारिवारिक आय। सबसे पास वाली रकम पर टैप करें, या सही रकम लिखें।",
                    "kn": "ಒಂದು ವರ್ಷದ ಕುಟುಂಬದ ಆದಾಯ. ಹತ್ತಿರದ ಮೊತ್ತವನ್ನು ಒತ್ತಿ, ಅಥವಾ ಸರಿಯಾದ ಮೊತ್ತ ಬರೆಯಿರಿ.",
                    "te": "ఒక సంవత్సరం కుటుంబ ఆదాయం. దగ్గరగా ఉన్న మొత్తాన్ని నొక్కండి, లేదా సరైన మొత్తం రాయండి.",
                    "ta": "ஒரு ஆண்டு குடும்ப வருமானம். அருகிலுள்ள தொகையைத் தொடுங்கள், அல்லது சரியான தொகையை எழுதுங்கள்."},
    "exact_amount": {"en": "Exact amount (₹ per year)", "hi": "सही रकम (₹ प्रति वर्ष)", "kn": "ಸರಿಯಾದ ಮೊತ್ತ (₹ ವರ್ಷಕ್ಕೆ)",
                     "te": "సరైన మొత్తం (₹ సంవత్సరానికి)", "ta": "சரியான தொகை (₹ ஆண்டுக்கு)"},
    "years": {"en": "years", "hi": "साल", "kn": "ವರ್ಷ", "te": "సంవత్సరాలు", "ta": "வயது"},
    "percent": {"en": "percent", "hi": "प्रतिशत", "kn": "ಶೇಕಡಾ", "te": "శాతం", "ta": "சதவீதம்"},
    "details_for_helper": {"en": "Full details (for a helper)", "hi": "पूरी जानकारी (मदद करने वाले के लिए)",
                           "kn": "ಪೂರ್ಣ ವಿವರಗಳು (ಸಹಾಯಕರಿಗೆ)", "te": "పూర్తి వివరాలు (సహాయకుడి కోసం)",
                           "ta": "முழு விவரங்கள் (உதவியாளருக்கு)"},
    "help_center": {"en": "Need help applying? Your nearest Common Service Centre (CSC) or government help centre can help you fill the form.",
                    "hi": "आवेदन में मदद चाहिए? अपने पास के जन सेवा केंद्र (CSC) या सरकारी सहायता केंद्र पर जाएँ, वे फ़ॉर्म भरने में मदद कर सकते हैं।",
                    "kn": "ಅರ್ಜಿ ಸಲ್ಲಿಸಲು ಸಹಾಯ ಬೇಕೇ? ಹತ್ತಿರದ ಸಾಮಾನ್ಯ ಸೇವಾ ಕೇಂದ್ರ (CSC) ಅಥವಾ ಸರ್ಕಾರಿ ಸಹಾಯ ಕೇಂದ್ರ ಫಾರ್ಮ್ ತುಂಬಲು ಸಹಾಯ ಮಾಡಬಹುದು.",
                    "te": "దరఖాస్తుకు సహాయం కావాలా? దగ్గరలోని కామన్ సర్వీస్ సెంటర్ (CSC) లేదా ప్రభుత్వ సహాయ కేంద్రం ఫారం నింపడంలో సహాయం చేయగలదు.",
                    "ta": "விண்ணப்பிக்க உதவி வேண்டுமா? அருகிலுள்ள பொது சேவை மையம் (CSC) அல்லது அரசு உதவி மையம் படிவத்தை நிரப்ப உதவும்."},
    "start_over": {"en": "Start again", "hi": "फिर से शुरू करें", "kn": "ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಿ", "te": "మళ్ళీ ప్రారంభించండి", "ta": "மீண்டும் தொடங்குங்கள்"},
    "bigger_text": {"en": "Bigger text", "hi": "बड़े अक्षर", "kn": "ದೊಡ್ಡ ಅಕ್ಷರಗಳು", "te": "పెద్ద అక్షరాలు", "ta": "பெரிய எழுத்துகள்"},
    "type_here": {"en": "Or type here", "hi": "या यहाँ लिखें", "kn": "ಅಥವಾ ಇಲ್ಲಿ ಬರೆಯಿರಿ", "te": "లేదా ఇక్కడ రాయండి", "ta": "அல்லது இங்கே எழுதுங்கள்"},
    "not_official": {"en": "Not an official government service. Please confirm on the official portal before applying.",
                     "hi": "यह सरकारी सेवा नहीं है। आवेदन से पहले आधिकारिक पोर्टल पर पुष्टि करें।",
                     "kn": "ಇದು ಅಧಿಕೃತ ಸರ್ಕಾರಿ ಸೇವೆಯಲ್ಲ. ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮೊದಲು ಅಧಿಕೃತ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ.",
                     "te": "ఇది అధికారిక ప్రభుత్వ సేవ కాదు. దరఖాస్తు చేసే ముందు అధికారిక పోర్టల్‌లో నిర్ధారించుకోండి.",
                     "ta": "இது அதிகாரப்பூர்வ அரசு சேவை அல்ல. விண்ணப்பிக்கும் முன் அதிகாரப்பூர்வ இணையதளத்தில் உறுதிப்படுத்துங்கள்."},
    "voice_off": {"en": "Voice is not working right now. Please tap the answers or type.",
                  "hi": "आवाज़ अभी काम नहीं कर रही। कृपया जवाब पर टैप करें या लिखें।",
                  "kn": "ಧ್ವನಿ ಈಗ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ. ದಯವಿಟ್ಟು ಉತ್ತರಗಳನ್ನು ಒತ್ತಿ ಅಥವಾ ಬರೆಯಿರಿ.",
                  "te": "వాయిస్ ఇప్పుడు పనిచేయడం లేదు. దయచేసి సమాధానాలపై నొక్కండి లేదా రాయండి.",
                  "ta": "குரல் இப்போது வேலை செய்யவில்லை. பதில்களைத் தொடுங்கள் அல்லது எழுதுங்கள்."},
    "card_spoken": {"en": "{name}. {status}.", "hi": "{name}। {status}।", "kn": "{name}. {status}.",
                    "te": "{name}. {status}.", "ta": "{name}. {status}."},
}

CATEGORY_LABELS = {
    "General": {"en": "General", "hi": "सामान्य", "kn": "ಸಾಮಾನ್ಯ", "te": "జనరల్", "ta": "பொது"},
    "OBC": {"en": "OBC (Backward class)", "hi": "ओबीसी (पिछड़ा वर्ग)", "kn": "ಒಬಿಸಿ (ಹಿಂದುಳಿದ ವರ್ಗ)",
            "te": "బీసీ (వెనుకబడిన తరగతి)", "ta": "பிற்படுத்தப்பட்டோர் (OBC)"},
    "SC": {"en": "SC (Scheduled Caste)", "hi": "अनुसूचित जाति (SC)", "kn": "ಪರಿಶಿಷ್ಟ ಜಾತಿ (SC)",
           "te": "షెడ్యూల్డ్ కులం (SC)", "ta": "பட்டியல் சாதி (SC)"},
    "ST": {"en": "ST (Scheduled Tribe)", "hi": "अनुसूचित जनजाति (ST)", "kn": "ಪರಿಶಿಷ್ಟ ಪಂಗಡ (ST)",
           "te": "షెడ్యూల్డ్ తెగ (ST)", "ta": "பழங்குடியினர் (ST)"},
    "EWS": {"en": "EWS (Economically weaker)", "hi": "आर्थिक रूप से कमज़ोर (EWS)", "kn": "ಆರ್ಥಿಕವಾಗಿ ದುರ್ಬಲ (EWS)",
            "te": "ఆర్థికంగా బలహీన వర్గం (EWS)", "ta": "பொருளாதாரத்தில் நலிந்தோர் (EWS)"},
    "Minority": {"en": "Minority", "hi": "अल्पसंख्यक", "kn": "ಅಲ್ಪಸಂಖ್ಯಾತ", "te": "మైనారిటీ", "ta": "சிறுபான்மையினர்"},
}

COURSE_LABELS = {
    "School": {"en": "School", "hi": "स्कूल", "kn": "ಶಾಲೆ", "te": "పాఠశాల", "ta": "பள்ளி"},
    "Diploma": {"en": "Diploma", "hi": "डिप्लोमा", "kn": "ಡಿಪ್ಲೊಮಾ", "te": "డిప్లొమా", "ta": "டிப்ளமோ"},
    "UG": {"en": "Degree (UG)", "hi": "स्नातक (UG)", "kn": "ಪದವಿ (UG)", "te": "డిగ్రీ (UG)", "ta": "இளநிலை பட்டம் (UG)"},
    "PG": {"en": "Post-graduate (PG)", "hi": "स्नातकोत्तर (PG)", "kn": "ಸ್ನಾತಕೋತ್ತರ (PG)", "te": "పీజీ (PG)", "ta": "முதுநிலை பட்டம் (PG)"},
    "PhD": {"en": "PhD", "hi": "पीएचडी (PhD)", "kn": "ಪಿಎಚ್‌ಡಿ (PhD)", "te": "పీహెచ్‌డీ (PhD)", "ta": "முனைவர் (PhD)"},
}

ICONS = {
    "Student": "🎓", "Farmer": "🌾", "Unorganised worker": "🧱", "Salaried": "💼", "Self-employed": "🏪",
    "Homemaker": "🏠", "Unemployed": "🔎", "Retired": "🧓",
    "School": "🏫", "Diploma": "🛠️", "UG": "🎓", "PG": "📘", "PhD": "🔬", NOT_STUDYING: "🚫",
    "Female": "👩", "Male": "👨", True: "✅", False: "❌",
}

# Income chips: exact rupee amounts (per year). The person taps the closest one
# or types the exact figure; near a scheme's limit, the exact figure matters.
INCOME_CHIPS = [50_000, 100_000, 150_000, 200_000, 250_000, 300_000, 400_000,
                500_000, 600_000, 800_000, 1_000_000, 1_500_000]

# States shown as big buttons first, by language; every other state is in a list.
STATE_SUGGESTIONS = {
    "en": ["Karnataka", "Tamil Nadu", "Telangana", "Andhra Pradesh", "Maharashtra", "Uttar Pradesh"],
    "hi": ["Uttar Pradesh", "Bihar", "Madhya Pradesh", "Rajasthan", "Delhi", "Karnataka"],
    "kn": ["Karnataka", "Maharashtra", "Andhra Pradesh", "Telangana", "Tamil Nadu", "Kerala"],
    "te": ["Telangana", "Andhra Pradesh", "Karnataka", "Tamil Nadu", "Maharashtra", "Odisha"],
    "ta": ["Tamil Nadu", "Puducherry", "Karnataka", "Kerala", "Andhra Pradesh", "Telangana"],
}
ALL_STATES = sorted(STATES)

YES_NO_FIELDS = set(REQUIREMENT_KEYS) | {"disability"}
NUMBER_FIELDS = {"age": (1, 120, 30), "marks_percent": (0, 100, 60)}


def ui(key: str, lang: str, **params) -> str:
    entry = UI[key]
    text = entry.get(lang) or entry["en"]
    return text.format(**params) if params else text


# Full display names where the extractor only keeps a word stem for matching
# (Tamil adds endings to place names, so the extractor matches "தமிழ்நா...").
STATE_DISPLAY = {
    "ta": {"Tamil Nadu": "தமிழ்நாடு", "Karnataka": "கர்நாடகா", "Kerala": "கேரளா", "Telangana": "தெலங்கானா",
           "Andhra Pradesh": "ஆந்திரப் பிரதேசம்", "Maharashtra": "மகாராஷ்டிரா"},
}

LAKH_WORD = {"en": "lakh", "hi": "लाख", "kn": "ಲಕ್ಷ", "te": "లక్షలు", "ta": "லட்சம்"}


def income_label(amount: int, lang: str) -> str:
    """₹2.5 lakh / ₹2.5 लाख, the way people say amounts; under a lakh as ₹50,000."""
    if amount < 100_000:
        return f"₹{amount:,}"
    lakhs = amount / 100_000
    num = f"{lakhs:g}"
    return f"₹{num} {LAKH_WORD.get(lang, 'lakh')}"


def state_label(state: str, lang: str) -> str:
    """State name in the person's script when we know it (taken from the
    extractor's own alias list), with the English name for a helper."""
    if state in STATE_DISPLAY.get(lang, {}):
        return f"{STATE_DISPLAY[lang][state]} · {state}"
    if lang != "en":
        lo, hi = i18n.SCRIPTS[lang]
        for alias in STATES[state][1]:
            if alias and all(lo <= ord(c) <= hi or not c.isalpha() for c in alias):
                return f"{alias} · {state}"
    return state


def option_label(field_name: str, value, lang: str) -> str:
    """Button text: picture + short label in the person's language."""
    icon = ICONS.get(value, "")
    if field_name == "category":
        text = CATEGORY_LABELS[value].get(lang, value)
    elif field_name == "course_level" and value in COURSE_LABELS:
        text = COURSE_LABELS[value].get(lang, value)
    elif field_name == "state":
        text = state_label(value, lang)
    elif field_name == "family_income":
        text = income_label(value, lang)
    elif isinstance(value, bool):
        text = ui("yes" if value else "no", lang)
    else:
        text = i18n.value_label(value, lang)
        text = text[:1].upper() + text[1:]
    return f"{icon} {text}".strip()


def choices_for(field_name: str, lang: str) -> list:
    """The values to show as buttons for a question (may be empty for number fields)."""
    if field_name == "occupation":
        return list(OCCUPATIONS)
    if field_name == "category":
        return list(CATEGORIES)
    if field_name == "course_level":
        return list(COURSE_LEVELS) + [NOT_STUDYING]
    if field_name == "gender":
        return ["Female", "Male"]
    if field_name in YES_NO_FIELDS:
        return [True, False]
    if field_name == "state":
        return STATE_SUGGESTIONS.get(lang, STATE_SUGGESTIONS["en"])
    if field_name == "family_income":
        return list(INCOME_CHIPS)
    return []


def for_speaking(text: str) -> str:
    """Text to read aloud: no markdown, no bracketed typing hints like "(reply 'skip')"."""
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"[*_#`>\[\]]", "", text)
    return re.sub(r"\s+", " ", text).strip()
