import json
import sqlite3
import requests

from datetime import datetime, timezone
from job_matcher import load_candidate_profile, load_jobs, clean_html

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.2:latest"
DB_NAME = "jobs.db"


def get_cached_analysis(job):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute(
        "SELECT ai_analysis FROM jobs WHERE url = ?",
        (job["url"],)
    )

    row = cursor.fetchone()
    conn.close()

    if row and row[0]:
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return None

    return None


def save_analysis(job, analysis):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE jobs
        SET ai_analysis = ?, ai_analyzed_at = ?
        WHERE url = ?
        """,
        (
            json.dumps(analysis, ensure_ascii=False),
            datetime.now(timezone.utc).isoformat(),
            job["url"]
        )
    )

    conn.commit()
    conn.close()


def analyze_job(job, profile):
    # Check database before calling AI
    cached = get_cached_analysis(job)

    if cached:
        print("Using saved AI analysis.")
        return cached

    print("No saved analysis. Starting local AI...")

    description = clean_html(job["description"])[:12000]

    candidate_info = {
        "education": profile.get("education", ""),
        "target_roles": profile.get("target_roles", []),
        "skills": profile.get("skills", []),
        "projects": profile.get("projects", []),
        "locations": profile.get("locations", [])
    }

    prompt = f"""
You are an expert technical recruitment analyst.

Evaluate this job against the candidate profile.

CANDIDATE:
{json.dumps(candidate_info, ensure_ascii=False)}

JOB:
Title: {job['title']}
Company: {job['company']}
Location: {job['location']}

Description:
{description}

RULES:
- Be honest and do not invent candidate qualifications.
- Only list matching skills explicitly supported by the profile.
- Do not assume a remote job accepts applicants from Cyprus.
- If Cyprus eligibility is not clear, use "unclear".
- Distinguish required skills from preferred skills.
- Consider whether the job is suitable for a junior candidate.
- Base your assessment on the actual job description.
- Relevance must be a number between 0 and 100.

Return ONLY valid JSON with these exact fields:
{{
    "relevance": 0,
    "job_category": "string",
    "required_experience": "string",
    "skills_required": [],
    "matching_skills": [],
    "missing_skills": [],
    "is_entry_level": true,
    "cyprus_eligibility": "unclear",
    "reason": "string",
    "recommendation": "maybe"
}}
"""

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1
            }
        },
        timeout=240
    )

    response.raise_for_status()

    result = json.loads(response.json()["response"])

    # Save result in database
    save_analysis(job, result)

    print("AI analysis saved successfully.")

    return result


def main():
    profile = load_candidate_profile()
    jobs = load_jobs()

    if not jobs:
        print("No jobs found in database.")
        return

    job = next(
        (j for j in jobs if "ai trainer" in j["title"].lower()),
        jobs[0]
    )

    print("Analyzing:", job["title"])
    print("Company:", job["company"])
    print("Using local AI model:", MODEL)
    print("\nPlease wait...\n")

    try:
        analysis = analyze_job(job, profile)

        print("\n========== AI JOB ANALYSIS ==========")
        print(json.dumps(analysis, indent=4, ensure_ascii=False))
        print("=====================================")

    except requests.RequestException as error:
        print("Ollama connection error:", error)

    except json.JSONDecodeError:
        print("AI returned invalid JSON.")

    except Exception as error:
        print("Analysis error:", error)


if __name__ == "__main__":
    main()
