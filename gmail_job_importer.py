import base64
import re
from bs4 import BeautifulSoup
from gmail_reader import connect_gmail
import sqlite3
from job_hunter import save_job




SENDER = "jobalerts-noreply@linkedin.com"
GMAIL_QUERY = f"from:{SENDER} newer_than:30d"


def get_email_body(payload):
    plain_parts = []
    html_parts = []

    def extract_parts(part):
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")

        if data:
            decoded = base64.urlsafe_b64decode(data).decode(
                "utf-8", errors="replace"
            )

            if mime == "text/plain":
                plain_parts.append(decoded)
            elif mime == "text/html":
                html_parts.append(decoded)

        for child in part.get("parts", []):
            extract_parts(child)

    extract_parts(payload)

    if plain_parts:
        return "\n".join(plain_parts)

    if html_parts:
        return BeautifulSoup(
            "\n".join(html_parts), "html.parser"
        ).get_text("\n")

    return ""


def extract_jobs(body):
    lines = [
        line.strip()
        for line in body.splitlines()
        if line.strip()
    ]

    jobs = []

    # deviding the Email into a separated alerts
    blocks = []
    current_block = []

    for line in lines:
        if re.fullmatch(r"-{10,}", line):
            if current_block:
                blocks.append(current_block)
                current_block = []
        else:
            current_block.append(line)

    if current_block:
        blocks.append(current_block)



    ignored = {
        "This company is actively hiring",
        "Apply with resume & profile",
        "1 school alum",
        "2 school alumni",
        "3 school alumni",
        "4 school alumni"
    }

    salary_pattern = re.compile(
      r"^(?:[$€£]\s?[\d,]+|[\d,]+\s?(?:USD|EUR|GBP))"
      r".*(?:/|per\s)",
      re.IGNORECASE
    )




    for block in blocks:
        for index, line in enumerate(block):

            if not line.startswith("View job:"):
                continue

            url = line.replace("View job:", "").strip()

            match = re.search(
                r"/(?:comm/)?jobs/view/(\d+)",
                url
            )

            if not match:
                continue

            job_id = match.group(1)

            # extracting the data from only the same job alert
            details = [
                item for item in block[:index]
                if item not in ignored
                and not salary_pattern.search(item)
                and not item.startswith("Your job alert")
                and not item.startswith("New jobs match")
            ]

            if len(details) < 3:
                continue

            title, company, location = details[-3:]

            jobs.append({
                "title": title,
                "company": company,
                "location": location,
                "url": f"https://www.linkedin.com/jobs/view/{job_id}/"
            })

    return jobs

def job_exists(url):
    with sqlite3.connect("jobs.db") as connection:
        result = connection.execute(
            "SELECT 1 FROM jobs WHERE url = ? LIMIT 1",
            (url,)
        ).fetchone()

    return result is not None








def main():
    print("=" * 55)
    print("       GMAIL JOB IMPORTER - IMPORT MODE")
    print("=" * 55)

    service = connect_gmail()

    result = service.users().messages().list(
        userId="me",
        q=GMAIL_QUERY,
        maxResults=100
    ).execute()

    messages = result.get("messages", [])

    print(f"\nEmails found: {len(messages)}")

    all_jobs = {}
    emails_with_jobs = 0

    for message in messages:
        email = service.users().messages().get(
            userId="me",
            id=message["id"],
            format="full"
        ).execute()

        body = get_email_body(email["payload"])

        if not body:
            continue

        jobs = extract_jobs(body)

        if jobs:
            emails_with_jobs += 1

        for job in jobs:
            all_jobs[job["url"]] = job

    print(f"Emails containing jobs: {emails_with_jobs}")
    print(f"Unique jobs extracted: {len(all_jobs)}")

    print("\n" + "=" * 55)
    print("       SAVING NEW LINKEDIN JOBS")
    print("=" * 55)

    saved = 0
    skipped = 0

    for job in all_jobs.values():

        if job_exists(job["url"]):
            skipped += 1
            continue

        normalized_job = {
            "title": job["title"],
            "company_name": job["company"],
            "candidate_required_location": job["location"],
            "url": job["url"],
            "description": "",
            "salary": "",
            "job_type": "",
            "publication_date": "",
            "category": "LinkedIn Job Alert",
            "tags": ["LinkedIn", "Email Alert"]
        }

        if save_job(normalized_job, source="LinkedIn Email"):
            saved += 1

    print(f"\nNew jobs saved: {saved}")
    print(f"Existing jobs skipped: {skipped}")
    print(f"Total processed: {saved + skipped}")

    print("\n" + "=" * 55)
    print("LINKEDIN IMPORT COMPLETED")


if __name__ == "__main__":
    main()

