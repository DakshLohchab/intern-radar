"""Publication evidence is independent of discovery, deadlines and AI output."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MAX_DAYS = 7


def today():
    return datetime.now(IST).date()


def decision(job, day):
    if job.get("stale"):
        return "Source unavailable"
    if job.get("deadline") and job["deadline"] < day.isoformat():
        return "Deadline passed"
    if not job.get("publication_source"):
        return "Original date unverified"
    try:
        posted = date.fromisoformat(job["posted_on"])
    except (KeyError, ValueError, TypeError):
        return "Original date unverified"
    age = (day - posted).days
    if age < 0:
        return "Future date"
    if age > MAX_DAYS:
        return "Older than seven days"
    if job.get("date_conflict"):
        return "Conflicting publication dates"
    return "Fresh"
