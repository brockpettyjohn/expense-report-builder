import json
import os
from datetime import datetime

from anthropic import Anthropic
from dotenv import load_dotenv


load_dotenv()


def _build_mcp_server(name: str, prefix: str) -> dict:
    """Build an MCP server config from env vars."""
    url = os.getenv(f"{prefix}_MCP_URL", "").strip()
    if not url:
        raise ValueError(f"Missing required env var: {prefix}_MCP_URL")

    server = {
        "type": "url",
        "name": name,
        "url": url,
    }

    auth_token = os.getenv(f"{prefix}_MCP_AUTH_TOKEN", "").strip()
    if auth_token:
        server["authorization_token"] = auth_token

    return server


def _month_range_strings() -> tuple[str, str]:
    now = datetime.now()
    first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first_of_month.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d")


def run_mcp_workflow() -> dict:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Missing required env var: ANTHROPIC_API_KEY")

    spreadsheet_id = os.getenv("SPREADSHEET_ID", "").strip()
    if not spreadsheet_id:
        raise ValueError("Missing required env var: SPREADSHEET_ID")

    label_name = os.getenv("UBER_GMAIL_LABEL", "Uber receipts").strip()
    sheet_name = os.getenv("SHEET_NAME", "Uber Rides").strip()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5").strip()

    gmail_server = _build_mcp_server("gmail", "GMAIL")
    sheets_server = _build_mcp_server("sheets", "SHEETS")
    start_date, end_date = _month_range_strings()

    client = Anthropic(api_key=api_key)

    user_prompt = f"""
You are running an Uber business receipt workflow through MCP tools.

Do ALL steps end-to-end:
1) Use Gmail MCP tools to find messages in label "{label_name}" between {start_date} and {end_date}.
2) Read each email body and extract ONLY Uber rides for business (exclude Uber Eats and personal rides).
3) For each valid ride extract:
   - ride_date (M/D/YYYY)
   - ride_time (H:MM AM/PM)
   - ride_charge (trip fare only, 2 decimals)
   - tip_amount (2 decimals)
   - total_charge (fare + tip + fees, 2 decimals)
4) Deduplicate by exact ride timestamp (ride_date + ride_time), keeping only the latest/final receipt.
5) Sort rides ascending by date/time.
6) Write/update Google Sheet id "{spreadsheet_id}" tab "{sheet_name}" with columns:
   Ride Date, Ride Time, Ride Charge, Tip Amount, Total Charge
   Then append a TOTAL row in the final row.
7) Return ONLY JSON with this shape:
{{
  "status": "ok" | "error",
  "emails_found": <int>,
  "rides_extracted": <int>,
  "rides_after_dedupe": <int>,
  "total_amount": "<decimal string>",
  "spreadsheet_id": "{spreadsheet_id}",
  "sheet_name": "{sheet_name}",
  "notes": "<short text>"
}}
"""

    response = client.beta.messages.create(
        model=model,
        max_tokens=4096,
        betas=["mcp-client-2025-11-20"],
        mcp_servers=[gmail_server, sheets_server],
        tools=[
            {"type": "mcp_toolset", "mcp_server_name": "gmail"},
            {"type": "mcp_toolset", "mcp_server_name": "sheets"},
        ],
        messages=[{"role": "user", "content": user_prompt}],
    )

    text_blocks = [block.text for block in response.content if getattr(block, "type", "") == "text"]
    raw_text = "\n".join(text_blocks).strip()
    if not raw_text:
        raise RuntimeError("No text response returned from Claude.")

    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise RuntimeError(f"Could not parse JSON response: {raw_text}")

    parsed = json.loads(raw_text[start : end + 1])
    return parsed


def main() -> None:
    print("=" * 60)
    print("UBER RECEIPT PROCESSOR - MCP MODE")
    print("=" * 60)

    try:
        result = run_mcp_workflow()
    except Exception as exc:
        print(f"Workflow failed: {exc}")
        return

    print(json.dumps(result, indent=2))

    if result.get("status") == "ok":
        spreadsheet_id = result.get("spreadsheet_id", "")
        if spreadsheet_id:
            print(f"\nSheet URL: https://docs.google.com/spreadsheets/d/{spreadsheet_id}")


if __name__ == "__main__":
    main()
