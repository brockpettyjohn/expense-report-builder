from googleapiclient.discovery import build


class SheetsClient:
    def __init__(self, credentials):
        self.service = build("sheets", "v4", credentials=credentials)

    def _sheet_exists(self, spreadsheet_id: str, sheet_name: str) -> bool:
        metadata = self.service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
        for sheet in metadata.get("sheets", []):
            title = sheet.get("properties", {}).get("title")
            if title == sheet_name:
                return True
        return False

    def create_sheet(self, spreadsheet_id: str, sheet_name: str) -> None:
        if self._sheet_exists(spreadsheet_id, sheet_name):
            return

        request_body = {
            "requests": [{"addSheet": {"properties": {"title": sheet_name}}}],
        }
        self.service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body=request_body,
        ).execute()

    def append_expenses(self, spreadsheet_id: str, sheet_name: str, expenses: list[dict]) -> int:
        self.create_sheet(spreadsheet_id, sheet_name)

        headers = ["Date", "Amount", "Category", "Trip Type", "Ride Time", "Ride Charge", "Tip Amount"]
        rows = [
            [
                item["ride_date"],
                item["total_charge"],
                item.get("category", "Uber"),
                item.get("trip_type", "Ride"),
                item["ride_time"],
                item["ride_charge"],
                item["tip_amount"],
            ]
            for item in expenses
        ]

        total = sum(float(item["total_charge"]) for item in expenses)
        rows.append(["Total", f"{total:.2f}", "", "", "", "", ""])

        body = {"values": [headers] + rows}
        target_range = f"'{sheet_name}'!A:G"

        self.service.spreadsheets().values().clear(
            spreadsheetId=spreadsheet_id,
            range=target_range,
            body={},
        ).execute()

        self.service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=target_range,
            valueInputOption="USER_ENTERED",
            body=body,
        ).execute()

        return len(expenses)

