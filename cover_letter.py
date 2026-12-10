"""Write a short, tailored cover letter for one job.

The letter is built from a fixed template filled with facts from applicant_profile.json,
so it never claims anything that is not in the profile. The only free text is one or two
"why this role" sentences written by the local LLM from the job description; they are
checked (no numbers, no claims about the candidate, short) and replaced by a plain
sentence when the check fails or Ollama is not running.
"""

import json
import re
from pathlib import Path

import requests

from job_matcher import clean_html

PROFILE_FILE = Path(__file__).resolve().parent / "applicant_profile.json"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.2:latest"

# Skills that can be named in the letter when the job mentions them (job wording -> letter wording)
SKILL_WORDS = {
    "sql": "SQL", "mysql": "MySQL", "python": "Python", "pandas": "pandas", "numpy": "NumPy",
    "power bi": "Power BI", "dashboard": "dashboards", "dashboards": "dashboards",
    "kpi": "KPI reporting", "kpis": "KPI reporting", "statistics": "statistics",
    "statistical": "statistics", "a b testing": "hypothesis testing",
    "hypothesis testing": "hypothesis testing", "excel": "Excel", "pivot": "Excel pivot tables", "tableau": None,
    "visualization": "data visualization", "visualisation": "data visualization",
    "data cleaning": "data cleaning", "etl": "data pipelines", "automation": "automation",
    "machine learning": "machine learning", "scikit learn": "scikit-learn",
    "tensorflow": "TensorFlow", "nlp": "NLP", "api": "REST APIs", "apis": "REST APIs",
    "git": "Git", "llm": "local LLMs",
    "matplotlib": "Matplotlib", "plotly": "Plotly", "streamlit": "Streamlit",
}
DEFAULT_SKILLS = ["SQL", "Python (pandas)", "statistics", "dashboards"]

BAD_HOOK_WORDS = ["i have", "i've", "my experience", "years", "degree", "i am skilled",
                  "i built", "i developed", "proven", "expert"]


def load_profile(path=PROFILE_FILE):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def _norm(text):
    text = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return f" {text.strip()} "


def job_text(job):
    return clean_html(job.get("description") or "")


def matched_skills(job, limit=6):
    norm = _norm(f"{job.get('title', '')} {job_text(job)}")
    found = []
    for word, label in SKILL_WORDS.items():
        if label and f" {word} " in norm and label not in found:
            found.append(label)
    for skill in DEFAULT_SKILLS:
        if len(found) >= 4:
            break
        if not any(skill.split()[0] in f for f in found):
            found.append(skill)
    return found[:limit]


def pick_projects(profile, job, count=2):
    """The projects whose keywords appear most in the job text (stable order on ties)."""
    norm = _norm(f"{job.get('title', '')} {job_text(job)}")
    scored = []
    for index, project in enumerate(profile["projects"]):
        hits = sum(1 for k in project["keywords"] if f" {_norm(k).strip()} " in norm)
        scored.append((-hits, index, project))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [project for _, _, project in scored[:count]]


def fallback_hook(job):
    return ("The role's focus on turning data into clear reporting and decisions matches "
            "the work I enjoy most.")


def hook_is_valid(text):
    if not text or len(text.split()) > 50 or len(text.split()) < 6:
        return False
    low = text.lower()
    if re.search(r"\d", text) or any(word in low for word in BAD_HOOK_WORDS):
        return False
    if "[" in text or "{" in text or "\n" in text.strip():
        return False
    return True


def llm_hook(job, timeout=180):
    """One or two sentences on why the role is interesting, or None."""
    description = job_text(job)[:4000]
    prompt = f"""Write one or two sentences (at most 40 words) for a cover letter, in the
first person, saying what interests the writer about this specific role and company.
Use only facts from the job description below. Do NOT mention the writer's skills,
experience, education, years or any numbers. No greeting. Return only the sentences.

Role: {job.get('title')}
Company: {job.get('company')}
Job description:
{description}"""
    try:
        response = requests.post(OLLAMA_URL, json={
            "model": MODEL, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.3, "num_predict": 90}}, timeout=timeout)
        response.raise_for_status()
        text = response.json().get("response", "").strip().strip('"').strip()
    except (requests.RequestException, ValueError):
        return None
    text = re.sub(r"\s+", " ", text)
    return text if hook_is_valid(text) else None


def build_letter(profile, job, hook=None):
    company = (job.get("company") or "").strip()
    if not company or company.lower().startswith("unknown"):
        company = ""
    title = (job.get("title") or "this").strip()
    exp = profile["experience"]
    first, second = pick_projects(profile, job)
    skills = matched_skills(job)
    hook = hook or fallback_hook(job)

    greeting = f"Dear Hiring Team at {company}," if company else "Dear Hiring Team,"
    closing_company = company or "your team"
    skills_text = ", ".join(skills[:-1]) + f" and {skills[-1]}" if len(skills) > 1 else skills[0]

    paragraphs = [
        greeting,
        f"I am applying for the {title} position. {hook}",
        (f"As a {exp['title']} at {exp['company']} in {exp['country']} ({exp['dates']}), I "
         f"extracted and processed operational and financial data with SQL, built dashboards "
         f"and visual reports to track project KPIs, and turned the results into insights "
         f"for project managers and senior leadership."),
        (f"I have also built end-to-end projects that show how I work. In {first['name']}, I "
         f"{first['fact']}. In {second['name']}, I {second['fact']}."),
        (f"For this role I would bring {skills_text}, a BSc in Computer Science (AI "
         f"department), and a habit of reporting every number with its sample size."),
        (f"I would welcome the chance to discuss how I can help {closing_company}. "
         f"My portfolio and code are at {profile['portfolio']}."),
        f"Kind regards,\n{profile['name']}\n{profile['phone']} | {profile['email']}",
    ]
    return "\n\n".join(paragraphs)


def allowed_numbers(profile, job):
    """Every number the letter may contain: those in the profile and in the job title."""
    source = json.dumps(profile, ensure_ascii=False) + " " + (job.get("title") or "")
    return set(re.findall(r"\d[\d,.]*\d|\d", source))


def check_letter(letter, profile, job):
    """Return a list of problems (empty when the letter is fine)."""
    problems = []
    allowed = allowed_numbers(profile, job)
    for number in re.findall(r"\d[\d,.]*\d|\d", letter):
        if number not in allowed:
            problems.append(f"unknown number {number}")
    words = len(letter.split())
    if not 140 <= words <= 300:
        problems.append(f"length {words} words")
    if re.search(r"\b(built|developed|created|designed|led)\b[^.]{0,60}\bpower bi\b", letter, re.I):
        problems.append("claims Power BI work")
    if "[" in letter or "{" in letter:
        problems.append("placeholder left")
    return problems


def write_cover_letter(job, profile=None, use_llm=True):
    profile = profile or load_profile()
    hook = llm_hook(job) if use_llm else None
    letter = build_letter(profile, job, hook)
    if check_letter(letter, profile, job):
        letter = build_letter(profile, job, None)
    return letter
