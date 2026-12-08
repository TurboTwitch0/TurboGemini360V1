import os
from pathlib import Path
from typing import List, Dict, Any

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def fetch_gmail_updates(query: str = "newer_than:2d", max_results: int = 10) -> List[Dict[str, Any]]:
    creds_path = Path("credentials.json")
    token_path = Path("token.json")

    if not creds_path.exists() and not token_path.exists():
        return [
            {
                "status": "not_configured",
                "message": "Place OAuth credentials.json in the project root to enable Gmail updates.",
            }
        ]

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    service = build("gmail", "v1", credentials=creds)
    resp = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
    messages = resp.get("messages", [])

    updates: List[Dict[str, Any]] = []
    for item in messages:
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=item["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"])
            .execute()
        )
        headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        updates.append(
            {
                "id": item["id"],
                "from": headers.get("From", "Unknown"),
                "subject": headers.get("Subject", "(No Subject)"),
                "date": headers.get("Date", ""),
                "snippet": msg.get("snippet", ""),
            }
        )
    return updates
