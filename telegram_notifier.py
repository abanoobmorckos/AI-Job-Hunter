import json
import requests
import sqlite3

DB_NAME = "jobs.db"


def send_telegram_message(message):
    with open("telegram_config.json", "r") as file:
        config = json.load(file)

    token = config["bot_token"]
    chat_id = config["chat_id"]

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    response = requests.post(
        url,
        json={
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=30
    )

    data = response.json()

    if data.get("ok"):
        print("Telegram notification sent successfully!")
        return True

    print("Telegram error:", data.get("description"))
    return False


def create_notification_table():
    connection = sqlite3.connect(DB_NAME)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS telegram_notifications (
            job_url TEXT PRIMARY KEY,
            sent_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.commit()
    connection.close()


def was_job_sent(job_url):
    connection = sqlite3.connect(DB_NAME)

    result = connection.execute(
        "SELECT 1 FROM telegram_notifications WHERE job_url = ?",
        (job_url,)
    ).fetchone()

    connection.close()

    return result is not None


def mark_job_as_sent(job_url):
    connection = sqlite3.connect(DB_NAME)

    connection.execute(
        "INSERT OR IGNORE INTO telegram_notifications (job_url) VALUES (?)",
        (job_url,)
    )

    connection.commit()
    connection.close()


if __name__ == "__main__":
    send_telegram_message(
        "🤖 AI Job Hunter is connected!"
    )
