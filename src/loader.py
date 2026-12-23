"""Load scheme records and validate them against LokSathi's data rules.

The same validate_record() function is used by scripts/validate_data.py and by
the app, so the command-line check and the running app can never disagree.

Rules (from the project spec):
  * source_url / application_url must be https URLs on an allowlisted domain
  * every required field must be present
  * "verified": false  -> warning in dev mode, error in production mode
  * last_verified older than 180 days -> warning
Only records with zero *errors* are returned as usable. Warnings are reported
but do not block (that is what makes dev mode different from production).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from .engine import OCCUPATIONS, REQUIREMENT_KEYS

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMES_PATH = PROJECT_ROOT / "data" / "schemes.json"
DEFAULT_DOMAINS_PATH = PROJECT_ROOT / "config" / "allowed_domains.txt"
DEFAULT_PORTALS_PATH = PROJECT_ROOT / "config" / "official_portals.txt"
STALE_AFTER_DAYS = 180

VALID_CATEGORIES = {"General", "OBC", "SC", "ST", "EWS", "Minority", "Any"}
VALID_GENDERS = {"Any", "Female", "Male"}
VALID_COURSE_LEVELS = {"UG", "PG", "Diploma", "PhD", "School"}
SPECIAL_DEADLINES = {"Rolling", "Check portal"}

# Must be present and non-empty.
REQUIRED_NON_EMPTY = [
    "id", "name", "provider", "state", "category_eligible", "gender",
    "benefit_summary", "documents_required",
    "application_deadline", "application_url", "source_url", "last_verified",
]
# Must be present; null means "no restriction".
REQUIRED_NULLABLE_NUMBERS = [
    "min_age", "max_age", "max_family_income_per_year", "min_previous_marks_percent",
]
REQUIRED_BOOLS = ["disability_required", "verified"]

# Records whose id starts with this are example placeholders. They can only be
# loaded with demo=True, and never in production mode.
EXAMPLE_ID_PREFIX = "example-"


@dataclass
class Issue:
    level: str        # "error" or "warning"
    record_id: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.record_id}: {self.message}"


@dataclass
class ValidationReport:
    valid: list = field(default_factory=list)       # usable scheme dicts
    issues: list = field(default_factory=list)      # list[Issue]
    rejected_ids: list = field(default_factory=list)
    mode: str = "dev"
    demo: bool = False

    @property
    def errors(self):
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.level == "warning"]


def get_mode() -> str:
    """Read the run mode from the LOKSATHI_ENV environment variable."""
    value = os.environ.get("LOKSATHI_ENV", "dev").strip().lower()
    return "production" if value in {"production", "prod"} else "dev"


def load_allowed_domains(path: Path | str = DEFAULT_DOMAINS_PATH) -> list[str]:
    domains = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip().lower()
        if line:
            domains.append(line.lstrip("*").strip("."))
    return domains


def domain_allowed(url: str, allowed_domains: list[str]) -> bool:
    """True only for https URLs whose host is (a subdomain of) an allowed domain."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    return any(host == d or host.endswith("." + d) for d in allowed_domains)


def _parse_date(value) -> date | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return None


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_record(rec, allowed_domains, mode="dev", today=None, demo=False) -> list[Issue]:
    """Return every problem found in one scheme record."""
    today = today or date.today()
    if not isinstance(rec, dict):
        return [Issue("error", "<not an object>", "record is not a JSON object")]

    rid = str(rec.get("id") or "<missing id>")
    issues: list[Issue] = []

    def error(msg):
        issues.append(Issue("error", rid, msg))

    def warn(msg):
        issues.append(Issue("warning", rid, msg))

    is_example = rid.startswith(EXAMPLE_ID_PREFIX)
    if is_example and mode == "production":
        error("example records are never allowed in production mode")
    # Demo mode relaxes ONLY the "TODO" placeholders on example records.
    relax_todo = is_example and demo and mode != "production"

    # 1. Required fields
    for f in REQUIRED_NON_EMPTY:
        v = rec.get(f)
        if v is None or (isinstance(v, (str, list)) and len(v) == 0):
            error(f"missing required field '{f}'")
    for f in REQUIRED_NULLABLE_NUMBERS:
        if f not in rec:
            error(f"missing required field '{f}' (use null for 'no restriction')")
        elif rec[f] is not None and (not _is_number(rec[f]) or rec[f] < 0):
            error(f"'{f}' must be a non-negative number or null")
    for f in REQUIRED_BOOLS:
        if not isinstance(rec.get(f), bool):
            error(f"'{f}' must be true or false")
    if "income_limit_inclusive" in rec and not isinstance(rec["income_limit_inclusive"], bool):
        error("'income_limit_inclusive' must be true or false if present")

    # 2. Allowed values
    cats = rec.get("category_eligible")
    if cats is not None:
        if not isinstance(cats, list):
            error("'category_eligible' must be a list")
        else:
            bad = [c for c in cats if c not in VALID_CATEGORIES]
            if bad:
                error(f"unknown categories {bad}; allowed: {sorted(VALID_CATEGORIES)}")
    if rec.get("gender") is not None and rec.get("gender") not in VALID_GENDERS:
        error(f"'gender' must be one of {sorted(VALID_GENDERS)}")
    levels = rec.get("course_levels")
    if levels is None:
        error("missing required field 'course_levels' (use [] for 'not limited to students')")
    else:
        if not isinstance(levels, list):
            error("'course_levels' must be a list")
        else:
            bad = [c for c in levels if c not in VALID_COURSE_LEVELS]
            if bad:
                error(f"unknown course levels {bad}; allowed: {sorted(VALID_COURSE_LEVELS)}")
    occs = rec.get("occupations_eligible")
    if occs is not None:
        if not isinstance(occs, list) or any(o not in OCCUPATIONS for o in occs):
            error(f"'occupations_eligible' must be a list from {OCCUPATIONS}")
    reqs = rec.get("requires")
    if reqs is not None:
        if not isinstance(reqs, dict):
            error("'requires' must be an object like {\"owns_farmland\": true}")
        else:
            for key, value in reqs.items():
                if key not in REQUIREMENT_KEYS:
                    error(f"unknown requirement '{key}'; allowed: {REQUIREMENT_KEYS}")
                elif not isinstance(value, bool):
                    error(f"requirement '{key}' must be true or false")
    docs = rec.get("documents_required")
    if docs is not None and (not isinstance(docs, list) or not all(isinstance(d, str) for d in docs)):
        error("'documents_required' must be a list of strings")

    lo, hi = rec.get("min_age"), rec.get("max_age")
    if _is_number(lo) and _is_number(hi) and lo > hi:
        error("min_age is greater than max_age")
    marks = rec.get("min_previous_marks_percent")
    if _is_number(marks) and marks > 100:
        error("min_previous_marks_percent cannot exceed 100")

    # 3. URLs must be on an allowed official domain
    for f in ("source_url", "application_url"):
        url = rec.get(f)
        if not url or (relax_todo and url == "TODO"):
            continue
        if not domain_allowed(url, allowed_domains):
            error(f"{f} '{url}' is not an https URL on an allowed official domain")

    # 4. Dates
    lv = rec.get("last_verified")
    if lv and not (relax_todo and lv == "TODO"):
        d = _parse_date(lv)
        if d is None:
            error(f"last_verified '{lv}' is not a YYYY-MM-DD date")
        elif d > today:
            error(f"last_verified {lv} is in the future")
        elif (today - d).days > STALE_AFTER_DAYS:
            warn(f"last_verified {lv} is older than {STALE_AFTER_DAYS} days; re-check the official source")

    deadline = rec.get("application_deadline")
    if deadline and deadline not in SPECIAL_DEADLINES:
        d = _parse_date(deadline)
        if d is None:
            error("application_deadline must be YYYY-MM-DD, 'Rolling' or 'Check portal'")
        elif d < today:
            warn(f"application_deadline {deadline} has passed")

    # 5. Verification flag
    if rec.get("verified") is False:
        if mode == "production":
            error("record is not verified (verified: false) - blocked in production mode")
        else:
            warn("record is not verified (verified: false) - allowed only in dev mode")

    return issues


def validate_dataset(records, allowed_domains, mode="dev", today=None, demo=False) -> ValidationReport:
    report = ValidationReport(mode=mode, demo=demo)
    if not isinstance(records, list):
        report.issues.append(Issue("error", "<file>", "schemes must be a JSON list"))
        return report

    seen: set[str] = set()
    for rec in records:
        issues = validate_record(rec, allowed_domains, mode=mode, today=today, demo=demo)
        rid = rec.get("id") if isinstance(rec, dict) else None
        if rid in seen:
            issues.append(Issue("error", str(rid), "duplicate id"))
        if rid:
            seen.add(rid)
        report.issues.extend(issues)
        if any(i.level == "error" for i in issues):
            report.rejected_ids.append(str(rid or "<missing id>"))
        else:
            report.valid.append(rec)
    return report


def read_records(path: Path | str = DEFAULT_SCHEMES_PATH):
    """Accept either a bare list or {"schemes": [...]} (the latter allows a _readme note)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "schemes" in data:
        return data["schemes"]
    return data


def load_schemes(path=None, domains_path=None, mode=None, demo=False, today=None) -> ValidationReport:
    """Load and validate the dataset. Only report.valid may ever be recommended."""
    mode = mode or get_mode()
    if mode == "production":
        demo = False  # demo data can never be switched on in production
    try:
        records = read_records(path or DEFAULT_SCHEMES_PATH)
        domains = load_allowed_domains(domains_path or DEFAULT_DOMAINS_PATH)
    except (OSError, json.JSONDecodeError) as exc:
        report = ValidationReport(mode=mode, demo=demo)
        report.issues.append(Issue("error", "<file>", f"could not read data: {exc}"))
        return report
    return validate_dataset(records, domains, mode=mode, today=today, demo=demo)


def load_official_portals(path=None, domains_path=None) -> list[tuple[str, str]]:
    """Read config/official_portals.txt; silently drop any URL that fails the allowlist."""
    path = Path(path or DEFAULT_PORTALS_PATH)
    if not path.exists():
        return []
    domains = load_allowed_domains(domains_path or DEFAULT_DOMAINS_PATH)
    portals = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        label, url = (part.strip() for part in line.split("|", 1))
        if label and domain_allowed(url, domains):
            portals.append((label, url))
    return portals
