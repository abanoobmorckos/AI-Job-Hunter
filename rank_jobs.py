import requests

from job_matcher import (
    load_candidate_profile,
    load_jobs,
    score_job
)

from ai_analyzer import analyze_job

from telegram_notifier import (
    send_telegram_message,
    create_notification_table,
    was_job_sent,
    mark_job_as_sent
)


def main():
    profile = load_candidate_profile()
    jobs = load_jobs()

    create_notification_table()

    ranked_jobs = []
    excluded_jobs = []

    for job in jobs:
        result = score_job(profile, job)

        if result["status"] == "Eligible":
            ranked_jobs.append((job, result))
        else:
            excluded_jobs.append((job, result))

    ranked_jobs.sort(
        key=lambda item: item[1]["total_score"],
        reverse=True
    )

    print("\n" + "=" * 60)
    print("       AI JOB HUNTER - JOB RANKING SYSTEM")
    print("=" * 60)

    print(f"\nCandidate: {profile['name']}")
    print(f"Total Jobs: {len(jobs)}")
    print(f"Eligible Jobs: {len(ranked_jobs)}")
    print(f"Excluded Jobs: {len(excluded_jobs)}")

    print("\n" + "=" * 60)
    print("             BEST MATCHING JOBS")
    print("=" * 60)

    notifications_sent = 0

    for job, result in ranked_jobs:

        print(f"\nScore: {result['total_score']}%")
        print(f"Level: {result['match_level']}")
        print(f"Title: {job['title']}")
        print(f"Company: {job['company']}")
        print(f"Location: {job['location']}")
        print(f"Matched Skills: {', '.join(result['matched_skills'])}")
        print(f"Apply: {job['url']}")

        print("\nAI ANALYSIS:")
        try:
            ai_result = analyze_job(job, profile)
        except (requests.RequestException, ValueError, KeyError) as error:
            # One failed AI call (Ollama down, bad JSON) should not stop the whole run
            print("AI Error:", error)
            print("-" * 60)
            continue

        relevance = ai_result.get("relevance", 0)
        recommendation = str(
            ai_result.get("recommendation", "")
        ).lower()

        print(f"AI Relevance: {relevance}")
        print(f"AI Recommendation: {recommendation}")
        print(f"Entry Level: {ai_result.get('is_entry_level', 'N/A')}")
        print(f"Cyprus Eligibility: {ai_result.get('cyprus_eligibility', 'N/A')}")
        print(f"Reason: {ai_result.get('reason', 'N/A')}")

        job_url = job["url"]

        if (
            relevance >= 70
            and recommendation in ("apply", "maybe")
            and ai_result.get("is_entry_level") is True
            and not was_job_sent(job_url)
        ):

            message = (
                "🎯 NEW JOB MATCH!\n\n"
                f"💼 Position: {job['title']}\n"
                f"🏢 Company: {job['company']}\n"
                f"📍 Location: {job['location']}\n"
                f"📊 Match Score: {result['total_score']}%\n"
                f"🤖 AI Relevance: {relevance}\n"
                f"📌 Recommendation: {recommendation}\n\n"
                f"📝 Reason:\n{ai_result.get('reason', 'N/A')}\n\n"
                f"🔗 Apply Here:\n{job_url}"
            )

            if send_telegram_message(message):
                mark_job_as_sent(job_url)
                notifications_sent += 1

        print("-" * 60)

    print("\nRanking and AI analysis completed successfully.")
    print(f"Telegram Notifications Sent: {notifications_sent}")


if __name__ == "__main__":
    main()
