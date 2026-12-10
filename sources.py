"""Extra job sources: Jobicy (several regions and industries), Himalayas, Jooble and the
public Workable job search (on-site and hybrid jobs in Egypt and Cyprus).

Every function returns a list of job dicts in the same shape that save_job() expects,
plus "search_country": the ISO code of the country whose search returned the job
(None when the search was not country-specific).

Only official public APIs are used, with a pause between requests.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

USER_AGENT = "AI-Job-Hunter/2.0 (personal job search script)"
HEADERS = {"User-Agent": USER_AGENT}
PAUSE_SECONDS = 1.5

# Jobicy: the geo slug decides which remote jobs are returned (jobs open to people in
# that country or region). "uae" and "united-arab-emirates" return the same list.
JOBICY_GEOS = {"uae": "AE", "egypt": "EG", "cyprus": "CY", "anywhere": None}
JOBICY_INDUSTRIES = ["engineering", "data-science"]

# Himalayas: remote jobs whose location restrictions allow residents of the country.
HIMALAYAS_COUNTRIES = {"AE": "United Arab Emirates", "EG": "Egypt", "CY": "Cyprus"}
MAX_LISTED_COUNTRIES = 8
HIMALAYAS_QUERIES = ["data analyst", "business intelligence", "data scientist", "machine learning",
                     "ai engineer", "python developer", "automation", "data engineer"]

# Jooble covers on-site jobs in the UAE and Egypt but needs a free API key.
JOOBLE_CONFIG = Path(__file__).resolve().parent / "jooble_config.json"
JOOBLE_LOCATIONS = {"Dubai": "AE", "Abu Dhabi": "AE", "Cairo": "EG", "Nicosia": "CY",
                    "Limassol": "CY"}
JOOBLE_QUERIES = ["data analyst", "business intelligence", "data scientist", "machine learning",
                  "python developer", "automation"]


def _join(value):
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return value or ""


def _get_json(url, params=None):
    response = requests.get(url, params=params, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


# ---------- Jobicy ----------

def jobicy_job(job, search_country):
    return {
        "title": job.get("jobTitle"),
        "company_name": job.get("companyName"),
        "candidate_required_location": job.get("jobGeo"),
        "url": job.get("url"),
        "description": job.get("jobDescription"),
        "job_type": _join(job.get("jobType")),
        "publication_date": job.get("pubDate"),
        "category": _join(job.get("jobIndustry")),
        "tags": [],
        "salary": "",
        "experience": job.get("jobLevel"),
        "search_country": search_country,
    }


def search_jobicy():
    """Fetch Jobicy jobs for each region and industry. Duplicates across searches are kept
    once, with every country whose search returned them."""
    jobs = {}
    for geo, country in JOBICY_GEOS.items():
        for industry in JOBICY_INDUSTRIES:
            print(f"Searching Jobicy: geo={geo}, industry={industry}...")
            try:
                data = _get_json("https://jobicy.com/api/v2/remote-jobs",
                                 {"count": 50, "geo": geo, "industry": industry})
            except (requests.RequestException, ValueError) as error:
                print(f"Jobicy search error for {geo}/{industry}: {error}")
                continue
            for raw in data.get("jobs", []):
                job = jobicy_job(raw, country)
                _merge(jobs, job)
            time.sleep(PAUSE_SECONDS)
    return list(jobs.values())


# ---------- Himalayas ----------

def himalayas_job(job, search_country):
    restrictions = job.get("locationRestrictions") or []
    if not restrictions:
        location = "Anywhere"
    elif len(restrictions) > MAX_LISTED_COUNTRIES:
        # Long lists (for example every EMEA country) are summarized; the full list
        # stays in raw_data and the target countries are kept in search_country.
        location = f"Multi-country ({len(restrictions)} countries)"
    else:
        location = ", ".join(restrictions)
    published = job.get("pubDate")
    if isinstance(published, (int, float)):
        published = datetime.fromtimestamp(published, timezone.utc).isoformat()
    salary = ""
    if job.get("minSalary") or job.get("maxSalary"):
        salary = (f"{job.get('currency') or ''} {job.get('minSalary') or ''}-{job.get('maxSalary') or ''}"
                  f" per {job.get('salaryPeriod') or 'year'}").strip()
    return {
        "title": job.get("title"),
        "company_name": job.get("companyName"),
        "candidate_required_location": location,
        "url": job.get("applicationLink") or job.get("guid"),
        "description": job.get("description") or job.get("excerpt"),
        "job_type": job.get("employmentType") or "",
        "publication_date": published or "",
        "category": _join(job.get("categories")),
        "tags": [],
        "salary": salary,
        "experience": _join(job.get("seniority")),
        "search_country": search_country,
    }


def search_himalayas(pages=1):
    """Search Himalayas for each target country and role keyword."""
    jobs = {}
    for code, country in HIMALAYAS_COUNTRIES.items():
        for query in HIMALAYAS_QUERIES:
            for page in range(1, pages + 1):
                print(f"Searching Himalayas: {query} / {country} (page {page})...")
                try:
                    data = _get_json("https://himalayas.app/jobs/api/search",
                                     {"q": query, "country": country, "page": page})
                except (requests.RequestException, ValueError) as error:
                    print(f"Himalayas search error for {query}/{country}: {error}")
                    break
                results = data.get("jobs", [])
                for raw in results:
                    _merge(jobs, himalayas_job(raw, code))
                time.sleep(PAUSE_SECONDS)
                if len(results) < 20:
                    break
    return list(jobs.values())


# ---------- Jooble ----------

def load_jooble_key():
    """Return the Jooble API key, or None when jooble_config.json is missing or empty."""
    if not JOOBLE_CONFIG.exists():
        return None
    try:
        key = json.loads(JOOBLE_CONFIG.read_text()).get("api_key", "").strip()
    except (ValueError, OSError):
        return None
    return key or None


def jooble_job(job, search_country):
    return {
        "title": job.get("title"),
        "company_name": job.get("company"),
        "candidate_required_location": job.get("location"),
        "url": job.get("link"),
        "description": job.get("snippet"),
        "job_type": job.get("type") or "",
        "publication_date": job.get("updated") or "",
        "category": "",
        "tags": [],
        "salary": job.get("salary") or "",
        "experience": "",
        "search_country": search_country,
    }


def search_jooble():
    """Search Jooble for on-site jobs. Skipped cleanly when no API key is configured."""
    key = load_jooble_key()
    if not key:
        print("Jooble skipped: no API key in jooble_config.json (see README).")
        return []
    jobs = {}
    for location, code in JOOBLE_LOCATIONS.items():
        for query in JOOBLE_QUERIES:
            print(f"Searching Jooble: {query} / {location}...")
            try:
                response = requests.post(f"https://jooble.org/api/{key}",
                                         json={"keywords": query, "location": location},
                                         headers=HEADERS, timeout=30)
                response.raise_for_status()
                results = response.json().get("jobs", [])
            except (requests.RequestException, ValueError) as error:
                print(f"Jooble search error for {query}/{location}: {error}")
                continue
            for raw in results:
                _merge(jobs, jooble_job(raw, code))
            time.sleep(PAUSE_SECONDS)
    return list(jobs.values())


# ---------- Workable ----------

# jobs.workable.com is Workable's public job search across all companies that hire with it.
WORKABLE_URL = "https://jobs.workable.com/api/v1/jobs"
WORKABLE_LOCATIONS = {"Egypt": "EG", "Cyprus": "CY"}
WORKABLE_QUERIES = ["data analyst", "business intelligence", "reporting analyst", "power bi",
                    "sql", "data", "analyst", "automation", "data scientist", "python"]


def workable_job(job, search_country):
    location = job.get("location") or {}
    places = job.get("locations") or [
        ", ".join(p for p in (location.get("city"), location.get("countryName")) if p)]
    workplace = (job.get("workplace") or "").replace("_", "-")
    company = job.get("company") or {}
    description = " ".join(part for part in (job.get("description"),
                                             job.get("requirementsSection"),
                                             job.get("benefitsSection")) if part)
    return {
        "title": job.get("title"),
        "company_name": company.get("title"),
        "candidate_required_location": "; ".join(places) + (f" ({workplace})" if workplace else ""),
        "url": job.get("url"),
        "description": description,
        "job_type": job.get("employmentType") or "",
        "publication_date": job.get("created") or "",
        "category": job.get("department") or "",
        "tags": [],
        "salary": "",
        "experience": "",
        "workplace": job.get("workplace") or "",
        "company_website": company.get("website") or "",
        "search_country": search_country,
    }


def search_workable():
    jobs = {}
    for location, code in WORKABLE_LOCATIONS.items():
        for query in WORKABLE_QUERIES:
            print(f"Searching Workable: {query} / {location}...")
            try:
                data = _get_json(WORKABLE_URL, {"query": query, "location": location})
            except (requests.RequestException, ValueError) as error:
                print(f"Workable search error for {query}/{location}: {error}")
                continue
            for raw in data.get("jobs", []):
                _merge(jobs, workable_job(raw, code))
            time.sleep(PAUSE_SECONDS)
    return list(jobs.values())


# ---------- helpers ----------

def _merge(jobs, job):
    """Add a job to the dict keyed by URL; if it is already there, add the search country."""
    url = job.get("url")
    if not url:
        return
    if url not in jobs:
        jobs[url] = job
        return
    existing = jobs[url]
    countries = {c for c in (existing.get("search_country") or "").split(",") if c}
    if job.get("search_country"):
        countries.add(job["search_country"])
    existing["search_country"] = ",".join(sorted(countries)) or None
