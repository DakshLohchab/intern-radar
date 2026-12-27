# InternRadar · Summer 2027

Find electrical engineering internships for May–July 2027. Search for a role, employer or skill, filter by location and domain, and bookmark postings in your browser. The Sources tab shows which public pages and feeds returned usable content on the last scan.

[Check scheduled runs](../../actions/workflows/intern_bot.yml) · [Read the latest scan](data/jobs.json) · [Edit sources](scrapers/sources.py)

## Start here

1. Keep this project on the default branch named **main** in a public GitHub repository. Standard public GitHub-hosted Linux runners and public GitHub Pages are free. No server, database, paid API, or AI key is required.
2. Under **Actions**, allow workflows if GitHub disabled them on a fork. The **Internship radar** workflow has `contents: write` and uses the built-in GitHub token. The branch must allow the bot to commit the two JSON files. Check repository or organization rules if the push fails.
3. Under **Settings → Pages → Build and deployment**, select **Deploy from a branch**. Select **main** and **/ (root)**, then **Save**. Open the URL GitHub displays after deployment. Keep `.nojekyll` and the three frontend files at the root.
4. Set up Telegram using the instructions below. Without these secrets the dashboard still updates. Fresh verified matches are eligible for their first alert when Telegram is connected.
5. Check **Actions → Internship radar**. Scans run at minute zero every two hours UTC with `0 */2 * * *`. No manual start is required. GitHub can queue or skip scheduled runs under load. To check immediately, choose **Run workflow**, select **main**, and optionally select the Telegram test checkbox.

The dashboard fetches the public **main** branch's `data/jobs.json` when hosted at a standard GitHub Pages project URL. Commits made using GitHub's built-in workflow token do not trigger a branch-based Pages rebuild. A same-site copy is the fallback and can be older. Check **Last updated** in Indian Standard Time. Open pages refresh every 15 minutes.

## Connect your private Telegram chat

1. Open the verified [@BotFather](https://t.me/BotFather) in Telegram. Send `/newbot`, choose a display name and a unique username ending in `bot`. Copy the token privately. Anyone with this token can control the bot.
2. Open the new bot, press **Start**, and send it a message. Do this before looking up your ID.
3. **Already have your numeric private chat ID?** Skip to step 4. Otherwise download [telegram_chat_id.py](telegram_chat_id.py) using GitHub's **Download raw file** button. Open a private terminal in the download folder. Run `py telegram_chat_id.py` on Windows or `python3 telegram_chat_id.py` on macOS or Linux. No packages are required. Send the one-time code it displays to your own bot in Telegram, then paste the BotFather token at the hidden terminal prompt. The helper reads recent bot updates directly from Telegram and prints only the ID for the matching private message. Run it once. You do not need a Telegram API ID or API hash.
4. Open **Settings → Secrets and variables → Actions → New repository secret**. Add `TELEGRAM_BOT_TOKEN` with the token and `TELEGRAM_CHAT_ID` with the numeric ID. Use secrets, never public variables, commits, chat messages or screenshots. Revoke a leaked token using BotFather.
5. To verify, run the workflow with **Send a test Telegram alert before scanning** checked. Alternatively run `python notifier.py --test` with both environment variables set locally. A test does not change the saved alert IDs. A manual workflow also performs a normal scan.

## Matching and limits

- **Industry** searches for internships with technical keywords in Delhi, Noida, Gurugram/Gurgaon or NCR. A generic NCR label requires checking your commute. Greenhouse, Lever and Workday are direct board integrations. Other employers, including local EV startups, are covered through targeted news feeds. The AICTE adapter looks for server-rendered cards. A site requiring JavaScript, a login or a challenge can remain unavailable.
- **Public LinkedIn posts** are monitored through Google News RSS searches over a seven-day window. Search the dashboard for `LinkedIn` to see these leads. Recruiter posts and job shares may be incomplete, unverified, delayed or unavailable. The bot flags email and résumé instructions when visible in the excerpt and links to the post through Google News. Check the original post and recruiter before sharing information. No private chats are read and no applications or messages are sent to recruiters.
- **DRDO and PSUs** use public notice pages and related news. Delhi labs receive extra weight. Outside the commute area, notices need explicit evidence of covered lodging. Some RSS links lead to an article or a notice. Verify the actual application on the organization's official site.
- **Research programs** require explicit language about no tuition or internship fees. Outside the commute area they must also state that housing is free or that the stipend covers lodging. An amount alone is insufficient. Positive fee signals and conditional housing can exclude otherwise relevant programs. General summer fellowships may lack a domain tag. Confirm the project list and academic eligibility before applying.
- **Schedule to verify** appears on the dashboard and in Telegram for relevant MNC and startup roles with unclear summer dates or longer terms. With a verified recent posting date, these trigger the same one-time alert even without a stated year or May–July window. Ask the employer whether the start date, duration and working days can be adjusted. DRDO, PSU and academic programs still require summer timing. The program watchlist links to portals even when no opening is confirmed.
- **Source checks** count endpoints, including separate feeds for the same organization. A successful check does not guarantee that every notice was retrieved. One failed portal does not stop the rest. The scraper limits response sizes, linked notices, Workday pagination and PDF reading to the first ten pages. Scanned images have no OCR. Extracted text can miss conditions, other locations, conflicting dates or earlier closures. Always read the posting.
- **Freshness** uses the original publication date in India. Day zero through day seven qualify. The scraper checks at reservation and immediately before sending. Expired deadlines, offline sources, missing or conflicting dates and news-only timestamps cannot trigger an alert. A recent news article can describe an old vacancy. Its date appears as Reported under Review. This trades fewer Telegram alerts for fewer false positives. Profile, funding, location and summer rules still apply.
- **Storage** stages each deduplicated identifier in data/jobs.json before assessment. The workflow persists the completed scan before delivery. The lead_history map retains identifiers, dates and outcome for 45 days after last sighting. It excludes raw pages. jobs contains verified fresh matches. review contains other current matches, including offline listings for up to 72 hours. Seen IDs remain separate. The Sources tab shows raw, matching and fresh counts before cross-source deduplication.
- **Discovery** includes public Internshala category pages and their listing details, DRDO publication and closing labels plus linked PDFs, additional PSU portals and employer listings. Workday tenant order rotates and requests are spaced out. A rate limit, script-only page, login or missing publication date may prevent an alert. Google News queries provide review leads. They are not a general web crawl. Optional BRAVE_SEARCH_API_KEY in Actions secrets enables six general web queries per scan, subject to provider pricing and quotas. Only structured postings and selected official PDFs qualify through that route. No key is needed for the default checks.
- **Diagnostics** compare data/jobs.json updated_at against Actions runs. A gap indicates scheduling or workflow problems. A current scan with few fresh leads indicates source access, freshness or profile filters. A fresh job with no alert may already be reserved. Optional AI summaries are capped at five attempts per scan and never decide age.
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
