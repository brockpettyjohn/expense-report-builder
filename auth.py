from google_auth_oauthlib.flow import InstalledAppFlow

from config import CREDENTIALS_FILE, GOOGLE_OAUTH_SCOPES, TOKEN_FILE, TOKEN_KEY_FILE, TOKENS_DIR
from utils.token_manager import load_credentials, refresh_token_if_needed, save_credentials


def authenticate_user() -> None:
    TOKENS_DIR.mkdir(parents=True, exist_ok=True)

    existing = load_credentials(TOKEN_FILE, TOKEN_KEY_FILE, GOOGLE_OAUTH_SCOPES)
    if existing:
        refreshed = refresh_token_if_needed(existing)
        save_credentials(refreshed, TOKEN_FILE, TOKEN_KEY_FILE)
        print("All set — you’re already signed in on this computer.")
        print("Next: run `python expense_report.py --last-days 7`")
        return

    if not CREDENTIALS_FILE.exists():
        raise FileNotFoundError(
            "Missing credentials.json.\n"
            "Please download OAuth Desktop credentials from Google Cloud and place it in this folder."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), GOOGLE_OAUTH_SCOPES)
    credentials = flow.run_local_server(port=8080, prompt="consent")
    save_credentials(credentials, TOKEN_FILE, TOKEN_KEY_FILE)

    print("\nSetup complete.")
    print("Next: run `python expense_report.py --last-days 7`")
    print("Optional: run `python expense_report.py --health-check`")
    print("Then set a weekly cron job (copy/paste from README) and you’re done.")


if __name__ == "__main__":
    authenticate_user()

