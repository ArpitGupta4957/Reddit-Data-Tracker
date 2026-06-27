# Reddit Course Sales Tracker 🚀

**Fully automated.** GitHub Actions runs every 30 minutes, fetches new Reddit DMs/comments/mentions, and pushes them to Google Sheets. Your friend just opens the sheet — always fresh, zero effort.

---

## How It Works

```
GitHub Actions (every 30 min)
        ↓
  reddit_tracker.py
        ↓
  Fetches new DMs + Comments + Mentions from Reddit
        ↓
  Writes to Google Sheets (only NEW rows, never overwrites your edits)
        ↓
  Your friend opens Google Sheets → sees fresh data ✅
```

---

## One-Time Setup (≈ 20 minutes)

### STEP 1 — Create a Google Sheet

1. Go to [sheets.google.com](https://sheets.google.com) → create a new blank sheet
2. Name it **"Reddit Course Tracker"**
3. Copy the Sheet ID from the URL:
   ```
   https://docs.google.com/spreadsheets/d/THIS_IS_YOUR_SHEET_ID/edit
   ```
   Save this — you'll need it later.

---

### STEP 2 — Create a Google Service Account

This lets the script write to Google Sheets automatically.

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (name it anything, e.g. "Reddit Tracker")
3. Enable these APIs:
   - Search **"Google Sheets API"** → Enable
   - Search **"Google Drive API"** → Enable
4. Go to **IAM & Admin → Service Accounts → Create Service Account**
   - Name: `reddit-tracker`
   - Click Create → Done
5. Click on the service account → **Keys tab → Add Key → JSON**
   - A `.json` file downloads — keep it safe!
6. Open your Google Sheet → click **Share** → paste the service account email (looks like `reddit-tracker@your-project.iam.gserviceaccount.com`) → give **Editor** access

---

### STEP 3 — Get Reddit API Credentials

1. Go to [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps)
2. Click **"create another app"**
   - Type: **script**
   - Name: `CourseTracker`
   - Redirect URI: `http://localhost:8080`
3. Click Create → copy:
   - **CLIENT_ID** (shown under the app name)
   - **CLIENT_SECRET** (labeled "secret")

---

### STEP 4 — Push This Repo to GitHub

1. Create a new repo on [github.com](https://github.com) (can be private)
2. Upload these files:
   ```
   reddit_tracker.py
   requirements.txt
   .github/workflows/tracker.yml
   ```

---

### STEP 5 — Add GitHub Secrets

In your GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**

Add all 6 secrets:

| Secret Name | Value |
|---|---|
| `REDDIT_CLIENT_ID` | Your Reddit app client ID |
| `REDDIT_CLIENT_SECRET` | Your Reddit app secret |
| `REDDIT_USERNAME` | Reddit username (without u/) |
| `REDDIT_PASSWORD` | Reddit account password |
| `GOOGLE_CREDENTIALS` | **Entire contents** of the JSON file from Step 2 |
| `SPREADSHEET_ID` | The sheet ID from Step 1 |

> 💡 For `GOOGLE_CREDENTIALS`: open the `.json` file in Notepad, select all, copy, paste as the secret value.

---

### STEP 6 — Trigger First Run

1. Go to your GitHub repo → **Actions tab**
2. Click **"Reddit Course Tracker"** → **"Run workflow"** → Run
3. Watch it run (takes ~1 min)
4. Open your Google Sheet — data should be there! ✅

After this, it runs **automatically every 30 minutes** with no input needed.

---

## Google Sheet Structure

| Tab | What's in it |
|---|---|
| 📊 Dashboard | Summary stats + how-to guide |
| 📋 All Messages | Every DM, comment, mention in one place |
| 📩 DMs | Only direct messages |
| 💬 Comments & Mentions | Post comments + subreddit mentions |
| _Cache | *(hidden)* Tracks seen IDs so nothing is duplicated |

---

## Status Workflow (for your friend)

| Status | Meaning |
|---|---|
| 🔵 New | Just came in, not looked at yet |
| Replied | Responded to this person |
| Follow-up | Need to get back to them |
| Closed | Done |

**Priority column:** Add High / Medium / Low manually. Filter by High to tackle hot leads first.

> ✅ **Your edits (Status, Priority, Notes) are NEVER overwritten.** New messages are always inserted at the top as new rows.

---

## FAQ

**Q: Can my friend use Excel instead of Google Sheets?**  
A: Yes! In Google Sheets → File → Download → Microsoft Excel (.xlsx) anytime. Or connect Excel to the sheet via Data → From Web using the sheet's published URL.

**Q: What if the script fails one cycle?**  
A: It'll pick up where it left off next cycle. No messages are lost.

**Q: Is there a delay?**  
A: GitHub Actions usually runs within 1-5 minutes of the scheduled time. So effectively ~30 min refresh.

**Q: How do I stop it?**  
A: GitHub repo → Actions → disable the workflow.
