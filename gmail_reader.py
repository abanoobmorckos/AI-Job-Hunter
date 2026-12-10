import os.path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

def connect_gmail():
    # Prefer the application token (send + read scopes) when it exists
    if os.path.exists("token_apply.json"):
        from gmail_apply import get_service
        return get_service()

    creds = None

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)

def main():
    service = connect_gmail()

    query = "from:info@itjobs.cy newer_than:30d"

    results = service.users().messages().list(
        userId="me",
        q=query,
        maxResults=10
    ).execute()

    messages = results.get("messages", [])

    print(f"\nITJobs.cy emails found: {len(messages)}\n")

    for message in messages:
        email = service.users().messages().get(
            userId="me",
            id=message["id"],
            format="metadata",
            metadataHeaders=["Subject", "From", "Date"]
        ).execute()

        headers = email.get("payload", {}).get("headers", [])

        print("-" * 50)

        for header in headers:
            print(f"{header['name']}: {header['value']}")

        print("Snippet:", email.get("snippet", ""))

if __name__ == "__main__":
    main()
