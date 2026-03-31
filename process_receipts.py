import os
import json
from datetime import datetime, timedelta
from anthropic import Anthropic
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient import discovery
import base64
from dotenv import load_dotenv

load_dotenv()

# Initialize clients and paths from environment variables
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
client = Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else Anthropic()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.getenv("GOOGLE_TOKEN_PATH", os.path.join(BASE_DIR, "token.json"))
CREDENTIALS_PATH = os.getenv("GOOGLE_CREDENTIALS_PATH", os.path.join(BASE_DIR, "credentials.json"))
SPREADSHEET_ID_ENV = os.getenv("SPREADSHEET_ID", "").strip()

# Gmail API scopes
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly', 
          'https://www.googleapis.com/auth/spreadsheets']

EXTRACTION_PROMPT = """You are an Uber business receipt extraction specialist.

CRITICAL RULES:
1. Extract ONLY Uber Rides (exclude Uber Eats)
2. Extract ONLY Business rides (exclude personal rides - look for context clues)
3. For each ride, extract:
   - Ride Date: Format as M/D/YYYY (e.g., 3/19/2026)
   - Ride Time: Format as H:MM AM/PM (e.g., 4:26 PM)
   - Ride Charge: Numeric, 2 decimals, trip fare ONLY (exclude tips and fees)
   - Tip Amount: Numeric, 2 decimals (tip given on the ride)
   - Total Charge: Numeric, 2 decimals (sum of fare + tip + fees)

4. DEDUPLICATION: Some rides have multiple receipt emails. Keep ONLY the latest/final receipt for each unique ride timestamp.

5. For the Total Charge, look for the line that says "Total charged" or "Amount charged to your card" - NOT subtotal.

6. Return ONLY valid JSON in this exact format:
{
  "rides": [
    {
      "ride_date": "3/19/2026",
      "ride_time": "4:26 PM",
      "ride_charge": "18.50",
      "tip_amount": "3.00",
      "total_charge": "21.50"
    }
  ],
  "notes": "Any deduplication notes or extraction issues"
}

If this email is Uber Eats (not rides), return:
{
  "rides": [],
  "notes": "This is Uber Eats, not rides - excluded"
}

If this email is a personal ride, return:
{
  "rides": [],
  "notes": "Marked as personal ride - excluded per requirements"
}
"""

def authenticate_gmail():
    """Authenticate with Gmail API"""
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_PATH):
                raise FileNotFoundError(
                    f"Google OAuth credentials file not found at: {CREDENTIALS_PATH}. "
                    "Download it from Google Cloud Console and save it as 'credentials.json' "
                    "next to process_receipts.py."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                CREDENTIALS_PATH, SCOPES)
            # Use a fixed localhost callback port so redirect URI can be registered once.
            creds = flow.run_local_server(port=8080)
        
        with open(TOKEN_PATH, 'w') as token:
            token.write(creds.to_json())
    
    return creds

def get_gmail_service(creds):
    """Create Gmail service"""
    return discovery.build('gmail', 'v1', credentials=creds)

def get_sheets_service(creds):
    """Create Google Sheets service"""
    return discovery.build('sheets', 'v4', credentials=creds)

def get_emails_from_label(service, label_name="Uber receipts"):
    """Get emails from the first day of the current month to today from a specific label."""
    try:
        # Calculate date range: first day of current month through today.
        end_date = datetime.now()
        start_date = end_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        # Format for Gmail query
        date_query = f"after:{start_date.strftime('%Y/%m/%d')} before:{end_date.strftime('%Y/%m/%d')}"
        
        # Get label ID by name
        results = service.users().labels().list(userId='me').execute()
        labels = results.get('labels', [])
        label_id = None
        
        for label in labels:
            if label['name'] == label_name:
                label_id = label['id']
                break
        
        if not label_id:
            print(f"Label '{label_name}' not found. Available labels:")
            for label in labels:
                print(f"  - {label['name']}")
            return []
        
        # Get messages from label within date range
        results = service.users().messages().list(
            userId='me',
            q=f'label:{label_name} {date_query}'
        ).execute()
        
        messages = results.get('messages', [])
        print(f"Found {len(messages)} emails in '{label_name}' from {start_date.strftime('%Y-%m-%d')} to today")
        return messages
    except Exception as e:
        print(f"Error fetching emails: {e}")
        return []

def get_email_body(service, message_id):
    """Extract email body from message"""
    try:
        message = service.users().messages().get(
            userId='me',
            id=message_id,
            format='full'
        ).execute()
        
        headers = message['payload']['headers']
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
        date_header = next((h['value'] for h in headers if h['name'] == 'Date'), '')
        
        # Get body
        body_content = None
        if 'parts' in message['payload']:
            for part in message['payload']['parts']:
                if part['mimeType'] == 'text/html':
                    data = part['body'].get('data', '')
                    if data:
                        body_content = base64.urlsafe_b64decode(data).decode('utf-8')
                        break
                elif part['mimeType'] == 'text/plain':
                    data = part['body'].get('data', '')
                    if data:
                        body_content = base64.urlsafe_b64decode(data).decode('utf-8')
        else:
            data = message['payload']['body'].get('data', '')
            if data:
                body_content = base64.urlsafe_b64decode(data).decode('utf-8')
        
        return body_content, subject, date_header
    except Exception as e:
        print(f"Error getting email body: {e}")
        return None, None, None

def extract_receipt_data(email_body):
    """Use Claude to extract receipt data from email"""
    try:
        response = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=2048,
            system=EXTRACTION_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"Please extract the Uber receipt data from this email:\n\n{email_body}"
                }
            ]
        )
        
        response_text = response.content[0].text
        
        # Find JSON in response
        start = response_text.find('{')
        end = response_text.rfind('}') + 1
        if start != -1 and end > start:
            json_str = response_text[start:end]
            return json.loads(json_str)
        else:
            print(f"Could not parse JSON from response")
            return {"rides": [], "notes": "Failed to parse response"}
    except json.JSONDecodeError as e:
        print(f"JSON parsing error: {e}")
        return {"rides": [], "notes": f"JSON error: {e}"}
    except Exception as e:
        print(f"Error extracting data: {e}")
        return {"rides": [], "notes": f"Extraction error: {e}"}

def deduplicate_rides(all_rides):
    """Remove duplicate rides based on timestamp"""
    seen_timestamps = {}
    deduplicated = []
    
    for ride in all_rides:
        timestamp = f"{ride['ride_date']}_{ride['ride_time']}"
        # Keep the ride (latest receipt should come last in processing)
        seen_timestamps[timestamp] = ride
    
    # Return deduplicated list
    return list(seen_timestamps.values())

def write_to_google_sheets(spreadsheet_id, sheet_name, rides):
    """Write extracted data to Google Sheets"""
    try:
        sheets_service = get_sheets_service(Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES))
        
        # Prepare data for sheet
        headers = ["Ride Date", "Ride Time", "Ride Charge", "Tip Amount", "Total Charge"]
        
        # Convert rides to rows
        rows = [[ride['ride_date'], ride['ride_time'], ride['ride_charge'], 
                ride['tip_amount'], ride['total_charge']] for ride in rides]
        
        # Calculate total
        if rows:
            total_charge = sum(float(row[4]) for row in rows)
            rows.append(["TOTAL", "", "", "", f"{total_charge:.2f}"])
        
        # Clear existing data and write new data
        body = {
            'values': [headers] + rows
        }
        
        result = sheets_service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!A:E",
            valueInputOption="RAW",
            body=body
        ).execute()
        
        print(f"Updated Google Sheet with {len(rides)} rides")
        return True
    except Exception as e:
        print(f"Error writing to Google Sheets: {e}")
        return False

def save_to_csv(rides):
    """Fallback: save to local CSV"""
    import csv
    from datetime import datetime
    
    filename = f"uber_receipts_{datetime.now().strftime('%Y%m%d')}.csv"
    
    try:
        with open(filename, 'w', newline='') as f:
            fieldnames = ['ride_date', 'ride_time', 'ride_charge', 'tip_amount', 'total_charge']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            
            for ride in rides:
                writer.writerow(ride)
            
            # Add total
            if rides:
                total = sum(float(ride['total_charge']) for ride in rides)
                writer.writerow({
                    'ride_date': 'TOTAL',
                    'total_charge': f"{total:.2f}"
                })
        
        print(f"Data written to {filename}")
        return filename
    except Exception as e:
        print(f"Error writing to CSV: {e}")
        return None

def main():
    print("=" * 60)
    print("UBER RECEIPT PROCESSOR - MONTHLY SUMMARY")
    print("=" * 60)
    
    # Use sheet ID from env when available; otherwise prompt interactively.
    if SPREADSHEET_ID_ENV:
        SPREADSHEET_ID = SPREADSHEET_ID_ENV
        print(f"Using SPREADSHEET_ID from .env: {SPREADSHEET_ID}")
    else:
        SPREADSHEET_ID = input("Enter your Google Sheet ID (or press Enter to save as CSV): ").strip()
    
    # Authenticate
    print("\nAuthenticating with Gmail...")
    creds = authenticate_gmail()
    service = get_gmail_service(creds)
    
    # Get emails from first of current month through today.
    print("\nFetching Uber receipt emails from first of current month to today...")
    messages = get_emails_from_label(service, label_name="Uber receipts")
    
    if not messages:
        print("No Uber receipt emails found from first of current month to today")
        return
    
    print(f"\nProcessing {len(messages)} email(s)...")
    
    all_rides = []
    
    # Process each email
    for idx, message in enumerate(messages, 1):
        message_id = message['id']
        print(f"\n[{idx}/{len(messages)}] Processing email...")
        
        # Get email body
        body, subject, date = get_email_body(service, message_id)
        if not body:
            print("  ✗ Could not retrieve email body")
            continue
        
        # Extract data using Claude
        print("  → Extracting with Claude...")
        data = extract_receipt_data(body)
        
        if data['rides']:
            all_rides.extend(data['rides'])
            print(f"  ✓ Extracted {len(data['rides'])} ride(s)")
        else:
            print(f"  ○ No business rides in this email ({data.get('notes', '')})")
    
    if not all_rides:
        print("\n" + "=" * 60)
        print("No business rides found to process")
        print("=" * 60)
        return
    
    # Deduplicate
    print(f"\nDeduplicating {len(all_rides)} rides...")
    deduplicated_rides = deduplicate_rides(all_rides)
    print(f"After deduplication: {len(deduplicated_rides)} unique rides")
    
    # Sort by date
    deduplicated_rides.sort(key=lambda x: datetime.strptime(f"{x['ride_date']} {x['ride_time']}", "%m/%d/%Y %I:%M %p"))
    
    # Write results
    print("\nWriting results...")
    
    if SPREADSHEET_ID:
        success = write_to_google_sheets(SPREADSHEET_ID, "Uber Rides", deduplicated_rides)
        if success:
            print(f"\n✓ Updated Google Sheet: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}")
    else:
        csv_file = save_to_csv(deduplicated_rides)
        if csv_file:
            print(f"\n✓ Saved to: {csv_file}")
    
    # Summary
    total_charge = sum(float(ride['total_charge']) for ride in deduplicated_rides)
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Total Rides: {len(deduplicated_rides)}")
    print(f"Total Amount: ${total_charge:.2f}")
    print("=" * 60)

if __name__ == "__main__":
    main()