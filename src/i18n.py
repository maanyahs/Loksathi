"""Language detection and fixed text templates for English, Hindi and Kannada.

Why templates and not machine translation?  Every sentence LokSathi shows is
built from these fixed strings plus values from the engine. That keeps the
"no new facts" guarantee in every language: nothing is generated freely.

NOTE: the Hindi and Kannada strings should be reviewed by a native speaker
before real use (see README > Limitations).
"""
from __future__ import annotations

LANGS = ("en", "hi", "kn", "te", "ta")
LANG_NAMES = {"en": "English", "hi": "Hindi", "kn": "Kannada", "te": "Telugu", "ta": "Tamil"}

# The English notice is ALWAYS shown, alongside a translation for hi/kn.
NOTICE_EN = "Please confirm on the official portal before applying."
NOTICE = {
    "en": NOTICE_EN,
    "hi": "आवेदन करने से पहले कृपया आधिकारिक पोर्टल पर पुष्टि करें।",
    "kn": "ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮೊದಲು ದಯವಿಟ್ಟು ಅಧಿಕೃತ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ.",
}

# Unicode block of each Indian script we reply in.
SCRIPTS = {
    "hi": (0x0900, 0x097F),   # Devanagari
    "kn": (0x0C80, 0x0CFF),   # Kannada
    "te": (0x0C00, 0x0C7F),   # Telugu
    "ta": (0x0B80, 0x0BFF),   # Tamil
}


def detect_language(text: str, default: str = "en") -> str:
    """Detect language from the script used (works offline, no dependencies).

    Counts letters per script. If at least 30% of the letters are in Indian
    scripts, the most common Indian script wins. Text with no letters at all
    (e.g. "21") keeps the previous language (`default`).
    Limitation: Hindi or Tamil typed in Roman letters is detected as English.
    """
    counts = {lang: 0 for lang in SCRIPTS}
    latin = 0
    for ch in text:
        cp = ord(ch)
        for lang, (lo, hi) in SCRIPTS.items():
            if lo <= cp <= hi:
                counts[lang] += 1
                break
        else:
            if ch.isascii() and ch.isalpha():
                latin += 1
    indic = sum(counts.values())
    if indic + latin == 0:
        return default
    if indic / (indic + latin) >= 0.3:
        return max(counts, key=counts.get)
    return "en"


def format_inr(amount) -> str:
    """Format rupees with Indian digit grouping: 300000 -> 'Rs 3,00,000'."""
    n = int(round(amount))
    digits = str(abs(n))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    return ("-" if n < 0 else "") + "Rs " + digits


def _num(x) -> str:
    """75.0 -> '75', 72.5 -> '72.5'."""
    return str(int(x)) if float(x).is_integer() else str(x)


# ---------------------------------------------------------------- UI strings
STRINGS = {
    "status_likely": {"en": "Likely eligible", "hi": "संभवतः पात्र", "kn": "ಬಹುಶಃ ಅರ್ಹ"},
    "status_not": {"en": "Not eligible", "hi": "पात्र नहीं", "kn": "ಅರ್ಹರಲ್ಲ"},
    "status_more": {"en": "Need more info", "hi": "और जानकारी चाहिए", "kn": "ಹೆಚ್ಚಿನ ಮಾಹಿತಿ ಬೇಕು"},
    "label_provider": {"en": "Provider", "hi": "प्रदाता", "kn": "ನೀಡುವವರು"},
    "label_benefit": {"en": "Benefit", "hi": "लाभ", "kn": "ಪ್ರಯೋಜನ"},
    "label_why": {"en": "Why", "hi": "कारण", "kn": "ಕಾರಣಗಳು"},
    "label_notes": {"en": "Other conditions to check", "hi": "जाँचने योग्य अन्य शर्तें", "kn": "ಪರಿಶೀಲಿಸಬೇಕಾದ ಇತರ ಷರತ್ತುಗಳು"},
    "label_documents": {"en": "Documents needed", "hi": "आवश्यक दस्तावेज़", "kn": "ಅಗತ್ಯ ದಾಖಲೆಗಳು"},
    "label_deadline": {"en": "Deadline", "hi": "अंतिम तिथि", "kn": "ಕೊನೆಯ ದಿನಾಂಕ"},
    "label_apply": {"en": "Apply at", "hi": "आवेदन यहाँ करें", "kn": "ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಸ್ಥಳ"},
    "label_source": {"en": "Official source", "hi": "आधिकारिक स्रोत", "kn": "ಅಧಿಕೃತ ಮೂಲ"},
    "label_last_verified": {"en": "Last verified", "hi": "अंतिम सत्यापन", "kn": "ಕೊನೆಯ ಪರಿಶೀಲನೆ"},
    "label_missing": {"en": "Still need to know", "hi": "अभी यह जानना बाकी है", "kn": "ಇನ್ನೂ ತಿಳಿಯಬೇಕಾದದ್ದು"},
    "profile_heading": {"en": "Based on what you told me", "hi": "आपकी दी गई जानकारी के आधार पर", "kn": "ನೀವು ನೀಡಿದ ಮಾಹಿತಿಯ ಆಧಾರದಲ್ಲಿ"},
    "section_likely": {"en": "Schemes you are likely eligible for ({n})", "hi": "योजनाएँ जिनके लिए आप संभवतः पात्र हैं ({n})", "kn": "ನೀವು ಬಹುಶಃ ಅರ್ಹರಾಗಿರುವ ಯೋಜನೆಗಳು ({n})"},
    "section_more": {"en": "Schemes that need more information ({n})", "hi": "योजनाएँ जिनके लिए और जानकारी चाहिए ({n})", "kn": "ಹೆಚ್ಚಿನ ಮಾಹಿತಿ ಬೇಕಾದ ಯೋಜನೆಗಳು ({n})"},
    "section_not": {"en": "Schemes you do not appear to qualify for ({n})", "hi": "योजनाएँ जिनके लिए आप पात्र नहीं लगते ({n})", "kn": "ನೀವು ಅರ್ಹರಲ್ಲವೆಂದು ತೋರುವ ಯೋಜನೆಗಳು ({n})"},
    "no_match": {
        "en": "I could not find any scheme in my dataset that you are likely eligible for. My dataset is small and does not cover every scheme, so please also check the official national and state government portals.",
        "hi": "मेरे डेटा में मुझे ऐसी कोई योजना नहीं मिली जिसके लिए आप संभवतः पात्र हों। मेरा डेटा छोटा है और इसमें हर योजना नहीं है, इसलिए कृपया आधिकारिक राष्ट्रीय और राज्य सरकारी पोर्टल भी देखें।",
        "kn": "ನನ್ನ ಮಾಹಿತಿಯಲ್ಲಿ ನೀವು ಬಹುಶಃ ಅರ್ಹರಾಗಿರುವ ಯಾವುದೇ ಯೋಜನೆ ಸಿಗಲಿಲ್ಲ. ನನ್ನ ಮಾಹಿತಿ ಚಿಕ್ಕದು ಮತ್ತು ಎಲ್ಲಾ ಯೋಜನೆಗಳನ್ನು ಒಳಗೊಂಡಿಲ್ಲ, ಆದ್ದರಿಂದ ದಯವಿಟ್ಟು ಅಧಿಕೃತ ರಾಷ್ಟ್ರೀಯ ಮತ್ತು ರಾಜ್ಯ ಸರ್ಕಾರಿ ಪೋರ್ಟಲ್‌ಗಳನ್ನೂ ನೋಡಿ.",
    },
    "followup_intro": {"en": "To check more schemes for you:", "hi": "आपके लिए और योजनाएँ जाँचने के लिए:", "kn": "ನಿಮಗಾಗಿ ಇನ್ನಷ್ಟು ಯೋಜನೆಗಳನ್ನು ಪರಿಶೀಲಿಸಲು:"},
    "fresh_start": {
        "en": "(This looks like a new introduction, so I have started a fresh profile and cleared your earlier answers.)",
        "hi": "(यह एक नया परिचय लगता है, इसलिए मैंने आपके पिछले उत्तर हटाकर नई प्रोफ़ाइल शुरू की है।)",
        "kn": "(ಇದು ಹೊಸ ಪರಿಚಯದಂತೆ ತೋರುತ್ತದೆ, ಆದ್ದರಿಂದ ನಿಮ್ಮ ಹಿಂದಿನ ಉತ್ತರಗಳನ್ನು ಅಳಿಸಿ ಹೊಸ ಪ್ರೊಫೈಲ್ ಪ್ರಾರಂಭಿಸಿದ್ದೇನೆ.)",
    },
    "portals_heading": {"en": "Official portals", "hi": "आधिकारिक पोर्टल", "kn": "ಅಧಿಕೃತ ಪೋರ್ಟಲ್‌ಗಳು"},
    "no_data": {
        "en": "No verified schemes are loaded yet, so I cannot make any recommendations.",
        "hi": "अभी कोई सत्यापित योजना लोड नहीं है, इसलिए मैं कोई सुझाव नहीं दे सकता।",
        "kn": "ಇನ್ನೂ ಯಾವುದೇ ಪರಿಶೀಲಿತ ಯೋಜನೆ ಲೋಡ್ ಆಗಿಲ್ಲ, ಆದ್ದರಿಂದ ನಾನು ಯಾವುದೇ ಶಿಫಾರಸು ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ.",
    },
    "didnt_understand": {"en": "Sorry, I could not understand that.", "hi": "क्षमा करें, मैं यह समझ नहीं पाया।", "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಅದು ಅರ್ಥವಾಗಲಿಲ್ಲ."},
    "skip_hint": {"en": "(Reply 'skip' if you would rather not say.)", "hi": "(अगर आप नहीं बताना चाहते, तो 'skip' लिखें।)", "kn": "(ಹೇಳಲು ಇಷ್ಟವಿಲ್ಲದಿದ್ದರೆ 'skip' ಎಂದು ಬರೆಯಿರಿ.)"},
    "unverified_badge": {"en": "UNVERIFIED RECORD (dev mode)", "hi": "UNVERIFIED RECORD (dev mode)", "kn": "UNVERIFIED RECORD (dev mode)"},
    "example_badge": {"en": "EXAMPLE DATA - NOT REAL", "hi": "EXAMPLE DATA - NOT REAL", "kn": "EXAMPLE DATA - NOT REAL"},
    "speech_likely": {"en": "You are likely eligible for {n} scheme(s): {names}.", "hi": "आप {n} योजना(ओं) के लिए संभवतः पात्र हैं: {names}।", "kn": "ನೀವು {n} ಯೋಜನೆ(ಗಳಿಗೆ) ಬಹುಶಃ ಅರ್ಹರು: {names}."},
    "speech_none": {"en": "I did not find a scheme you are likely eligible for.", "hi": "मुझे ऐसी कोई योजना नहीं मिली जिसके लिए आप संभवतः पात्र हों।", "kn": "ನೀವು ಬಹುಶಃ ಅರ್ಹರಾಗಿರುವ ಯೋಜನೆ ಸಿಗಲಿಲ್ಲ."},
}

QUESTIONS = {
    "state": {"en": "Which state or union territory do you live in?", "hi": "आप किस राज्य या केंद्र शासित प्रदेश में रहते हैं?", "kn": "ನೀವು ಯಾವ ರಾಜ್ಯ ಅಥವಾ ಕೇಂದ್ರಾಡಳಿತ ಪ್ರದೇಶದಲ್ಲಿ ವಾಸಿಸುತ್ತೀರಿ?"},
    "category": {"en": "Which category do you belong to: General, OBC, SC, ST, EWS or Minority?", "hi": "आप किस श्रेणी से हैं: General, OBC, SC, ST, EWS या Minority?", "kn": "ನೀವು ಯಾವ ವರ್ಗಕ್ಕೆ ಸೇರಿದವರು: General, OBC, SC, ST, EWS ಅಥವಾ Minority?"},
    "family_income": {"en": "What is your family's total income per year? (for example: 2.5 lakh)", "hi": "आपके परिवार की कुल वार्षिक आय कितनी है? (जैसे: 2.5 लाख)", "kn": "ನಿಮ್ಮ ಕುಟುಂಬದ ಒಟ್ಟು ವಾರ್ಷಿಕ ಆದಾಯ ಎಷ್ಟು? (ಉದಾ: 2.5 ಲಕ್ಷ)"},
    "course_level": {"en": "What are you studying now: School, Diploma, UG, PG or PhD? (If you are not studying, say 'not studying'.)", "hi": "आप अभी क्या पढ़ रहे हैं: स्कूल, डिप्लोमा, UG, PG या PhD? (अगर आप पढ़ाई नहीं कर रहे, तो 'पढ़ाई नहीं' लिखें।)", "kn": "ನೀವು ಈಗ ಏನು ಓದುತ್ತಿದ್ದೀರಿ: ಶಾಲೆ, ಡಿಪ್ಲೊಮಾ, UG, PG ಅಥವಾ PhD? (ಓದುತ್ತಿಲ್ಲದಿದ್ದರೆ 'ಓದುತ್ತಿಲ್ಲ' ಎಂದು ಬರೆಯಿರಿ.)"},
    "age": {"en": "How old are you?", "hi": "आपकी उम्र कितनी है?", "kn": "ನಿಮ್ಮ ವಯಸ್ಸು ಎಷ್ಟು?"},
}

FIELD_LABELS = {
    "state": {"en": "state", "hi": "राज्य", "kn": "ರಾಜ್ಯ"},
    "category": {"en": "category", "hi": "श्रेणी", "kn": "ವರ್ಗ"},
    "family_income": {"en": "family income", "hi": "पारिवारिक आय", "kn": "ಕುಟುಂಬದ ಆದಾಯ"},
    "course_level": {"en": "course level", "hi": "पाठ्यक्रम स्तर", "kn": "ಕೋರ್ಸ್ ಮಟ್ಟ"},
    "age": {"en": "age", "hi": "आयु", "kn": "ವಯಸ್ಸು"},
    "gender": {"en": "gender", "hi": "लिंग", "kn": "ಲಿಂಗ"},
    "marks_percent": {"en": "previous marks %", "hi": "पिछले अंक %", "kn": "ಹಿಂದಿನ ಅಂಕಗಳು %"},
    "disability": {"en": "disability status", "hi": "दिव्यांगता की स्थिति", "kn": "ಅಂಗವೈಕಲ್ಯ ಸ್ಥಿತಿ"},
    "occupation": {"en": "occupation", "hi": "व्यवसाय", "kn": "ಉದ್ಯೋಗ"},
}

# Values that get translated for display. Category codes (OBC, SC...) and
# state names are kept as-is.
VALUE_LABELS = {
    "Female": {"en": "female", "hi": "महिला", "kn": "ಮಹಿಳಾ"},
    "Male": {"en": "male", "hi": "पुरुष", "kn": "ಪುರುಷ"},
    "Not studying": {"en": "not studying", "hi": "पढ़ाई नहीं कर रहे", "kn": "ಓದುತ್ತಿಲ್ಲ"},
}

OCCUPATION_LABELS = {
    "Student": {"en": "student", "hi": "विद्यार्थी", "kn": "ವಿದ್ಯಾರ್ಥಿ"},
    "Farmer": {"en": "farmer", "hi": "किसान", "kn": "ರೈತ"},
    "Unorganised worker": {"en": "unorganised / daily-wage worker", "hi": "असंगठित / दिहाड़ी मज़दूर", "kn": "ಅಸಂಘಟಿತ / ದಿನಗೂಲಿ ಕಾರ್ಮಿಕ"},
    "Salaried": {"en": "salaried employee", "hi": "वेतनभोगी कर्मचारी", "kn": "ಸಂಬಳದ ಉದ್ಯೋಗಿ"},
    "Self-employed": {"en": "self-employed", "hi": "स्वरोज़गार", "kn": "ಸ್ವಉದ್ಯೋಗಿ"},
    "Homemaker": {"en": "homemaker", "hi": "गृहिणी", "kn": "ಗೃಹಿಣಿ"},
    "Unemployed": {"en": "unemployed", "hi": "बेरोज़गार", "kn": "ನಿರುದ್ಯೋಗಿ"},
    "Retired": {"en": "retired", "hi": "सेवानिवृत्त", "kn": "ನಿವೃತ್ತ"},
}

# Yes/no facts used by schemes' "requires". For each key:
#   yes / no : the condition, phrased so it fits "This scheme requires that ___"
#   q        : the follow-up question
REQUIREMENTS = {
    "owns_farmland": {
        "yes": {"en": "you or your family own cultivable farmland in your names", "hi": "आपके या आपके परिवार के नाम पर खेती की ज़मीन हो", "kn": "ನಿಮ್ಮ ಅಥವಾ ನಿಮ್ಮ ಕುಟುಂಬದ ಹೆಸರಿನಲ್ಲಿ ಕೃಷಿ ಭೂಮಿ ಇರಬೇಕು"},
        "no": {"en": "you do not own farmland", "hi": "आपके नाम पर खेती की ज़मीन न हो", "kn": "ನಿಮ್ಮ ಹೆಸರಿನಲ್ಲಿ ಕೃಷಿ ಭೂಮಿ ಇರಬಾರದು"},
        "q": {"en": "Do you or your family own cultivable farmland in your names?", "hi": "क्या आपके या आपके परिवार के नाम पर खेती की ज़मीन है?", "kn": "ನಿಮ್ಮ ಅಥವಾ ನಿಮ್ಮ ಕುಟುಂಬದ ಹೆಸರಿನಲ್ಲಿ ಕೃಷಿ ಭೂಮಿ ಇದೆಯೇ?"},
    },
    "landholding_up_to_2_hectares": {
        "yes": {"en": "your farmland is 2 hectares (about 5 acres) or less", "hi": "आपकी खेती की ज़मीन 2 हेक्टेयर (लगभग 5 एकड़) या उससे कम हो", "kn": "ನಿಮ್ಮ ಕೃಷಿ ಭೂಮಿ 2 ಹೆಕ್ಟೇರ್ (ಸುಮಾರು 5 ಎಕರೆ) ಅಥವಾ ಕಡಿಮೆ ಇರಬೇಕು"},
        "no": {"en": "your farmland is more than 2 hectares", "hi": "आपकी खेती की ज़मीन 2 हेक्टेयर से अधिक हो", "kn": "ನಿಮ್ಮ ಕೃಷಿ ಭೂಮಿ 2 ಹೆಕ್ಟೇರ್‌ಗಿಂತ ಹೆಚ್ಚು ಇರಬೇಕು"},
        "q": {"en": "Is your farmland 2 hectares (about 5 acres) or less?", "hi": "क्या आपकी खेती की ज़मीन 2 हेक्टेयर (लगभग 5 एकड़) या उससे कम है?", "kn": "ನಿಮ್ಮ ಕೃಷಿ ಭೂಮಿ 2 ಹೆಕ್ಟೇರ್ (ಸುಮಾರು 5 ಎಕರೆ) ಅಥವಾ ಕಡಿಮೆ ಇದೆಯೇ?"},
    },
    "is_income_tax_payer": {
        "yes": {"en": "you pay income tax", "hi": "आप आयकर देते हों", "kn": "ನೀವು ಆದಾಯ ತೆರಿಗೆ ಪಾವತಿಸುತ್ತಿರಬೇಕು"},
        "no": {"en": "you do not pay income tax", "hi": "आप आयकर नहीं देते हों", "kn": "ನೀವು ಆದಾಯ ತೆರಿಗೆ ಪಾವತಿಸುತ್ತಿರಬಾರದು"},
        "q": {"en": "Do you pay income tax?", "hi": "क्या आप आयकर देते हैं?", "kn": "ನೀವು ಆದಾಯ ತೆರಿಗೆ ಪಾವತಿಸುತ್ತೀರಾ?"},
    },
    "is_epfo_esic_nps_member": {
        "yes": {"en": "you are a member of EPFO/PF, ESIC or NPS", "hi": "आप EPFO/PF, ESIC या NPS के सदस्य हों", "kn": "ನೀವು EPFO/PF, ESIC ಅಥವಾ NPS ಸದಸ್ಯರಾಗಿರಬೇಕು"},
        "no": {"en": "you are not a member of EPFO/PF, ESIC or NPS", "hi": "आप EPFO/PF, ESIC या NPS के सदस्य न हों", "kn": "ನೀವು EPFO/PF, ESIC ಅಥವಾ NPS ಸದಸ್ಯರಾಗಿರಬಾರದು"},
        "q": {"en": "Are you a member of EPFO (PF), ESIC or NPS?", "hi": "क्या आप EPFO (PF), ESIC या NPS के सदस्य हैं?", "kn": "ನೀವು EPFO (PF), ESIC ಅಥವಾ NPS ಸದಸ್ಯರೇ?"},
    },
    "has_bank_account": {
        "yes": {"en": "you have a savings bank or post office account", "hi": "आपका बचत बैंक या डाकघर खाता हो", "kn": "ನಿಮಗೆ ಉಳಿತಾಯ ಬ್ಯಾಂಕ್ ಅಥವಾ ಅಂಚೆ ಕಚೇರಿ ಖಾತೆ ಇರಬೇಕು"},
        "no": {"en": "you do not have a bank account", "hi": "आपका बैंक खाता न हो", "kn": "ನಿಮಗೆ ಬ್ಯಾಂಕ್ ಖಾತೆ ಇರಬಾರದು"},
        "q": {"en": "Do you have a savings bank or post office account?", "hi": "क्या आपका बचत बैंक या डाकघर खाता है?", "kn": "ನಿಮಗೆ ಉಳಿತಾಯ ಬ್ಯಾಂಕ್ ಅಥವಾ ಅಂಚೆ ಕಚೇರಿ ಖಾತೆ ಇದೆಯೇ?"},
    },
    "has_bpl_card": {
        "yes": {"en": "your family has a BPL or Antyodaya (AAY) ration card", "hi": "आपके परिवार के पास बीपीएल या अंत्योदय (AAY) राशन कार्ड हो", "kn": "ನಿಮ್ಮ ಕುಟುಂಬಕ್ಕೆ ಬಿಪಿಎಲ್ ಅಥವಾ ಅಂತ್ಯೋದಯ (AAY) ಪಡಿತರ ಚೀಟಿ ಇರಬೇಕು"},
        "no": {"en": "your family does not have a BPL card", "hi": "आपके परिवार के पास बीपीएल कार्ड न हो", "kn": "ನಿಮ್ಮ ಕುಟುಂಬಕ್ಕೆ ಬಿಪಿಎಲ್ ಚೀಟಿ ಇರಬಾರದು"},
        "q": {"en": "Does your family have a BPL or Antyodaya (AAY) ration card?", "hi": "क्या आपके परिवार के पास बीपीएल या अंत्योदय (AAY) राशन कार्ड है?", "kn": "ನಿಮ್ಮ ಕುಟುಂಬಕ್ಕೆ ಬಿಪಿಎಲ್ ಅಥವಾ ಅಂತ್ಯೋದಯ (AAY) ಪಡಿತರ ಚೀಟಿ ಇದೆಯೇ?"},
    },
    "is_pregnant_or_lactating": {
        "yes": {"en": "you are pregnant or breastfeeding", "hi": "आप गर्भवती हों या स्तनपान करा रही हों", "kn": "ನೀವು ಗರ್ಭಿಣಿ ಅಥವಾ ಹಾಲುಣಿಸುವ ತಾಯಿ ಆಗಿರಬೇಕು"},
        "no": {"en": "you are not pregnant or breastfeeding", "hi": "आप गर्भवती या स्तनपान कराने वाली न हों", "kn": "ನೀವು ಗರ್ಭಿಣಿ ಅಥವಾ ಹಾಲುಣಿಸುವ ತಾಯಿ ಆಗಿರಬಾರದು"},
        "q": {"en": "Are you pregnant or breastfeeding a baby?", "hi": "क्या आप गर्भवती हैं या शिशु को स्तनपान करा रही हैं?", "kn": "ನೀವು ಗರ್ಭಿಣಿಯೇ ಅಥವಾ ಮಗುವಿಗೆ ಹಾಲುಣಿಸುತ್ತಿದ್ದೀರಾ?"},
    },
    "has_daughter_under_10": {
        "yes": {"en": "you are the parent or guardian of a girl below 10 years", "hi": "आप 10 वर्ष से कम उम्र की बेटी के माता-पिता या अभिभावक हों", "kn": "ನೀವು 10 ವರ್ಷಕ್ಕಿಂತ ಕಡಿಮೆ ವಯಸ್ಸಿನ ಹೆಣ್ಣು ಮಗುವಿನ ಪೋಷಕರಾಗಿರಬೇಕು"},
        "no": {"en": "you do not have a daughter below 10 years", "hi": "आपकी 10 वर्ष से कम उम्र की बेटी न हो", "kn": "ನಿಮಗೆ 10 ವರ್ಷಕ್ಕಿಂತ ಕಡಿಮೆ ವಯಸ್ಸಿನ ಮಗಳು ಇರಬಾರದು"},
        "q": {"en": "Do you have a daughter (or are you guardian of a girl) below 10 years of age?", "hi": "क्या आपकी 10 वर्ष से कम उम्र की बेटी है (या आप किसी बालिका के अभिभावक हैं)?", "kn": "ನಿಮಗೆ 10 ವರ್ಷಕ್ಕಿಂತ ಕಡಿಮೆ ವಯಸ್ಸಿನ ಮಗಳು ಇದ್ದಾಳೆಯೇ (ಅಥವಾ ನೀವು ಹೆಣ್ಣು ಮಗುವಿನ ಪೋಷಕರೇ)?"},
    },
    "household_has_lpg": {
        "yes": {"en": "your household already has an LPG connection", "hi": "आपके घर में पहले से एलपीजी कनेक्शन हो", "kn": "ನಿಮ್ಮ ಮನೆಯಲ್ಲಿ ಈಗಾಗಲೇ ಎಲ್‌ಪಿಜಿ ಸಂಪರ್ಕ ಇರಬೇಕು"},
        "no": {"en": "nobody in your household already has an LPG connection", "hi": "आपके घर में किसी के नाम पर पहले से एलपीजी कनेक्शन न हो", "kn": "ನಿಮ್ಮ ಮನೆಯಲ್ಲಿ ಯಾರ ಹೆಸರಿನಲ್ಲೂ ಎಲ್‌ಪಿಜಿ ಸಂಪರ್ಕ ಇರಬಾರದು"},
        "q": {"en": "Does anyone in your household already have an LPG gas connection?", "hi": "क्या आपके घर में किसी के नाम पर पहले से एलपीजी गैस कनेक्शन है?", "kn": "ನಿಮ್ಮ ಮನೆಯಲ್ಲಿ ಯಾರ ಹೆಸರಿನಲ್ಲಾದರೂ ಈಗಾಗಲೇ ಎಲ್‌ಪಿಜಿ ಗ್ಯಾಸ್ ಸಂಪರ್ಕ ಇದೆಯೇ?"},
    },
    "owns_pucca_house": {
        "yes": {"en": "your family owns a pucca house", "hi": "आपके परिवार के पास पक्का मकान हो", "kn": "ನಿಮ್ಮ ಕುಟುಂಬಕ್ಕೆ ಪಕ್ಕಾ ಮನೆ ಇರಬೇಕು"},
        "no": {"en": "your family does not own a pucca house anywhere in India", "hi": "आपके परिवार के पास भारत में कहीं भी पक्का मकान न हो", "kn": "ನಿಮ್ಮ ಕುಟುಂಬಕ್ಕೆ ಭಾರತದಲ್ಲಿ ಎಲ್ಲಿಯೂ ಪಕ್ಕಾ ಮನೆ ಇರಬಾರದು"},
        "q": {"en": "Does anyone in your family own a pucca (permanent) house anywhere in India?", "hi": "क्या आपके परिवार में किसी के नाम पर भारत में कहीं भी पक्का मकान है?", "kn": "ನಿಮ್ಮ ಕುಟುಂಬದಲ್ಲಿ ಯಾರ ಹೆಸರಿನಲ್ಲಾದರೂ ಭಾರತದಲ್ಲಿ ಎಲ್ಲಾದರೂ ಪಕ್ಕಾ ಮನೆ ಇದೆಯೇ?"},
    },
    "lives_in_urban_area": {
        "yes": {"en": "you live in a town or city (urban area)", "hi": "आप किसी शहर या कस्बे (शहरी क्षेत्र) में रहते हों", "kn": "ನೀವು ನಗರ ಅಥವಾ ಪಟ್ಟಣದಲ್ಲಿ (ನಗರ ಪ್ರದೇಶ) ವಾಸಿಸುತ್ತಿರಬೇಕು"},
        "no": {"en": "you live in a village (rural area)", "hi": "आप किसी गाँव (ग्रामीण क्षेत्र) में रहते हों", "kn": "ನೀವು ಹಳ್ಳಿಯಲ್ಲಿ (ಗ್ರಾಮೀಣ ಪ್ರದೇಶ) ವಾಸಿಸುತ್ತಿರಬೇಕು"},
        "q": {"en": "Do you live in a town or city (not a village)?", "hi": "क्या आप शहर या कस्बे में रहते हैं (गाँव में नहीं)?", "kn": "ನೀವು ನಗರ ಅಥವಾ ಪಟ್ಟಣದಲ್ಲಿ ವಾಸಿಸುತ್ತೀರಾ (ಹಳ್ಳಿಯಲ್ಲಿ ಅಲ್ಲ)?"},
    },
    "is_woman_head_of_household": {
        "yes": {"en": "you are a woman named as head of the family on the ration card", "hi": "आप राशन कार्ड पर परिवार की मुखिया के रूप में दर्ज महिला हों", "kn": "ನೀವು ಪಡಿತರ ಚೀಟಿಯಲ್ಲಿ ಕುಟುಂಬದ ಮುಖ್ಯಸ್ಥೆಯಾಗಿ ದಾಖಲಾದ ಮಹಿಳೆ ಆಗಿರಬೇಕು"},
        "no": {"en": "you are not the head of the family on the ration card", "hi": "आप राशन कार्ड पर परिवार की मुखिया न हों", "kn": "ನೀವು ಪಡಿತರ ಚೀಟಿಯಲ್ಲಿ ಕುಟುಂಬದ ಮುಖ್ಯಸ್ಥೆ ಆಗಿರಬಾರದು"},
        "q": {"en": "Are you named as the head of the family on your ration card?", "hi": "क्या राशन कार्ड पर आप परिवार की मुखिया के रूप में दर्ज हैं?", "kn": "ಪಡಿತರ ಚೀಟಿಯಲ್ಲಿ ನೀವು ಕುಟುಂಬದ ಮುಖ್ಯಸ್ಥೆಯಾಗಿ ದಾಖಲಾಗಿದ್ದೀರಾ?"},
    },
    "recent_graduate_or_diploma": {
        "yes": {"en": "you finished a degree or diploma in an eligible recent year and have been unemployed for at least 180 days since", "hi": "आपने हाल के पात्र वर्ष में डिग्री या डिप्लोमा पूरा किया हो और तब से कम से कम 180 दिन से बेरोज़गार हों", "kn": "ನೀವು ಇತ್ತೀಚಿನ ಅರ್ಹ ವರ್ಷದಲ್ಲಿ ಪದವಿ ಅಥವಾ ಡಿಪ್ಲೊಮಾ ಮುಗಿಸಿ, ಅಂದಿನಿಂದ ಕನಿಷ್ಠ 180 ದಿನ ನಿರುದ್ಯೋಗಿಯಾಗಿರಬೇಕು"},
        "no": {"en": "you are not a recent graduate or diploma holder", "hi": "आप हाल ही के स्नातक या डिप्लोमा धारक न हों", "kn": "ನೀವು ಇತ್ತೀಚಿನ ಪದವೀಧರ ಅಥವಾ ಡಿಪ್ಲೊಮಾ ಹೊಂದಿರುವವರಾಗಿರಬಾರದು"},
        "q": {"en": "Did you finish a degree or diploma recently (2023 or later) and have been without a job for at least 6 months since?", "hi": "क्या आपने हाल में (2023 या बाद में) डिग्री या डिप्लोमा पूरा किया है और तब से कम से कम 6 महीने से नौकरी नहीं है?", "kn": "ನೀವು ಇತ್ತೀಚೆಗೆ (2023 ಅಥವಾ ನಂತರ) ಪದವಿ ಅಥವಾ ಡಿಪ್ಲೊಮಾ ಮುಗಿಸಿ, ಅಂದಿನಿಂದ ಕನಿಷ್ಠ 6 ತಿಂಗಳು ಉದ್ಯೋಗವಿಲ್ಲದೆ ಇದ್ದೀರಾ?"},
    },
}

# Follow-up questions for fields outside the five required ones.
FOLLOWUP_QUESTIONS = {
    "gender": {"en": "Are you female or male?", "hi": "आप महिला हैं या पुरुष?", "kn": "ನೀವು ಮಹಿಳೆಯೇ ಅಥವಾ ಪುರುಷರೇ?"},
    "marks_percent": {"en": "What percentage did you get in your last exam?", "hi": "पिछली परीक्षा में आपको कितने प्रतिशत अंक मिले?", "kn": "ಕಳೆದ ಪರೀಕ್ಷೆಯಲ್ಲಿ ನಿಮಗೆ ಎಷ್ಟು ಶೇಕಡಾ ಅಂಕಗಳು ಬಂದಿವೆ?"},
    "disability": {"en": "Do you have a disability?", "hi": "क्या आपको कोई दिव्यांगता है?", "kn": "ನಿಮಗೆ ಯಾವುದಾದರೂ ಅಂಗವೈಕಲ್ಯ ಇದೆಯೇ?"},
    "occupation": {"en": "What do you do? For example: student, farmer, daily-wage worker, salaried job, self-employed, homemaker, unemployed or retired.", "hi": "आप क्या करते हैं? जैसे: विद्यार्थी, किसान, दिहाड़ी मज़दूर, नौकरी, स्वरोज़गार, गृहिणी, बेरोज़गार या सेवानिवृत्त।", "kn": "ನೀವು ಏನು ಮಾಡುತ್ತೀರಿ? ಉದಾ: ವಿದ್ಯಾರ್ಥಿ, ರೈತ, ದಿನಗೂಲಿ ಕಾರ್ಮಿಕ, ಸಂಬಳದ ಉದ್ಯೋಗ, ಸ್ವಉದ್ಯೋಗ, ಗೃಹಿಣಿ, ನಿರುದ್ಯೋಗಿ ಅಥವಾ ನಿವೃತ್ತ."},
}

# ----------------------------------------------------- engine reason templates
# One template per reason code produced by src/engine.py.
REASONS = {
    "state_match": {
        "en": "This scheme is for {scheme_state}, and you are from {user_state}.",
        "hi": "यह योजना {scheme_state} के लिए है; आपका राज्य ({user_state}) मेल खाता है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_state} ರಾಜ್ಯಕ್ಕೆ; ನಿಮ್ಮ ರಾಜ್ಯ ({user_state}) ಹೊಂದಿಕೆಯಾಗುತ್ತದೆ.",
    },
    "state_mismatch": {
        "en": "This scheme is only for residents of {scheme_state}; you said {user_state}.",
        "hi": "यह योजना केवल {scheme_state} के निवासियों के लिए है; आपने {user_state} बताया है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_state} ರಾಜ್ಯದ ನಿವಾಸಿಗಳಿಗೆ ಮಾತ್ರ; ನಿಮ್ಮ ರಾಜ್ಯ: {user_state}.",
    },
    "state_unknown": {
        "en": "This scheme is only for {scheme_state}, and I don't know your state yet.",
        "hi": "यह योजना केवल {scheme_state} के लिए है, और आपका राज्य अभी पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_state} ರಾಜ್ಯಕ್ಕೆ ಮಾತ್ರ, ಮತ್ತು ನಿಮ್ಮ ರಾಜ್ಯ ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ.",
    },
    "category_match": {
        "en": "Your category ({user_category}) is one of the eligible categories.",
        "hi": "आपकी श्रेणी ({user_category}) पात्र श्रेणियों में है।",
        "kn": "ನಿಮ್ಮ ವರ್ಗ ({user_category}) ಅರ್ಹ ವರ್ಗಗಳಲ್ಲಿ ಇದೆ.",
    },
    "category_mismatch": {
        "en": "This scheme is only for {allowed}; your category is {user_category}.",
        "hi": "यह योजना केवल इन श्रेणियों के लिए है: {allowed}; आपकी श्रेणी {user_category} है।",
        "kn": "ಈ ಯೋಜನೆ ಈ ವರ್ಗಗಳಿಗೆ ಮಾತ್ರ: {allowed}; ನಿಮ್ಮ ವರ್ಗ: {user_category}.",
    },
    "category_unknown": {
        "en": "This scheme is only for {allowed}, and I don't know your category yet.",
        "hi": "यह योजना केवल इन श्रेणियों के लिए है: {allowed}, और आपकी श्रेणी अभी पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆ ಈ ವರ್ಗಗಳಿಗೆ ಮಾತ್ರ: {allowed}, ಮತ್ತು ನಿಮ್ಮ ವರ್ಗ ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ.",
    },
    "gender_match": {
        "en": "This scheme is for {scheme_gender} applicants, which matches you.",
        "hi": "यह योजना {scheme_gender} आवेदकों के लिए है, जो आपसे मेल खाता है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_gender} ಅರ್ಜಿದಾರರಿಗೆ, ಇದು ನಿಮಗೆ ಹೊಂದಿಕೆಯಾಗುತ್ತದೆ.",
    },
    "gender_mismatch": {
        "en": "This scheme is only for {scheme_gender} applicants.",
        "hi": "यह योजना केवल {scheme_gender} आवेदकों के लिए है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_gender} ಅರ್ಜಿದಾರರಿಗೆ ಮಾತ್ರ.",
    },
    "gender_unknown": {
        "en": "This scheme is only for {scheme_gender} applicants, and I don't know your gender.",
        "hi": "यह योजना केवल {scheme_gender} आवेदकों के लिए है, और आपका लिंग पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆ {scheme_gender} ಅರ್ಜಿದಾರರಿಗೆ ಮಾತ್ರ, ಮತ್ತು ನಿಮ್ಮ ಲಿಂಗ ತಿಳಿದಿಲ್ಲ.",
    },
    "age_ok": {
        "en": "Your age ({age}) is within the age limit ({range}).",
        "hi": "आपकी आयु ({age} वर्ष) आयु सीमा ({range}) के भीतर है।",
        "kn": "ನಿಮ್ಮ ವಯಸ್ಸು ({age} ವರ್ಷ) ವಯೋಮಿತಿ ({range}) ಒಳಗಿದೆ.",
    },
    "age_below_min": {
        "en": "Your age ({age}) is below the minimum age of {min}.",
        "hi": "आपकी आयु ({age} वर्ष) न्यूनतम आयु {min} वर्ष से कम है।",
        "kn": "ನಿಮ್ಮ ವಯಸ್ಸು ({age} ವರ್ಷ) ಕನಿಷ್ಠ ವಯಸ್ಸು {min} ವರ್ಷಕ್ಕಿಂತ ಕಡಿಮೆ.",
    },
    "age_above_max": {
        "en": "Your age ({age}) is above the maximum age of {max}.",
        "hi": "आपकी आयु ({age} वर्ष) अधिकतम आयु {max} वर्ष से अधिक है।",
        "kn": "ನಿಮ್ಮ ವಯಸ್ಸು ({age} ವರ್ಷ) ಗರಿಷ್ಠ ವಯಸ್ಸು {max} ವರ್ಷಕ್ಕಿಂತ ಹೆಚ್ಚು.",
    },
    "age_unknown": {
        "en": "This scheme has an age limit ({range}), and I don't know your age.",
        "hi": "इस योजना की आयु सीमा ({range}) है, और आपकी आयु पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆಗೆ ವಯೋಮಿತಿ ({range}) ಇದೆ, ಮತ್ತು ನಿಮ್ಮ ವಯಸ್ಸು ತಿಳಿದಿಲ್ಲ.",
    },
    "income_within": {
        "en": "Your family income {income} is within the limit of {limit}.",
        "hi": "आपकी पारिवारिक आय {income} सीमा {limit} के भीतर है।",
        "kn": "ನಿಮ್ಮ ಕುಟುಂಬದ ಆದಾಯ {income}, ಮಿತಿ {limit} ಒಳಗಿದೆ.",
    },
    "income_exceeds": {
        "en": "Your family income {income} exceeds the limit of {limit}.",
        "hi": "आपकी पारिवारिक आय {income} सीमा {limit} से अधिक है।",
        "kn": "ನಿಮ್ಮ ಕುಟುಂಬದ ಆದಾಯ {income}, ಮಿತಿ {limit} ಕ್ಕಿಂತ ಹೆಚ್ಚು.",
    },
    "income_at_limit_excluded": {
        "en": "Your family income {income} is exactly the limit of {limit}, but this scheme requires income below the limit.",
        "hi": "आपकी पारिवारिक आय {income} ठीक सीमा {limit} के बराबर है, लेकिन इस योजना में आय सीमा से कम होनी चाहिए।",
        "kn": "ನಿಮ್ಮ ಕುಟುಂಬದ ಆದಾಯ {income} ನಿಖರವಾಗಿ ಮಿತಿ {limit} ಗೆ ಸಮ, ಆದರೆ ಈ ಯೋಜನೆಗೆ ಆದಾಯ ಮಿತಿಗಿಂತ ಕಡಿಮೆ ಇರಬೇಕು.",
    },
    "income_unknown": {
        "en": "This scheme has a family income limit of {limit} per year, and I don't know your income.",
        "hi": "इस योजना की पारिवारिक आय सीमा {limit} प्रति वर्ष है, और आपकी आय पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆಯ ವಾರ್ಷಿಕ ಕುಟುಂಬ ಆದಾಯ ಮಿತಿ {limit}, ಮತ್ತು ನಿಮ್ಮ ಆದಾಯ ತಿಳಿದಿಲ್ಲ.",
    },
    "course_match": {
        "en": "Your course level ({user_level}) is eligible.",
        "hi": "आपका पाठ्यक्रम स्तर ({user_level}) पात्र है।",
        "kn": "ನಿಮ್ಮ ಕೋರ್ಸ್ ಮಟ್ಟ ({user_level}) ಅರ್ಹವಾಗಿದೆ.",
    },
    "course_mismatch": {
        "en": "This scheme is only for {allowed} students; your level is {user_level}.",
        "hi": "यह योजना केवल इन पाठ्यक्रम स्तरों के लिए है: {allowed}; आपका स्तर {user_level} है।",
        "kn": "ಈ ಯೋಜನೆ ಈ ಕೋರ್ಸ್ ಮಟ್ಟಗಳಿಗೆ ಮಾತ್ರ: {allowed}; ನಿಮ್ಮ ಮಟ್ಟ: {user_level}.",
    },
    "course_unknown": {
        "en": "This scheme is for {allowed} students, and I don't know your course level.",
        "hi": "यह योजना इन पाठ्यक्रम स्तरों के लिए है: {allowed}, और आपका स्तर पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆ ಈ ಕೋರ್ಸ್ ಮಟ್ಟಗಳಿಗೆ: {allowed}, ಮತ್ತು ನಿಮ್ಮ ಮಟ್ಟ ತಿಳಿದಿಲ್ಲ.",
    },
    "occupation_match": {
        "en": "This scheme is for {allowed}, which matches you.",
        "hi": "यह योजना इनके लिए है: {allowed}, जो आपसे मेल खाता है।",
        "kn": "ಈ ಯೋಜನೆ ಇವರಿಗೆ: {allowed}, ಇದು ನಿಮಗೆ ಹೊಂದಿಕೆಯಾಗುತ್ತದೆ.",
    },
    "occupation_mismatch": {
        "en": "This scheme is only for {allowed}; you said you are: {user_occupation}.",
        "hi": "यह योजना केवल इनके लिए है: {allowed}; आपने बताया: {user_occupation}।",
        "kn": "ಈ ಯೋಜನೆ ಇವರಿಗೆ ಮಾತ್ರ: {allowed}; ನೀವು ತಿಳಿಸಿದ್ದು: {user_occupation}.",
    },
    "occupation_unknown": {
        "en": "This scheme is only for {allowed}, and I don't know what you do yet.",
        "hi": "यह योजना केवल इनके लिए है: {allowed}, और मुझे अभी नहीं पता कि आप क्या करते हैं।",
        "kn": "ಈ ಯೋಜನೆ ಇವರಿಗೆ ಮಾತ್ರ: {allowed}, ಮತ್ತು ನೀವು ಏನು ಮಾಡುತ್ತೀರಿ ಎಂದು ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ.",
    },
    "req_ok": {
        "en": "Condition met: {cond}.",
        "hi": "शर्त पूरी: {cond}।",
        "kn": "ಷರತ್ತು ಪೂರೈಸಿದೆ: {cond}.",
    },
    "req_fail": {
        "en": "This scheme requires that {cond}.",
        "hi": "इस योजना की शर्त है कि {cond}।",
        "kn": "ಈ ಯೋಜನೆಯ ಷರತ್ತು: {cond}.",
    },
    "req_unknown": {
        "en": "This scheme requires that {cond}, and I don't know this yet.",
        "hi": "इस योजना की शर्त है कि {cond}, और यह मुझे अभी पता नहीं है।",
        "kn": "ಈ ಯೋಜನೆಯ ಷರತ್ತು: {cond}, ಮತ್ತು ಇದು ನನಗೆ ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ.",
    },
    "not_studying": {
        "en": "This scheme is for students, and you said you are not currently studying.",
        "hi": "यह योजना विद्यार्थियों के लिए है, और आपने बताया कि आप अभी पढ़ाई नहीं कर रहे हैं।",
        "kn": "ಈ ಯೋಜನೆ ವಿದ್ಯಾರ್ಥಿಗಳಿಗೆ, ಮತ್ತು ನೀವು ಈಗ ಓದುತ್ತಿಲ್ಲ ಎಂದು ತಿಳಿಸಿದ್ದೀರಿ.",
    },
    "marks_ok": {
        "en": "Your previous marks ({marks}%) meet the minimum of {min}%.",
        "hi": "आपके पिछले अंक ({marks}%) न्यूनतम {min}% की शर्त पूरी करते हैं।",
        "kn": "ನಿಮ್ಮ ಹಿಂದಿನ ಅಂಕಗಳು ({marks}%) ಕನಿಷ್ಠ {min}% ಷರತ್ತನ್ನು ಪೂರೈಸುತ್ತವೆ.",
    },
    "marks_below": {
        "en": "Your previous marks ({marks}%) are below the minimum of {min}%.",
        "hi": "आपके पिछले अंक ({marks}%) न्यूनतम {min}% से कम हैं।",
        "kn": "ನಿಮ್ಮ ಹಿಂದಿನ ಅಂಕಗಳು ({marks}%) ಕನಿಷ್ಠ {min}% ಗಿಂತ ಕಡಿಮೆ.",
    },
    "marks_unknown": {
        "en": "This scheme needs at least {min}% in your previous exam, and I don't know your marks.",
        "hi": "इस योजना के लिए पिछली परीक्षा में कम से कम {min}% अंक चाहिए, और आपके अंक पता नहीं हैं।",
        "kn": "ಈ ಯೋಜನೆಗೆ ಹಿಂದಿನ ಪರೀಕ್ಷೆಯಲ್ಲಿ ಕನಿಷ್ಠ {min}% ಅಂಕಗಳು ಬೇಕು, ಮತ್ತು ನಿಮ್ಮ ಅಂಕಗಳು ತಿಳಿದಿಲ್ಲ.",
    },
    "disability_ok": {
        "en": "This scheme is for students with a disability, and you mentioned one.",
        "hi": "यह योजना दिव्यांग विद्यार्थियों के लिए है, और आपने दिव्यांगता बताई है।",
        "kn": "ಈ ಯೋಜನೆ ವಿಕಲಚೇತನ ವಿದ್ಯಾರ್ಥಿಗಳಿಗೆ, ಮತ್ತು ನೀವು ಅಂಗವೈಕಲ್ಯವನ್ನು ತಿಳಿಸಿದ್ದೀರಿ.",
    },
    "disability_required_no": {
        "en": "This scheme is only for students with a disability.",
        "hi": "यह योजना केवल दिव्यांग विद्यार्थियों के लिए है।",
        "kn": "ಈ ಯೋಜನೆ ವಿಕಲಚೇತನ ವಿದ್ಯಾರ್ಥಿಗಳಿಗೆ ಮಾತ್ರ.",
    },
    "disability_unknown": {
        "en": "This scheme is only for students with a disability; please tell me if you have one.",
        "hi": "यह योजना केवल दिव्यांग विद्यार्थियों के लिए है; कृपया बताएं कि क्या आपको कोई दिव्यांगता है।",
        "kn": "ಈ ಯೋಜನೆ ವಿಕಲಚೇತನ ವಿದ್ಯಾರ್ಥಿಗಳಿಗೆ ಮಾತ್ರ; ನಿಮಗೆ ಅಂಗವೈಕಲ್ಯ ಇದೆಯೇ ಎಂದು ತಿಳಿಸಿ.",
    },
}

AGE_RANGE = {
    "both": {"en": "{min}-{max} years", "hi": "{min}-{max} वर्ष", "kn": "{min}-{max} ವರ್ಷ"},
    "min": {"en": "minimum {min} years", "hi": "न्यूनतम {min} वर्ष", "kn": "ಕನಿಷ್ಠ {min} ವರ್ಷ"},
    "max": {"en": "maximum {max} years", "hi": "अधिकतम {max} वर्ष", "kn": "ಗರಿಷ್ಠ {max} ವರ್ಷ"},
}


def t(key: str, lang: str, **params) -> str:
    """Look up a UI string, falling back to English."""
    table = STRINGS[key]
    return table.get(lang, table["en"]).format(**params)


def question(field_name: str, lang: str) -> str:
    """Question for any field: required ones, follow-ups, or yes/no requirements."""
    for table in (QUESTIONS, FOLLOWUP_QUESTIONS):
        if field_name in table:
            return table[field_name].get(lang, table[field_name]["en"])
    if field_name in REQUIREMENTS:
        q = REQUIREMENTS[field_name]["q"]
        return q.get(lang, q["en"]) + " " + YES_NO_HINT[lang]
    raise KeyError(field_name)


YES_NO_HINT = {"en": "(yes / no)", "hi": "(हाँ / नहीं)", "kn": "(ಹೌದು / ಇಲ್ಲ)"}


# English short labels for yes/no facts ("Still need to know: whether you pay income tax").
# Hindi/Kannada reuse the question itself, which reads naturally there.
REQUIREMENT_LABELS_EN = {
    "owns_farmland": "whether you own farmland", "landholding_up_to_2_hectares": "whether your land is up to 2 hectares",
    "is_income_tax_payer": "whether you pay income tax", "is_epfo_esic_nps_member": "whether you are in EPFO/PF, ESIC or NPS",
    "has_bank_account": "whether you have a bank account", "has_bpl_card": "whether you have a BPL/Antyodaya card",
    "is_pregnant_or_lactating": "whether you are pregnant or breastfeeding", "has_daughter_under_10": "whether you have a daughter under 10",
    "household_has_lpg": "whether your household already has LPG", "owns_pucca_house": "whether your family owns a pucca house",
    "lives_in_urban_area": "whether you live in a town or city", "is_woman_head_of_household": "whether you are head of family on the ration card",
    "recent_graduate_or_diploma": "whether you are a recent graduate/diploma holder without a job",
}


def field_label(field_name: str, lang: str) -> str:
    if field_name in FIELD_LABELS:
        return FIELD_LABELS[field_name].get(lang, field_name)
    if lang == "en" and field_name in REQUIREMENT_LABELS_EN:
        return REQUIREMENT_LABELS_EN[field_name]
    if field_name in REQUIREMENTS:
        # Short label = the question without its question mark.
        q = REQUIREMENTS[field_name]["q"]
        return q.get(lang, q["en"]).rstrip("?").rstrip()
    return field_name


def value_label(value, lang: str) -> str:
    if value in VALUE_LABELS:
        return VALUE_LABELS[value].get(lang, str(value))
    if value in OCCUPATION_LABELS:
        return OCCUPATION_LABELS[value].get(lang, str(value))
    return str(value)


def age_range(lo, hi, lang: str) -> str:
    key = "both" if lo is not None and hi is not None else ("min" if lo is not None else "max")
    return AGE_RANGE[key][lang].format(min=_num(lo) if lo is not None else "",
                                      max=_num(hi) if hi is not None else "")


def render_reason(reason, lang: str = "en") -> str:
    """Turn an engine Reason (code + raw params) into a sentence in `lang`."""
    p = dict(reason.params)
    # Format raw values for display.
    for key in ("income", "limit"):
        if p.get(key) is not None:
            p[key] = format_inr(p[key])
    for key in ("marks", "min", "max", "age"):
        if isinstance(p.get(key), (int, float)):
            p[key] = _num(p[key])
    if "age_min" in p or "age_max" in p:
        p["range"] = age_range(p.get("age_min"), p.get("age_max"), lang)
    if "scheme_gender" in p:
        p["scheme_gender"] = value_label(p["scheme_gender"], lang)
    if reason.code.startswith("occupation_"):
        p["allowed"] = ", ".join(value_label(o, lang) for o in p["allowed"])
        p["user_occupation"] = value_label(p.get("user_occupation"), lang)
    if reason.code.startswith("req_"):
        p["cond"] = REQUIREMENTS[p["key"]]["yes" if p["required"] else "no"][lang]
    template = REASONS[reason.code].get(lang, REASONS[reason.code]["en"])
    return template.format(**p)


# ---------------------------------------------------------------- extra languages
def _merge_locale(code: str, tr: dict) -> None:
    """Add one language from src/locales/<code>.py into the tables above."""
    for name in ("STRINGS", "QUESTIONS", "FIELD_LABELS", "VALUE_LABELS", "OCCUPATION_LABELS",
                 "FOLLOWUP_QUESTIONS", "REASONS", "AGE_RANGE"):
        table = globals()[name]
        for key, text in tr[name].items():
            table[key][code] = text
    for key, parts in tr["REQUIREMENTS"].items():
        for part, text in parts.items():
            REQUIREMENTS[key][part][code] = text
    NOTICE[code] = tr["NOTICE"]
    YES_NO_HINT[code] = tr["YES_NO_HINT"]


from .locales import ta as _ta, te as _te  # noqa: E402

_merge_locale("te", _te.TRANSLATIONS)
_merge_locale("ta", _ta.TRANSLATIONS)
