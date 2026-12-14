"""Shared Google Sheets access (gspread + service account) for the pipeline.

Requires GOOGLE_SERVICE_ACCOUNT_JSON (path to the service account key file)
and GOOGLE_SHEET_ID in .env. The target spreadsheet must be shared with the
service account's client_email (Editor access) -- see .env.example.
"""
import os

import gspread
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

_CLIENT = None


def get_client() -> gspread.Client:
    global _CLIENT
    if _CLIENT is None:
        key_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
        if not key_path:
            raise RuntimeError(
                "GOOGLE_SERVICE_ACCOUNT_JSON not set in .env -- see .env.example "
                "for how to create a Google service account and share the target sheet with it."
            )
        creds = Credentials.from_service_account_file(key_path, scopes=SCOPES)
        _CLIENT = gspread.authorize(creds)
    return _CLIENT


def get_spreadsheet() -> gspread.Spreadsheet:
    sheet_id = os.environ.get("GOOGLE_SHEET_ID")
    if not sheet_id:
        raise RuntimeError("GOOGLE_SHEET_ID not set in .env.")
    return get_client().open_by_key(sheet_id)


def get_or_create_tab(spreadsheet: gspread.Spreadsheet, title: str, rows=1000, cols=20):
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=rows, cols=cols)


def read_all_records(spreadsheet: gspread.Spreadsheet, title: str) -> list:
    try:
        tab = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return []
    return tab.get_all_records()
