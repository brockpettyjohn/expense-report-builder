import re
from datetime import datetime


MONEY_PATTERN = r"\$?\s*([\d,]+\.\d{2})"
DATE_PATTERNS = [
    # March 3, 2026 at 4:26 PM
    re.compile(
        r"([A-Za-z]+ \d{1,2}, \d{4})\s+at\s+(\d{1,2}:\d{2}\s*[APMapm]{2})",
        re.IGNORECASE,
    ),
    # 3/3/2026 4:26 PM
    re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2}\s*[APMapm]{2})"),
]


class ReceiptParser:
    def is_uber_eats(self, subject: str, body: str) -> bool:
        text = f"{subject}\n{body}".lower()
        return "uber eats" in text or "delivery" in text

    def is_likely_personal(self, subject: str, body: str) -> bool:
        text = f"{subject}\n{body}".lower()
        return "personal profile" in text or "business profile" not in text and "business" in text

    @staticmethod
    def _to_decimal_str(raw: str) -> str:
        return f"{float(raw.replace(',', '')):.2f}"

    def _extract_total(self, body: str) -> str | None:
        patterns = [
            rf"Total charged[\s:]*{MONEY_PATTERN}",
            rf"Amount charged to your card[\s:]*{MONEY_PATTERN}",
            rf"Total[\s:]*{MONEY_PATTERN}",
        ]
        for pattern in patterns:
            match = re.search(pattern, body, flags=re.IGNORECASE)
            if match:
                return self._to_decimal_str(match.group(1))
        return None

    def _extract_tip(self, body: str) -> str:
        match = re.search(rf"Tip[\s:]*{MONEY_PATTERN}", body, flags=re.IGNORECASE)
        if not match:
            return "0.00"
        return self._to_decimal_str(match.group(1))

    def _extract_ride_charge(self, body: str, total_charge: str, tip_amount: str) -> str:
        match = re.search(rf"(Trip|Fare)[\s:]*{MONEY_PATTERN}", body, flags=re.IGNORECASE)
        if match:
            return self._to_decimal_str(match.group(2))

        total = float(total_charge)
        tip = float(tip_amount)
        charge = max(total - tip, 0.0)
        return f"{charge:.2f}"

    def _extract_datetime(self, body: str, fallback_dt: datetime | None) -> tuple[str, str]:
        for pattern in DATE_PATTERNS:
            match = pattern.search(body)
            if not match:
                continue

            date_part, time_part = match.group(1), match.group(2)
            for fmt in ("%B %d, %Y %I:%M %p", "%m/%d/%Y %I:%M %p"):
                try:
                    parsed = datetime.strptime(f"{date_part} {time_part.upper()}", fmt)
                    return parsed.strftime("%-m/%-d/%Y"), parsed.strftime("%-I:%M %p")
                except ValueError:
                    continue

        if fallback_dt:
            return fallback_dt.strftime("%-m/%-d/%Y"), fallback_dt.strftime("%-I:%M %p")

        now = datetime.now()
        return now.strftime("%-m/%-d/%Y"), now.strftime("%-I:%M %p")

    def parse_uber_receipt(self, email_obj: dict) -> dict | None:
        subject = email_obj.get("subject", "")
        body = email_obj.get("body", "")
        email_date = email_obj.get("date")

        if not body:
            return None
        if self.is_uber_eats(subject, body):
            return None

        total_charge = self._extract_total(body)
        if not total_charge:
            return None

        tip_amount = self._extract_tip(body)
        ride_charge = self._extract_ride_charge(body, total_charge, tip_amount)
        ride_date, ride_time = self._extract_datetime(body, email_date)

        return {
            "ride_date": ride_date,
            "ride_time": ride_time,
            "ride_charge": ride_charge,
            "tip_amount": tip_amount,
            "total_charge": total_charge,
            "category": "Uber",
            "trip_type": "Ride",
        }

