"""LinkedIn post drafts sent to a separate Telegram group, once a day at a random time.

Nothing is posted to LinkedIn: each draft arrives in the "LinkedIn Posts" group for the
owner to copy, edit and post. Topics rotate between a finding from one of the projects
(only numbers measured in those projects), a practical SQL / Excel / pandas tip, and a
short take on a recent data/AI article from a public RSS feed (with its link).

The group is detected automatically: add the bot to the group and send any message there.
"""

import random
import re
import xml.etree.ElementTree as ET

import requests

import applications as apps

POST_WINDOW = (9, 20)     # a different random time every day, Cyprus time
NOTE = "انسخه، عدّل براحتك، وانشره 👇 (احفظ الصورة وحطها مع البوست)"
RSS_FEEDS = ["https://www.kdnuggets.com/feed"]
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.2:latest"

FINDINGS = [
    ("olist",
     "Late deliveries hurt reviews more than I expected.\n\n"
     "In my e-commerce project I analysed about 100,000 orders from Olist, a Brazilian "
     "marketplace, with SQL (joins, CTEs and window functions).\n\n"
     "The clearest result: 62.4% of late orders got a 1-2 star review, against 9.3% of orders "
     "that arrived on time.\n\n"
     "A second finding surprised me: 97% of customers ordered only once, so retention is "
     "a bigger opportunity than acquisition.\n\n"
     "My takeaway as an analyst: before building a model, check the simple operational "
     "metrics. Sometimes one well-chosen comparison explains most of the story.\n\n"
     "Full analysis and SQL: {portfolio}\n\n#DataAnalysis #SQL"),
    ("telco",
     "Contract type told me more about churn than any model feature.\n\n"
     "I tested churn drivers for 7,043 customers in IBM's sample telecom dataset using chi-square and Mann-Whitney "
     "tests before training anything.\n\n"
     "Customers on month-to-month contracts churned at 42.7%, compared with 2.8% for "
     "two-year contracts. That single comparison is something a business team can act on "
     "the same week.\n\n"
     "The model came after: it finds 78.3% of churners, with a ROC-AUC of 0.842. I cared "
     "most about recall, because missing a churner usually costs more than a retention "
     "call that was not needed.\n\n"
     "Lesson: test the hypothesis first, then model, and choose the metric that matches the "
     "business cost.\n\nProject: {portfolio}\n\n#DataAnalytics #Statistics"),
    ("jobmarket",
     "What do data job postings actually ask for?\n\n"
     "I collected 1,334 job postings and cleaned them down to 1,247 unique jobs.\n\n"
     "Among postings that described data or AI work, Python appeared in 55.4% and SQL in "
     "28.7%. LLM-related skills already appeared in 40.4% of them.\n\n"
     "I reported every share with its sample size and a 95% confidence interval, because "
     "a percentage without its base can mislead.\n\n"
     "For anyone starting out: SQL and Python together are still the safest foundation, "
     "and it is worth learning how LLM tools fit into analysis work.\n\n"
     "Method and code: {portfolio}\n\n#DataAnalyst #Python #SQL"),
    ("jobhunter",
     "I automated the boring part of my own job search.\n\n"
     "I built a small Python pipeline that collects postings from public job APIs into "
     "SQLite, scores them with simple rules (role, seniority, location, experience), and "
     "asks a local LLM running on my laptop to review the best matches.\n\n"
     "On one run it collected 1,000 jobs and the rules kept 75 eligible ones, so the LLM "
     "only had to read a small share. Matches arrive on Telegram.\n\n"
     "What I learned: rules first, LLM second. Cheap filters remove most of the noise, and "
     "the model is only used where judgement helps.\n\n"
     "Code: {github}\n\n#Python #Automation #LLM"),
]

TIPS = [
    ("SQL tip: keep the latest row per customer with a window function.\n\n"
     "Instead of a self-join, number the rows and keep the first one:\n\n"
     "WITH ranked AS (\n  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id "
     "ORDER BY order_date DESC) AS rn\n  FROM orders\n)\nSELECT * FROM ranked WHERE rn = 1;\n\n"
     "It is easier to read, and changing \"latest\" to \"first\" is one word.\n\n#SQL #DataAnalysis"),
    ("Excel tip: XLOOKUP replaces most VLOOKUP headaches.\n\n"
     "=XLOOKUP(A2, Customers[ID], Customers[Country], \"Not found\")\n\n"
     "It looks left or right, does not break when a column is inserted, and the fourth "
     "argument handles missing values without wrapping everything in IFERROR.\n\n"
     "Pair it with a Pivot Table on top of a proper Excel Table and your report updates "
     "itself when new rows arrive.\n\n#Excel #DataAnalysis"),
    ("pandas tip: named aggregation makes group summaries readable.\n\n"
     "summary = df.groupby(\"region\").agg(\n    orders=(\"order_id\", \"nunique\"),\n"
     "    revenue=(\"price\", \"sum\"),\n    avg_review=(\"review_score\", \"mean\"),\n)\n\n"
     "You get clear column names in one step, with no renaming or multi-level headers "
     "afterwards.\n\n#Python #pandas"),
    ("SQL tip: COUNT(*) and COUNT(column) are not the same.\n\n"
     "COUNT(*) counts rows. COUNT(review_score) skips NULLs. If the two differ, you have "
     "missing data, and any average you report is based on fewer rows than you think.\n\n"
     "I now check both before reporting a rate, and I always write the sample size next to "
     "the percentage.\n\n#SQL #DataQuality"),
    ("Excel tip: before building a Pivot Table, turn the range into a Table (Ctrl + T).\n\n"
     "New rows are picked up automatically, formulas use readable names like Sales[Amount], "
     "and slicers work out of the box.\n\n"
     "Small habit, fewer broken reports.\n\n#Excel #Reporting"),
    ("pandas tip: check your joins.\n\n"
     "pd.merge(orders, customers, on=\"customer_id\", how=\"left\", validate=\"many_to_one\", "
     "indicator=True)\n\n"
     "validate raises an error if the join would duplicate rows, and indicator shows which "
     "rows did not match. Both have saved me from silently wrong totals.\n\n#Python #pandas"),
]


# Title and code shown on each tip's image (same order as TIPS)
TIP_CARDS = [
    ("SQL: latest row per customer",
     "WITH ranked AS (\n  SELECT *,\n    ROW_NUMBER() OVER (\n      PARTITION BY customer_id\n"
     "      ORDER BY order_date DESC) AS rn\n  FROM orders\n)\nSELECT * FROM ranked WHERE rn = 1;"),
    ("Excel: XLOOKUP instead of VLOOKUP",
     "=XLOOKUP(A2,\n         Customers[ID],\n         Customers[Country],\n         \"Not found\")"),
    ("pandas: named aggregation",
     "summary = df.groupby(\"region\").agg(\n    orders=(\"order_id\", \"nunique\"),\n"
     "    revenue=(\"price\", \"sum\"),\n    avg_review=(\"review_score\", \"mean\"),\n)"),
    ("SQL: COUNT(*) vs COUNT(column)",
     "SELECT\n  COUNT(*)            AS all_rows,\n  COUNT(review_score) AS rows_with_score\nFROM reviews;"),
    ("Excel: make it a Table first",
     "Select the range  ->  Ctrl + T\n\n=SUM(Sales[Amount])\nInsert > PivotTable > from Table"),
    ("pandas: check your joins",
     "pd.merge(orders, customers,\n         on=\"customer_id\", how=\"left\",\n"
     "         validate=\"many_to_one\",\n         indicator=True)"),
]


# ---------- Telegram group ----------

def posts_chat_id():
    return apps.get_state("posts_chat_id")


def detect_group(update):
    """Save the chat id of the group the bot was added to (or a message from a group).
    Returns the chat id when a new group was saved."""
    chat = ((update.get("my_chat_member") or {}).get("chat")
            or (update.get("message") or {}).get("chat") or {})
    if chat.get("type") not in ("group", "supergroup") or posts_chat_id():
        return None
    apps.set_state("posts_chat_id", chat["id"])
    return chat["id"]


# ---------- drafts ----------

def _profile_links():
    from cover_letter import load_profile
    profile = load_profile()
    return {"portfolio": profile["portfolio"], "github": profile["github"]}


def finding_post(index):
    name, text = FINDINGS[index % len(FINDINGS)]
    return text.format(**_profile_links())


def finding_draft(index):
    from post_images import finding_image
    name, _ = FINDINGS[index % len(FINDINGS)]
    return finding_post(index), _safe_image(lambda: finding_image(name))


def tip_post(index):
    return TIPS[index % len(TIPS)]


def tip_draft(index):
    from post_images import tip_image
    i = index % len(TIPS)
    title, code = TIP_CARDS[i]
    return tip_post(index), _safe_image(lambda: tip_image(i, title, code))


def _safe_image(make):
    try:
        return make()
    except Exception as error:  # an image must never block the draft
        print("Post image skipped:", error)
        return None


def latest_article(timeout=20):
    for feed in RSS_FEEDS:
        try:
            response = requests.get(feed, timeout=timeout,
                                    headers={"User-Agent": "AI-Job-Hunter/2.0"})
            response.raise_for_status()
            item = ET.fromstring(response.content).find("./channel/item")
        except (requests.RequestException, ET.ParseError):
            continue
        if item is not None:
            return {"title": (item.findtext("title") or "").strip(),
                    "link": (item.findtext("link") or "").strip()}
    return None


def take_is_valid(text):
    if not text or not 15 <= len(text.split()) <= 70 or re.search(r"\d", text):
        return False
    low = text.lower()
    return not any(w in low for w in ("i have years", "in my years", "as an expert", "power bi"))


def llm_take(title):
    prompt = (f"Article title: {title}\n\nWrite two or three sentences, first person, modest "
              "tone, giving a junior data analyst's view on why this topic matters for "
              "everyday analysis work. Only react to the title; do not state facts about the "
              "article. No numbers, no hashtags, no emojis. Return only the sentences.")
    try:
        response = requests.post(OLLAMA_URL, json={"model": MODEL, "prompt": prompt,
                                                   "stream": False,
                                                   "options": {"temperature": 0.4}},
                                 timeout=180)
        response.raise_for_status()
        text = re.sub(r"\s+", " ", response.json().get("response", "")).strip().strip('"')
    except (requests.RequestException, ValueError):
        return None
    return text if take_is_valid(text) else None


def news_draft():
    from urllib.parse import urlparse
    from post_images import news_image
    article = latest_article()
    if not article or not article["title"]:
        return None
    source = urlparse(article["link"]).netloc.replace("www.", "")
    return news_post(article), _safe_image(lambda: news_image(article["title"], source))


def news_post(article=None):
    article = article or latest_article()
    if not article or not article["title"]:
        return None
    take = llm_take(article["title"]) or (
        "It is a good reminder that tools keep changing, but the basics stay the same: "
        "clean data, a clear question and honest reporting of what the numbers can and "
        "cannot say.")
    return (f"Something I read this week: \"{article['title']}\"\n\n{take}\n\n"
            f"Source: {article['link']}\n\nCurious how others see it.\n\n#DataAnalytics #AI")


def next_draft():
    """Rotate: finding -> tip -> news. Counters are kept in bot_state."""
    turn = int(apps.get_state("post_turn", "0"))
    kind = ["finding", "tip", "news"][turn % 3]
    count = int(apps.get_state(f"post_count_{kind}", "0"))
    draft = {"finding": lambda: finding_draft(count), "tip": lambda: tip_draft(count),
             "news": news_draft}[kind]()
    if draft is None:  # no article available: use a tip instead
        kind, count = "tip", int(apps.get_state("post_count_tip", "0"))
        draft = tip_draft(count)
    apps.set_state("post_turn", turn + 1)
    apps.set_state(f"post_count_{kind}", count + 1)
    return draft


def send_photo(chat_id, path):
    from auto_apply import telegram_config
    token = telegram_config()["bot_token"]
    with open(path, "rb") as file:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                                 data={"chat_id": chat_id,
                                       "caption": "الصورة اللي تحطها مع البوست 👆"},
                                 files={"photo": file}, timeout=60)
    return response.json().get("ok", False)


def send_draft(draft):
    """draft is (text, image_path or None)."""
    from auto_apply import telegram
    text, image = draft if isinstance(draft, tuple) else (draft, None)
    chat_id = posts_chat_id()
    if not chat_id:
        return False
    telegram("sendMessage", chat_id=chat_id, text=NOTE, disable_web_page_preview=True)
    if image:
        send_photo(chat_id, image)
    telegram("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview=True)
    return True


def posts_tick(local_now):
    """Called from the service loop. Sends the held first draft once the group exists,
    then one draft a day at a random time between 09:00 and 20:00 Cyprus time."""
    if not posts_chat_id():
        return
    if not apps.get_state("first_post_sent"):
        apps.set_state("post_turn", 1)  # the first post is the Olist finding
        apps.set_state("post_count_finding", 1)
        if send_draft(finding_draft(0)):
            apps.set_state("first_post_sent", local_now.date().isoformat())
            apps.set_state("post_day", local_now.date().isoformat())
        return
    today = local_now.date().isoformat()
    if apps.get_state("post_day") == today:
        return
    if apps.get_state("post_plan_day") != today:
        start, end = POST_WINDOW
        apps.set_state("post_plan_day", today)
        apps.set_state("post_plan_minute", random.randint(start * 60, end * 60))
    if local_now.hour * 60 + local_now.minute >= int(apps.get_state("post_plan_minute")):
        apps.set_state("post_day", today)
        send_draft(next_draft())
