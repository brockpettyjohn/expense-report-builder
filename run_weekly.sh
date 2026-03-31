#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ ! -x "venv/bin/python" ]]; then
  echo "Missing venv at: $SCRIPT_DIR/venv"
  echo "Run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

mkdir -p logs
"$SCRIPT_DIR/venv/bin/python" expense_report.py --last-days 7 >> logs/cron.log 2>&1
