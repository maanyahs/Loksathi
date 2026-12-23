"""Profile extractor: free text -> structured profile dict.

This is the ONLY place an LLM may be used to *understand* the user. It has
two modes:
  (a) LLM mode  - Claude via the Anthropic API, if ANTHROPIC_API_KEY is set
                  and the `anthropic` package is installed. Its JSON output is
                  validated field by field; anything invalid becomes None.
  (b) regex mode - offline keyword/regex rules (default, fully tested).

Golden rule: if a value is not clearly stated, it stays None. We never guess.
The conversation manager then asks a follow-up question.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field

from .engine import OCCUPATIONS, REQUIREMENT_KEYS, empty_profile

CATEGORIES = ["General", "OBC", "SC", "ST", "EWS", "Minority"]
COURSE_LEVELS = ["School", "Diploma", "UG", "PG", "PhD"]
NOT_STUDYING = "Not studying"   # a profile value only; schemes never list it
DEFAULT_MODEL = "claude-sonnet-5-5"


@dataclass
class Extraction:
    profile: dict
    notes: list = field(default_factory=list)   # human-readable parsing notes
    mode: str = "regex"


# ---------------------------------------------------------------- normalising
# Devanagari and Kannada digits -> ASCII digits
_DIGITS = str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯౦౧౨౩౪౫౬౭౮౯௦௧௨௩௪௫௬௭௮௯",
                        "0123456789" * 4)


def normalize(text: str) -> str:
    """NFC-normalise, convert Indian digits, drop zero-width joiners, tidy spaces."""
    text = unicodedata.normalize("NFC", text or "")
    text = text.translate(_DIGITS).replace("\u200c", "").replace("\u200d", "")
    return " ".join(text.split())


def _n(s: str) -> str:
    """Normalise a pattern string the same way as input text."""
    return unicodedata.normalize("NFC", s).replace("\u200c", "").replace("\u200d", "")


def _find_any(text: str, english: list[str], indic: list[str]) -> bool:
    """English patterns use word boundaries (case-insensitive); Indian-script
    patterns use plain substring/regex search, because \\b is unreliable
    inside Devanagari/Kannada words (vowel signs are not 'word' characters)."""
    for pat in english:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return any(re.search(_n(pat), text) for pat in indic)


# ---------------------------------------------------------------- income
_UNIT_MULTIPLIERS = [
    (r"crores?|cr\b|करोड़|ಕೋಟಿ|కోటి|கோடி", 10_000_000),
    (r"lakhs?\b|lacs?\b|lpa\b|l\b|लाख|ಲಕ್ಷ|లక్ష|இலட்ச|லட்ச", 100_000),
    (r"thousand\b|k\b|हज़ार|हजार|ಸಾವಿರ|వేల|ஆயிரம்", 1_000),
]
_CURRENCY = r"(?:rs\.?|inr|₹|rupees?|रु\.?|रुपये|ರೂ\.?|రూ\.?|ரூ\.?)"
_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)"
_MONTHLY = r"(?:per\s*month|monthly|a\s*month|/\s*month|p\.?m\.?\b|प्रति\s*माह|महीना|महीने|मासिक|ತಿಂಗಳಿಗೆ|ಮಾಸಿಕ|నెలకు|మాసిక|மாதம்|மாதத்திற்கு|மாதாந்திர)"
_INCOME_WORDS = r"(?:income|salary|earn\w*|ctc|आय|आमदनी|कमाई|ಆದಾಯ|ವರಮಾನ|ఆదాయం|జీతం|வருமானம்|சம்பளம்)"
_NON_INCOME_AFTER = r"\s*(?:%|percent|years?|yrs?|साल|वर्ष|ವರ್ಷ|प्रतिशत|ಶೇ|సంవత్సర|ఏళ్ల|శాతం|வயது|ஆண்டு|சதவீத)"


def _to_number(raw: str) -> float:
    return float(raw.replace(",", ""))


def _is_monthly(text: str, start: int, end: int) -> bool:
    """'15000 per month' (after) or 'monthly income 15000' / 'నెలకు 15 వేలు' (just before)."""
    after = re.match(rf"\s*{_MONTHLY}", text[end:end + 25], re.IGNORECASE)
    before = re.search(rf"{_MONTHLY}\s*(?:{_INCOME_WORDS})?\s*(?:is|of|:|-)?\s*{_CURRENCY}?\s*$", text[max(0, start - 30):start],
                       re.IGNORECASE)
    return bool(after or before)


def _income_candidates(text: str):
    """Yield (position, rupees, is_monthly) for every money-like amount."""
    unit_alt = "|".join(f"(?:{u})" for u, _ in _UNIT_MULTIPLIERS)
    seen_spans = []
    # 1) amounts with a unit: "3 lakh", "2.5L", "Rs 2.5 lakh", "3 लाख", "50k"
    for m in re.finditer(rf"{_CURRENCY}?\s*{_AMOUNT}\s*({_n(unit_alt)})", text, re.IGNORECASE):
        unit = m.group(2).lower()
        mult = next(v for u, v in _UNIT_MULTIPLIERS if re.fullmatch(_n(u), unit, re.IGNORECASE))
        seen_spans.append(m.span())
        yield m.start(), _to_number(m.group(1)) * mult, _is_monthly(text, m.start(), m.end())
    # 2) currency-marked amounts: "Rs 3,00,000", "₹250000", "300000 rupees"
    patterns = [rf"{_CURRENCY}\s*{_AMOUNT}", rf"{_AMOUNT}\s*(?:/-|{_CURRENCY})"]
    # 3) plain numbers right after an income word: "income 300000", "income is 3,00,000"
    patterns.append(rf"{_INCOME_WORDS}\D{{0,25}}?{_AMOUNT}")
    for i, pat in enumerate(patterns):
        for m in re.finditer(pat, text, re.IGNORECASE):
            span = m.span(1)
            if i == 2 and 0 < _to_number(m.group(1)) < 1000:
                continue  # "income not sure, I'm 21" - 21 is not rupees
            if any(s <= span[0] < e for s, e in seen_spans):
                continue
            if re.match(_NON_INCOME_AFTER, text[span[1]:], re.IGNORECASE):
                continue  # "income ... 21 years" - that 21 is an age, not money
            seen_spans.append(span)
            yield span[0], _to_number(m.group(1)), _is_monthly(text, span[0], span[1])


def parse_income(text: str, notes: list | None = None, bare_number_ok: bool = False):
    """Annual family income in rupees, or None if unclear."""
    text = normalize(text)
    notes = notes if notes is not None else []
    cands = sorted(_income_candidates(text))
    if not cands and bare_number_ok:
        m = re.fullmatch(rf"\s*{_AMOUNT}\s*", text)
        if m:
            value = _to_number(m.group(1))
            if value >= 1000:      # "3" alone is ambiguous (3 lakh? 3 thousand?)
                return int(value)
            notes.append("income: a bare small number is ambiguous; please add 'lakh' or the full amount")
        return None
    if not cands:
        return None
    # Prefer the first amount that comes after an income word.
    kw = re.search(_INCOME_WORDS, text, re.IGNORECASE)
    if kw:
        after = [c for c in cands if c[0] >= kw.start()]
        cands = after or cands
    values = {(round(v), monthly) for _, v, monthly in cands}
    if len(values) > 1 and not kw:
        notes.append("income: found several different amounts, so I did not pick one")
        return None
    _, value, monthly = cands[0]
    if monthly:
        notes.append("income: stated per month, converted to per year (x12)")
        value *= 12
    return int(round(value))


# ---------------------------------------------------------------- age
_AGE_PATTERNS = [
    r"(\d{1,2})\s*-?\s*years?\s*-?\s*old",
    r"\bage[d]?\s*(?:is|of|:|-|=)?\s*(\d{1,2})\b",
    r"(\d{1,2})\s*(?:yrs?|y/o|yo)\b",
    r"\b(\d{1,2})\s*years?\b(?!\s*(?:course|program|programme|degree|of|in|ago|back|diploma))",
    r"\bi\s*(?:am|'m)\s*(\d{1,2})\b(?!\s*(?:%|lakh|l\b|k\b|th|st|nd|rd))",
    _n(r"(\d{1,2})\s*(?:साल|वर्ष)(?!\s*(?:का|की|के)\s*(?:कोर्स|पाठ्यक्रम))"),
    _n(r"(?:उम्र|आयु)\s*(?:है)?\s*:?\s*(\d{1,2})"),
    _n(r"(\d{1,2})\s*ವರ್ಷ"),
    _n(r"ವಯಸ್ಸು\s*:?\s*(\d{1,2})"),
]


def parse_age(text: str, bare_number_ok: bool = False):
    text = normalize(text)
    for pat in _AGE_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            age = int(m.group(1))
            if 5 <= age <= 99:
                return age
    if bare_number_ok:
        m = re.fullmatch(r"\s*(\d{1,2})\s*", text)
        if m and 5 <= int(m.group(1)) <= 99:
            return int(m.group(1))
    return None


# ---------------------------------------------------------------- marks
def parse_marks(text: str, notes: list | None = None):
    text = normalize(text)
    notes = notes if notes is not None else []
    found = set()
    for pat in [r"(\d{1,3}(?:\.\d+)?)\s*(?:%|percent(?:age)?\b|प्रतिशत|ಶೇಕಡಾ|శాతం|சதவீத)",
                _n(r"ಶೇ(?:ಕಡಾ)?\s*(\d{1,3}(?:\.\d+)?)")]:
        for m in re.finditer(pat, text, re.IGNORECASE):
            v = float(m.group(1))
            if 0 <= v <= 100:
                found.add(v)
    if re.search(r"\bc?gpa\b", text, re.IGNORECASE) and not found:
        notes.append("marks: CGPA is not converted to %, because conversion rules differ by university")
    if len(found) == 1:
        v = found.pop()
        return int(v) if v.is_integer() else v
    if len(found) > 1:
        notes.append("marks: found more than one percentage, so I did not pick one")
    return None


# ---------------------------------------------------------------- category
_CATEGORY_RULES = {
    "OBC": ([r"\bobc\b", r"other\s+backward\s+class"],
            ["ओबीसी", "पिछड़ा वर्ग", "पिछड़ी जाति", "अन्य पिछड़ा", "ಒಬಿಸಿ", "ಹಿಂದುಳಿದ ವರ್ಗ"]),
    # Uppercase "SC"/"ST" alone (not preceded by "." so "B.Sc" doesn't count),
    # or lowercase followed by a category word.
    "SC": ([r"(?-i:(?<![.\w])SC(?![\w.]))", r"(?<![.\w])sc\s+(?:category|caste|candidate|student|community)",
            r"scheduled\s+castes?"],
           ["अनुसूचित जाति", "एससी", "ಪರಿಶಿಷ್ಟ ಜಾತಿ", "ಎಸ್ಸಿ"]),
    "ST": ([r"(?-i:(?<![.\w])ST(?![\w.]))", r"(?<![.\w])st\s+(?:category|tribe|candidate|student|community)",
            r"scheduled\s+tribes?"],
           ["अनुसूचित जनजाति", "एसटी", "ಪರಿಶಿಷ್ಟ ಪಂಗಡ", "ಎಸ್ಟಿ"]),
    "EWS": ([r"\bews\b", r"economically\s+weaker\s+section"],
            ["ईडब्ल्यूएस", "आर्थिक रूप से कमजोर", "ಇಡಬ್ಲ್ಯೂಎಸ್"]),
    "General": ([r"\bgeneral\s+(?:category|caste|merit|quota)", r"\bgen(?:eral)?\s+cat(?:egory)?\b",
                 r"\bopen\s+category\b", r"\bunreserved\b", r"(?-i:\bGM\b)", r"(?-i:\bGEN\b)"],
                ["सामान्य वर्ग", "सामान्य श्रेणी", "जनरल", "ಸಾಮಾನ್ಯ ವರ್ಗ", "ಸಾಮಾನ್ಯ ಅರ್ಹತೆ"]),
    "Minority": ([r"\bminority\b", r"\bminorities\b"], ["अल्पसंख्यक", "ಅಲ್ಪಸಂಖ್ಯಾತ"]),
}


def parse_category(text: str, notes: list | None = None, expecting: bool = False):
    text = normalize(text)
    notes = notes if notes is not None else []
    found = [cat for cat, (en, ind) in _CATEGORY_RULES.items() if _find_any(text, en, ind)]
    if not found and expecting:
        # Answering "which category?" - a bare word like "general" or "sc" is enough.
        bare = text.strip(" .!").lower()
        for cat in CATEGORIES:
            if bare == cat.lower() or bare == "gen":
                return cat
        if _find_any(text, [], ["सामान्य", "ಸಾಮಾನ್ಯ"]):
            return "General"
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        notes.append(f"category: found {', '.join(found)}; please tell me just one")
    return None


# ---------------------------------------------------------------- gender
def parse_gender(text: str):
    text = normalize(text)
    female = _find_any(text, [r"\b(?:female|woman|women|girl|lady)\b"],
                       ["लड़की", "महिला", "छात्रा", "ಹುಡುಗಿ", "ಮಹಿಳೆ", "ವಿದ್ಯಾರ್ಥಿನಿ",
                        "అమ్మాయి", "మహిళ", "స్త్రీ", "విద్యార్థిని",
                        "பெண்(?!\\s*குழந்தை)", "மாணவி"])
    male = _find_any(text, [r"\b(?:male|man|boy)\b"],
                     ["लड़का", "पुरुष", "ಹುಡುಗ(?!ಿ)", "ಪುರುಷ",
                      "అబ్బాయి", "పురుషుడు", "ஆண்(?!ட)", "பையன்"])
    if female and not male:
        return "Female"
    if male and not female:
        return "Male"
    return None


# ---------------------------------------------------------------- course level
_COURSE_RULES = {
    "PhD": ([r"\bph\.?\s?d\b", r"\bdoctoral\b", r"\bdoctorate\b"], ["पीएचडी", "ಪಿಎಚ್ಡಿ"]),
    "PG": ([r"\bm\.?\s?tech\b", r"\bm\.\s?sc\b", r"\bmsc\b", r"\bm\.?\s?com\b", r"\bmba\b", r"\bmca\b",
            r"(?-i:\bMA\b)", r"\bm\.a\.", r"\bm\.?\s?pharm\b", r"\bll\.?m\b",
            r"\bpost[\s-]?graduat\w*", r"\bmasters?\b", r"\bpg\b"],
           ["स्नातकोत्तर", "एम.टेक", "एमटेक", "एमबीए", "ಸ್ನಾತಕೋತ್ತರ", "ಎಂಬಿಎ", "ಎಂ.ಟೆಕ್", "ಎಂಟೆಕ್"]),
    "UG": ([r"\bb\.?\s?tech\b", r"\bb\.\s?e\b\.?", r"(?-i:\bBE\b)", r"\bb\.\s?sc\b", r"\bbsc\b",
            r"\bb\.?\s?com\b", r"\bbca\b", r"\bbba\b", r"(?-i:\bBA\b)", r"\bb\.a\.", r"\bmbbs\b",
            r"\bbds\b", r"\bll\.?b\b", r"\bb\.?\s?pharm\b", r"\bb\.?\s?arch\b",
            r"\bunder[\s-]?graduat\w*", r"\bug\b", r"\bbachelor'?s?\b"],
           ["बी.टेक", "बीटेक", "बी.ए", "(?<!एम)बीए", "बीएससी", "बी.एससी", "बीकॉम", "स्नातक(?!ोत्तर)",
            "ग्रेजुएशन", "ಬಿ.ಟೆಕ್", "ಬಿಟೆಕ್", "ಬಿ.ಇ", "ಬಿಇ", "ಬಿಎಸ್ಸಿ", "ಬಿಕಾಂ", "(?<!ಎಂ)ಬಿಎ",
            "ಪದವಿ(?!\\s*ಪೂರ್ವ)", "ಸ್ನಾತಕ(?!ೋತ್ತರ)"]),
    "Diploma": ([r"\bdiploma\b", r"\bpolytechnic\b", r"\biti\b"],
                ["डिप्लोमा", "पॉलिटेक्निक", "आईटीआई", "ಡಿಪ್ಲೊಮಾ", "ಪಾಲಿಟೆಕ್ನಿಕ್"]),
    "School": ([r"\bschool\b", r"\bclass\s*(?:[1-9]|1[0-2])(?:st|nd|rd|th)?\b",
                r"\b(?:[1-9]|1[0-2])(?:st|nd|rd|th)\s+(?:class|std|standard|grade)\b",
                r"\b(?:10|11|12)th\b", r"\bsslc\b", r"\bpuc\b", r"\bpre[\s-]?university\b",
                r"\bhigher\s+secondary\b", r"\bintermediate\b"],
               ["स्कूल", "विद्यालय", "कक्षा", "दसवीं", "बारहवीं", "10वीं", "12वीं",
                "ಶಾಲೆ", "ಪಿಯುಸಿ", "ಎಸ್ಎಸ್ಎಲ್ಸಿ", "ಪದವಿ\\s*ಪೂರ್ವ", "ತರಗತಿ"]),
}


_NOT_STUDYING_RULES = (
    [r"\bnot\s+(?:a\s+)?(?:student|studying)\b", r"\b(?:don'?t|do\s+not)\s+study\b",
     r"\bnot\s+in\s+(?:college|school)\b", r"\bdropped\s+out\b", r"\b(?:no\s+longer|stopped)\s+studying\b"],
    ["पढ़ाई नहीं", "पढ़ नहीं रहा", "पढ़ नहीं रही", "छात्र नहीं", "ಓದುತ್ತಿಲ್ಲ", "ವಿದ್ಯಾರ್ಥಿ ಅಲ್ಲ", "ವಿದ್ಯಾರ್ಥಿಯಲ್ಲ",
     "చదవడం లేదు", "చదువుకోవడం లేదు", "విద్యార్థి కాదు", "படிக்கவில்லை", "மாணவர் அல்ல"],
)
# A class number next to a percentage ("80% in 12th") is a past exam, not the current course.
_PAST_EXAM_HINT = r"%|percent|प्रतिशत|ಶೇ"
_CURRENTLY_IN_SCHOOL = r"\b(?:studying|study)\s+in\b|\bschool\b|\bpuc\b|स्कूल|ಶಾಲೆ|ಪಿಯುಸಿ|ಓದುತ್ತಿದ್ದೇನೆ"


def parse_course_level(text: str, notes: list | None = None):
    text = normalize(text)
    notes = notes if notes is not None else []
    if _find_any(text, *_NOT_STUDYING_RULES):
        return NOT_STUDYING
    found = [lvl for lvl, (en, ind) in _COURSE_RULES.items() if _find_any(text, en, ind)]
    if found == ["School"] and re.search(_PAST_EXAM_HINT, text, re.IGNORECASE) \
            and not re.search(_CURRENTLY_IN_SCHOOL, text, re.IGNORECASE):
        notes.append("course level: a class mentioned with marks is treated as a past exam")
        return None
    # "12th 85%, now in B.Tech" - the school mention is a past qualification.
    if "School" in found and len(found) > 1:
        found.remove("School")
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        notes.append(f"course level: found {', '.join(found)}; please tell me your current course")
    return None


# ---------------------------------------------------------------- disability
def parse_disability(text: str):
    text = normalize(text)
    negative = _find_any(
        text,
        [r"\b(?:no|not|without|non)[\s-]+(?:a\s+|any\s+)?(?:disab|pwd|pwbd|handicap|divyang|differently)",
         r"\b(?:don'?t|do\s+not)\s+have\s+(?:a\s+|any\s+)?disab"],
        ["विकलांग नहीं", "दिव्यांग नहीं", "कोई विकलांगता नहीं", "कोई दिव्यांगता नहीं",
         "ಅಂಗವೈಕಲ್ಯ ಇಲ್ಲ", "ಅಂಗವಿಕಲ ಅಲ್ಲ", "ಅಂಗವಿಕಲನಲ್ಲ", "ಅಂಗವಿಕಲೆಯಲ್ಲ",
         "వైకల్యం లేదు", "மாற்றுத்திறன் இல்லை", "ஊனம் இல்லை"],
    )
    if negative:
        return False
    positive = _find_any(
        text,
        [r"\b(?:disabled|disability|disabilities|pwd|pwbd|divyang|handicapped)\b",
         r"\b(?:differently|specially)[\s-]abled\b", r"\b(?:visually|hearing)\s+impaired\b"],
        ["विकलांग", "दिव्यांग", "ಅಂಗವಿಕಲ", "ವಿಕಲಚೇತನ", "ಅಂಗವೈಕಲ್ಯ", "వికలాంగ", "దివ్యాంగ",
         "మానసిక వైకల్యం", "மாற்றுத்திறனாளி", "ஊனமுற்ற"],
    )
    return True if positive else None


# ---------------------------------------------------------------- state
# Canonical name -> aliases. English aliases match on word boundaries;
# Hindi/Kannada aliases match as substrings. Short abbreviations (UP, MP, TN)
# are deliberately left out because they clash with ordinary words.
STATES = {
    "Andhra Pradesh": (["andhra pradesh", "andhra"], ["आंध्र प्रदेश", "ಆಂಧ್ರ ಪ್ರದೇಶ"]),
    "Arunachal Pradesh": (["arunachal pradesh", "arunachal"], ["अरुणाचल प्रदेश"]),
    "Assam": (["assam"], ["असम", "ಅಸ್ಸಾಂ"]),
    "Bihar": (["bihar"], ["बिहार", "ಬಿಹಾರ"]),
    "Chhattisgarh": (["chhattisgarh", "chattisgarh"], ["छत्तीसगढ़"]),
    "Goa": (["goa"], ["गोवा", "ಗೋವಾ"]),
    "Gujarat": (["gujarat"], ["गुजरात", "ಗುಜರಾತ್"]),
    "Haryana": (["haryana"], ["हरियाणा"]),
    "Himachal Pradesh": (["himachal pradesh", "himachal"], ["हिमाचल प्रदेश"]),
    "Jharkhand": (["jharkhand"], ["झारखंड", "झारखण्ड"]),
    "Karnataka": (["karnataka"], ["कर्नाटक", "ಕರ್ನಾಟಕ"]),
    "Kerala": (["kerala"], ["केरल", "ಕೇರಳ"]),
    "Madhya Pradesh": (["madhya pradesh"], ["मध्य प्रदेश", "ಮಧ್ಯ ಪ್ರದೇಶ"]),
    "Maharashtra": (["maharashtra"], ["महाराष्ट्र", "ಮಹಾರಾಷ್ಟ್ರ"]),
    "Manipur": (["manipur"], ["मणिपुर"]),
    "Meghalaya": (["meghalaya"], ["मेघालय"]),
    "Mizoram": (["mizoram"], ["मिज़ोरम", "मिजोरम"]),
    "Nagaland": (["nagaland"], ["नागालैंड"]),
    "Odisha": (["odisha", "orissa"], ["ओडिशा", "ओड़िशा", "ಒಡಿಶಾ"]),
    "Punjab": (["punjab"], ["पंजाब", "ಪಂಜಾಬ್"]),
    "Rajasthan": (["rajasthan"], ["राजस्थान", "ರಾಜಸ್ಥಾನ"]),
    "Sikkim": (["sikkim"], ["सिक्किम"]),
    "Tamil Nadu": (["tamil nadu", "tamilnadu"], ["तमिलनाडु", "तमिल नाडु", "ತಮಿಳುನಾಡು"]),
    "Telangana": (["telangana"], ["तेलंगाना", "ತೆಲಂಗಾಣ"]),
    "Tripura": (["tripura"], ["त्रिपुरा"]),
    "Uttar Pradesh": (["uttar pradesh"], ["उत्तर प्रदेश", "ಉತ್ತರ ಪ್ರದೇಶ"]),
    "Uttarakhand": (["uttarakhand", "uttaranchal"], ["उत्तराखंड", "उत्तराखण्ड"]),
    "West Bengal": (["west bengal", "bengal"], ["पश्चिम बंगाल", "ಪಶ್ಚಿಮ ಬಂಗಾಳ"]),
    "Andaman and Nicobar Islands": (["andaman", "nicobar"], ["अंडमान"]),
    "Chandigarh": (["chandigarh"], ["चंडीगढ़"]),
    "Dadra and Nagar Haveli and Daman and Diu": (["dadra", "nagar haveli", "daman", "diu"], ["दादरा"]),
    "Delhi": (["delhi", "new delhi", "nct of delhi"], ["दिल्ली", "ದೆಹಲಿ"]),
    "Jammu and Kashmir": (["jammu and kashmir", "jammu & kashmir", "j&k", "jammu", "kashmir"], ["जम्मू", "कश्मीर"]),
    "Ladakh": (["ladakh"], ["लद्दाख"]),
    "Lakshadweep": (["lakshadweep"], ["लक्षद्वीप"]),
    "Puducherry": (["puducherry", "pondicherry"], ["पुडुचेरी", "ಪುದುಚೇರಿ"]),
}


# ---------------------------------------------------------------- Telugu & Tamil vocabulary
# Added to the tables above so every parser understands Telugu (te) and Tamil (ta).
_AGE_PATTERNS += [
    _n(r"(\d{1,2})\s*(?:సంవత్సరాల|సంవత్సరాలు|ఏళ్ల|ఏళ్లు)"),
    _n(r"వయస్సు\s*:?\s*(\d{1,2})"),
    _n(r"(\d{1,2})\s*(?:வயது|வயதான|ஆண்டு)"),
    _n(r"வயது\s*:?\s*(\d{1,2})"),
]
for _cat, _words in {
    "OBC": ["ఓబీసీ", "బీసీ", "వెనుకబడిన తరగతి", "ஓபிசி", "பிற்படுத்தப்பட்ட"],
    "SC": ["ఎస్సీ", "షెడ్యూల్డ్ కులం", "ఎస్.సి", "எஸ்சி", "பட்டியல் சாதி", "ஆதிதிராவிடர்"],
    "ST": ["ఎస్టీ", "షెడ్యూల్డ్ తెగ", "గిరిజన", "எஸ்டி", "பழங்குடி"],
    "EWS": ["ఈడబ్ల్యూఎస్", "இடபிள்யூஎஸ்"],
    "General": ["జనరల్", "సాధారణ వర్గం", "ஜெனரல்", "பொதுப் பிரிவு", "பொது பிரிவு"],
    "Minority": ["మైనారిటీ", "అల్పసంఖ్యాక", "சிறுபான்மை"],
}.items():
    _CATEGORY_RULES[_cat][1].extend(_words)

for _lvl, _words in {
    "PhD": ["పీహెచ్డీ", "పిహెచ్డి", "பிஎச்டி", "முனைவர்"],
    "PG": ["ఎంటెక్", "ఎం.టెక్", "ఎంబీఏ", "పీజీ", "పోస్ట్ గ్రాడ్యుయేషన్", "எம்.டெக்", "எம்டெக்", "எம்பிஏ", "முதுகலை"],
    "UG": ["బీటెక్", "బి.టెక్", "బీఎస్సీ", "బీకాం", "(?<!ఎం)బీఏ", "ఇంజనీరింగ్ విద్యార్థి",
           "பி.டெக்", "பிடெக்", "பி.இ", "பிஇ", "பி.எஸ்சி", "பிஎஸ்சி", "பி.காம்", "பிகாம்", "(?<!எம்)பிஏ", "இளங்கலை"],
    "Diploma": ["డిప్లొమా", "పాలిటెక్నిక్", "ఐటీఐ", "டிப்ளோமா", "பாலிடெக்னிக்", "ஐடிஐ"],
    "School": ["పాఠశాల", "స్కూల్", "ఇంటర్", "తరగతి", "பள்ளி", "ஸ்கூல்", "வகுப்பு"],
}.items():
    _COURSE_RULES[_lvl][1].extend(_words)

for _state, _words in {
    # Tamil adds case endings that change the last letters ("தமிழ்நாடு" -> "தமிழ்நாட்டை"),
    # so Tamil names are matched on their stems.
    "Telangana": ["తెలంగాణ", "தெலங்கான", "தெலுங்கான"],
    "Andhra Pradesh": ["ఆంధ్రప్రదేశ్", "ఆంధ్ర ప్రదేశ్", "ఆంధ్ర", "ஆந்திர"],
    "Tamil Nadu": ["తమిళనాడు", "தமிழ்நா", "தமிழ் நாட"],
    "Karnataka": ["కర్ణాటక", "கர்நாடக"],
    "Kerala": ["కేరళ", "கேரள"],
    "Maharashtra": ["మహారాష్ట్ర", "மகாராஷ்டிர"],
    "Odisha": ["ఒడిశా", "ஒடிசா"],
    "Delhi": ["ఢిల్లీ", "டெல்லி", "தில்லி"],
    "Puducherry": ["పుదుచ్చేరి", "புதுச்சேரி"],
}.items():
    STATES[_state][1].extend(_words)


def parse_state(text: str, notes: list | None = None):
    text = normalize(text)
    notes = notes if notes is not None else []
    found = []
    for canonical, (english, indic) in STATES.items():
        en_pats = [r"(?<![\w&])" + re.escape(a) + r"(?![\w&])" for a in english]
        # Hindi aliases must not run into another Devanagari letter, so that
        # "असम" (Assam) does not match inside "असमर्थ" (unable). Kannada adds
        # case endings directly ("ಕರ್ನಾಟಕದ"), so no such check there.
        indic_pats = [re.escape(_n(a)) + (r"(?![\u0900-\u097F])" if "\u0900" <= a[0] <= "\u097F" else "")
                      for a in indic]
        if _find_any(text, en_pats, indic_pats):
            found.append(canonical)
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        notes.append(f"state: found {', '.join(found)}; please tell me the state you live in")
    return None



# ---------------------------------------------------------------- occupation
# Family words: "my father is a farmer" describes the father, not the user.
_RELATION_BEFORE = re.compile(
    r"(?:father|mother|dad|mom|mum|parents?|husband|wife|son|daughter|brother|sister|"
    + _n("पिता|पापा|माँ|माता|पति|पत्नी|बेटा|बेटी|भाई|बहन|ತಂದೆ|ತಾಯಿ|ಗಂಡ|ಹೆಂಡತಿ|ಮಗ|ಮಗಳು|ಅಣ್ಣ|ಅಕ್ಕ|"
         "నాన్న|తండ్రి|అమ్మ|తల్లి|భర్త|భార్య|కొడుకు|కూతురు|அப்பா|தந்தை|அம்மா|தாய்|கணவர்|மனைவி|மகன்|மகள்")
    + r")\S*\s*(?:is|are|was|works?|का|की|के|ಅವರು)?\s*(?:an?\s+)?\S*\s*$",
    re.IGNORECASE,
)

_OCCUPATION_RULES = {
    "Farmer": ([r"\bfarm(?:er|ing)\b", r"\bkisan\b", r"\bagricultur(?:e|ist)\b", r"\bcultivator\b"],
               ["किसान", "कृषक", "खेती करता", "खेती करती", "ರೈತ", "ಕೃಷಿಕ"]),
    "Unorganised worker": ([r"\bdaily[\s-]?wage", r"\blabou?rer\b", r"\bconstruction\s+worker\b",
                            r"\bdomestic\s+(?:worker|help)\b", r"\bmaid\b", r"\bstreet\s+vendor\b",
                            r"\bhawker\b", r"\b(?:auto|taxi|truck|cab)\s+driver\b", r"\bdriver\b",
                            r"\bma[jz]door\b", r"\bcoolie\b", r"\brickshaw\b", r"\bgig\s+worker\b",
                            r"\bdelivery\s+(?:boy|partner|agent|worker)\b", r"\btailor\b", r"\bweaver\b",
                            r"\bunorgani[sz]ed\b", r"\bworker\b"],
                           ["मजदूर", "मज़दूर", "दिहाड़ी", "ड्राइवर", "ಕೂಲಿ", "ಕಾರ್ಮಿಕ", "ಚಾಲಕ"]),
    "Salaried": ([r"\bsalaried\b", r"\b(?:government|govt|private|office|it)\s+(?:job|employee|sector)\b",
                  r"\bemployee\b", r"\bsoftware\s+(?:engineer|developer)\b", r"\bi\s+work\s+(?:at|for|in)\s+(?:a|an)\s+company\b"],
                 ["नौकरी करता", "नौकरी करती", "सरकारी कर्मचारी", "कर्मचारी", "ಸಂಬಳ", "ಉದ್ಯೋಗಿ", "ಸರ್ಕಾರಿ ನೌಕರ"]),
    "Self-employed": ([r"\bself[\s-]?employed\b", r"\bshop\s?keeper\b", r"\b(?:own|run)\s+(?:a\s+|my\s+)?(?:small\s+)?(?:shop|business)\b",
                       r"\bbusiness(?:man|woman)\b"],
                      ["दुकानदार", "दुकान चलाता", "दुकान चलाती", "व्यापारी", "व्यवसायी", "ಅಂಗಡಿ", "ವ್ಯಾಪಾರಿ", "ಸ್ವಉದ್ಯೋಗ"]),
    "Homemaker": ([r"\bhome\s?maker\b", r"\bhouse\s?wife\b", r"\bstay[\s-]at[\s-]home\b"],
                  ["गृहिणी", "हाउसवाइफ", "ಗೃಹಿಣಿ"]),
    "Unemployed": ([r"\bunemployed\b", r"\bjobless\b", r"\b(?:no|without\s+a?)\s+job\b", r"\blooking\s+for\s+(?:a\s+)?(?:job|work)\b"],
                   ["बेरोजगार", "बेरोज़गार", "नौकरी नहीं", "ನಿರುದ್ಯೋಗಿ", "ಕೆಲಸ ಇಲ್ಲ"]),
    "Retired": ([r"\bretired\b", r"\bpensioner\b"], ["सेवानिवृत्त", "रिटायर", "ನಿವೃತ್ತ"]),
    "Student": ([r"\bstudent\b", r"\bstudying\b", r"\bi\s+study\b"],
                ["विद्यार्थी", "छात्र", "छात्रा", "पढ़ाई कर", "ವಿದ್ಯಾರ್ಥಿ", "ಓದುತ್ತಿದ್ದೇನೆ"]),
}


def _find_self(text: str, english: list, indic: list) -> bool:
    """Like _find_any, but ignores matches that describe a family member
    ("my father is a farmer") or are possessive ("farmer's daughter")."""
    pats = [(p, re.IGNORECASE) for p in english] + [(_n(p), 0) for p in indic]
    for pat, flags in pats:
        for m in re.finditer(pat, text, flags):
            before = text[max(0, m.start() - 40):m.start()]
            after = text[m.end():m.end() + 3]
            if _RELATION_BEFORE.search(before) or after.startswith(("'s", "’s")):
                continue
            return True
    return False


def parse_occupation(text: str, notes: list | None = None, course_level=None):
    text = normalize(text)
    notes = notes if notes is not None else []
    found = [occ for occ, (en, ind) in _OCCUPATION_RULES.items() if _find_self(text, en, ind)]
    # "not a student" / "not studying" must not count as Student.
    if course_level == NOT_STUDYING and "Student" in found:
        found.remove("Student")
    # "unemployed worker" -> unemployed; "student, looking for a job" -> student
    if "Unemployed" in found and "Unorganised worker" in found:
        found.remove("Unorganised worker")
    if "Student" in found and "Unemployed" in found:
        found.remove("Unemployed")
    if not found and course_level and course_level != NOT_STUDYING:
        return "Student"            # "B.Tech, 3rd year" -> a student
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        notes.append(f"occupation: found {', '.join(found)}; please tell me your main occupation")
    return None


# ---------------------------------------------------------------- yes / no
_YES = (r"^\s*(?:yes|yeah|yep|y|haan|ha|han|ji|sure|correct|of course|avunu|aam)\b|"
        + _n(r"^\s*(?:हाँ|हां|जी हाँ|जी|ಹೌದು|ಹೂಂ|ಇದೆ|అవును|ఔను|ఉంది|ஆம்|ஆமாம்|உண்டு|இருக்கு)"))
_NO = (r"^\s*(?:no|nope|n|nahi|nahin|not really|ledu|illai)\b|"
       + _n(r"^\s*(?:नहीं|ना|जी नहीं|ಇಲ್ಲ|ಇಲ್ಲಾ|కాదు|లేదు|இல்லை)"))


def parse_yes_no(text: str):
    text = normalize(text).lower()
    if re.search(_NO, text, re.IGNORECASE):
        return False
    if re.search(_YES, text, re.IGNORECASE):
        return True
    return None


# ---------------------------------------------------------------- land size
_ACRES_PER_HECTARE = 2.471     # 1 hectare = 2.471 acres
_GUNTAS_PER_ACRE = 40          # Karnataka land measure


def parse_land_hectares(text: str):
    """'3 acres', '1.5 hectare', '20 guntas', '2 ಎಕರೆ' -> hectares, else None."""
    text = normalize(text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(hectares?|ha\b|acres?|guntas?|" + _n("हेक्टेयर|एकड़|ಹೆಕ್ಟೇರ್|ಎಕರೆ|ಗುಂಟೆ|హెక్టార్|ఎకర|ஹெக்டேர்|ஏக்கர்") + ")",
                  text, re.IGNORECASE)
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2).lower()
    if unit.startswith(("hectare", "ha", _n("हेक्टेयर"), _n("ಹೆಕ್ಟೇರ್"), _n("హెక్టార్"), _n("ஹெக்டேர்"))):
        return value
    if unit.startswith(("gunta", _n("ಗುಂಟೆ"))):
        return value / _GUNTAS_PER_ACRE / _ACRES_PER_HECTARE
    return value / _ACRES_PER_HECTARE


# ---------------------------------------------------------------- yes/no facts from free text
# For each requirement key: (negative patterns, positive patterns), English + Indian script.
# Negative patterns are checked first ("no LPG connection" contains "LPG connection").
_REQ_RULES = {
    "owns_farmland": (
        ([r"\blandless\b", r"\bno\s+(?:farm\s?)?land\b", r"\b(?:don'?t|do\s+not)\s+own\s+(?:any\s+)?(?:farm\s?)?land\b", r"\btenant\s+farmer\b"],
         ["भूमिहीन", "ज़मीन नहीं", "जमीन नहीं", "ಜಮೀನು ಇಲ್ಲ", "ಭೂಮಿ ಇಲ್ಲ"]),
        ([r"\b(?:own|have|has)\s+(?:\d+(?:\.\d+)?\s*)?(?:acres?|hectares?|guntas?)\b",
          r"\b\d+(?:\.\d+)?\s*(?:acres?|hectares?|guntas?)\s+(?:of\s+)?(?:farm\s?)?land\b",
          r"\b(?:my|our)\s+(?:own\s+)?(?:farm\s?land|land|farm)\b", r"\bown\s+(?:farm\s?)?land\b"],
         ["ज़मीन है", "जमीन है", "एकड़", "ಜಮೀನು ಇದೆ", "ಎಕರೆ", "ಗುಂಟೆ"]),
    ),
    "is_income_tax_payer": (
        ([r"\b(?:don'?t|do\s+not|never)\s+(?:pay|file)\s+(?:any\s+)?(?:income\s+)?tax", r"\bnot\s+an?\s+(?:income\s+)?tax\s?payer\b",
          r"\bno\s+income\s+tax\b"],
         ["आयकर नहीं", "इनकम टैक्स नहीं", "ಆದಾಯ ತೆರಿಗೆ ಕಟ್ಟುವುದಿಲ್ಲ", "ತೆರಿಗೆ ಪಾವತಿಸುವುದಿಲ್ಲ"]),
        ([r"\b(?:i|we)\s+(?:pay|file)\s+(?:income\s+)?tax", r"\bincome\s?tax\s?payer\b", r"\bfile\s+(?:my\s+)?itr\b"],
         ["आयकर देता", "आयकर देती", "इनकम टैक्स भरता", "इनकम टैक्स भरती", "ಆದಾಯ ತೆರಿಗೆ ಕಟ್ಟುತ್ತೇನೆ"]),
    ),
    "is_epfo_esic_nps_member": (
        ([r"\b(?:no|not\s+(?:a\s+member\s+of|in|covered\s+(?:by|under)|enrolled\s+in)|without)\s+(?:the\s+)?(?:epfo?|pf|esic?|nps)\b",
          r"\bnot\s+(?:an?\s+)?(?:epfo?|pf|esic?|nps)\s+(?:member|subscriber|account\s+holder)\b",
          r"\b(?:don'?t|do\s+not|doesn'?t)\s+have\s+(?:an?\s+)?(?:epfo?|pf|esic?|nps)\b"],
         ["पीएफ नहीं", "ಪಿಎಫ್ ಇಲ್ಲ"]),
        ([r"\b(?:epfo?|esic?|nps)\b", r"\b(?:have|has|my)\s+pf\b", r"\bpf\s+(?:account|deduct)"],
         ["पीएफ कटता", "ಪಿಎಫ್ ಇದೆ"]),
    ),
    "has_bank_account": (
        ([r"\b(?:no|without|don'?t\s+have\s+a?)\s+bank\s+account\b"], ["बैंक खाता नहीं", "ಬ್ಯಾಂಕ್ ಖಾತೆ ಇಲ್ಲ"]),
        ([r"\bbank\s+account\b", r"\bsavings\s+account\b", r"\bjan\s?dhan\b", r"\bpost\s+office\s+account\b"],
         ["बैंक खाता", "ಬ್ಯಾಂಕ್ ಖಾತೆ"]),
    ),
    "has_bpl_card": (
        ([r"\bapl\s+(?:card|ration)", r"\b(?:no|not)\s+(?:a\s+)?bpl\b"], ["एपीएल", "बीपीएल नहीं", "ಎಪಿಎಲ್", "ಬಿಪಿಎಲ್ ಇಲ್ಲ"]),
        ([r"\bbpl\b", r"\bantyodaya\b", r"\baay\s+card\b", r"\bbelow\s+(?:the\s+)?poverty\s+line\b"],
         ["बीपीएल", "अंत्योदय", "गरीबी रेखा से नीचे", "ಬಿಪಿಎಲ್", "ಅಂತ್ಯೋದಯ"]),
    ),
    "is_pregnant_or_lactating": (
        ([r"\bnot\s+pregnant\b"], ["गर्भवती नहीं", "ಗರ್ಭಿಣಿ ಅಲ್ಲ"]),
        ([r"\bpregnant\b", r"\bexpecting\s+(?:a\s+)?baby\b", r"\bbreast\s?feeding\b", r"\blactating\b", r"\bnew\s+mother\b"],
         ["गर्भवती", "स्तनपान", "ಗರ್ಭಿಣಿ", "ಹಾಲುಣಿಸು"]),
    ),
    "household_has_lpg": (
        ([r"\bno\s+(?:lpg|gas)\s+(?:connection|cylinder)\b", r"\b(?:cook|cooking)\s+(?:on|with)\s+(?:wood|firewood|chulha|kerosene)\b"],
         ["गैस कनेक्शन नहीं", "चूल्हे पर", "लकड़ी पर", "ಗ್ಯಾಸ್ ಸಂಪರ್ಕ ಇಲ್ಲ", "ಸೌದೆ ಒಲೆ"]),
        ([r"\b(?:have|has|got)\s+(?:an?\s+)?(?:lpg|gas)\s+(?:connection|cylinder)\b"],
         ["गैस कनेक्शन है", "ಗ್ಯಾಸ್ ಸಂಪರ್ಕ ಇದೆ"]),
    ),
    "owns_pucca_house": (
        ([r"\bno\s+(?:pucca|own|permanent)\s+house\b", r"\b(?:don'?t|do\s+not)\s+own\s+a\s+house\b", r"\bhomeless\b", r"\bkutcha\s+house\b"],
         ["अपना घर नहीं", "पक्का मकान नहीं", "कच्चा मकान", "ಸ್ವಂತ ಮನೆ ಇಲ್ಲ", "ಪಕ್ಕಾ ಮನೆ ಇಲ್ಲ"]),
        ([r"\bown\s+(?:a\s+)?(?:pucca\s+)?house\b", r"\bpucca\s+house\b"], ["पक्का मकान है", "ಸ್ವಂತ ಮನೆ ಇದೆ"]),
    ),
    "lives_in_urban_area": (
        ([r"\bvillage\b", r"\brural\b"], ["गाँव", "गांव", "ग्रामीण", "ಹಳ್ಳಿ", "ಗ್ರಾಮ"]),
        ([r"\b(?:city|town|urban)\b"], ["शहर", "ಪಟ್ಟಣ", "ನಗರದಲ್ಲಿ"]),
    ),
    "is_woman_head_of_household": (
        ([r"\bnot\s+(?:the\s+)?head\s+of\s+(?:the\s+)?(?:family|household)\b"], ["मुखिया नहीं", "ಮುಖ್ಯಸ್ಥೆ ಅಲ್ಲ"]),
        ([r"\bhead\s+of\s+(?:the\s+|my\s+)?(?:family|household)\b"], ["परिवार की मुखिया", "ಕುಟುಂಬದ ಮುಖ್ಯಸ್ಥೆ"]),
    ),
}


for _occ, _words in {
    "Farmer": ["రైతు", "వ్యవసాయం చేస్తా", "விவசாயி", "விவசாயம் செய்கி"],
    "Unorganised worker": ["కూలీ", "కార్మికుడు", "కార్మికురాలు", "డ్రైవర్", "கூலி", "தொழிலாளி", "ஓட்டுநர்"],
    "Salaried": ["ప్రభుత్వ ఉద్యోగి", "ఉద్యోగం చేస్తున్నా", "జీతం పొందే", "அரசு ஊழியர்", "சம்பளம் பெறும்", "ஊழியர்"],
    "Self-employed": ["దుకాణం", "వ్యాపారం", "స్వయం ఉపాధి", "கடை நடத்து", "வியாபாரம்", "சுயதொழில்"],
    "Homemaker": ["గృహిణి", "இல்லத்தரசி"],
    "Unemployed": ["నిరుద్యోగి", "ఉద్యోగం లేదు", "வேலையில்லா", "வேலை இல்லை"],
    "Retired": ["పదవీ విరమణ", "రిటైర్", "ஓய்வு பெற்ற"],
    "Student": ["విద్యార్థి", "విద్యార్థిని", "చదువుతున్నా", "மாணவர்", "மாணவி", "படிக்கிறேன்"],
}.items():
    _OCCUPATION_RULES[_occ][1].extend(_words)

for _key, (_neg, _pos) in {
    "owns_farmland": (["భూమి లేదు", "భూమిలేని", "நிலம் இல்லை", "நிலமற்ற"],
                      ["ఎకరాలు", "ఎకరం", "భూమి ఉంది", "ஏக்கர்", "நிலம் உள்ளது", "நிலம் இருக்கு"]),
    "is_income_tax_payer": (["ఆదాయపు పన్ను చెల్లించను", "పన్ను కట్టను", "வருமான வரி செலுத்துவதில்லை", "வரி கட்டுவதில்லை"],
                            ["ఆదాయపు పన్ను చెల్లిస్తా", "வருமான வரி செலுத்துகிறேன்"]),
    "is_epfo_esic_nps_member": (["పీఎఫ్ లేదు", "பிஎஃப் இல்லை"], ["పీఎఫ్ ఉంది", "பிஎஃப் உள்ளது"]),
    "has_bank_account": (["బ్యాంకు ఖాతా లేదు", "வங்கிக் கணக்கு இல்லை", "வங்கி கணக்கு இல்லை"],
                         ["బ్యాంకు ఖాతా", "வங்கிக் கணக்கு", "வங்கி கணக்கு"]),
    "has_bpl_card": (["ఏపీఎల్", "బీపీఎల్ లేదు", "பிபிஎல் இல்லை"], ["బీపీఎల్", "అంత్యోదయ", "பிபிஎல்", "அந்த்யோதயா"]),
    "is_pregnant_or_lactating": (["గర్భిణీ కాదు", "கர்ப்பிணி இல்லை"],
                                 ["గర్భిణీ", "గర్భవతి", "పాలిచ్చే", "கர்ப்பிணி", "கர்ப்பமாக", "பாலூட்டும்"]),
    "household_has_lpg": (["గ్యాస్ కనెక్షన్ లేదు", "எரிவாயு இணைப்பு இல்லை", "கேஸ் இணைப்பு இல்லை"],
                          ["గ్యాస్ కనెక్షన్ ఉంది", "எரிவாயு இணைப்பு உள்ளது"]),
    "owns_pucca_house": (["సొంత ఇల్లు లేదు", "పక్కా ఇల్లు లేదు", "சொந்த வீடு இல்லை"], ["సొంత ఇల్లు ఉంది", "சொந்த வீடு உள்ளது"]),
    "lives_in_urban_area": (["గ్రామం", "పల్లె", "கிராமம்", "கிராமத்தில்"], ["పట్టణం", "నగరం", "நகரம்", "நகரத்தில்", "பட்டணம்"]),
    "is_woman_head_of_household": (["కుటుంబ పెద్ద కాదు", "குடும்பத் தலைவி இல்லை"], ["కుటుంబ పెద్ద", "குடும்பத் தலைவி"]),
}.items():
    _REQ_RULES[_key][0][1].extend(_neg)
    _REQ_RULES[_key][1][1].extend(_pos)


def parse_requirements(text: str) -> dict:
    """Yes/no facts stated in free text. Only clearly stated facts are returned."""
    text = normalize(text)
    found = {}
    for key, ((neg_en, neg_in), (pos_en, pos_in)) in _REQ_RULES.items():
        if _find_any(text, neg_en, neg_in):
            found[key] = False
        elif _find_any(text, pos_en, pos_in):
            found[key] = True
    # Land size -> the 2-hectare rule (only when an area is actually given).
    hectares = parse_land_hectares(text)
    if hectares is not None and found.get("owns_farmland") is not False:
        found["owns_farmland"] = True
        found["landholding_up_to_2_hectares"] = hectares <= 2
    # A daughter's age: "daughter aged 4", "my 6 year old daughter", "बेटी 3 साल".
    m = re.search(r"(?:daughter|baby\s+girl|" + _n("बेटी|ಮಗಳು|కూతురు|కుమార్తె|மகள்") + r")\D{0,25}?(\d{1,2})|(\d{1,2})\D{0,25}?(?:daughter|" + _n("बेटी|ಮಗಳು|కూతురు|కుమార్తె|மகள்") + ")",
                  text, re.IGNORECASE)
    if m:
        found["has_daughter_under_10"] = int(m.group(1) or m.group(2)) < 10
    elif re.search(r"\bbaby\s+girl\b|\bnew\s?born\s+(?:daughter|girl)\b", text, re.IGNORECASE):
        found["has_daughter_under_10"] = True
    elif re.search(r"\bno\s+daughters?\b", text, re.IGNORECASE):
        found["has_daughter_under_10"] = False
    return found


BOOLEAN_FIELDS = set(REQUIREMENT_KEYS) | {"disability"}

# ---------------------------------------------------------------- regex mode
def extract_regex(text: str, expected_field: str | None = None) -> Extraction:
    """Offline extraction. `expected_field` is the field we just asked about,
    which lets a bare reply like "21" or "general" be understood."""
    notes: list[str] = []
    p = empty_profile()
    p["family_income"] = parse_income(text, notes, bare_number_ok=expected_field == "family_income")
    p["age"] = parse_age(text, bare_number_ok=expected_field == "age")
    p["marks_percent"] = parse_marks(text, notes)
    p["category"] = parse_category(text, notes, expecting=expected_field == "category")
    p["gender"] = parse_gender(text)
    p["course_level"] = parse_course_level(text, notes)
    p["disability"] = parse_disability(text)
    p["state"] = parse_state(text, notes)
    p["occupation"] = parse_occupation(text, notes, p["course_level"])
    p.update(parse_requirements(text))
    if p.get("is_pregnant_or_lactating") and p["gender"] is None:
        p["gender"] = "Female"      # follows logically; not a guess

    # Short answers to the question we just asked.
    if expected_field in BOOLEAN_FIELDS and p.get(expected_field) is None:
        p[expected_field] = parse_yes_no(text)
    if expected_field == "gender" and p["gender"] is None:
        bare = normalize(text).strip(" .!").lower()
        p["gender"] = {"f": "Female", "m": "Male"}.get(bare)
    if expected_field == "marks_percent" and p["marks_percent"] is None:
        m = re.fullmatch(r"\s*(\d{1,3}(?:\.\d+)?)\s*", normalize(text))
        if m and 0 <= float(m.group(1)) <= 100:
            v = float(m.group(1))
            p["marks_percent"] = int(v) if v.is_integer() else v
    if expected_field == "occupation" and p["occupation"] is None and p["course_level"] == NOT_STUDYING:
        notes.append("occupation: 'not studying' does not say what you do")
    return Extraction(profile=p, notes=notes, mode="regex")


# ---------------------------------------------------------------- LLM mode
LLM_SYSTEM_PROMPT = """You extract a person's profile from their message for an Indian government-scheme eligibility tool.
Return ONLY a JSON object with exactly these keys:
  "age": integer or null
  "state": the Indian state/UT name in English, or null
  "category": one of "General","OBC","SC","ST","EWS","Minority", or null
  "gender": "Female", "Male", or null
  "family_income": annual family income in rupees as an integer, or null
  "course_level": one of "School","Diploma","UG","PG","PhD","Not studying", or null
  "marks_percent": previous exam percentage as a number, or null
  "disability": true, false, or null
  "occupation": one of {occupations}, or null
  plus these yes/no facts, each true, false, or null: {req_keys}
Rules: use null whenever the message does not clearly state a value. Never guess or infer.
1 lakh = 100000, 1 crore = 10000000. Convert monthly income to annual (x12) only if the message says it is monthly.
Do not convert CGPA to percentage. A family member's job ("my father is a farmer") is not the user's occupation.
The message may be in English, Hindi or Kannada.{hint}"""


def llm_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def clean_llm_profile(raw: dict, notes: list) -> dict:
    """Validate every field the LLM returned; anything invalid becomes None."""
    p = empty_profile()
    if not isinstance(raw, dict):
        notes.append("llm: response was not a JSON object")
        return p

    def num(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    age = num(raw.get("age"))
    p["age"] = int(age) if age is not None and 5 <= age <= 99 else None
    income = num(raw.get("family_income"))
    p["family_income"] = int(income) if income is not None and income >= 0 else None
    marks = num(raw.get("marks_percent"))
    p["marks_percent"] = marks if marks is not None and 0 <= marks <= 100 else None
    p["category"] = raw.get("category") if raw.get("category") in CATEGORIES else None
    p["gender"] = raw.get("gender") if raw.get("gender") in ("Female", "Male") else None
    p["course_level"] = raw.get("course_level") if raw.get("course_level") in COURSE_LEVELS + [NOT_STUDYING] else None
    p["disability"] = raw.get("disability") if isinstance(raw.get("disability"), bool) else None
    state = raw.get("state")
    p["state"] = parse_state(state) if isinstance(state, str) else None   # map to canonical name
    p["occupation"] = raw.get("occupation") if raw.get("occupation") in OCCUPATIONS else None
    for key in REQUIREMENT_KEYS:
        p[key] = raw.get(key) if isinstance(raw.get(key), bool) else None
    for key, value in raw.items():
        if key in p and value is not None and p[key] is None:
            notes.append(f"llm: ignored invalid value for {key}: {value!r}")
    return p


def extract_llm(text: str, expected_field: str | None = None, client=None) -> Extraction:
    """LLM extraction. Falls back to regex mode on any error."""
    notes: list[str] = []
    try:
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        hint = f"\nThe user is answering a question about: {expected_field}." if expected_field else ""
        response = client.messages.create(
            model=os.environ.get("LOKSATHI_MODEL", DEFAULT_MODEL),
            max_tokens=300,
            system=LLM_SYSTEM_PROMPT.format(hint=hint, occupations=", ".join(f'"{o}"' for o in OCCUPATIONS),
                                            req_keys=", ".join(REQUIREMENT_KEYS)),
            messages=[{"role": "user", "content": text}],
        )
        raw_text = response.content[0].text.strip()
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        raw = json.loads(match.group(0)) if match else None
        return Extraction(profile=clean_llm_profile(raw, notes), notes=notes, mode="llm")
    except Exception as exc:  # network error, bad JSON, missing package...
        fallback = extract_regex(text, expected_field)
        fallback.notes.insert(0, f"llm unavailable ({type(exc).__name__}); used offline parser")
        return fallback


def extract(text: str, expected_field: str | None = None, use_llm: bool | None = None) -> Extraction:
    """Main entry point. use_llm=None means 'use the LLM if it is configured'."""
    if use_llm is None:
        use_llm = llm_available()
    return extract_llm(text, expected_field) if use_llm else extract_regex(text, expected_field)
