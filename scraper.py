"""One complete scan. Use --reserve in Actions to persist claims before sending."""

import argparse
import json
import logging
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import notifier
from scrapers.fetch import collect_all
from scrapers.freshness import decision, today as current_day
from scrapers.rules import END, assess, identity
from scrapers.verify import summarize

DATA = Path(__file__).resolve().parent / "data"
IST = ZoneInfo("Asia/Kolkata")


def read(name, default):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(name, data):
    path = DATA / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def scan(results, now):
    today = now.astimezone(IST).date()
    stamp = now.isoformat(timespec="seconds")
    snapshot = read("jobs.json", {"jobs": []})
    previous = {j["id"]: j for j in snapshot["jobs"] + snapshot.get("review", [])}
    current, sources = {}, []
    history = snapshot.get("lead_history", {})
    pending = []
    for notices, source in results:
        sources.append(source)
        source.update(found=len(notices), matched=0, fresh=0)
        for notice in notices:
            pending.append((notice, source))
    # Persist minimal identifiers before assessment. Never persist raw page text.
    for n, _ in pending:
        try:
            key = identity(n.url, n.title)
        except (ValueError, TypeError, AttributeError):
            continue
        entry = history.setdefault(
            key, {"first_seen": previous.get(key, {}).get("first_seen", stamp)}
        )
        entry.update(last_seen=stamp, state="Pending")
        if n.source.kind != "rss" and n.posted_on:
            try:
                published = date.fromisoformat(n.posted_on)
                if published <= today:
                    original = entry.setdefault("original_date", published.isoformat())
                    if original != published.isoformat():
                        entry["conflict"] = True
            except (TypeError, ValueError):
                pass
    cutoff = (now - timedelta(days=45)).isoformat(timespec="seconds")
    history = {k: v for k, v in history.items() if v["last_seen"] >= cutoff}
    save("jobs.json", {**snapshot, "lead_history": history})
    summaries_left = 5
    for n, source in pending:
        try:
            entry = history[identity(n.url, n.title)]
            entry["state"] = "Profile or availability filter"
            job = assess(n, today)
            if not job:
                continue
            key = job["id"]
            old = previous.get(key, {})
            source["matched"] += 1
            evidence = "" if n.source.kind == "rss" else n.source.kind
            job.update(
                publication_source=evidence if job.get("posted_on") else "",
                date_conflict=bool(entry.get("conflict"))
                or bool(
                    job.get("posted_on")
                    and job["posted_on"]
                    > datetime.fromisoformat(entry["first_seen"])
                    .astimezone(IST)
                    .date()
                    .isoformat()
                ),
                first_seen=entry["first_seen"],
                last_seen=stamp,
                review=old.get("review", ""),
            )
            state = decision(job, today)
            source["fresh"] += int(state == "Fresh")
            if key in current and decision(current[key], today) == "Fresh":
                continue
            entry["state"] = state
            if state == "Fresh" and not job["review"] and summaries_left:
                summaries_left -= 1
                job["review"] = summarize(n)
            current[key] = job
        except Exception as exc:
            logging.warning(
                "Skipped malformed %s notice (%s)", source["name"], type(exc).__name__
            )
    # Briefly retain a previously active result when its source cannot be read.
    offline = {s["url"] for s in sources if s["status"] != "ok"}
    for key, old in previous.items():
        if key in current or old["source"] not in offline or today > END:
            continue
        if old["deadline"] and old["deadline"] < today.isoformat():
            continue
        if now - datetime.fromisoformat(old["last_seen"]) < timedelta(days=3):
            current[key] = dict(old, stale=True)
    for job in current.values():
        job["alert_status"] = decision(job, today)
        if job["id"] in history:
            history[job["id"]]["state"] = job["alert_status"]
        found = (
            datetime.fromisoformat(job["first_seen"]).astimezone(IST).date().isoformat()
        )
        job["sort_date"] = job.get("posted_on") or found
    jobs = sorted(
        current.values(),
        key=lambda j: (
            j["sort_date"],
            bool(j.get("posted_on")),
            j["first_seen"],
            j["match_score"],
        ),
        reverse=True,
    )
    fresh = [j for j in jobs if j["alert_status"] == "Fresh"]
    review = [j for j in jobs if j["alert_status"] != "Fresh"]
    save(
        "jobs.json",
        dict(
            updated_at=stamp,
            jobs=fresh,
            review=review,
            sources=sources,
            lead_history=history,
        ),
    )
    logging.info(
        "%d/%d source checks succeeded. %d active matches.",
        len(sources) - len(offline),
        len(sources),
        len(jobs),
    )
    return jobs


def reserve(jobs):
    seen = set(read("seen_ids.json", []))
    claims = []
    if not notifier.configured():
        logging.info(
            "Telegram secrets absent. Skipping alerts without marking jobs delivered."
        )
        return claims
    for job in jobs:
        if job["id"] not in seen and decision(job, current_day()) == "Fresh":
            seen.add(job["id"])
            claims.append(job["id"])
    save("seen_ids.json", sorted(seen))
    return claims


def deliver(claims):
    seen = set(read("seen_ids.json", []))
    jobs = {j["id"]: j for j in read("jobs.json", {})["jobs"]}
    failed = False
    for i, key in enumerate(dict.fromkeys(claims)):
        if key not in seen or key not in jobs:
            continue
        if i:
            time.sleep(1.1)
        if decision(jobs[key], current_day()) != "Fresh":
            seen.discard(key)
            save("seen_ids.json", sorted(seen))
            continue
        state = notifier.send(jobs[key])
        if state == "accepted":
            logging.info("Telegram accepted alert %s", key)
        else:
            logging.error("Alert %s: %s", key, state)
            failed = True
        if state == "rejected":
            seen.remove(key)
            save("seen_ids.json", sorted(seen))
    if failed:
        raise SystemExit("Check Telegram delivery logs.")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--reserve", type=Path, help="write new alert IDs for a separate delivery step"
    )
    mode.add_argument("--deliver", type=Path, help="send a reserved batch once")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    DATA.mkdir(exist_ok=True)
    if args.deliver:
        claims = json.loads(args.deliver.read_text())
        args.deliver.unlink()
        deliver(claims)
        return
    results = list(collect_all())
    jobs = scan(results, datetime.now(UTC))
    claims = reserve(jobs)
    if args.reserve:
        args.reserve.write_text(json.dumps(claims))
    else:
        deliver(claims)


if __name__ == "__main__":
    main()
