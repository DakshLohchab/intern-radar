# InternRadar · Summer 2027

Find electrical engineering internships for May–July 2027. Search for a role, employer or skill, filter by location and domain, and bookmark postings in your browser. The Sources tab shows which public pages and feeds returned usable content on the last scan.

[Check scheduled runs](../../actions/workflows/intern_bot.yml) · [Read the latest scan](data/jobs.json) · [Edit sources](scrapers/sources.py)

## Start here

1. Keep this project on the default branch named **main** in a public GitHub repository. Standard public GitHub-hosted Linux runners and public GitHub Pages are free. No server, database, paid API, or AI key is required.
2. Under **Actions**, allow workflows if GitHub disabled them on a fork. The **Internship radar** workflow has `contents: write` and uses the built-in GitHub token. The branch must allow the bot to commit the two JSON files. Check repository or organization rules if the push fails.
3. Under **Settings → Pages → Build and deployment**, select **Deploy from a branch**. Select **main** and **/ (root)**, then **Save**. Open the URL GitHub displays after deployment. Keep `.nojekyll` and the three frontend files at the root.
4. Set up Telegram using the instructions below. Without these secrets the dashboard still updates. Active matches are eligible for their first alert when Telegram is connected.
5. Check **Actions → Internship radar**. Scans run at minute zero every two hours UTC with `0 */2 * * *`. No manual start is required. GitHub can queue or skip scheduled runs under load. To check immediately, choose **Run workflow**, select **main**, and optionally select the Telegram test checkbox.

The dashboard fetches the public **main** branch's `data/jobs.json` when hosted at a standard GitHub Pages project URL. Commits made using GitHub's built-in workflow token do not trigger a branch-based Pages rebuild. A same-site copy is the fallback and can be older. Check **Last updated** in Indian Standard Time. Open pages refresh every 15 minutes.

## Connect your private Telegram chat

1. Open the verified [@BotFather](https://t.me/BotFather) in Telegram. Send `/newbot`, choose a display name and a unique username ending in `bot`. Copy the token privately. Anyone with this token can control the bot.
2. Open the new bot, press **Start**, and send it a message. Do this before looking up your ID.
3. In a local terminal with Python 3, run the following. Paste your token only at the hidden prompt. The script asks the Telegram Bot API for recent updates and prints only the most recent private chat ID. Use a dedicated bot and verify that you were the last sender.

```sh
python - <<'PY'
from getpass import getpass
from json import load
from urllib.request import urlopen

token = getpass("Bot token (hidden) ").strip()
try:
    with urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as r:
        updates = load(r)["result"]
    chats = [u.get("message", {}).get("chat", {}) for u in reversed(updates)]
    print(next((c["id"] for c in chats if c.get("type") == "private"),
               "No private message found. Send /start to your bot and try again."))
except Exception:
    print("Unable to read updates. Check your token and any existing webhook.")
PY
```

4. Open **Settings → Secrets and variables → Actions → New repository secret**. Add `TELEGRAM_BOT_TOKEN` with the token and `TELEGRAM_CHAT_ID` with the numeric ID. Use secrets, never public variables, commits, chat messages or screenshots. Revoke a leaked token using BotFather.
5. To verify, run the workflow with **Send a test Telegram alert before scanning** checked. Alternatively run `python notifier.py --test` with both environment variables set locally. A test does not change the saved alert IDs. A manual workflow also performs a normal scan.

## Matching and limits

- **Industry** searches for internships with technical keywords in Delhi, Noida, Gurugram/Gurgaon or NCR. A generic NCR label requires checking your commute. Greenhouse, Lever and Workday are direct board integrations. Other employers, including local EV startups, are covered through targeted news feeds. The AICTE adapter looks for server-rendered cards. A site requiring JavaScript, a login or a challenge can remain unavailable.
- **DRDO and PSUs** use public notice pages and related news. Delhi labs receive extra weight. Outside the commute area, notices need explicit evidence of covered lodging. Some RSS links lead to an article or a notice. Verify the actual application on the organization's official site.
- **Research programs** require explicit language about no tuition or internship fees. Outside the commute area they must also state that housing is free or that the stipend covers lodging. An amount alone is insufficient. Positive fee signals and conditional housing can exclude otherwise relevant programs. General summer fellowships may lack a domain tag. Confirm the project list and academic eligibility before applying.
- **Dates to verify** are relevant 2027 employer listings where the summer window is unclear. They are saved separately under `review` and never trigger alerts. The program watchlist links to portals even when no opening is confirmed.
- **Source checks** count endpoints, including separate feeds for the same organization. A successful check does not guarantee that every notice was retrieved. One failed portal does not stop the rest. The scraper limits response sizes, linked notices, Workday pagination and PDF reading to the first ten pages. Scanned images have no OCR. Extracted text can miss conditions, other locations, conflicting dates or earlier closures. Always read the posting.
- **Data** stores current matches under `jobs`, newest discovery first, breaking ties by score. Scores weight location, technical fit, funding evidence, priority labs and deadline availability. They are ranking scores, not eligibility probabilities. Results missing from a successfully read source drop out. A failed source can leave a marked stale entry for up to 72 hours, never beyond its parsed deadline or July 31, 2027.
- **Alerts** use SHA-256 of the normalized URL and title. The workflow commits new IDs before delivery, serializes scans and retries explicit Telegram rejections on the next scan. A timeout or crash after reservation can leave a missed message. Check the chat before manually removing the specific ID from `data/seen_ids.json`. Never clear the full list unless you want all active alerts again. Different titles or URLs for the same job can produce distinct IDs.
- **Public data** includes source URLs, evidence excerpts and optional AI notes. Bookmarks stay in the current browser. No student identity, credentials or chat ID belong in the repository.

## Optional AI review

Leave both keys unset for the zero-cost default. An optional `OPENROUTER_API_KEY` uses the free model router. Otherwise a `GEMINI_API_KEY` uses Gemini Flash-Lite. Supply only a free-tier, billing-disabled project and check provider quotas and data terms first. Enabling either sends public notice text and a generic third-year B.Tech EE eligibility question to that provider. The output is advisory. It cannot override filters, change the link or trigger an alert. Failed requests fall back to the extracted evidence.

## Run locally

Use Python 3.11. The commands below assume a POSIX shell. Keep Telegram variables unset for a dashboard-only scan.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m compileall -q scraper.py notifier.py scrapers tests
python -m unittest discover -s tests -v
python scraper.py
python -m http.server 3000 --bind 127.0.0.1
```

Open [the local dashboard](http://127.0.0.1:3000/). Tests use fixtures and simulated failures. They never contact Telegram. Avoid running local delivery alongside scheduled delivery with separate copies of the history.

To change coverage, edit `scrapers/sources.py`, inspect the parser in `scrapers/fetch.py` and adjust the season and cost checks in `scrapers/rules.py`. Disable the workflow after the season, or update the date rules and tests for another intake.
