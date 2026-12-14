"""Telegram client. Keep URLs containing the bot token out of tracebacks and logs."""

import argparse
import html
import logging
import os
import time

import requests


def configured():
    return all(
        os.getenv(k, "").strip() for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    )


def message(job):
    def field(key):
        return html.escape(str(job.get(key) or "Not stated")[:290])

    schedule = []
    if job.get("sort_date"):
        label = "Posted" if job.get("posted_on") else "Found"
        schedule.append(f"{label} · {field('sort_date')}")
    if job.get("linkedin"):
        schedule.append(
            "LinkedIn · Verify the recruiter and opening in the original post."
        )
        if job.get("application_note"):
            schedule.append(field("application_note"))
    if job.get("duration"):
        schedule.append(f"🗓 Duration · {field('duration')}")
    if job.get("needs_dates"):
        schedule.append(
            "⚠️ <b>Schedule to verify</b> · Ask whether May–July 2027 and your working days are possible."
        )
    terms = [
        f"<b>{name.title()}</b> {html.escape(value[:230])}"
        for name, value in job.get("terms", {}).items()
        if value
    ]
    link_label = (
        "Open LinkedIn post" if job.get("linkedin") else "Open application or notice"
    )
    return "\n".join(
        [
            f"📡 <b>{field('organization')}</b>",
            f"<b>{field('title')}</b>",
            f"{field('category')} · {field('location')}",
            f"🏷 {field('cost_hostel_status')}",
            *schedule,
            *terms,
            f"📅 Deadline · {field('deadline')}",
            f'<a href="{html.escape(job["apply_url"], quote=True)}">{link_label} ↗</a>',
        ]
    )


def send(job):
    """Return accepted, rejected (safe to retry), or unknown (avoid duplicates)."""
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    payload = dict(
        chat_id=os.environ["TELEGRAM_CHAT_ID"].strip(),
        text=message(job),
        parse_mode="HTML",
        link_preview_options={"is_disabled": True},
    )
    for attempt in range(2):
        try:
            response = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json=payload,
                timeout=15,
                allow_redirects=False,
            )
            result = response.json()
            if response.status_code == 200 and result.get("ok"):
                return "accepted"
            if response.status_code == 429 and not attempt:
                delay = int(result.get("parameters", {}).get("retry_after", 3))
                if 0 <= delay <= 45:
                    time.sleep(delay + 1)
                    continue
            if 400 <= response.status_code < 500 and result.get("ok") is False:
                logging.error(
                    "Telegram rejected message (HTTP %s)", response.status_code
                )
                return "rejected"
        except (requests.RequestException, ValueError, AttributeError, TypeError):
            pass
        logging.error("Telegram delivery uncertain. Check chat before manual retry.")
        return "unknown"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", required=True)
    parser.parse_args()
    if not configured():
        parser.error("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")
    status = send(
        dict(
            organization="Intern Radar",
            title="Test only · Telegram is connected",
            location="Delhi",
            category="Summer 2027",
            cost_hostel_status="Sample alert",
            apply_url="https://github.com/",
            deadline="Test only",
        )
    )
    if status != "accepted":
        raise SystemExit(1)
    print("Telegram accepted the test message.")
