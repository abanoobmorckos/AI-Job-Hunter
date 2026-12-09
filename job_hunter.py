import requests
import sqlite3
import json
import time
from datetime import datetime, timezone
from rank_jobs import main as rank_jobs_main

DB_NAME = "jobs.db"

KEYWORDS = [
    "AI Engineer",
    "Machine Learning",
    "Data Analyst",
    "Python Developer",
    "AI Automation",
    "Data Science",
]

API_URL = "https://remotive.com/api/remote-jobs"


def create_database():
    """Create the database and ensure all required columns exist."""

    with sqlite3.connect(DB_NAME) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT,
                location TEXT,
                url TEXT UNIQUE,
                source TEXT,
                date_found TEXT
            )
        """)

        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(jobs)")
        }

        new_columns = {
            "description": "TEXT",
            "salary": "TEXT",
            "job_type": "TEXT",
            "publication_date": "TEXT",
            "category": "TEXT",
            "tags": "TEXT",
            "experience": "TEXT",
            "raw_data": "TEXT",
            "ai_analysis": "TEXT",
            "ai_analyzed_at": "TEXT",
        }

        for column, data_type in new_columns.items():
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE jobs ADD COLUMN {column} {data_type}"
                )


def search_jobs(keyword):
    """Fetch jobs from Remotive API."""

    try:
        response = requests.get(
            API_URL,
            params={"search": keyword},
            timeout=30,
            headers={"User-Agent": "AI-Job-Hunter/2.0"},
        )

        response.raise_for_status()

        return response.json().get("jobs", [])

    except (requests.RequestException, ValueError) as error:
        print(f"Search error for {keyword}: {error}")
        return []





def search_jobicy():
    """Fetch jobs from multiple Jobicy locations."""

    locations = [
        "europe",
        "cyprus",
        "united-arab-emirates",
        "anywhere"
    ]

    unique_jobs = {}

    for geo in locations:
        print(f"Searching Jobicy: {geo}...")

        try:
            response = requests.get(
                "https://jobicy.com/api/jobs",
                params={
                    "count": 50,
                    "geo": geo,
                    "industry": "engineering"
                },
                timeout=30
            )

            response.raise_for_status()

            jobs = response.json().get("jobs", [])

            for job in jobs:
                url = job.get("url")

                if not url or url in unique_jobs:
                    continue

                unique_jobs[url] = {
                    "title": job.get("jobTitle"),
                    "company_name": job.get("companyName"),
                    "candidate_required_location": job.get("jobGeo"),
                    "url": url,
                    "description": job.get("jobDescription"),
                    "job_type": ", ".join(job.get("jobType", [])) if isinstance(job.get("jobType"), list) else job.get("jobType", ""),
                    "publication_date": job.get("pubDate"),
                    "category": ", ".join(job.get("jobIndustry", [])) if isinstance(job.get("jobIndustry"), list) else job.get("jobIndustry", ""),
                    "tags": [],
                    "salary": "",
                    "experience": job.get("jobLevel")
                }

            time.sleep(2)

        except (requests.RequestException, ValueError) as error:
            print(f"Jobicy search error for {geo}: {error}")

    return list(unique_jobs.values())







def save_job(job, source="Remotive"):
    """Insert or update a job in the database."""

    url = job.get("url")

    if not url:
        return False

    description = job.get("description", "")

    tags = job.get("tags", [])

    if isinstance(tags, list):
        tags = ", ".join(str(tag) for tag in tags)

    raw_data = json.dumps(job, ensure_ascii=False)

    with sqlite3.connect(DB_NAME) as connection:

        cursor = connection.execute("""
            INSERT INTO jobs (
                title,
                company,
                location,
                url,
                source,
                date_found,
                description,
                salary,
                job_type,
                publication_date,
                category,
                tags,
                raw_data
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(url) DO UPDATE SET
                title = excluded.title,
                company = excluded.company,
                location = excluded.location,
                description = excluded.description,
                ai_analysis = CASE
                    WHEN jobs.description != excluded.description THEN NULL
                    ELSE jobs.ai_analysis
                END,
                ai_analyzed_at = CASE
                    WHEN jobs.description != excluded.description THEN NULL
                    ELSE jobs.ai_analyzed_at
                END,
                salary = excluded.salary,
                job_type = excluded.job_type,
                publication_date = excluded.publication_date,
                category = excluded.category,
                tags = excluded.tags,
                raw_data = excluded.raw_data
        """, (
            job.get("title", "Unknown title"),
            job.get("company_name", "Unknown company"),
            job.get("candidate_required_location", "Not specified"),
            url,
            source,
            datetime.now(timezone.utc).isoformat(),
            description,
            job.get("salary", ""),
            job.get("job_type", ""),
            job.get("publication_date", ""),
            job.get("category", ""),
            tags,
            raw_data,
        ))

        return cursor.rowcount > 0


def main():

    create_database()

    total_received = 0
    total_saved = 0

    for keyword in KEYWORDS:

        print(f"\nSearching for: {keyword}")

        jobs = search_jobs(keyword)

        print(f"Received: {len(jobs)} jobs")

        total_received += len(jobs)

        for job in jobs:

            if save_job(job):
                total_saved += 1

        time.sleep(1)

    print("\nSearching jobs from Jobicy...")

    jobicy_jobs = search_jobicy()

    print(f"Jobicy jobs received: {len(jobicy_jobs)}")

    total_received += len(jobicy_jobs)

    for job in jobicy_jobs:

        if save_job(job, source="Jobicy"):
            total_saved += 1

    print("\n========== JOB HUNTER REPORT ==========")
    print(f"Total jobs received: {total_received}")
    print(f"New or updated jobs: {total_saved}")

    with sqlite3.connect(DB_NAME) as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM jobs"
        ).fetchone()[0]

    print(f"Total jobs in database: {total}")
    print("=======================================")

    print("\nStarting automatic job ranking...")
    rank_jobs_main()


if __name__ == "__main__":
    main()
