"""One complete scan. Use --reserve in Actions to persist claims before sending."""

import argparse
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import notifier
from scrapers.fetch import collect_all
from scrapers.rules import END, assess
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
    for notices, source in results:
        sources.append(source)
        for n in notices:
            try:
                job = assess(n, today)
                if not job:
                    continue
                key = job["id"]
                if key in current:
                    continue
                old = previous.get(key, {})
                job.update(
                    posted_on=job.get("posted_on") or old.get("posted_on"),
                    first_seen=old.get("first_seen", stamp),
                    last_seen=stamp,
                    review=old.get("review") or summarize(n),
                )
                current[key] = job
            except Exception as exc:
                logging.warning(
                    "Skipped malformed %s notice (%s)",
                    source["name"],
                    type(exc).__name__,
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
    save("jobs.json", dict(updated_at=stamp, jobs=jobs, review=[], sources=sources))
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
        if job["id"] not in seen and not job.get("stale"):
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
    jobs = scan(collect_all(), datetime.now(UTC))
    claims = reserve(jobs)
    if args.reserve:
        args.reserve.write_text(json.dumps(claims))
    else:
        deliver(claims)


if __name__ == "__main__":
    main()
