import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
TOKENS_DIR = Path(os.getenv("TOKENS_DIR", BASE_DIR / "tokens"))
LOGS_DIR = Path(os.getenv("LOGS_DIR", BASE_DIR / "logs"))

GOOGLE_OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]

UBER_EMAIL_FILTER = os.getenv(
    "UBER_EMAIL_FILTER",
    'from:noreply@uber.com subject:("Uber trip" OR receipt) -subject:("Uber Eats" OR Eats)',
)
CREDENTIALS_FILE = Path(os.getenv("GOOGLE_CREDENTIALS_PATH", BASE_DIR / "credentials.json"))
TOKEN_FILE = Path(os.getenv("GOOGLE_TOKEN_PATH", TOKENS_DIR / "google_token.enc"))
TOKEN_KEY_FILE = Path(os.getenv("GOOGLE_TOKEN_KEY_PATH", TOKENS_DIR / "token.key"))
SHEET_ID = os.getenv("SPREADSHEET_ID", "").strip()
SHEET_NAME = os.getenv("SHEET_NAME", "Uber Expenses").strip()
LOG_FILE = Path(os.getenv("LOG_FILE", LOGS_DIR / "expense_report.log"))

