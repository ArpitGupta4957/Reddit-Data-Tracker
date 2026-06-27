"""
Reddit Course Sales Tracker
============================
Runs via GitHub Actions every 30 minutes.
Fetches new Reddit DMs, comments, mentions → writes to Google Sheets.

All credentials come from environment variables (GitHub Secrets).
Seen message IDs are cached in a hidden _Cache sheet inside Google Sheets
so we never re-fetch or duplicate old messages.
"""

import os
import sys
import json
import praw
import gspread
from google.oauth2.service_account import Credentials
from gspread_formatting import (
    format_cell_range, CellFormat, Color, TextFormat,
    set_frozen, set_column_width
)
from datetime import datetime, timezone


# ── Load credentials from environment ────────────────
REDDIT_CLIENT_ID     = os.environ["REDDIT_CLIENT_ID"]
REDDIT_CLIENT_SECRET = os.environ["REDDIT_CLIENT_SECRET"]
REDDIT_USERNAME      = os.environ["REDDIT_USERNAME"]
REDDIT_PASSWORD      = os.environ["REDDIT_PASSWORD"]
GOOGLE_CREDENTIALS   = os.environ["GOOGLE_CREDENTIALS"]   # JSON string
SPREADSHEET_ID       = os.environ["SPREADSHEET_ID"]

FETCH_LIMIT = 100

# ── Color palette ─────────────────────────────────────
def rgb(h):
    h = h.lstrip("#")
    r,g,b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
    return Color(r/255, g/255, b/255)

HEADERS = [
    "#", "Type", "From (Username)", "Date & Time (UTC)",
    "Subject / Post Title", "Message / Comment",
    "Subreddit", "Link", "Status", "Priority", "Notes"
]

TYPE_COLORS = {
    "📩 DM":             "#DBEAFE",
    "💬 Comment Reply":  "#DCFCE7",
    "🔔 Mention":        "#FEF9C3",
    "🗨️ Post Comment":  "#EDE9FE",
}
NEW_ROW_COLOR = "#FFF3CD"

def _ts(utc):
    return datetime.fromtimestamp(utc, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")

def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

def log(msg):
    print(f"[{_now()}]  {msg}", flush=True)


# ── Google Sheets connection ──────────────────────────
def connect_sheets():
    creds_dict = json.loads(GOOGLE_CREDENTIALS)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    gc = gspread.authorize(creds)
    return gc.open_by_key(SPREADSHEET_ID)


# ── Seen-IDs cache (stored in hidden _Cache sheet) ───
def load_seen(spreadsheet):
    try:
        ws = spreadsheet.worksheet("_Cache")
        vals = ws.col_values(1)
        return set(vals[1:])   # skip header row
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet("_Cache", rows=10000, cols=1)
        ws.update("A1", [["seen_id"]])
        # Hide the sheet tab (cosmetic)
        spreadsheet.batch_update({"requests": [{
            "updateSheetProperties": {
                "properties": {"sheetId": ws.id, "hidden": True},
                "fields": "hidden"
            }
        }]})
        return set()

def save_seen(spreadsheet, new_ids):
    if not new_ids:
        return
    ws = spreadsheet.worksheet("_Cache")
    ws.append_rows([[i] for i in new_ids], value_input_option="RAW")


# ── Reddit fetch ──────────────────────────────────────
def fetch_new(reddit, seen_ids):
    new_rows = []
    new_ids  = set()

    log("Fetching inbox (DMs, replies, mentions)…")
    for item in reddit.inbox.all(limit=FETCH_LIMIT):
        uid = f"inbox_{item.id}"
        if uid in seen_ids:
            continue
        if type(item).__name__ == "Message":
            kind    = "📩 DM"
            subject = item.subject or ""
            body    = item.body or ""
            sub     = ""
            link    = f"https://reddit.com/message/messages/{item.id}"
        else:
            subj_lower = (getattr(item,"subject","") or "").lower()
            kind    = "🔔 Mention" if "mention" in subj_lower else "💬 Comment Reply"
            subject = getattr(item, "link_title", "") or ""
            body    = item.body or ""
            sub     = str(item.subreddit) if item.subreddit else ""
            link    = f"https://reddit.com{item.context}" if getattr(item,"context",None) else ""

        new_rows.append({
            "id": uid, "Type": kind,
            "From": str(item.author) if item.author else "[deleted]",
            "Date": _ts(item.created_utc),
            "Subject/Post": subject, "Message": body,
            "Subreddit": sub, "Link": link,
            "Status": "🔵 New", "Priority": "", "Notes": "",
        })
        new_ids.add(uid)

    log("Fetching comments on your posts…")
    for submission in reddit.redditor(REDDIT_USERNAME).submissions.new(limit=30):
        submission.comments.replace_more(limit=0)
        for c in submission.comments.list():
            uid = f"comment_{c.id}"
            if uid in seen_ids or str(c.author) == REDDIT_USERNAME:
                continue
            new_rows.append({
                "id": uid, "Type": "🗨️ Post Comment",
                "From": str(c.author) if c.author else "[deleted]",
                "Date": _ts(c.created_utc),
                "Subject/Post": submission.title,
                "Message": c.body,
                "Subreddit": str(submission.subreddit),
                "Link": f"https://reddit.com{c.permalink}",
                "Status": "🔵 New", "Priority": "", "Notes": "",
            })
            new_ids.add(uid)

    new_rows.sort(key=lambda x: x["Date"], reverse=True)
    return new_rows, new_ids


# ── Sheet helpers ─────────────────────────────────────
def ensure_sheet(spreadsheet, title, cols=11):
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title, rows=5000, cols=cols)
        _write_header(ws)
        return ws

def _write_header(ws):
    ws.update("A1", [HEADERS], value_input_option="RAW")
    fmt = CellFormat(
        backgroundColor=rgb("1A1A2E"),
        textFormat=TextFormat(bold=True, foregroundColor=rgb("FFFFFF"), fontSize=10),
        horizontalAlignment="CENTER",
    )
    format_cell_range(ws, "A1:K1", fmt)
    set_frozen(ws, rows=1)
    col_widths = [40,120,140,160,280,400,120,300,90,90,200]
    for i, w in enumerate(col_widths, 1):
        set_column_width(ws, gspread.utils.rowcol_to_a1(1,i)[0], w)


def _row_to_list(r, num):
    return [
        num, r["Type"], r["From"], r["Date"],
        r["Subject/Post"], r["Message"],
        r["Subreddit"], r["Link"],
        r.get("Status","🔵 New"), r.get("Priority",""), r.get("Notes",""),
    ]


def prepend_rows(ws, new_rows):
    """Insert new rows at row 2 (just below header), push old data down."""
    if not new_rows:
        return

    # Insert blank rows first (batch)
    ws.spreadsheet.batch_update({"requests": [{
        "insertDimension": {
            "range": {
                "sheetId": ws.id,
                "dimension": "ROWS",
                "startIndex": 1,          # 0-indexed, so row 2
                "endIndex": 1 + len(new_rows)
            },
            "inheritFromBefore": False
        }
    }]})

    # Write data into those blank rows
    data = [_row_to_list(r, i+1) for i, r in enumerate(new_rows)]
    ws.update(f"A2:K{1+len(new_rows)}", data, value_input_option="USER_ENTERED")

    # Highlight new rows
    for i in range(len(new_rows)):
        row_num = i + 2
        fmt = CellFormat(backgroundColor=rgb(NEW_ROW_COLOR))
        format_cell_range(ws, f"A{row_num}:K{row_num}", fmt)

    # Re-number # column from row 2 downward
    total = ws.row_count
    num_vals = [[i] for i in range(1, total)]
    ws.update(f"A2:A{total}", num_vals, value_input_option="RAW")


# ── Dashboard ─────────────────────────────────────────
def update_dashboard(ws_dash, spreadsheet):
    """Count live stats from the All Messages sheet and refresh Dashboard."""
    ws_all = spreadsheet.worksheet("📋 All Messages")
    all_data = ws_all.get_all_records()

    total   = len(all_data)
    pending = sum(1 for r in all_data if "New" in str(r.get("Status","")) or "Pending" in str(r.get("Status","")))
    dms     = sum(1 for r in all_data if "DM"      in str(r.get("Type","")))
    replies = sum(1 for r in all_data if "Reply"   in str(r.get("Type","")))
    mention = sum(1 for r in all_data if "Mention" in str(r.get("Type","")))
    post_c  = sum(1 for r in all_data if "Post"    in str(r.get("Type","")))

    ws_dash.clear()

    rows = [
        ["📊 Reddit Course Sales Tracker"],
        [f"🔄 Auto-refreshes every 30 min via GitHub Actions  |  Last updated: {_now()}"],
        [""],
        ["SUMMARY",         "Count"],
        ["📩 Direct Messages",    dms],
        ["💬 Comment Replies",    replies],
        ["🔔 Mentions",           mention],
        ["🗨️ Post Comments",     post_c],
        ["",                     ""],
        ["📌 TOTAL Messages",     total],
        ["🔴 Need Reply",         pending],
        [""],
        ["HOW TO USE THIS SHEET"],
        ["📋 All Messages tab  →  Everything in one place. Use filter dropdowns to sort/search."],
        ["📩 DMs tab           →  Only direct messages. Prioritize these."],
        ["💬 Comments tab      →  Post comments + subreddit mentions."],
        ["✅ Status column     →  Change '🔵 New' → 'Replied' or 'Follow-up' after responding."],
        ["⭐ Priority column   →  Add High / Medium / Low to sort leads."],
        ["📝 Notes column      →  E.g. 'Sent coupon', 'Bulk buyer - follow up Friday'."],
        ["🛡️ Your edits are SAFE — new rows are always added at the top, never overwriting your work."],
    ]
    ws_dash.update("A1", rows, value_input_option="USER_ENTERED")

    # Title formatting
    format_cell_range(ws_dash, "A1", CellFormat(
        backgroundColor=rgb("1A1A2E"),
        textFormat=TextFormat(bold=True, foregroundColor=rgb("FFFFFF"), fontSize=16),
    ))
    format_cell_range(ws_dash, "A2", CellFormat(
        textFormat=TextFormat(foregroundColor=rgb("666666"), fontSize=9)
    ))
    format_cell_range(ws_dash, "A4:B11", CellFormat(
        backgroundColor=rgb("F8FAFC"),
        textFormat=TextFormat(bold=False, fontSize=10),
    ))
    format_cell_range(ws_dash, "A4:B4", CellFormat(
        backgroundColor=rgb("1A1A2E"),
        textFormat=TextFormat(bold=True, foregroundColor=rgb("FFFFFF"), fontSize=10),
    ))
    format_cell_range(ws_dash, "A10:B11", CellFormat(
        backgroundColor=rgb("FEF9C3"),
        textFormat=TextFormat(bold=True, fontSize=11),
    ))

    set_column_width(ws_dash, "A", 380)
    set_column_width(ws_dash, "B", 100)


# ── Main ──────────────────────────────────────────────
def main():
    log("=" * 50)
    log("Reddit Course Sales Tracker — GitHub Actions")
    log("=" * 50)

    # Connect Reddit
    log(f"Connecting to Reddit as u/{REDDIT_USERNAME}…")
    reddit = praw.Reddit(
        client_id=REDDIT_CLIENT_ID,
        client_secret=REDDIT_CLIENT_SECRET,
        username=REDDIT_USERNAME,
        password=REDDIT_PASSWORD,
        user_agent=f"CourseTracker/3.0 by {REDDIT_USERNAME}",
    )
    log(f"Logged in as: u/{reddit.user.me()}")

    # Connect Google Sheets
    log("Connecting to Google Sheets…")
    spreadsheet = connect_sheets()
    log(f"Opened spreadsheet: {spreadsheet.title}")

    # Load seen IDs
    seen_ids = load_seen(spreadsheet)
    log(f"Already tracked: {len(seen_ids)} message(s)")

    # Fetch new from Reddit
    new_rows, new_ids = fetch_new(reddit, seen_ids)

    if not new_rows:
        log("No new messages this cycle.")
    else:
        log(f"Found {len(new_rows)} new message(s). Updating sheets…")

        # Ensure sheets exist
        ws_all  = ensure_sheet(spreadsheet, "📋 All Messages")
        ws_dm   = ensure_sheet(spreadsheet, "📩 DMs")
        ws_cm   = ensure_sheet(spreadsheet, "💬 Comments & Mentions")

        # Prepend new rows to each sheet
        prepend_rows(ws_all, new_rows)
        prepend_rows(ws_dm,  [r for r in new_rows if "DM"  in r["Type"]])
        prepend_rows(ws_cm,  [r for r in new_rows if "DM" not in r["Type"]])

        # Save seen IDs
        save_seen(spreadsheet, new_ids)
        log(f"Saved {len(new_ids)} new IDs to cache")

    # Always refresh dashboard
    ws_dash = ensure_sheet(spreadsheet, "📊 Dashboard", cols=2)
    update_dashboard(ws_dash, spreadsheet)
    log("Dashboard updated.")

    log("✅ Done!")


if __name__ == "__main__":
    main()
