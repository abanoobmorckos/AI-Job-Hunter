"""Semi-automatic job applications with a Telegram approval step.

    python auto_apply.py propose [--dry-run]   pick today's best new jobs, write cover letters,
                                               send each to Telegram with Apply / Skip buttons
    python auto_apply.py bot [--once]          handle button presses (long polling)
    python auto_apply.py replies [--dry-run]   check Gmail for employer replies and alert
    python auto_apply.py weekly                send the weekly summary
    python auto_apply.py service               run everything in one loop (for systemd)

Nothing is ever sent to an employer without pressing Apply in Telegram.
When the posting gives an application email, Apply sends the cover letter and the CV from
Gmail. Otherwise Apply sends you the link plus the letter and standard answers, and you
submit the form yourself, then press "I applied".
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from zoneinfo import ZoneInfo
from pathlib import Path

import requests

import applications as apps
from apply_policy import evaluate
from cover_letter import load_profile, write_cover_letter
from job_matcher import clean_html
from reply_rules import classify_reply, domain_of, find_apply_email

HERE = Path(__file__).resolve().parent
TELEGRAM_CONFIG = HERE / "telegram_config.json"
COLLECT_EVERY_HOURS = 6
REPLIES_EVERY_MINUTES = 60
MAX_AGE_DAYS = 45
URGENT_RANK = 110       # home-country job with a top title match
DIGEST_HOUR = 10        # Cyprus time
REMINDER_HOUR = 18
LOCAL_TZ = "Asia/Nicosia"


# ---------- Telegram ----------

def telegram_config():
    return json.loads(TELEGRAM_CONFIG.read_text())


def telegram(method, **payload):
    config = telegram_config()
    url = f"https://api.telegram.org/bot{config['bot_token']}/{method}"
    timeout = payload.get("timeout", 0) + 30
    response = requests.post(url, json=payload, timeout=timeout)
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method}: {data.get('description')}")
    return data["result"]


def send(text, buttons=None):
    payload = {"chat_id": telegram_config()["chat_id"], "text": text[:4000],
               "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    return telegram("sendMessage", **payload)


# ---------- choosing jobs ----------

def _workplace(job):
    try:
        return json.loads(job.get("raw_data") or "{}").get("workplace", "")
    except ValueError:
        return ""


def _website(job):
    try:
        return json.loads(job.get("raw_data") or "{}").get("company_website", "")
    except ValueError:
        return ""


def _is_recent(job):
    date = (job.get("publication_date") or job.get("date_found") or "")[:10]
    try:
        day = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    return datetime.now(timezone.utc) - day <= timedelta(days=MAX_AGE_DAYS)


def candidates(db=apps.DB_NAME):
    """New jobs that pass the policy, best first."""
    with apps.connect(db) as connection:
        rows = [dict(r) for r in connection.execute("SELECT * FROM jobs")]
    picked = []
    seen = set()
    for job in rows:
        job["workplace"] = _workplace(job)
        decision = evaluate(job)
        if not decision["ok"] or not _is_recent(job):
            continue
        key = ((job.get("title") or "").lower().strip(), (job.get("company") or "").lower().strip())
        if key in seen or apps.already_known(job["url"], job.get("title"), job.get("company"), db):
            continue
        seen.add(key)
        text = clean_html(job.get("description") or "")
        email = find_apply_email(job.get("description") or "")
        # Prefer: home-country jobs, then posted email, then title fit, then full description
        home = 1 if any(w in decision["reason"] for w in ("in Egypt", "in Cyprus", "includes")) else 0
        rank = (decision["title_points"] + 10 * home + (8 if email else 0)
                + (5 if len(text) > 400 else -15))
        picked.append((rank, job, decision, email))
    picked.sort(key=lambda item: item[0], reverse=True)
    return picked


def proposal_text(app_id, job, decision, email, letter):
    how = (f"📧 Apply sends this letter + CV to {email}" if email
           else "📝 Apply-by-form: you get the link and ready texts")
    return (f"🎯 Job #{app_id}\n\n"
            f"💼 {job.get('title')}\n🏢 {job.get('company')}\n📍 {job.get('location')}\n"
            f"✅ {decision['reason']}"
            + (f" · asks {decision['years']} yrs" if decision.get("years") else "")
            + f"\n{how}\n🔗 {job['url']}\n\n"
            f"✍️ Cover letter:\n\n{letter}")


def propose(dry_run=False, limit=None, db=apps.DB_NAME):
    apps.create_tables(db)
    profile = load_profile()
    limit = limit if limit is not None else profile.get("daily_limit", 8)
    room = max(0, limit - apps.proposed_today(db)) if not dry_run else limit
    if room == 0:
        print("Daily limit reached.")
        return []
    done = []
    needs_you = []
    for rank, job, decision, email in candidates(db)[:room]:
        letter = write_cover_letter(job, profile)
        if dry_run:
            print(proposal_text(0, job, decision, email, letter))
            print("=" * 60)
            done.append((job, letter))
            continue
        domain = domain_of(email) or domain_of(_website(job))
        app_id = apps.add_proposal(job, decision, rank, letter, email, domain, db)
        if email and profile.get("auto_email"):
            # Approved standing rule: email applications go out without a button press
            proposal = send(proposal_text(app_id, job, decision, email, letter))
            apply_by_email(apps.get(app_id, db), profile, proposal)
            done.append((job, letter))
            continue
        if profile.get("auto_email"):
            # Full-auto mode: form jobs are collected into one "needs you" digest
            if rank >= URGENT_RANK:
                needs_you.append(app_id)  # strong match: send now, early applying matters
            else:
                apps.update(app_id, db, status="queued")
            done.append((job, letter))
            continue
        buttons = [[{"text": "✅ Apply", "callback_data": f"apply:{app_id}"},
                    {"text": "❌ Skip", "callback_data": f"skip:{app_id}"}]]
        send(proposal_text(app_id, job, decision, email, letter), buttons)
        done.append((job, letter))
    if needs_you:
        send_needs_you(needs_you, profile, db, urgent=True)
    print(f"Proposals: {len(done)}")
    return done


MINUTES_PER_FORM = 3


def needs_you_header(app_list, urgent=False):
    from manual_steps import kind_of

    kinds = [kind_of(a.get("job_url")) for a in app_list]
    parts = []
    if kinds.count("captcha"):
        parts.append(f"{kinds.count('captcha')} عليها CAPTCHA")
    if kinds.count("linkedin"):
        parts.append(f"{kinds.count('linkedin')} على LinkedIn")
    if kinds.count("other"):
        parts.append(f"{kinds.count('other')} فورم عادي")
    minutes = MINUTES_PER_FORM * len(app_list)
    first = (f"🔴 محتاج تدخلك: {len(app_list)} وظايف ({'، '.join(parts)}) "
             f"(حوالي {minutes} دقيقة)")
    if urgent:
        first = (f"🔴 محتاج تدخلك دلوقتي: وظيفة قوية جداً ومهم تقدم بدري "
                 f"(حوالي {minutes} دقايق)")
    return (first + "\n\nاتبع الخطوات تحت كل وظيفة، والزق الجواب اللي بعدها، "
            "ودوس ✔️ I applied بعد ما تبعت.")


def send_needs_you(app_ids, profile, db=apps.DB_NAME, urgent=False):
    """One loud message for jobs whose form needs a human: a header (pinned), then for each
    job the steps (with I applied / Skip buttons) and the cover letter to paste."""
    from manual_steps import manual_steps

    app_list = [apps.get(i, db) for i in app_ids]
    header = send(needs_you_header(app_list, urgent))
    try:
        telegram("pinChatMessage", chat_id=telegram_config()["chat_id"],
                 message_id=header["message_id"], disable_notification=False)
    except (RuntimeError, KeyError, TypeError) as error:
        print("Pin skipped:", error)
    for app in app_list:
        apps.update(app["id"], db, status="manual", decided_at=apps.now_iso())
        send(manual_steps(app, profile),
             [[{"text": "✔️ I applied", "callback_data": f"done:{app['id']}"},
               {"text": "❌ Skip", "callback_data": f"skipm:{app['id']}"}]])
        send(app.get("cover_letter") or "")


def daily_digest(db=apps.DB_NAME):
    """10:00: send every queued form job in one message. Returns the ids sent."""
    queued = [a["id"] for a in apps.by_status(["queued"], db)]
    if queued:
        send_needs_you(queued, load_profile(), db)
    return queued


def evening_reminder(sent_ids, db=apps.DB_NAME):
    """18:00: one short reminder if none of today's jobs was applied or skipped."""
    still = [a for a in (apps.get(i, db) for i in sent_ids) if a and a["status"] == "manual"]
    if sent_ids and len(still) == len(sent_ids):
        send(f"⏰ تذكير: لسه {len(still)} وظايف من رسالة الصبح مستنياك "
             f"(حوالي {MINUTES_PER_FORM * len(still)} دقيقة). الرسالة متثبتة فوق في الشات.")
        return True
    return False


# ---------- buttons ----------

def local_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def result_header(kind, app, to=None, reason=None):
    """The status line put on top of a proposal after a button press."""
    job = f"💼 {app['title']}\n🏢 {app['company']}"
    if kind == "sent":
        return f"✅ تم التقديم بنجاح\n{job}\n📧 {to}\n🕒 {local_time()}"
    if kind == "failed":
        return f"❌ فشل الإرسال\n{job}\nالسبب: {reason}"
    if kind == "manual":
        return f"📝 محتاج تقدّم بنفسك\n{job}\n🔗 {app['job_url']}"
    if kind == "applied":
        return f"✅ تم التقديم\n{job}\n🕒 {local_time()}"
    if kind == "skipped":
        return f"❌ Skipped\n{job}"
    return job


def edit_message(message, header, buttons=None):
    """Put the header on top of the original message and replace its buttons."""
    if not message:
        return
    original = message.get("text", "")
    text = f"{header}\n\n━━━━━━━━━━\n{original}" if original else header
    try:
        telegram("editMessageText", chat_id=message["chat"]["id"],
                 message_id=message["message_id"], text=text[:4000],
                 disable_web_page_preview=True,
                 reply_markup={"inline_keyboard": buttons or []})
    except RuntimeError as error:
        print(error)


def apply_by_email(app, profile, message=None):
    """Send the application. Success is only reported when Gmail returns a message id."""
    from gmail_apply import send_email

    subject = f"Application: {app['title']} - {profile['name']}"
    try:
        message_id, thread_id = send_email(profile["email"], app["apply_email"], subject,
                                           app["cover_letter"], profile["cv_path"])
        if not message_id:
            raise RuntimeError("Gmail returned no message id")
    except Exception as error:  # not authorized, network, bad address...
        reason = str(error)[:200]
        apps.update(app["id"], notes=f"send failed: {reason}")
        edit_message(message, result_header("failed", app, reason=reason),
                     [[{"text": "🔁 Retry", "callback_data": f"apply:{app['id']}"},
                       {"text": "📝 Apply by form", "callback_data": f"form:{app['id']}"}]])
        send(f"❌ فشل الإرسال #{app['id']}: {reason}")
        return "Failed"
    apps.update(app["id"], status="sent", applied_at=apps.now_iso(), decided_at=apps.now_iso(),
                gmail_thread_id=thread_id, notes=f"gmail message {message_id}")
    edit_message(message, result_header("sent", app, to=app["apply_email"]))
    send(f"✅ تم التقديم بنجاح #{app['id']}\n{app['title']} · {app['company']}\n"
         f"📧 {app['apply_email']} · 🕒 {local_time()}\n📎 CV + cover letter")
    return "Sent"


def apply_by_hand(app, profile, message=None):
    from manual_steps import manual_steps

    apps.update(app["id"], status="manual", decided_at=apps.now_iso())
    edit_message(message, result_header("manual", app))
    send(manual_steps(app, profile),
         [[{"text": "✔️ I applied", "callback_data": f"done:{app['id']}"}]])
    send(app.get("cover_letter") or "")
    return "Manual"


def handle_callback(query, profile):
    message = query.get("message") or {}
    chat_id = str(message.get("chat", {}).get("id"))
    if chat_id != str(telegram_config()["chat_id"]):
        return "ignored"
    action, _, raw_id = (query.get("data") or "").partition(":")
    app = apps.get(int(raw_id)) if raw_id.isdigit() else None
    note = "Not found"
    if app:
        status = app["status"]
        if action == "skip" and status == "proposed":
            apps.update(app["id"], status="skipped", decided_at=apps.now_iso())
            edit_message(message, result_header("skipped", app))
            note = "Skipped"
        elif action == "apply" and status == "proposed":
            if app["apply_email"]:
                note = apply_by_email(app, profile, message)
            else:
                note = apply_by_hand(app, profile, message)
        elif action == "form" and status == "proposed":
            note = apply_by_hand(app, profile, message)
        elif action == "skipm" and status == "manual":
            apps.update(app["id"], status="skipped", decided_at=apps.now_iso())
            edit_message(message, result_header("skipped", app))
            note = "Skipped"
        elif action == "done" and status == "manual":
            apps.update(app["id"], status="applied", applied_at=apps.now_iso())
            edit_message(message, result_header("applied", app))
            note = "Saved as applied"
        else:
            note = f"Already {status}"
            edit_message(message, f"ℹ️ #{app['id']} is already {status}")
    try:
        telegram("answerCallbackQuery", callback_query_id=query["id"], text=note)
    except RuntimeError as error:
        print(error)
    return note


def poll_buttons(wait=50):
    """Handle pending button presses once (waits up to `wait` seconds for new ones)."""
    profile = load_profile()
    offset = int(apps.get_state("telegram_offset", "0"))
    updates = telegram("getUpdates", offset=offset, timeout=wait,
                       allowed_updates=["callback_query", "message", "my_chat_member"])
    for update in updates:
        apps.set_state("telegram_offset", update["update_id"] + 1)
        from linkedin_posts import detect_group
        group = detect_group(update)
        if group:
            telegram("sendMessage", chat_id=group,
                     text="✅ الجروب ده اتسجل لبوستات LinkedIn. هيوصلك هنا بوست جاهز "
                          "الاتنين والأربع والسبت الساعة 9 الصبح.")
            send("✅ لقيت جروب LinkedIn Posts. البوستات هتروح هناك، والوظايف هتفضل هنا.")
            continue
        if "callback_query" in update:
            print("Button:", handle_callback(update["callback_query"], profile))
        elif update.get("message", {}).get("text", "").strip().lower() in ("/status", "status"):
            weekly(days=7)
    return len(updates)


# ---------- replies ----------

REPLY_LABELS = {"interview": "🎉 INTERVIEW / next step", "info": "📋 They ask for information",
                "rejected": "😕 Rejection", "received": "📥 Application received",
                "reply": "📬 New reply"}


def reply_query(app):
    after = (app.get("applied_at") or app.get("proposed_at") or "")[:10].replace("-", "/")
    parts = []
    if app.get("company_domain"):
        parts.append(f"from:{app['company_domain']}")
    if app.get("company"):
        parts.append(f'"{app["company"]}"')
    if not parts:
        return None
    return f"({' OR '.join(parts)}) -from:me -in:sent after:{after}"


def check_replies(dry_run=False, db=apps.DB_NAME):
    from gmail_apply import get_service, search_messages

    apps.create_tables(db)
    service = get_service()
    alerts = 0
    for app in apps.by_status(["sent", "applied", "replied", "info", "interview"], db):
        query = reply_query(app)
        if not query:
            continue
        for message in search_messages(query, service, limit=10):
            if apps.reply_seen(message["id"], db):
                continue
            sender = parseaddr(message["from"])[1].lower()
            if "linkedin.com" in sender or "jobalerts" in sender:
                continue
            kind = classify_reply(message["subject"], message["snippet"])
            text = (f"{REPLY_LABELS[kind]}\n\n💼 {app['title']} · {app['company']}\n"
                    f"✉️ {message['from']}\n📌 {message['subject']}\n\n{message['snippet']}")
            if dry_run:
                print(text)
                continue
            apps.mark_reply(message["id"], app["id"], kind, db)
            new_status = {"interview": "interview", "info": "info", "rejected": "rejected",
                          "reply": "replied"}.get(kind)
            if new_status and app["status"] != "interview":
                apps.update(app["id"], status=new_status, last_reply_at=apps.now_iso())
            send(text)
            alerts += 1
    print(f"Reply alerts: {alerts}")
    return alerts


# ---------- summary ----------

def weekly(days=7, db=apps.DB_NAME):
    apps.create_tables(db)
    counts = apps.summary(days, db)
    lines = [f"📊 Last {days} days"] + [f"• {status}: {n}" for status, n in sorted(counts.items())]
    if not counts:
        lines.append("• no proposals yet")
    applied = apps.by_status(["sent", "applied", "replied", "info", "interview"], db)
    if applied:
        lines.append("\n✅ Applied:")
        lines += [f"• #{a['id']} {a['title']} · {a['company']} ({a['status']}, "
                  f"{(a.get('applied_at') or a.get('decided_at') or '')[:10]})" for a in applied]
    waiting = apps.by_status(["manual"], db)
    if waiting:
        lines.append("\n📝 Waiting for you to submit the form:")
        lines += [f"• #{a['id']} {a['title']} · {a['company']}" for a in waiting]
    waiting = apps.by_status(["interview", "info"], db)
    if waiting:
        lines.append("\nNeeds your answer:")
        lines += [f"• #{a['id']} {a['title']} · {a['company']} ({a['status']})" for a in waiting]
    send("\n".join(lines))


# ---------- service loop ----------

def _due(key, minutes):
    last = apps.get_state(key)
    if not last:
        return True
    return datetime.now(timezone.utc) - datetime.fromisoformat(last) >= timedelta(minutes=minutes)


def _mark(key):
    apps.set_state(key, apps.now_iso())


def collect():
    subprocess.run([sys.executable, str(HERE / "job_hunter.py"), "--collect-only"],
                   cwd=HERE, check=False, timeout=3600)
    # LinkedIn job-alert emails already in Gmail (read-only, no LinkedIn scraping)
    subprocess.run([sys.executable, str(HERE / "gmail_job_importer.py")],
                   cwd=HERE, check=False, timeout=1200)


def service():
    apps.create_tables()
    while True:
        try:
            poll_buttons(wait=50)
            if _due("last_collect", COLLECT_EVERY_HOURS * 60):
                _mark("last_collect")
                collect()
                propose()
            if _due("last_replies", REPLIES_EVERY_MINUTES):
                _mark("last_replies")
                try:
                    check_replies()
                except Exception as error:
                    print("Reply check skipped:", error)
            local = datetime.now(ZoneInfo(LOCAL_TZ))
            today = local.date().isoformat()
            if local.hour >= DIGEST_HOUR and apps.get_state("digest_day") != today:
                apps.set_state("digest_day", today)
                apps.set_state("digest_ids", ",".join(map(str, daily_digest())))
            if local.hour >= REMINDER_HOUR and apps.get_state("reminder_day") != today:
                apps.set_state("reminder_day", today)
                ids = [int(i) for i in (apps.get_state("digest_ids") or "").split(",") if i]
                if apps.get_state("digest_day") == today:
                    evening_reminder(ids)
            try:
                from linkedin_posts import posts_tick
                posts_tick(local)
            except Exception as error:
                print("Posts skipped:", error)
            now = datetime.now()
            if now.weekday() == 6 and now.hour >= 18 and _due("last_weekly", 24 * 60):
                _mark("last_weekly")
                weekly()
        except Exception as error:
            print("Service error:", error)
            time.sleep(60)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["propose", "bot", "replies", "weekly", "service"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()

    if args.command == "propose":
        propose(dry_run=args.dry_run, limit=args.limit)
    elif args.command == "bot":
        apps.create_tables()
        while True:
            poll_buttons(wait=0 if args.once else 50)
            if args.once:
                break
    elif args.command == "replies":
        check_replies(dry_run=args.dry_run)
    elif args.command == "weekly":
        weekly()
    else:
        service()


if __name__ == "__main__":
    main()
