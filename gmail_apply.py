"""Gmail access for applications: send an application email with the CV attached, and
search the inbox for employer replies.

It uses its own token file (token_apply.json) with the send + read scopes, so the
read-only token used by the job-alert importer is not touched. Create it once with:

    python gmail_apply.py --auth

which opens Google's consent page in the browser; you sign in and approve yourself.
"""

import argparse
import base64
import mimetypes
import os
from email.message import EmailMessage
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKEN_FILE = HERE / "token_apply.json"
CREDENTIALS_FILE = HERE / "credentials.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/gmail.readonly"]


class NeedsAuth(RuntimeError):
    """token_apply.json is missing or no longer valid: run `python gmail_apply.py --auth`."""


def get_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not TOKEN_FILE.exists():
        raise NeedsAuth("token_apply.json not found")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json())
        else:
            raise NeedsAuth("token_apply.json is not valid")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def authorize():
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    TOKEN_FILE.write_text(creds.to_json())
    os.chmod(TOKEN_FILE, 0o600)
    print("Saved token_apply.json")


def build_message(sender, to, subject, body, attachment=None):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    if attachment:
        path = Path(attachment)
        mime, _ = mimetypes.guess_type(path.name)
        main, sub = (mime or "application/octet-stream").split("/")
        message.add_attachment(path.read_bytes(), maintype=main, subtype=sub, filename=path.name)
    return message


def send_email(sender, to, subject, body, attachment=None, service=None):
    """Send the email and return (message_id, thread_id)."""
    service = service or get_service()
    message = build_message(sender, to, subject, body, attachment)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    result = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return result.get("id"), result.get("threadId")


def search_messages(query, service=None, limit=20):
    service = service or get_service()
    result = service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
    found = []
    for item in result.get("messages", []):
        message = service.users().messages().get(
            userId="me", id=item["id"], format="metadata",
            metadataHeaders=["From", "Subject", "Date"]).execute()
        headers = {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}
        found.append({"id": message["id"], "thread_id": message.get("threadId"),
                      "from": headers.get("from", ""), "subject": headers.get("subject", ""),
                      "date": headers.get("date", ""), "snippet": message.get("snippet", "")})
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth", action="store_true", help="create token_apply.json")
    if parser.parse_args().auth:
        authorize()
    else:
        parser.print_help()
