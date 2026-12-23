# LokSathi

A chatbot that helps people in India (students, farmers, workers, women and families, and senior citizens) find the central and Karnataka government schemes they are **likely eligible** for. You can type or **speak** in English, Hindi, Kannada, Telugu or Tamil, and speak in other Indian languages too (translated to English).

> **Disclaimer:** LokSathi is an informational student project, **not** an official government service. Always confirm on the official portal before applying.

## 1. Overview

A person describes themselves in plain language, for example *"I'm a 21-year-old B.Tech student from Karnataka, OBC category, family income 3 lakh"* or *"I am a 38 year old farmer from Karnataka with 3 acres of land, income 1.5 lakh"*. LokSathi then:

1. **Extracts** a structured profile: age, state, category, income, occupation, and yes/no facts such as land, BPL card, pregnancy or bank account.
2. **Asks one short question at a time** for any required detail that is missing (state, occupation, category, income, age, and course level for students). It never assumes a value. After showing results it asks **one more** question, choosing the fact that would settle the most "need more info" schemes.
3. **Checks** the profile against a **verified dataset** using deterministic Python rules. No AI is involved in deciding eligibility.
4. **Explains** each result: the reasons, the documents needed, the deadline, the official source link, the date the record was last verified, and the notice *"Please confirm on the official portal before applying."*

**Made for people who can't read long instructions.** The person picks their language with big buttons written in its own script. Every question is read aloud and can be answered by tapping a picture button (🌾 farmer, 🏠 homemaker, ✅ yes / ❌ no, ₹ amounts...), by speaking, or by typing. When they speak, the app reads back what it heard and asks them to confirm with "Yes, that's right" or "Say again". Results are short cards with a 🔊 Listen button. The full details (links, documents, reasons) sit under "Full details (for a helper)", and the app points people to their nearest Common Service Centre (CSC) for help applying.

Design principle: **the AI may help *understand* the user and *rephrase* answers, but it never decides eligibility and never supplies facts.** Every fact comes from `data/schemes.json`, and every record must point to an official `gov.in` or `nic.in` source.

## 2. Architecture

```mermaid
flowchart TD
    MIC[Voice recording<br/>st.audio_input] --> STT{speech.py}
    STT -->|SARVAM_API_KEY| SV[Sarvam saaras<br/>auto-detect, accents,<br/>translate other languages]
    STT -->|fallback| GG[Google Web Speech<br/>free]
    SV --> CF[User checks and<br/>edits the transcript]
    GG --> CF
    CF --> U
    U[User message<br/>en / hi / kn / te / ta] --> L[i18n.detect_language<br/>script-based, offline]
    L --> X{extractor.py}
    X -->|ANTHROPIC_API_KEY set| XL[LLM mode<br/>Claude returns JSON]
    X -->|default / fallback| XR[Regex mode<br/>lakh, crore, Rs, Indian digits]
    XL --> V[Validate every field<br/>invalid -> None]
    XR --> C
    V --> C[conversation.py<br/>missing required field?]
    C -->|yes| Q[Ask ONE question<br/>in user's language]
    Q --> U
    C -->|no| E[engine.py<br/>deterministic rules<br/>NO LLM]
    D[(data/schemes.json)] --> VD[loader.py<br/>validate_record]
    A[config/allowed_domains.txt] --> VD
    VD -->|only valid records| E
    E --> EX[explainer.py<br/>fixed templates]
    EX -->|optional| R[LLM rephrase]
    R --> G{fact_guard<br/>new number / URL /<br/>scheme name?}
    G -->|fails| EX2[use template text]
    G -->|passes| OUT
    EX --> OUT[Answer + source link +<br/>last_verified + notice]
    EX2 --> OUT
    OUT --> TTS[optional gTTS<br/>Hindi / Kannada]
```

| File | Responsibility |
|---|---|
| `src/loader.py` | Loads `schemes.json` and runs `validate_record()` on every record. Only valid records are returned. |
| `src/extractor.py` | Turns free text into a profile. Has an LLM mode, with every field it returns validated, and an offline regex mode. |
| `src/conversation.py` | Asks for missing required fields one at a time (course level only for students), supports `skip`, detects a new person, and picks follow-up questions after results (`plan_followup`). |
| `src/engine.py` | Pure rules for state, category, gender, age, income, occupation, course, marks, disability, and the yes/no `requires` conditions. Each returns pass, fail or unknown, and these combine into *Likely eligible*, *Not eligible* or *Need more info*. |
| `src/explainer.py` | Builds the answer from templates. The optional LLM rephrase is checked by `fact_guard()`. |
| `src/i18n.py`, `src/locales/` | Script-based language detection, plus every string and reason template in English, Hindi, Kannada (in `i18n.py`), Telugu and Tamil (`locales/te.py`, `locales/ta.py`). |
| `src/speech.py` | Voice input: Sarvam AI speech-to-text (auto-detect, accents, code-mixing, translation) with a free Google fallback. Detects placeholder keys, explains Sarvam errors (403, 402, 429) in plain words, and switches to the free engine when the key is refused. |
| `src/ui_text.py` | Button labels, icons and interface text in all five languages for the tap-and-listen screen. Turns a tap into a profile value the engine already understands. |
| `scripts/check_voice.py` | Tests the Sarvam key with one second of silence. |
| `scripts/validate_data.py` | Command-line data check. Exit code 1 means the data failed. |
| `evaluation/run_eval.py` | Reports precision, recall, accuracy and failures, plus the extractor's per-field accuracy. |
| `app.py` | Streamlit app: language picker, questions read aloud, picture answer buttons, voice with read-back confirmation, simple result cards. Profile is held in session state only. |

### Key design decisions (useful for a viva)

- **`null` means "no restriction", but an unknown user value is not a pass.** If a scheme's `max_family_income_per_year` is `null`, the income rule is skipped. If the scheme has a limit but we don't know the user's income, the result is *Need more info*, never *Likely eligible*.
- **Income exactly at the limit.** Official rules say either "not exceeding" (≤) or "less than" (<). The optional field `income_limit_inclusive` records which (default `true`, meaning ≤). Set it from the exact wording on the official page.
- **Status logic.** Any failed criterion gives *Not eligible*. Otherwise, any unknown criterion gives *Need more info*. Otherwise the result is *Likely eligible*. Age limits are inclusive.
- **Multilingual output uses templates, not machine translation.** This keeps the guarantee that no new facts are added in any language. Scheme names and URLs are never translated, and the English notice is always shown next to the translated one.
- **Tapped answers skip the parser.** A button press calls `conversation.answer(field, value)` with a value the engine already accepts, so nothing has to be "understood" and nothing can be misread. Spoken or typed answers still go through the extractor.
- **New person vs. correction.** Once results have been shown, a message that starts with "I am a..." or restates three or more facts starts a **fresh profile**, and the user is told so. Smaller messages ("my income is 2 lakh", "I got 80%") are treated as corrections and merged. Without this, a new introduction would inherit the previous person's answers.
- **Occupation instead of "student only".** Everyone is asked what they do. Student schemes (those with `course_levels`) fail for non-students with a clear reason; worker, farmer or unemployed schemes use `occupations_eligible`.
- **Yes/no conditions, one generic rule.** Scheme-specific facts (farmland, BPL card, income-tax payer, pregnancy, LPG connection, pucca house, and so on) are not separate code paths. A scheme lists them in `requires`, e.g. `{"owns_farmland": true, "is_income_tax_payer": false}`, and one engine function checks them all. Adding a new condition means adding one key and its wording in `src/i18n.py`.
- **The smartest next question.** After results, `plan_followup` counts which unknown fact blocks the most "Need more info" schemes and asks only that one. It never asks the same thing twice, and says so if it didn't understand an answer.
- **"My father is a farmer" is not your job.** The occupation parser ignores matches right after a family word (father, पिता, ತಂದೆ...) or followed by "'s".
- **Voice never goes straight in.** The transcript is shown in an editable box and the user presses *Send*. Speech recognition makes mistakes, especially with names and numbers, and eligibility depends on them, so a person confirms the text first.
- **Accents and mixed languages.** Sarvam's `saaras` model is trained on Indian speech and handles regional accents and Hindi/English mixing. LokSathi asks for `codemix` output, which keeps English words like "B.Tech", "OBC" and "lakh" in Latin script so the parser can read them, and sends a list of scheme words (`keyterms`) to bias recognition towards them.
- **Other Indian languages.** Speech in Malayalam, Marathi, Bengali, Gujarati, Punjabi, Odia or Urdu is translated to English by Sarvam, because the rule-based parser reads only the five supported languages.
- **Fact guard.** If the LLM's rephrased text contains a number, URL or scheme name not present in the engine's text, or drops the notice, it is thrown away and the template text is shown instead.

## 3. Voice input and languages

| | Typed | Spoken (Sarvam key) | Spoken (free fallback) | Replies in |
|---|---|---|---|---|
| English, Hindi, Kannada, Telugu, Tamil | yes | yes, language auto-detected | yes, pick the language first | the same language |
| Malayalam, Marathi, Bengali, Gujarati, Punjabi, Odia, Urdu | no | yes, translated to English | no (can't translate) | English |

**Get a Sarvam key (recommended for voice):** sign up at Sarvam AI's dashboard (a free trial is included), create an API key, and set it before starting the app:

```bash
export SARVAM_API_KEY="your-key"     # Windows PowerShell: $env:SARVAM_API_KEY="your-key"
```

Or, so you don't have to `export` the key every time, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and put the key inside the quotes. That file is in `.gitignore`, so it never gets committed.

**Test the key:** `python scripts/check_voice.py` sends one second of silence to Sarvam and tells you whether the key works.

**If voice shows an error:**

| What you see | What it means | Fix |
|---|---|---|
| "placeholder text" | `SARVAM_API_KEY` still holds example text such as `your-key` | Paste the real key from the Sarvam dashboard |
| "Sarvam did not accept the API key" (HTTP 403) | The key is wrong, incomplete, or was deleted | Copy the key again (no quotes or spaces inside), then restart the app |
| "credits are used up" (HTTP 402) | The free trial credits are used up | Add credits, or remove the key to use the free engine |
| "Too many voice requests" (HTTP 429) | Rate limit reached | Wait a few seconds and try again |

When Sarvam refuses the key or has no credits, the app switches to the free engine for the rest of the session, so voice still works. Restart the app after fixing the key.

Without a key, voice uses the free Google Web Speech service through the `SpeechRecognition` package. It needs internet, cannot auto-detect the language, and is less accurate with strong accents.

**Notes:**
- Recordings must be under 30 seconds.
- The browser asks for microphone permission. It works on `localhost`; a deployed app needs HTTPS.
- Audio goes to the speech service only to be transcribed; LokSathi does not store it.

## 4. Setup and run

```bash
cd loksathi
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m pytest                                      # 317 tests
python scripts/validate_data.py                       # data check (PASS in dev, with 'unverified' warnings)
streamlit run app.py                                  # dev mode: the 23 real schemes, marked UNVERIFIED

LOKSATHI_ENV=production streamlit run app.py          # only records with verified: true
```

Optional environment variables:

| Variable | Effect |
|---|---|
| `SARVAM_API_KEY` | Best voice input: auto-detects the language, handles accents, translates other Indian languages. |
| `LOKSATHI_STT_MODEL` | Sarvam model (default `saaras:v4`). |
| `ANTHROPIC_API_KEY` | Enables LLM understanding of messages, and the optional fact-checked rephrasing. |
| `LOKSATHI_MODEL` | Claude model name (default `claude-sonnet-5-5`). |
| `LOKSATHI_ENV=production` | Unverified records are blocked, and demo data can't be switched on. |
| `LOKSATHI_DEMO=1` | Loads any `example-` placeholder records, with a "NOT REAL" banner (dev mode only; the shipped dataset has none). |

Without an API key everything still works, using the offline regex parser.

## 5. The dataset

`data/schemes.json` holds **23 real schemes** (19 central, 4 Karnataka). Each rule was read from the official document in its `source_url`: student schemes on 2026-12-12 and the rest on 2026-12-14.

| Group | Schemes (id) | Key rules the engine checks |
|---|---|---|
| Students | `pm-usp-csss`, `pms-sc`, `pms-st`, `pm-yasasvi-pms-obc`, `pms-swd`, `aicte-pragati-degree` | category, income, course level, gender, disability |
| Farmers | `pm-kisan`, `pm-kmy` | farmer, owns farmland, not an income-tax payer; PM-KMY also age 18-40 and up to 2 ha |
| Workers | `e-shram`, `pm-sym` | unorganised/self-employed, not a tax payer, not in EPFO/ESIC/NPS; PM-SYM age 18-40 |
| Anyone with a bank account | `apy`, `pmjjby`, `pmsby` | age bands 18-40 / 18-50 / 18-70; APY not for tax payers |
| Women & families | `pmmvy`, `ssy`, `pmuy` | pregnant/breastfeeding; daughter under 10; adult woman with no LPG in the household |
| Health, housing, pensions | `ab-pmjay-vay-vandana`, `pmay-u-2`, `ignoaps` | age 70+; urban, no pucca house, income up to ₹9 lakh; age 60+ with BPL card |
| Karnataka | `ka-gruha-lakshmi`, `ka-shakti`, `ka-anna-bhagya`, `ka-yuva-nidhi` | Karnataka resident; woman head of family and not a tax payer; woman; BPL/AAY card; unemployed recent graduate |

**Every record is `verified: false`**, because a person has not yet re-read the sources. In dev mode they load with an UNVERIFIED badge. In production mode they're blocked until you check each one against its source and set `verified: true`.

**Rules the schema can't check** are in each record's `notes` and are shown to the user as "Other conditions to check". Examples:
- PM-KISAN's exclusions for government employees and professionals.
- PM-SYM's limit on the worker's *own* income.
- PMMVY's alternative routes (SC/ST, BPL, e-Shram...).
- Ujjwala's deprivation declaration.

**Known date issues.**
- The SC/ST post-matric income limit may rise from ₹2.5 lakh to ₹4.5 lakh (proposed in 2026, pending as of late 2026).
- The Karnataka records come from the Karnataka State Legal Services Authority handbook (`kslsa.kar.nic.in`), which describes the 2023 launch rules. The guarantees were confirmed to continue in 2026 under the new government, with a beneficiary re-verification drive.
- Yuva Nidhi's source names the 2023 passing year; later years have been added since.

## 6. How to add a new scheme from an official source

1. Open the scheme's page on an official domain (`*.gov.in` or `*.nic.in`). Use the scheme guidelines or notification PDF, not a news article or a coaching site.
2. Copy this template into the `schemes` list in `data/schemes.json`:

```json
{
  "id": "short-unique-slug",
  "name": "Exact name as written on the official page",
  "provider": "Central",
  "state": "All-India",
  "category_eligible": ["SC", "ST"],
  "gender": "Any",
  "min_age": null, "max_age": null,
  "max_family_income_per_year": 250000,
  "income_limit_inclusive": true,
  "course_levels": ["UG", "PG"],
  "occupations_eligible": null,
  "requires": {"has_bank_account": true},
  "min_previous_marks_percent": null,
  "disability_required": false,
  "benefit_summary": "One line, copied/paraphrased from the official page",
  "documents_required": ["Income certificate", "Caste certificate"],
  "application_deadline": "YYYY-MM-DD or Rolling or Check portal",
  "application_url": "https://... (official domain)",
  "source_url": "https://... (the page/PDF you took the rules from)",
  "last_verified": "YYYY-MM-DD (today)",
  "verified": true,
  "notes": "e.g. 'Income rule says not exceeding Rs 2.5 lakh (guidelines section 3)'"
}
```

3. Fill each field **only** from the official text. If the page doesn't state a limit, use `null`. Don't guess.
   - `provider` is `"Central"` or the state's name. `state` is `"All-India"` or the state's name, spelled as the extractor writes it (for example `"Tamil Nadu"` or `"Jammu and Kashmir"`).
   - `category_eligible` may include `"Any"`. `course_levels` uses `UG`, `PG`, `Diploma`, `PhD` and `School`. In Karnataka, PUC counts as `School`. Use `[]` for schemes that are not only for students.
   - `occupations_eligible` (optional) lists who it is for, from: Student, Farmer, Unorganised worker, Salaried, Self-employed, Homemaker, Unemployed, Retired.
   - `requires` (optional) holds yes/no conditions from the list in `src/engine.py` (`REQUIREMENT_KEYS`). To add a new condition, add its key there and its wording and question in `src/i18n.py` (`REQUIREMENTS`).
   - For `income_limit_inclusive`, "not exceeding / up to / ≤" means `true`, and "less than / below" means `false`.
4. Run `python scripts/validate_data.py --mode production`. It must print `RESULT: PASS`.
5. Add or label test profiles that cover the new scheme (see section 8).

If a scheme's official site is on a different government domain, add that domain to `config/allowed_domains.txt` only after confirming it is official.

## 7. Data verification workflow

```
Official page/PDF --> copy into schemes.json (verified: false)
        --> second person re-reads the source, checks every field
        --> set verified: true, last_verified: today
        --> validate_data.py --mode production  (must PASS)
        --> label evaluation profiles --> run_eval.py
Every 180 days: validator warns on stale records --> re-check source --> update last_verified
```

What the validator enforces (`src/loader.py`):

| Check | Dev mode | Production mode |
|---|---|---|
| `source_url` / `application_url` not https on an allowed domain | error | error |
| Required field missing or wrong type or value | error | error |
| `verified: false` | warning | **error** |
| `last_verified` older than 180 days | warning | warning |
| `last_verified` in the future or not a date | error | error |
| Deadline already passed | warning | warning |
| Duplicate `id` | error | error |
| `example-` record | rejected unless `LOKSATHI_DEMO=1` | always rejected |

The domain check matches exact domains or subdomains, so it rejects tricks like `gov.in.evil.com`, `fakegov.in` and `https://gov.in@evil.com`. The app only ever recommends records with zero errors.

## 8. Evaluation

`evaluation/test_profiles.json` has 50 profiles. p01-p40 are students: every category, all course levels, Hindi and Kannada descriptions, missing fields, and edge cases (income exactly at the limit, ₹1 over, zero income, age boundaries, monthly income). p41-p50 are the general public: farmers with land below and above 2 ha (including Karnataka guntas), workers, a pregnant homemaker, senior citizens, an unemployed graduate, and a high-income salaried person who should match very little. Each profile has a free-text `description`, a ground-truth structured `profile`, and `expected_schemes: null`, which you fill in from the official rules (`[]` means "should match nothing").

```bash
python evaluation/run_eval.py                    # engine on ground-truth profiles
python evaluation/run_eval.py --via-extractor    # end to end: text -> extractor -> engine
```

**Metrics.** Every (profile, scheme) pair is one yes/no decision, where yes means *Likely eligible*.
- Precision: of the schemes suggested, the share that were correct.
- Recall: of the correct schemes, the share that were suggested.
- Pair accuracy: correct decisions divided by all decisions.
- Exact match: profiles whose suggested set is exactly right.

### Results

| Measure | Result | Notes |
|---|---|---|
| Unit tests | 317 / 317 pass | validator 23, engine 38, extractor 188, conversation 13, explainer and hallucination 23, languages 17, voice 13, eval maths 2 |
| Hallucination check (5 languages) | pass | Over 1,000 profile × language combinations, no output names a scheme outside the dataset |
| Extractor field accuracy (regex) | 99.6% (448/450) | 9 core fields × 50 profiles. The 2 misses are a bare age like "22," with no "years" or "age" next to it. Measured on profiles written by the same author as the parser, so expect lower accuracy on real users. |
| Engine precision / recall | *to be filled in* | Label `expected_schemes` by hand from the official rules. Don't copy the engine's output, or you'd only be testing the engine against itself. |

Copy the table printed by `run_eval.py` here once you have labelled the profiles.

## 9. Limitations

- **The dataset is small and not yet human-verified.** It has 23 schemes (19 central, 4 Karnataka). Karnataka's SSP scholarships use categories like Cat-1/2A/2B/3A/3B that the schema doesn't model yet. All records are `verified: false` until someone checks them against the sources.
- **"Any one of these" rules aren't modelled.** Some schemes accept you through any one of several routes (PMMVY: income below ₹8 lakh OR SC/ST OR BPL OR e-Shram...). The engine only does "all of these" rules, so such routes are written in `notes` rather than checked.
- **Personal vs. family income.** The profile has family income only; PM-SYM's limit is on the worker's own monthly income, so it is in `notes`.
- **Rules are simplified.** Real schemes have conditions the schema can't express, such as parental occupation, domicile duration, the number of children per family, renewal rules, or sub-quotas. Use `notes`, and keep the "confirm on the official portal" message.
- **Hindi in Roman letters** ("mera income 3 lakh hai") is detected as English. The extractor still reads the numbers and keywords, but replies come in English.
- **Translations** in `src/i18n.py` and `src/locales/` should be reviewed by native Hindi, Kannada, Telugu and Tamil speakers. Scheme data fields (benefit, documents) stay in English.
- **Read-aloud uses gTTS**, which needs internet and sends the text being spoken to Google. Browsers may block the first automatic playback until the person has tapped something on the page; the 🔊 Listen button always works.
- **Income buttons are rounded amounts.** If a family's income is close to a scheme's limit, the exact amount should be typed in the box under the buttons.
- **Voice accuracy depends on the speech service.** Sarvam is built for Indian accents, but no recogniser is perfect. Names, numbers and amounts are most at risk, which is why the transcript must be checked before sending. The voice tests use fake services; real audio was not tested in this build environment.
- **The interface was not viewed in a browser here.** Streamlit couldn't be installed in the build environment, so the layout was checked by running the app's logic, not by looking at it.
- **The regex parser is deliberately cautious.** When it sees conflicting values (two states, two categories) or a bare number it can't place, it leaves the field empty and asks. It does not convert CGPA to a percentage.
- **State matching** compares names. City names ("Bengaluru") aren't mapped to states, and short forms like UP, MP and TN aren't recognised.
- **gTTS** needs an internet connection.

## 10. Future work

- Add `benefit_summary_hi` / `_kn` fields, filled from official Hindi and Kannada notifications.
- Support transliterated (Roman-script) Hindi, Kannada, Telugu and Tamil input.
- Full replies in more languages (Malayalam, Marathi, Bengali...) instead of translating them to English.
- Add more criteria to the schema: domicile years, parental occupation, institution type, and renewal or fresh application.
- Build an admin page to enter schemes with side-by-side source PDF viewing and a two-person verification sign-off.
- Add an automatic link checker that flags `source_url`s that have died or changed.
- Collect labelled real-user queries (with consent) for a fairer extractor evaluation.
- Add more languages (Tamil, Telugu, Marathi) through the same template system.
