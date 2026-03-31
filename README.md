# Uber Expense Reporter

Pulls Uber receipts from Gmail and writes them to Google Sheets.

## Setup

1. Create a virtual environment and install dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Copy the example env file and set your Spreadsheet ID:

```bash
cp .env.example .env
```

Open `.env` and paste your Google Sheet ID into `SPREADSHEET_ID=`. You can find the ID in the sheet URL: `https://docs.google.com/spreadsheets/d/<THIS_PART>/edit`

3. Add `credentials.json` to the project root.

> **Note:** Brock will provide this file directly. Do not create your own.

4. Authenticate:

```bash
python auth.py
```

A browser window will open for Google sign-in. Allow Gmail read and Sheets write permissions. You only need to do this once.

## Run a report

```bash
python expense_report.py --last-days 7
```

## AUTOMATION

Use this once and it will run weekly without manual work.

1. Confirm auth + connectivity:

```bash
python auth.py
python expense_report.py --health-check --last-days 30
```

2. Make sure runner is executable:

```bash
chmod +x run_weekly.sh
```

3. Add weekly cron job:

```bash
crontab -e
```

Add this line (Mondays at 9:00 AM):

```bash
0 9 * * 1 /path/to/austin-uber-receipts/run_weekly.sh
```

4. Check logs after the first run:
- `logs/expense_report.log`
- `logs/cron.log`
