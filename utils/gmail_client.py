import base64
from datetime import date
from email.utils import parsedate_to_datetime

from googleapiclient.discovery import build


class GmailClient:
    def __init__(self, credentials):
        self.service = build("gmail", "v1", credentials=credentials)

    @staticmethod
    def _gmail_date(d: date) -> str:
        return d.strftime("%Y/%m/%d")

    def _list_message_ids(self, query: str) -> list[str]:
        ids: list[str] = []
        next_page_token = None

        while True:
            response = (
                self.service.users()
                .messages()
                .list(userId="me", q=query, pageToken=next_page_token, maxResults=500)
                .execute()
            )
            ids.extend(msg["id"] for msg in response.get("messages", []))
            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break

        return ids

    def search_uber_emails(self, base_filter: str, start_date: date, end_date: date) -> list[str]:
        # Gmail "before" is exclusive, so caller should pass (actual_end + 1 day) if needed.
        date_filter = f"after:{self._gmail_date(start_date)} before:{self._gmail_date(end_date)}"
        query = f"{base_filter} {date_filter}"
        return self._list_message_ids(query)

    @staticmethod
    def _decode_part(data: str) -> str:
        if not data:
            return ""
        try:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def _extract_body_from_payload(self, payload: dict) -> str:
        mime_type = payload.get("mimeType", "")
        body_data = payload.get("body", {}).get("data", "")
        parts = payload.get("parts", [])

        if mime_type in {"text/plain", "text/html"} and body_data:
            return self._decode_part(body_data)

        for part in parts:
            nested = self._extract_body_from_payload(part)
            if nested:
                return nested

        return ""

    def get_email(self, message_id: str) -> dict:
        message = (
            self.service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )

        headers = message.get("payload", {}).get("headers", [])
        subject = next((h["value"] for h in headers if h.get("name") == "Subject"), "")
        sender = next((h["value"] for h in headers if h.get("name") == "From"), "")
        date_raw = next((h["value"] for h in headers if h.get("name") == "Date"), "")

        parsed_date = None
        if date_raw:
            try:
                parsed_date = parsedate_to_datetime(date_raw)
            except Exception:
                parsed_date = None

        body = self._extract_body_from_payload(message.get("payload", {}))
        return {
            "id": message_id,
            "subject": subject,
            "from": sender,
            "date": parsed_date,
            "body": body,
        }

