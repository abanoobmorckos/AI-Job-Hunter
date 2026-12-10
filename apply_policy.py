"""Decide which collected jobs are worth applying to.

Rules (no network, no database, easy to test):
- Title: data / BI / reporting analyst roles and a few related junior data or AI roles.
  Senior, lead, manager, head, principal, staff and director titles are skipped.
- Experience: postings that ask for more than 3 years are skipped.
- Location:
    * on-site or hybrid in Egypt or Cyprus: yes
    * remote: yes, unless the posting limits it to countries outside Egypt, Cyprus,
      Europe / EU, EMEA, MENA, the Middle East or Africa
    * on-site anywhere else: only if the posting offers visa sponsorship or relocation
"""

import re

from regions import REGION_KEYWORDS, normalize_region, normalize_text

# ---------- titles ----------

TITLE_PATTERNS = [
    # (phrase, points)
    ("junior data analyst", 100), ("data analyst", 95), ("reporting analyst", 90),
    ("bi analyst", 90), ("business intelligence analyst", 90), ("power bi", 80),
    ("bi developer", 75), ("data automation", 85), ("analytics analyst", 85),
    ("insights analyst", 85), ("data insights", 80), ("sql analyst", 85),
    ("operations analyst", 70), ("business data analyst", 90), ("product analyst", 70),
    ("marketing analyst", 65), ("financial data analyst", 85), ("data quality analyst", 80),
    ("analytics engineer", 65), ("junior data scientist", 75), ("data scientist", 60),
    ("junior machine learning", 60), ("junior ai engineer", 60), ("ai automation", 65),
    ("automation analyst", 75), ("data specialist", 70), ("reporting specialist", 75),
]

SENIOR_WORDS = ["senior", "sr", "lead", "principal", "staff", "manager", "director", "head",
                "chief", "vp", "architect", "expert"]
JUNIOR_WORDS = ["junior", "jr", "entry level", "graduate", "trainee", "intern", "internship",
                "associate", "assistant"]


def _norm(text):
    return normalize_text(text)


def _has(norm, phrase):
    return f" {phrase} " in norm


def title_points(title):
    """0-100: how close the title is to the target roles. 0 means not a target role."""
    norm = _norm(title)
    if any(_has(norm, w) for w in SENIOR_WORDS):
        return 0
    best = 0
    for phrase, points in TITLE_PATTERNS:
        if _has(norm, _norm(phrase).strip()):
            best = max(best, points)
    if best and any(_has(norm, w) for w in JUNIOR_WORDS):
        best = min(100, best + 5)
    return best


# ---------- experience ----------

YEARS_RE = re.compile(r"(\d{1,2})\s*(?:\+|-\s*\d{1,2}|to\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)", re.I)


def years_required(text):
    """Smallest 'N years' number in the text, or None. The smallest one is usually the
    minimum the role asks for ('2-4 years' -> 2)."""
    found = [int(n) for n in YEARS_RE.findall(text or "") if 0 < int(n) <= 20]
    return min(found) if found else None


MAX_YEARS = 3

# ---------- location ----------

HOME_REGIONS = {"Egypt", "Cyprus"}
REMOTE_OK_REGIONS = {"Egypt", "Cyprus", "Europe", "EMEA", "Worldwide"}
REMOTE_OK_WORDS = ["anywhere", "worldwide", "global", "remote", "emea", "europe", "eu", "mena",
                   "middle east", "africa", "egypt", "cyprus"]
# These boards only list remote jobs.
REMOTE_ONLY_SOURCES = {"Remotive", "Jobicy", "Himalayas"}
REMOTE_WORDS = ["remote", "work from home", "wfh", "anywhere", "worldwide", "fully distributed"]

SPONSOR_POSITIVE = ["visa sponsorship", "sponsor your visa", "sponsorship available",
                    "will sponsor", "we sponsor", "visa support", "relocation package",
                    "relocation support", "relocation assistance", "help you relocate",
                    "relocation is provided", "relocation provided", "work permit support",
                    "we provide visa", "visa provided", "visa and relocation"]
SPONSOR_NEGATIVE = ["no visa sponsorship", "not able to sponsor", "unable to sponsor",
                    "cannot sponsor", "can not sponsor", "do not sponsor", "does not sponsor",
                    "will not sponsor", "won t sponsor", "no sponsorship", "without sponsorship",
                    "not offer sponsorship", "not provide sponsorship", "no relocation",
                    "must have the right to work", "must be authorized to work",
                    "must be eligible to work", "eu citizens only", "us citizens only"]


def offers_sponsorship(text):
    norm = _norm(text)
    if any(_has(norm, _norm(p).strip()) for p in SPONSOR_NEGATIVE):
        return False
    return any(_has(norm, _norm(p).strip()) for p in SPONSOR_POSITIVE)


def is_remote(location, workplace="", source=""):
    if (workplace or "").lower() == "remote" or source in REMOTE_ONLY_SOURCES:
        return True
    norm = _norm(location)
    return any(_has(norm, w) for w in REMOTE_WORDS)


def location_decision(location, description="", workplace="", search_country="", source=""):
    """Return (ok, reason)."""
    region = normalize_region(location)
    remote = is_remote(location, workplace, source)

    if region in HOME_REGIONS:
        return True, f"{'Remote' if remote else 'On-site/hybrid'} in {region}"

    norm_location = _norm(location)
    for home in sorted(HOME_REGIONS):
        if any(_has(norm_location, w) for w in REGION_KEYWORDS[home]):
            return True, f"Location includes {home}"

    if remote:
        # Searches for jobs open to residents of Egypt or Cyprus are trusted.
        codes = {c for c in (search_country or "").split(",") if c}
        if codes & {"EG", "CY"}:
            return True, "Remote, open to Egypt/Cyprus residents"
        if region in REMOTE_OK_REGIONS or region == "Unknown":
            return True, f"Remote ({region})"
        if region == "Multi-region":
            norm = _norm(location)
            if any(_has(norm, w) for w in ["europe", "eu", "emea", "mena", "middle east",
                                            "africa", "egypt", "cyprus", "worldwide"]):
                return True, "Remote, includes Europe/EMEA"
        return False, f"Remote but limited to {region}"

    if offers_sponsorship(description):
        return True, f"On-site in {region}, visa/relocation offered"
    return False, f"On-site in {region} without visa sponsorship"


# Titles such as "Data Analyst - Remote USA" limit the job to one place.
TITLE_LIMITS = ["usa", "us only", "united states", "canada", "latam", "latin america", "brazil",
                "india", "apac", "australia", "philippines", "us based", "us remote"]


# Requirements the candidate does not meet (no Greek, no driving licence).
LANGUAGE_RE = re.compile(r"\bgreek\b", re.I)
LANGUAGE_NEED_RE = re.compile(r"(fluen\w*|native|proficien\w*|excellent|required|must|"
                              r"knowledge of|speak\w*|written and spoken)", re.I)
LICENCE_RE = re.compile(r"driv(?:ing|er'?s?)\s+licen[cs]e|driving\s+permit|own\s+(?:car|vehicle)",
                        re.I)


def missing_requirement(text):
    """Return a short reason if the posting asks for Greek or a driving licence, else None."""
    text = text or ""
    for match in LANGUAGE_RE.finditer(text):
        around = text[max(0, match.start() - 80): match.end() + 80]
        if LANGUAGE_NEED_RE.search(around):
            return "Requires Greek"
    if LICENCE_RE.search(text):
        return "Requires a driving licence"
    return None


# ---------- final decision ----------

def evaluate(job):
    """job: dict with title, location, description and optional workplace / search_country.
    Returns dict(ok, reason, title_points, years)."""
    title = job.get("title") or ""
    description = job.get("description") or ""
    points = title_points(title)
    if points == 0:
        return {"ok": False, "reason": "Not a target role or too senior",
                "title_points": 0, "years": None}

    title_norm = _norm(title)
    if any(_has(title_norm, w) for w in TITLE_LIMITS):
        return {"ok": False, "reason": "Title limits the job to another country",
                "title_points": points, "years": None}

    missing = missing_requirement(f"{title} {description}")
    if missing:
        return {"ok": False, "reason": missing, "title_points": points, "years": None}

    years = years_required(description)
    if years is not None and years > MAX_YEARS:
        return {"ok": False, "reason": f"Asks for {years}+ years",
                "title_points": points, "years": years}

    ok, reason = location_decision(job.get("location") or "", description,
                                   job.get("workplace") or "", job.get("search_country") or "",
                                   job.get("source") or "")
    return {"ok": ok, "reason": reason, "title_points": points, "years": years}
