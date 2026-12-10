"""Pure text rules (no network): find an application email address in a job posting,
get a company's domain, and classify an employer's reply."""

import re
from urllib.parse import urlparse

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
BAD_EMAIL_WORDS = ["noreply", "no-reply", "donotreply", "privacy", "gdpr", "dpo@", "example.",
                   "support@", "abuse@", "unsubscribe", "legal@", "security@", "press@",
                   "media@", "sentry", "wixpress", "@2x", ".png", ".jpg"]
APPLY_WORDS = ["apply", "send", "cv", "resume", "résumé", "application", "applications",
               "submit", "email us", "e-mail", "careers", "jobs@", "hr@", "recruit"]
JOB_BOARD_DOMAINS = ["workable.com", "himalayas.app", "remotive.com", "jobicy.com",
                     "jooble.org", "linkedin.com", "greenhouse.io", "lever.co", "ashbyhq.com"]


def find_apply_email(text):
    """The email address the posting asks applicants to write to, or None.
    An address is only used when apply words appear within 120 characters of it."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = text.replace("&#64;", "@").replace("[at]", "@").replace("(at)", "@")
    best = None
    for match in EMAIL_RE.finditer(text):
        email = match.group(0).strip(".").lower()
        if any(word in email for word in BAD_EMAIL_WORDS):
            continue
        around = text[max(0, match.start() - 120): match.end() + 60].lower()
        if any(word in around for word in APPLY_WORDS):
            best = best or email
            if any(email.startswith(p) for p in ("jobs@", "careers@", "hr@", "recruit")):
                return email
    return best


def domain_of(value):
    """Domain from a website URL or an email address, without 'www.'."""
    value = (value or "").strip().lower()
    if not value:
        return ""
    if "@" in value and "/" not in value:
        domain = value.rsplit("@", 1)[1]
    else:
        domain = urlparse(value if "://" in value else f"https://{value}").netloc
    domain = domain.split(":")[0]
    if domain.startswith("www."):
        domain = domain[4:]
    if any(domain.endswith(board) for board in JOB_BOARD_DOMAINS):
        return ""
    return domain


INTERVIEW_WORDS = ["interview", "schedule a call", "schedule a meeting", "book a time",
                   "calendly", "availability", "available for a call", "next step",
                   "next stage", "phone screen", "screening call", "meet you", "assessment",
                   "technical test", "home assignment", "task for you", "case study"]
REJECT_WORDS = ["unfortunately", "regret to inform", "not moving forward", "will not be moving",
                "decided to move forward with other", "other candidates", "not been successful",
                "not selected", "position has been filled", "no longer", "not a fit",
                "we will not be proceeding", "keep your cv on file", "keep your resume on file"]
INFO_WORDS = ["could you send", "could you please send", "please send", "please provide",
              "please share", "please fill", "please complete", "questionnaire",
              "salary expectation", "expected salary", "notice period",
              "references", "copy of your"]
AUTO_WORDS = ["thank you for applying", "thanks for applying", "we have received your application",
              "we received your application", "application has been received",
              "application received", "this is an automated", "do not reply"]


def _any(words, text):
    return any(re.search(r"\b" + re.escape(word) + r"\b", text) for word in words)


def classify_reply(subject, body):
    """Return one of: interview, rejected, info, received, reply."""
    text = re.sub(r"\s+", " ", f"{subject} {body}".lower())
    if _any(REJECT_WORDS, text):
        return "rejected"
    if _any(INTERVIEW_WORDS, text):
        return "interview"
    if _any(INFO_WORDS, text):
        return "info"
    if _any(AUTO_WORDS, text):
        return "received"
    return "reply"
