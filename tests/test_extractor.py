"""Tests for the offline extractor (src/extractor.py), incl. Hindi and Kannada."""
import json

import pytest

from src.extractor import (clean_llm_profile, extract_llm, extract_regex, parse_age, parse_category,
                           parse_course_level, parse_disability, parse_gender, parse_income,
                           parse_marks, parse_state)


# --- income ------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("family income 3 lakh", 300000),
    ("income is 3,00,000", 300000),
    ("Rs 2.5L", 250000),
    ("Rs. 2.5 lakhs per annum", 250000),
    ("₹250000", 250000),
    ("our income is 2,50,000/-", 250000),
    ("family earns 4.5 LPA", 450000),
    ("income 1.2 crore", 12000000),
    ("income 80k", 80000),
    ("my family income is 300000", 300000),
    ("father earns 20000 per month", 240000),          # monthly -> yearly
    ("परिवार की आय 3 लाख है", 300000),
    ("आय ३ लाख", 300000),                               # Devanagari digits
    ("ನಮ್ಮ ಕುಟುಂಬದ ಆದಾಯ 2.5 ಲಕ್ಷ", 250000),
    ("ಆದಾಯ ೨ ಲಕ್ಷ", 200000),                            # Kannada digits
    ("I am 21 years old", None),                       # no income at all
    ("income not sure, I'm 21", None),
])
def test_parse_income(text, expected):
    assert parse_income(text) == expected


def test_income_ambiguity_is_not_guessed():
    notes = []
    assert parse_income("Rs 2 lakh or maybe Rs 3 lakh", notes) is None
    assert notes


def test_bare_income_only_when_asked_and_large_enough():
    assert parse_income("300000") is None
    assert parse_income("300000", bare_number_ok=True) == 300000
    assert parse_income("3", bare_number_ok=True) is None   # 3 what? never assume


# --- age -----------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("I'm a 21-year-old B.Tech student", 21),
    ("I am 19 years old", 19),
    ("age: 22", 22),
    ("aged 18, from Kerala", 18),
    ("I am 20, OBC", 20),
    ("मेरी उम्र 20 साल है", 20),
    ("मैं 22 वर्ष का हूँ", 22),
    ("ನನಗೆ 21 ವರ್ಷ", 21),
    ("ವಯಸ್ಸು ೧೯", 19),
    ("2nd year B.Tech student", None),
    ("a 4 years course", None),
    ("I scored 85%", None),
])
def test_parse_age(text, expected):
    assert parse_age(text) == expected


def test_bare_age_only_when_asked():
    assert parse_age("21") is None
    assert parse_age("21", bare_number_ok=True) == 21


# --- category ------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("OBC category", "OBC"),
    ("I belong to the SC community", "SC"),
    ("I am ST", "ST"),
    ("I am from general category", "General"),
    ("EWS", "EWS"),
    ("minority student", "Minority"),
    ("Scheduled Tribe", "ST"),
    ("B.Sc student", None),                  # 'Sc' in B.Sc is not SC
    ("1st year student", None),              # 'st' in 1st is not ST
    ("मैं ओबीसी श्रेणी से हूँ", "OBC"),
    ("अनुसूचित जाति", "SC"),
    ("अनुसूचित जनजाति", "ST"),
    ("पिछड़ा वर्ग", "OBC"),
    ("ನಾನು ಪರಿಶಿಷ್ಟ ಜಾತಿ", "SC"),
    ("ಪರಿಶಿಷ್ಟ ಪಂಗಡ", "ST"),
    ("ಹಿಂದುಳಿದ ವರ್ಗ", "OBC"),
])
def test_parse_category(text, expected):
    assert parse_category(text) == expected


def test_conflicting_categories_are_not_guessed():
    notes = []
    assert parse_category("OBC or SC", notes) is None and notes


def test_bare_category_when_asked():
    assert parse_category("general") is None
    assert parse_category("general", expecting=True) == "General"
    assert parse_category("sc", expecting=True) == "SC"
    assert parse_category("सामान्य", expecting=True) == "General"


# --- course level ----------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("B.Tech student", "UG"),
    ("doing BSc", "UG"),
    ("MBBS 2nd year", "UG"),
    ("M.Tech in CSE", "PG"),
    ("MBA student", "PG"),
    ("PhD scholar", "PhD"),
    ("diploma in mechanical", "Diploma"),
    ("ITI student", "Diploma"),
    ("class 10", "School"),
    ("studying in 2nd PUC", "School"),
    ("got 85% in 12th, now doing B.Tech", "UG"),   # school = past qualification
    ("मैं बीटेक कर रहा हूँ", "UG"),
    ("एमबीए", "PG"),                                # not confused with बीए
    ("स्नातकोत्तर", "PG"),
    ("ನಾನು ಬಿ.ಟೆಕ್ ವಿದ್ಯಾರ್ಥಿ", "UG"),
    ("ಪದವಿ ಪೂರ್ವ ಕಾಲೇಜು", "School"),                # pre-university, not degree
    ("ಸ್ನಾತಕೋತ್ತರ", "PG"),
    ("I am a student", None),
    ("I got 80% in 12th", None),                     # past exam, not the current course
    ("studying in class 12, got 85% in 10th", "School"),
    ("I am not studying", "Not studying"),
    ("I am a farmer, not a student", "Not studying"),
    ("मैं पढ़ाई नहीं कर रहा", "Not studying"),
    ("ನಾನು ಓದುತ್ತಿಲ್ಲ", "Not studying"),
])
def test_parse_course_level(text, expected):
    assert parse_course_level(text) == expected


def test_conflicting_course_levels():
    assert parse_course_level("B.Tech and M.Tech") is None


# --- state / gender / marks / disability ------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("from Karnataka", "Karnataka"),
    ("I live in tamil nadu", "Tamil Nadu"),
    ("New Delhi", "Delhi"),
    ("Orissa", "Odisha"),
    ("मैं उत्तर प्रदेश से हूँ", "Uttar Pradesh"),
    ("ನಾನು ಕರ್ನಾಟಕದವನು", "Karnataka"),
    ("मैं असमर्थ हूँ", None),                        # 'असम' inside another word
    ("born in Bihar, live in Kerala", None),          # ambiguous
])
def test_parse_state(text, expected):
    assert parse_state(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("I am a girl", "Female"), ("female student", "Female"), ("I'm a man", "Male"),
    ("मैं एक लड़की हूँ", "Female"), ("ನಾನು ಹುಡುಗಿ", "Female"), ("ನಾನು ಹುಡುಗ", "Male"),
    ("I am a student", None),
])
def test_parse_gender(text, expected):
    assert parse_gender(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("I scored 85% in 12th", 85), ("72.5 percent", 72.5), ("90 प्रतिशत", 90), ("ಶೇ 88", 88),
    ("CGPA 8.5", None), ("85% in 10th and 90% in 12th", None),
])
def test_parse_marks(text, expected):
    assert parse_marks(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("I am a person with disability", True), ("PwD candidate", True), ("दिव्यांग", True),
    ("ನಾನು ವಿಕಲಚೇತನ", True), ("no disability", False), ("I don't have any disability", False),
    ("विकलांग नहीं", False), ("I am a student", None),
])
def test_parse_disability(text, expected):
    assert parse_disability(text) == expected


# --- full sentence -------------------------------------------------------------
def test_spec_example_sentence():
    p = extract_regex("I'm a 21-year-old B.Tech student from Karnataka, OBC category, family income 3 lakh").profile
    assert {k: v for k, v in p.items() if v is not None} == {
        "age": 21, "state": "Karnataka", "category": "OBC", "family_income": 300000,
        "course_level": "UG", "occupation": "Student"}


def test_hindi_sentence():
    p = extract_regex("मैं बिहार से 20 साल की लड़की हूँ, अनुसूचित जाति, बीए कर रही हूँ, परिवार की आय 1.5 लाख").profile
    assert (p["state"], p["age"], p["gender"], p["category"], p["course_level"], p["family_income"]) == \
        ("Bihar", 20, "Female", "SC", "UG", 150000)


def test_kannada_sentence():
    p = extract_regex("ನಾನು ಕರ್ನಾಟಕದ 19 ವರ್ಷದ ಹುಡುಗಿ, ಹಿಂದುಳಿದ ವರ್ಗ, ಡಿಪ್ಲೊಮಾ, ಕುಟುಂಬದ ಆದಾಯ 2 ಲಕ್ಷ").profile
    assert (p["state"], p["age"], p["gender"], p["category"], p["course_level"], p["family_income"]) == \
        ("Karnataka", 19, "Female", "OBC", "Diploma", 200000)


def test_nothing_is_invented_from_empty_text():
    assert all(v is None for v in extract_regex("hello").profile.values())


# --- LLM mode (with a fake client, no network) ------------------------------------
class FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.messages = self

    def create(self, **kwargs):
        class Block:
            text = self.reply
        class Resp:
            content = [Block()]
        return Resp()


def test_llm_output_is_validated():
    reply = json.dumps({"age": 21, "state": "karnataka", "category": "BC", "gender": "Female",
                        "family_income": 300000, "course_level": "B.Tech", "marks_percent": 150,
                        "disability": "no"})
    ex = extract_llm("anything", client=FakeClient(reply))
    assert ex.mode == "llm"
    assert ex.profile["state"] == "Karnataka" and ex.profile["age"] == 21
    # invalid values are dropped, never kept
    assert ex.profile["category"] is None and ex.profile["course_level"] is None
    assert ex.profile["marks_percent"] is None and ex.profile["disability"] is None


def test_llm_failure_falls_back_to_regex():
    ex = extract_llm("income 3 lakh", client=FakeClient("not json at all"))
    # bad JSON -> clean_llm_profile gets None -> all None, but no crash
    assert ex.mode == "llm" and ex.profile["family_income"] is None

    class Broken:
        @property
        def messages(self):
            raise ConnectionError("offline")
    ex = extract_llm("income 3 lakh", client=Broken())
    assert ex.mode == "regex" and ex.profile["family_income"] == 300000


def test_clean_llm_profile_rejects_non_dict():
    notes = []
    assert all(v is None for v in clean_llm_profile(["x"], notes).values()) and notes


# --- general public: occupation, yes/no, requirements --------------------------------
from src.extractor import parse_land_hectares, parse_occupation, parse_requirements, parse_yes_no  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    ("I am a farmer", "Farmer"), ("I am a 40 yr old farmer", "Farmer"),
    ("daily wage labourer", "Unorganised worker"), ("I drive an auto, auto driver", "Unorganised worker"),
    ("I work as a software engineer", "Salaried"), ("I run a small shop", "Self-employed"),
    ("I am a housewife", "Homemaker"), ("unemployed graduate", "Unemployed"),
    ("retired teacher", "Retired"), ("B.Tech 3rd year", "Student"),
    ("मैं किसान हूँ", "Farmer"), ("मैं मज़दूर हूँ", "Unorganised worker"), ("मैं गृहिणी हूँ", "Homemaker"),
    ("ನಾನು ರೈತ", "Farmer"), ("ನಾನು ಗೃಹಿಣಿ", "Homemaker"), ("ನಾನು ನಿರುದ್ಯೋಗಿ", "Unemployed"),
    ("my father is a farmer, I am a B.Tech student", "Student"),   # father's job is not mine
    ("I am a farmer's daughter", None),
    ("I am not studying", None),
])
def test_parse_occupation(text, expected):
    from src.extractor import parse_course_level
    assert parse_occupation(text, course_level=parse_course_level(text)) == expected


@pytest.mark.parametrize("text,expected", [
    ("yes", True), ("Yeah", True), ("haan", True), ("हाँ", True), ("ಹೌದು", True),
    ("no", False), ("nahi", False), ("नहीं", False), ("ಇಲ್ಲ", False), ("maybe", None),
])
def test_parse_yes_no(text, expected):
    assert parse_yes_no(text) == expected


@pytest.mark.parametrize("text,ha", [
    ("2 hectares", 2.0), ("5 acres", 5 / 2.471), ("40 guntas", 1 / 2.471), ("2 ಎಕರೆ", 2 / 2.471), ("no land", None),
])
def test_land_conversion(text, ha):
    got = parse_land_hectares(text)
    assert (got is None and ha is None) or abs(got - ha) < 1e-9


@pytest.mark.parametrize("text,key,expected", [
    ("I own 3 acres of land", "landholding_up_to_2_hectares", True),     # 3 acres = 1.2 ha
    ("we have 6 acres", "landholding_up_to_2_hectares", False),          # 6 acres = 2.4 ha
    ("I am landless", "owns_farmland", False),
    ("I don't pay income tax", "is_income_tax_payer", False),
    ("I pay income tax", "is_income_tax_payer", True),
    ("no PF, no ESIC", "is_epfo_esic_nps_member", False),
    ("we have a BPL card", "has_bpl_card", True), ("we have an APL card", "has_bpl_card", False),
    ("I am pregnant", "is_pregnant_or_lactating", True),
    ("no LPG connection, we cook on firewood", "household_has_lpg", False),
    ("we don't own a house", "owns_pucca_house", False),
    ("I live in a village", "lives_in_urban_area", False),
    ("I have a 4 year old daughter", "has_daughter_under_10", True),
    ("my daughter is 12", "has_daughter_under_10", False),
    ("बीपीएल कार्ड है", "has_bpl_card", True), ("ಬಿಪಿಎಲ್ ಚೀಟಿ ಇದೆ", "has_bpl_card", True),
    ("गर्भवती हूँ", "is_pregnant_or_lactating", True),
])
def test_parse_requirements(text, key, expected):
    assert parse_requirements(text).get(key) == expected


def test_pregnancy_implies_female():
    assert extract_regex("I am pregnant").profile["gender"] == "Female"


def test_yes_no_answer_to_a_followup_question():
    assert extract_regex("yes", expected_field="has_bpl_card").profile["has_bpl_card"] is True
    assert extract_regex("ಇಲ್ಲ", expected_field="owns_pucca_house").profile["owns_pucca_house"] is False
    assert extract_regex("f", expected_field="gender").profile["gender"] == "Female"
    assert extract_regex("82", expected_field="marks_percent").profile["marks_percent"] == 82


# --- Telugu and Tamil -----------------------------------------------------------------
def test_telugu_full_sentence():
    p = extract_regex("నేను తెలంగాణకు చెందిన 21 సంవత్సరాల బీటెక్ విద్యార్థిని, బీసీ, కుటుంబ ఆదాయం 2 లక్షలు").profile
    assert (p["state"], p["age"], p["course_level"], p["category"], p["family_income"], p["gender"], p["occupation"]) == \
        ("Telangana", 21, "UG", "OBC", 200000, "Female", "Student")


def test_tamil_full_sentence():
    p = extract_regex("நான் தமிழ்நாட்டைச் சேர்ந்த 40 வயது விவசாயி, 3 ஏக்கர் நிலம் உள்ளது, பிற்படுத்தப்பட்ட பிரிவு, ஆண்டு வருமானம் 1.5 லட்சம்").profile
    assert (p["state"], p["age"], p["occupation"], p["category"], p["family_income"]) == \
        ("Tamil Nadu", 40, "Farmer", "OBC", 150000)
    assert p["owns_farmland"] is True and p["landholding_up_to_2_hectares"] is True   # 3 acres = 1.2 ha


@pytest.mark.parametrize("text,field,expected", [
    ("ఆదాయం ౨ లక్షలు", "family_income", 200000),          # Telugu digits
    ("வருமானம் ௨ லட்சம்", "family_income", 200000),        # Tamil digits
    ("నెలకు 15 వేల జీతం", "family_income", 180000),          # monthly -> yearly
    ("வயது 35", "age", 35), ("35 வயது", "age", 35), ("వయస్సు 19", "age", 19),
    ("నేను గృహిణి", "occupation", "Homemaker"), ("நான் இல்லத்தரசி", "occupation", "Homemaker"),
    ("నేను నిరుద్యోగి", "occupation", "Unemployed"), ("நான் கூலித் தொழிலாளி", "occupation", "Unorganised worker"),
    ("ఎస్సీ", "category", "SC"), ("பழங்குடி", "category", "ST"),
    ("எம்பிஏ", "course_level", "PG"),                           # not confused with பிஏ (BA)
    ("நான் பெண்", "gender", "Female"), ("21 ஆண்டு", "gender", None),   # ஆண்டு (year) is not ஆண் (male)
    ("எனக்கு பெண் குழந்தை உள்ளது", "gender", None),             # "girl child" is not the user's gender
    ("నాన్న రైతు, నేను బీటెక్ చదువుతున్నా", "occupation", "Student"),
])
def test_telugu_tamil_fields(text, field, expected):
    assert extract_regex(text).profile[field] == expected


@pytest.mark.parametrize("text,expected", [("అవును", True), ("లేదు", False), ("ஆம்", True), ("இல்லை", False)])
def test_telugu_tamil_yes_no(text, expected):
    assert parse_yes_no(text) == expected


def test_telugu_tamil_requirements():
    assert parse_requirements("బీపీఎల్ కార్డు ఉంది")["has_bpl_card"] is True
    assert parse_requirements("சொந்த வீடு இல்லை")["owns_pucca_house"] is False
    assert parse_requirements("నేను గర్భిణీ")["is_pregnant_or_lactating"] is True
    assert parse_requirements("எனக்கு 4 வயது மகள் இருக்கிறாள்")["has_daughter_under_10"] is True


@pytest.mark.parametrize("text", ["not EPFO member", "I am not an EPF member", "I don't have PF",
                                  "not covered by ESIC", "no NPS", "I am not a member of EPFO"])
def test_epfo_negations(text):
    assert parse_requirements(text).get("is_epfo_esic_nps_member") is False


def test_epfo_positive_still_detected():
    assert parse_requirements("my PF is deducted, I am an EPFO member").get("is_epfo_esic_nps_member") is True
