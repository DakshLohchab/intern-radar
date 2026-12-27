import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import scraper
from scrapers import fetch
from scrapers.freshness import decision
from scrapers.rules import Notice, assess
from scrapers.sources import Source, INDUSTRY

NOW = datetime(2026, 12, 27, 5, tzinfo=UTC)
DAY = NOW.date()
URL = "https://example.org/job/1"
DIRECT = Source("Chip", INDUSTRY, URL, kind="greenhouse")


def lead(posted, source=DIRECT):
    return Notice(source, "FPGA internship in Noida", URL, posted_on=posted)


class Alerts(TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(scraper, "DATA", Path(self.enterContext(TemporaryDirectory())))
        )
        self.clock = self.enterContext(
            patch.object(scraper, "current_day", return_value=DAY)
        )
        self.enterContext(patch("notifier.configured", return_value=True))
        self.enterContext(patch("scraper.summarize", return_value=""))

    def scan(self, *items):
        return scraper.scan(
            [(list(items), dict(name="Test", url=URL, status="ok"))], NOW
        )

    def test_age(self):
        for age in (-1, 0, 6, 7, 8, 21, 90):
            item = {
                "posted_on": (DAY - timedelta(days=age)).isoformat(),
                "publication_source": "html",
            }
            self.assertEqual(decision(item, DAY) == "Fresh", 0 <= age <= 7)
        for raw in (None, "", "n/a", "2026-02-30"):
            self.assertNotEqual(
                decision(dict(publication_source="html", posted_on=raw), DAY), "Fresh"
            )

    def test_archive_then_retry(self):
        check = scraper.assess

        def staged(n, day):
            self.assertEqual(
                next(iter(scraper.read("jobs.json", {})["lead_history"].values()))[
                    "state"
                ],
                "Pending",
            )
            return check(n, day)

        with patch("scraper.assess", side_effect=staged):
            self.scan(lead(""))
        self.assertFalse(scraper.reserve(self.scan(lead(""))))
        self.assertEqual(len(scraper.read("jobs.json", {})["review"]), 1)
        self.assertEqual(len(scraper.reserve(self.scan(lead("2026-12-26")))), 1)

    def test_news_repost(self):
        rss = Source("Industry", INDUSTRY, URL, kind="rss")
        self.assertFalse(scraper.reserve(self.scan(lead("2026-12-27", rss))))

    def test_rediscovery(self):
        self.assertFalse(scraper.reserve(self.scan(lead("2026-12-05"))))
        self.assertFalse(scraper.reserve(self.scan(lead("2026-12-27"))))

    def test_midnight(self):
        ids = scraper.reserve(self.scan(lead("2026-12-20")))
        self.assertEqual(len(ids), 1)
        self.clock.return_value = DAY + timedelta(days=1)
        with patch("notifier.send") as send:
            scraper.deliver(ids)
            send.assert_not_called()
        self.assertEqual(scraper.read("seen_ids.json", None), [])

    def test_closed_and_offline(self):
        for props in (dict(stale=True), dict(deadline="2026-12-26")):
            self.assertFalse(
                scraper.reserve([dict(self.scan(lead("2026-12-25"))[0], **props)])
            )


class Sources(TestCase):
    def test_date_labels(self):
        self.assertEqual(
            fetch.published("Published Date 21/12/2026 End Date 25/01/2027"),
            "2026-12-21",
        )
        for text in (
            "Start Date 26/12/2026",
            "Last updated 27 December 2026",
            "Deadline 2027-01-01",
            "Posted on 01/12/2026 Published on 27/12/2026",
        ):
            self.assertEqual(fetch.published(text), "")

    @patch("scrapers.fetch.download")
    def test_drdo(self, get):
        s = Source("DRDO", "DRDO", "https://drdo.gov.in/drdo/en/offerings/vacancies")
        get.side_effect = [
            (
                s.url,
                b'<li>SSPL Delhi summer internship 2027 Advertisement No 13/2026 Published Date 24/12/2026 Start Date 25/12/2026 End Date 04/01/2027 <a href="/notice">View More</a></li>',
            ),
            (
                "https://drdo.gov.in/notice",
                b"<main>Summer 2027 internship for undergraduate electronics engineering students in Delhi</main>",
            ),
        ]
        notice = next(fetch.official(s))
        self.assertEqual(notice.posted_on, "2026-12-24")
        self.assertEqual(assess(notice, DAY)["deadline"], "2027-01-04")

    @patch("scrapers.fetch.download")
    def test_internshala(self, get):
        s = Source(
            "Internshala",
            INDUSTRY,
            "https://internshala.com/internships/",
            kind="careers",
        )
        data = {
            "@type": "JobPosting",
            "title": "Embedded Systems",
            "datePosted": "2026-12-22",
            "validThrough": "2027-01-02",
            "jobLocation": {"address": {"addressLocality": "Noida"}},
            "hiringOrganization": {"name": "Chip Co"},
        }
        get.side_effect = [
            (s.url, b'<a href="/internship/detail/embedded">Embedded Systems</a>'),
            (
                URL,
                (
                    '<script type="application/ld+json">'
                    + json.dumps({"@graph": [data]})
                    + "</script>"
                ).encode(),
            ),
        ]
        job = assess(next(fetch.careers(s)), DAY)
        self.assertEqual(
            (job["organization"], job["posted_on"], job["deadline"]),
            ("Chip Co", "2026-12-22", "2027-01-02"),
        )

    @patch("scrapers.fetch.download", return_value=(URL, b"<html>Sign in</html>"))
    def test_blocked(self, get):
        rows, meta = fetch.collect(Source("Internshala", INDUSTRY, URL, kind="careers"))
        self.assertFalse(rows)
        self.assertNotEqual(meta["status"], "ok")
