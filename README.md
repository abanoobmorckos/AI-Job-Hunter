# AI Job Hunter

A personal automation pipeline that collects job postings, scores them against my profile, analyzes the best ones with a **local LLM**, and sends matches to **Telegram**.

I built it to support my own job search, and it runs on a modest laptop (i7-4720HQ, GTX 960M 4GB) with no paid APIs.

## How it works

```
Remotive API ───┐
Jobicy API ─────┤
Himalayas API ──┼─> SQLite (jobs.db) ─> rule-based scoring ─> local LLM analysis (Ollama) ─> Telegram alert
Jooble API* ────┤                       (skills, role, location,   (cached in the DB)
Gmail alerts ───┘                        seniority, experience)
* optional, needs a free API key
```

| Step | File | What it does |
| --- | --- | --- |
| Collect | `job_hunter.py`, `sources.py` | Fetches jobs from the Remotive, Jobicy, Himalayas and (optional) Jooble public APIs and upserts them into SQLite. Jobicy and Himalayas are searched for remote jobs open to residents of the UAE, Egypt and Cyprus |
| Normalize | `regions.py` | Maps each location to one region (UAE, Egypt, Cyprus, Gulf, Europe, EMEA, North America, Worldwide, Multi-region) |
| Collect | `gmail_job_importer.py`, `gmail_reader.py` | Reads LinkedIn job-alert emails through the Gmail API (read-only) and imports title, company and location |
| Score | `job_matcher.py` | Extracts skills with regex aliases and computes a weighted score (skills 35%, role 25%, location 15%, experience 15%, seniority 10%); excludes senior, unrelated or location-restricted roles |
| Analyze | `ai_analyzer.py` | Sends the job and my profile to a local Llama 3.2 model through Ollama, gets structured JSON (relevance, missing skills, entry-level or not), and caches it |
| Notify | `rank_jobs.py`, `telegram_notifier.py` | Ranks eligible jobs and sends strong entry-level matches to Telegram once |

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp candidate_profile.example.json candidate_profile.json   # edit with your own profile
ollama pull llama3.2
```

Optional integrations:

- **Gmail import:** create an OAuth client in Google Cloud, save it as `credentials.json`, run `python gmail_job_importer.py` once to sign in.
- **Telegram:** create a bot with BotFather, run `python telegram_setup.py` to get your chat id, and save `{"bot_token": "...", "chat_id": "..."}` as `telegram_config.json`.
- **Jooble (on-site jobs in the UAE, Egypt and Cyprus):** request a free API key at https://jooble.org/api/about and save `{"api_key": "..."}` as `jooble_config.json`. Without it, Jooble is skipped.

These files are in `.gitignore` and are never committed.

## Run

```bash
python job_hunter.py                 # collect, then rank + analyze + notify
python job_hunter.py --collect-only  # collect only (no ranking, LLM or Telegram)
python gmail_job_importer.py  # import LinkedIn alert emails
```

## Applying with one tap

`auto_apply.py` turns matches into applications, with a human approval step:

1. **Pick** – `apply_policy.py` keeps data / BI / reporting analyst roles and related junior data or AI roles that ask for at most 3 years. Location rules: on-site or hybrid in Egypt or Cyprus, remote jobs open to these countries (or to Europe / EMEA / worldwide), and on-site jobs elsewhere only when the posting offers visa sponsorship or relocation. At most `daily_limit` jobs a day.
2. **Write** – `cover_letter.py` fills a fixed template with facts from `applicant_profile.json`, choosing the two projects that fit the posting. The local LLM only writes one "why this role" sentence; it is rejected if it contains numbers or claims about the candidate. Every number in the letter must exist in the profile.
3. **Ask** – each job goes to Telegram with the letter and **Apply / Skip** buttons.
4. **Apply** – if the posting gives an application email, Apply sends the letter with the CV attached from Gmail. Otherwise Apply sends back the link and ready answers, and an **I applied** button.
5. **Follow up** – every hour the inbox is searched for replies from the companies. Each reply is classified (interview, information request, rejection, acknowledgement) and sent to Telegram. A summary arrives every Sunday, or on demand with `/status`.

Statuses are kept in the `applications` table of `jobs.db`.

```bash
cp applicant_profile.example.json applicant_profile.json   # then fill in your details
python gmail_apply.py --auth          # one-time Gmail consent (send + read)
python auto_apply.py propose --dry-run --limit 1   # preview a proposal, sends nothing
python auto_apply.py service          # collect every 6 h, buttons, hourly reply checks
```

To keep it running in the background: copy `deploy/ai-job-hunter.service` to `~/.config/systemd/user/`, then `systemctl --user enable --now ai-job-hunter`.

Job boards used for applications: the official Remotive, Jobicy and Himalayas APIs, the public Workable job search (Egypt and Cyprus) and Jooble with an API key. Sites that forbid automated access are not used, and no website form is filled automatically.

## Results

On my own run (December 2026), the pipeline had collected **1,000 jobs** (599 from LinkedIn email alerts, 372 from Jobicy, 29 from Remotive). Rule-based scoring kept **75 eligible jobs**, and the local LLM analyzed and cached 76 of them.

## Tests

Unit tests cover the scoring rules in `job_matcher.py` (skill extraction, skill, role, seniority, location and experience scores), the region rules in `regions.py`, the API parsers in `sources.py`, and the application rules (job policy, cover-letter checks, application-email finding, reply classification and the applications table). They need no network, database or personal files:

```bash
python -m unittest discover -s tests -v
```

## Data fields

Besides title, company, location and description, each job stores:

- `date_found`: when the job was first seen (never changed), and `last_seen`: the last time a source returned it, so trends can be measured without counting a job twice.
- `region`: the normalized region of the location.
- `search_country`: which country searches returned the job (`AE`, `EG`, `CY`), meaning the job is open to residents of that country even when its location says "EMEA" or lists many countries.

Himalayas makes 24 requests per run, so it runs at most every 6 hours; the other sources run every time.

## Limitations

- Jobs imported from email alerts have no description, so they are scored on title and location only.
- Skill extraction is keyword-based, so it can miss skills written in unusual ways.
- The LLM analysis is a helper for prioritizing, not a final decision.

## Tech

Python, SQLite, Requests, BeautifulSoup, Gmail API, Ollama (Llama 3.2), Telegram Bot API.

Job data comes from the public APIs of [Remotive](https://remotive.com), [Jobicy](https://jobicy.com), [Himalayas](https://himalayas.app) and, optionally, [Jooble](https://jooble.org).
