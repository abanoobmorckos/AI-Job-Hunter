import argparse
import json
import sqlite3
import time
from datetime import datetime, timezone

import requests

from regions import normalize_region
from sources import search_himalayas, search_jobicy, search_jooble, search_workable

DB_NAME = "jobs.db"

KEYWORDS = [
    "AI Engineer",
    "Machine Learning",
    "Data Analyst",
    "Python Developer",
    "AI Automation",
    "Data Science",
    "Business Intelligence",
    "Reporting Analyst",
    "Analytics",
]

API_URL = "https://remotive.com/api/remote-jobs"

# Himalayas makes many requests, so it runs at most once every few hours.
HIMALAYAS_MIN_HOURS = 6


def create_database():
    """Create the database and ensure all required columns exist.

    date_found is set when a job is first inserted and never changed (first seen);
    last_seen is updated every time a source returns the job again.
    """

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
            "region": "TEXT",
            "last_seen": "TEXT",
            "search_country": "TEXT",
        }

        for column, data_type in new_columns.items():
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE jobs ADD COLUMN {column} {data_type}"
                )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS source_runs (
                source TEXT PRIMARY KEY,
                last_run TEXT
            )
        """)

        # Fill the new columns for jobs saved before they existed
        missing = connection.execute(
            "SELECT id, location FROM jobs WHERE region IS NULL"
        ).fetchall()
        connection.executemany(
            "UPDATE jobs SET region = ? WHERE id = ?",
            [(normalize_region(location), job_id) for job_id, location in missing],
        )
        connection.execute(
            "UPDATE jobs SET last_seen = date_found WHERE last_seen IS NULL"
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
    location = job.get("candidate_required_location", "Not specified")
    now = datetime.now(timezone.utc).isoformat()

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
                raw_data,
                experience,
                region,
                last_seen,
                search_country
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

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
                raw_data = excluded.raw_data,
                experience = excluded.experience,
                region = excluded.region,
                last_seen = excluded.last_seen,
                search_country = CASE
                    WHEN excluded.search_country IS NULL THEN jobs.search_country
                    WHEN jobs.search_country IS NULL OR jobs.search_country = '' THEN excluded.search_country
                    WHEN instr(',' || jobs.search_country || ',', ',' || excluded.search_country || ',') > 0
                        THEN jobs.search_country
                    ELSE jobs.search_country || ',' || excluded.search_country
                END
        """, (
            job.get("title", "Unknown title"),
            job.get("company_name", "Unknown company"),
            location,
            url,
            source,
            now,
            description,
            job.get("salary", ""),
            job.get("job_type", ""),
            job.get("publication_date", ""),
            job.get("category", ""),
            tags,
            raw_data,
            job.get("experience", ""),
            normalize_region(location),
            now,
            job.get("search_country"),
        ))

        return cursor.rowcount > 0


def source_is_due(source, min_hours):
    """True if the source has not run in the last min_hours hours."""
    with sqlite3.connect(DB_NAME) as connection:
        row = connection.execute(
            "SELECT last_run FROM source_runs WHERE source = ?", (source,)
        ).fetchone()
    if not row:
        return True
    last_run = datetime.fromisoformat(row[0])
    return (datetime.now(timezone.utc) - last_run).total_seconds() >= min_hours * 3600


def mark_source_run(source):
    with sqlite3.connect(DB_NAME) as connection:
        connection.execute(
            "INSERT INTO source_runs (source, last_run) VALUES (?, ?) "
            "ON CONFLICT(source) DO UPDATE SET last_run = excluded.last_run",
            (source, datetime.now(timezone.utc).isoformat()),
        )


def save_all(jobs, source):
    saved = 0
    for job in jobs:
        if save_job(job, source=source):
            saved += 1
    return saved


def main():

    parser = argparse.ArgumentParser(description="Collect jobs, then rank and notify.")
    parser.add_argument("--collect-only", action="store_true",
                        help="only collect jobs; skip ranking, AI analysis and Telegram")
    parser.add_argument("--force-all", action="store_true",
                        help="run every source now, ignoring the Himalayas interval")
    args = parser.parse_args()

    create_database()

    total_received = 0
    total_saved = 0

    for keyword in KEYWORDS:

        print(f"\nSearching for: {keyword}")

        jobs = search_jobs(keyword)

        print(f"Received: {len(jobs)} jobs")

        total_received += len(jobs)
        total_saved += save_all(jobs, "Remotive")

        time.sleep(1)

    print("\nSearching jobs from Jobicy...")
    jobicy_jobs = search_jobicy()
    print(f"Jobicy jobs received: {len(jobicy_jobs)}")
    total_received += len(jobicy_jobs)
    total_saved += save_all(jobicy_jobs, "Jobicy")

    if args.force_all or source_is_due("Himalayas", HIMALAYAS_MIN_HOURS):
        print("\nSearching jobs from Himalayas...")
        himalayas_jobs = search_himalayas()
        print(f"Himalayas jobs received: {len(himalayas_jobs)}")
        total_received += len(himalayas_jobs)
        total_saved += save_all(himalayas_jobs, "Himalayas")
        mark_source_run("Himalayas")
    else:
        print(f"\nHimalayas skipped: it runs at most every {HIMALAYAS_MIN_HOURS} hours.")

    print("\nSearching jobs from Workable (Egypt and Cyprus)...")
    workable_jobs = search_workable()
    print(f"Workable jobs received: {len(workable_jobs)}")
    total_received += len(workable_jobs)
    total_saved += save_all(workable_jobs, "Workable")

    print("\nSearching jobs from Jooble...")
    jooble_jobs = search_jooble()
    total_received += len(jooble_jobs)
    total_saved += save_all(jooble_jobs, "Jooble")

    print("\n========== JOB HUNTER REPORT ==========")
    print(f"Total jobs received: {total_received}")
    print(f"New or updated jobs: {total_saved}")

    with sqlite3.connect(DB_NAME) as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM jobs"
        ).fetchone()[0]

    print(f"Total jobs in database: {total}")
    print("=======================================")

    if args.collect_only:
        print("\nCollect-only mode: ranking and notifications skipped.")
        return

    from rank_jobs import main as rank_jobs_main

    print("\nStarting automatic job ranking...")
    rank_jobs_main()


if __name__ == "__main__":
    main()
