import argparse
from datetime import datetime, timedelta

from config import (
    GOOGLE_OAUTH_SCOPES,
    LOG_FILE,
    SHEET_ID,
    SHEET_NAME,
    TOKEN_FILE,
    TOKEN_KEY_FILE,
    UBER_EMAIL_FILTER,
)
from utils.gmail_client import GmailClient
from utils.logger import setup_logger
from utils.receipt_parser import ReceiptParser
from utils.sheets_client import SheetsClient
from utils.token_manager import load_credentials, refresh_token_if_needed, save_credentials


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an Uber expense report from Gmail and write it to Google Sheets."
    )
    parser.add_argument("--start-date", help="Start date in YYYY-MM-DD format.")
    parser.add_argument("--end-date", help="End date in YYYY-MM-DD format.")
    parser.add_argument(
        "--last-days",
        type=int,
        default=7,
        help="Use the last N days when start/end are not provided (default: 7).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Process data but do not write to Sheets.")
    parser.add_argument(
        "--health-check",
        action="store_true",
        help="Verify Gmail and Sheets access, then exit (does not write data).",
    )
    return parser.parse_args()


def date_range_from_args(args: argparse.Namespace) -> tuple[datetime.date, datetime.date]:
    if args.start_date and args.end_date:
        start = datetime.strptime(args.start_date, "%Y-%m-%d").date()
        end_inclusive = datetime.strptime(args.end_date, "%Y-%m-%d").date()
    elif args.start_date or args.end_date:
        raise ValueError("Provide both --start-date and --end-date, or neither.")
    else:
        end_inclusive = datetime.now().date()
        start = end_inclusive - timedelta(days=args.last_days)

    # Gmail "before" is exclusive, so add one day to include the provided end date.
    end_exclusive = end_inclusive + timedelta(days=1)
    return start, end_exclusive


def deduplicate_rides(rides: list[dict]) -> list[dict]:
    deduped: dict[str, dict] = {}
    for ride in rides:
        ride_key = f"{ride['ride_date']}_{ride['ride_time']}"
        deduped[ride_key] = ride
    return list(deduped.values())


def sort_rides(rides: list[dict]) -> list[dict]:
    return sorted(
        rides,
        key=lambda r: datetime.strptime(f"{r['ride_date']} {r['ride_time']}", "%m/%d/%Y %I:%M %p"),
    )


def load_and_refresh_credentials():
    creds = load_credentials(TOKEN_FILE, TOKEN_KEY_FILE, GOOGLE_OAUTH_SCOPES)
    if not creds:
        raise RuntimeError("No authentication token found. Run `python auth.py` first.")
    creds = refresh_token_if_needed(creds)
    save_credentials(creds, TOKEN_FILE, TOKEN_KEY_FILE)
    return creds


def run_health_check(args: argparse.Namespace) -> None:
    logger = setup_logger(__name__, LOG_FILE)
    creds = load_and_refresh_credentials()

    start_date, end_date = date_range_from_args(args)
    gmail = GmailClient(creds)
    message_ids = gmail.search_uber_emails(UBER_EMAIL_FILTER, start_date, end_date)

    if not SHEET_ID:
        raise RuntimeError("SPREADSHEET_ID is not set. Add it to your .env file.")

    sheets = SheetsClient(creds)
    sheets.create_sheet(SHEET_ID, SHEET_NAME)

    logger.info("Health check OK. Emails found=%s. Sheet reachable=%s/%s", len(message_ids), SHEET_ID, SHEET_NAME)
    print("Health check OK.")
    print(f"- Gmail access: OK (found {len(message_ids)} matching emails in range)")
    print(f"- Sheets access: OK (sheet reachable: {SHEET_NAME})")


def main() -> None:
    args = parse_args()
    if args.health_check:
        run_health_check(args)
        return

    logger = setup_logger(__name__, LOG_FILE)

    if not SHEET_ID and not args.dry_run:
        raise RuntimeError("SPREADSHEET_ID is not set. Add it to your .env file.")

    start_date, end_date = date_range_from_args(args)
    logger.info("Starting report for %s through %s", start_date, end_date - timedelta(days=1))

    creds = load_and_refresh_credentials()
    gmail = GmailClient(creds)
    parser = ReceiptParser()

    message_ids = gmail.search_uber_emails(UBER_EMAIL_FILTER, start_date, end_date)
    logger.info("Found %s matching emails", len(message_ids))

    expenses: list[dict] = []
    for idx, message_id in enumerate(message_ids, start=1):
        email_obj = gmail.get_email(message_id)
        parsed = parser.parse_uber_receipt(email_obj)
        if not parsed:
            continue
        expenses.append(parsed)
        logger.info("Parsed receipt %s/%s", idx, len(message_ids))

    if not expenses:
        logger.info("No expenses found in selected date range.")
        print("No Uber expenses found for this date range.")
        return

    deduped = deduplicate_rides(expenses)
    ordered = sort_rides(deduped)
    total = sum(float(item["total_charge"]) for item in ordered)

    logger.info("Parsed=%s, deduped=%s, total=$%.2f", len(expenses), len(ordered), total)

    if args.dry_run:
        print(f"Dry run complete. {len(ordered)} expenses found. Total: ${total:.2f}")
        return

    sheets = SheetsClient(creds)
    written = sheets.append_expenses(SHEET_ID, SHEET_NAME, ordered)
    logger.info("Wrote %s rows to sheet '%s'", written, SHEET_NAME)

    print(f"Report complete. {written} expenses written. Total: ${total:.2f}")
    print(f"Sheet: https://docs.google.com/spreadsheets/d/{SHEET_ID}")


if __name__ == "__main__":
    main()

