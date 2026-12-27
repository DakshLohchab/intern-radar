import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import requests

import notifier
import scraper
from scrapers import fetch
from scrapers.rules import Notice, assess, deadline, identity
from scrapers.sources import ACADEMIC, INDUSTRY, Source
from scrapers.verify import summarize

TODAY = date(2027, 1, 15)
NOW = datetime(2027, 1, 15, tzinfo=UTC)
URL = "https://example.org/notice"
ORG = Source("Chip Co", INDUSTRY, URL, kind="workday")
TITLE = "FPGA Intern – Summer 2027"


def role(title=TITLE, text="Apply by 1 April 2027", location="Noida"):
    return Notice(ORG, title, URL, text, location, posted_on=TODAY.isoformat())


def campus(terms, city="Kanpur"):
    return Notice(
        Source("College", ACADEMIC, URL, city),
        "Summer research internship 2027",
        URL,
        terms,
    )


class Rules(TestCase):
    def test_identity(self):
        self.assertEqual(
            identity("https://EXAMPLE.ORG/x/?b=2&a=1&utm_medium=p#ref", "A  JOB"),
            identity("https://example.org/x?a=1&b=2", "a job"),
        )
        self.assertNotEqual(identity(URL, "FPGA"), identity(URL, "UVM"))

    def test_dates(self):
        for value in (
            "15/02/2027",
            "15.02.2027",
            "2027-02-15",
            "February 15, 2027",
            "15th Feb 2027",
        ):
            self.assertEqual(
                deadline("Last date to apply: " + value), date(2027, 2, 15)
            )
        self.assertIsNone(assess(role(text="Deadline 4 Jan 2027"), TODAY))
        self.assertIsNone(assess(role(), date(2027, 8, 1)))
        self.assertIsNone(assess(role(text="Applications are closed"), TODAY))

    def test_intake(self):
        self.assertIsNone(assess(role("Electrical Intern Summer 2026"), TODAY))
        for title in [
            "Power Systems Intern Spring 2027",
            "FPGA Intern 2027",
            "Firmware Intern",
        ]:
            self.assertTrue(assess(role(title), TODAY)["needs_dates"])
        self.assertTrue(
            assess(role("FPGA intern", "Apply by 1 May 2027"), TODAY)["needs_dates"]
        )
        self.assertFalse(
            assess(role("Firmware intern", "May–July 2027"), TODAY)["needs_dates"]
        )

    def test_non_industry_window_unchanged(self):
        for category in ("DRDO", "PSU", ACADEMIC):
            s = Source("Institute", category, URL, "Delhi")
            for title, text in [
                ("RTL Internship", "No fees"),
                ("RTL Internship Summer 2027", "No fees. Duration: 6 months"),
            ]:
                self.assertIsNone(assess(Notice(s, title, URL, text), TODAY))

    def test_flexible_still_requires_location_fit_and_opening(self):
        for n in [
            role("FPGA Intern", location="Pune"),
            role("Accounting Intern"),
            role("FPGA Intern", "Deadline 01/01/2027"),
            role("FPGA Intern", "Applications closed"),
            role("RTL Intern", "Fee: INR 800"),
        ]:
            self.assertIsNone(assess(n, TODAY))

    def test_ncr(self):
        self.assertEqual(
            assess(role(location="Gurgaon"), TODAY)["location"], "Gurugram"
        )
        self.assertIsNone(assess(role(text="Delhi office", location="Pune"), TODAY))
        self.assertIsNone(assess(role(title="Marketing Intern Summer 2027"), TODAY))
        self.assertIsNone(assess(role(text="Final year students only"), TODAY))
        self.assertIsNone(assess(role("FPGA Engineer Summer 2027"), TODAY))

    def test_lab(self):
        j = assess(
            Notice(
                Source("DRDO", "DRDO", URL),
                "SSPL Summer 2027 Internship",
                URL,
                "Verilog and firmware",
            ),
            TODAY,
        )
        self.assertEqual(j["location"], "Delhi")
        self.assertEqual(j["domain_tags"], ["VLSI/RTL", "Embedded"])

    def test_strict_fee(self):
        self.assertTrue(assess(campus("No internship fee", "Delhi"), TODAY))
        for term in [
            "Hostel fee: nil",
            "Free hostel",
            "No tuition fee. Application fee: ₹500. Free hostel",
            "No registration fee. Free hostel",
            "No fees. Hostel not available. Stipend ₹3000.",
            "No fees. Free hostel subject to availability",
            "Internship fee Rs 1500. Free hostel",
            "No fees. No free hostel",
            "No fee. Stipend does not cover hostel.",
        ]:
            self.assertIsNone(assess(campus(term), TODAY), term)

    def test_funding(self):
        for stay in [
            "Free hostel provided.",
            "Accommodation is free.",
            "Stipend covers housing.",
        ]:
            j = assess(campus("No tuition fees. Stipend ₹12000. " + stay), TODAY)
            self.assertTrue(j["zero_hostel_campus"])
            self.assertIn("12000", j["terms"]["stipend"])

    def test_malicious_link(self):
        n = role()
        n.url = "javascript:alert(1)"
        self.assertIsNone(assess(n, TODAY))


class Readers(TestCase):
    @patch("scrapers.fetch.download")
    def test_boards(self, get):
        for kind, obj in [
            (
                "greenhouse",
                {
                    "jobs": [
                        dict(title=TITLE, location={"name": "Delhi"}, absolute_url=URL)
                    ]
                },
            ),
            (
                "lever",
                [dict(text=TITLE, hostedUrl=URL, categories={"location": "Noida"})],
            ),
        ]:
            get.return_value = URL, json.dumps(obj).encode()
            self.assertTrue(
                assess(
                    next(fetch.board(Source("Test", INDUSTRY, URL, kind=kind))), TODAY
                )
            )

    @patch("scrapers.fetch.download")
    def test_workday(self, get):
        get.side_effect = [
            (URL, json.dumps(d).encode())
            for d in [
                dict(
                    facets=[
                        dict(
                            facetParameter="locations",
                            values=[dict(descriptor="Noida", id="local")],
                        )
                    ]
                ),
                dict(
                    total=1,
                    jobPostings=[
                        dict(
                            title=TITLE,
                            externalPath="/job/Test",
                            locationsText="2 locations",
                        )
                    ],
                ),
                dict(
                    jobPostingInfo=dict(
                        location="Bangalore",
                        additionalLocations=["Noida"],
                        jobDescription="<p>Hardware</p>",
                    )
                ),
            ]
        ]
        listing = next(fetch.workday(ORG))
        self.assertEqual(assess(listing, TODAY)["location"], "Noida")

    @patch("scrapers.fetch.download")
    def test_feeds(self, get):
        get.return_value = (
            URL,
            b'<rss version="2.0"><channel><item><title>NXP RTL Intern Summer 2027 in Noida</title><link>https://example.org/job</link></item></channel></rss>',
        )
        self.assertEqual(next(fetch.feed(ORG)).organization, "NXP")

    @patch("scrapers.fetch.detail", return_value=("Electrical. No fee.", URL))
    @patch("scrapers.fetch.download")
    def test_html(self, get, _):
        get.return_value = (
            URL,
            b"<html><p>"
            + b"News " * 30
            + b'</p><tr><td>Summer internship 2027</td><td><a href="/notice.pdf">View</a></td></tr></html>',
        )
        s = Source("College", ACADEMIC, URL, "Delhi")
        self.assertIsNotNone(assess(next(fetch.official(s)), TODAY))

    @patch("scrapers.fetch.download", side_effect=requests.Timeout)
    def test_fault_isolation(self, _):
        results = list(
            fetch.collect_all([ORG, Source("Other", INDUSTRY, "https://example.com")])
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0][1]["status"], "Timeout")


class State(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(scraper, "DATA", Path(folder.name)))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(scraper, "current_day", return_value=TODAY))
        self.meta = dict(name="Test", url=URL, status="ok")

    def test_persistence(self):
        matches = scraper.scan(
            [([role(), role(), role("FPGA intern 2027")], self.meta)], NOW
        )
        self.assertEqual(len(matches), 2)
        self.assertEqual(len(scraper.read("jobs.json", {})["review"]), 0)
        self.assertEqual(scraper.reserve(matches), [])
        os.environ.update(TELEGRAM_BOT_TOKEN="dummy", TELEGRAM_CHAT_ID="dummy")
        ids = scraper.reserve(matches)
        self.assertEqual(len(ids), 2)
        with (
            patch("notifier.send", return_value="accepted") as send,
            patch("scraper.time.sleep"),
        ):
            scraper.deliver(ids)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(
                sum(call.args[0]["needs_dates"] for call in send.call_args_list), 1
            )
        self.assertEqual(scraper.reserve(matches), [])
        self.assertEqual(
            scraper.scan(
                [([], dict(self.meta, status="Timeout"))], NOW + timedelta(days=1)
            )[0]["stale"],
            True,
        )
        self.assertEqual(
            scraper.scan(
                [([], dict(self.meta, status="Timeout"))], NOW + timedelta(days=4)
            ),
            [],
        )

    def test_recency_and_first_seen(self):
        old = role("FPGA intern")
        old.posted_on = "2026-12-03"
        fresh = role("RTL intern")
        fresh.posted_on = "2027-01-15"
        unknown = role("Embedded systems intern")
        unknown.posted_on = ""
        matches = scraper.scan([([old, unknown, fresh], self.meta)], NOW)
        self.assertEqual(
            [job["title"] for job in matches], [fresh.title, unknown.title, old.title]
        )
        self.assertIn("Posted · 2027-01-15", notifier.message(matches[0]))
        self.assertIn("Found · 2027-01-15", notifier.message(matches[1]))
        self.assertEqual(
            scraper.scan([([unknown], self.meta)], NOW + timedelta(days=1))[0][
                "sort_date"
            ],
            "2027-01-15",
        )

    def test_previous_review_lead_becomes_alert(self):
        job = role("Technical Internship 2027", "ASIC design")
        prior = assess(job, TODAY)
        prior.update(first_seen=NOW.isoformat(), last_seen=NOW.isoformat())
        scraper.save("jobs.json", {"jobs": [], "review": [prior]})
        os.environ.update(TELEGRAM_BOT_TOKEN="dummy", TELEGRAM_CHAT_ID="dummy")
        result = scraper.scan([([job], self.meta)], NOW + timedelta(hours=2))
        self.assertEqual(result[0]["first_seen"], NOW.isoformat())
        self.assertEqual(scraper.reserve(result), [prior["id"]])
        self.assertEqual(scraper.reserve(result), [])

    def test_delivery_failure(self):
        matches = scraper.scan([([role()], self.meta)], NOW)
        os.environ.update(TELEGRAM_BOT_TOKEN="dummy", TELEGRAM_CHAT_ID="dummy")
        for outcome in ("rejected", "unknown"):
            ids = scraper.reserve(matches)
            self.assertEqual(len(ids), 1)
            with (
                patch("notifier.send", return_value=outcome),
                self.assertRaises(SystemExit),
            ):
                scraper.deliver(ids)
        self.assertEqual(scraper.reserve(matches), [])

    @patch("requests.post")
    def test_telegram(self, post):
        job = assess(role(title="RTL & FPGA <Intern> Summer 2027"), TODAY)
        os.environ.update(TELEGRAM_BOT_TOKEN="dummy", TELEGRAM_CHAT_ID="dummy")
        post.return_value = Mock(status_code=200)
        post.return_value.json.return_value = {"ok": True}
        self.assertEqual(notifier.send(job), "accepted")
        self.assertIn(
            "&amp; FPGA &lt;Intern&gt;", post.call_args.kwargs["json"]["text"]
        )
        post.side_effect = requests.Timeout()
        self.assertEqual(notifier.send(job), "unknown")

    @patch("requests.post")
    def test_model_fallback(self, post):
        self.assertEqual(summarize(role()), "")
        post.assert_not_called()
        os.environ["GEMINI_API_KEY"] = "dummy"
        post.side_effect = requests.Timeout()
        self.assertEqual(summarize(role()), "")


class AdditionalChecks(TestCase):
    def test_long_placement(self):
        for term in ["6 months", "four months", "3–6 months", "12-month"]:
            job = assess(role(text="Duration: " + term), TODAY)
            self.assertEqual(job["duration"], term)
            self.assertIn("Schedule to verify", notifier.message(job))
        self.assertNotIn(
            "Schedule to verify",
            notifier.message(assess(role(text="Duration: 3 months"), TODAY)),
        )

    def test_post_dates(self):
        self.assertEqual(fetch.posting_day("2027-01-14T22:00:00Z"), "2027-01-15")
        self.assertEqual(fetch.posting_day(int(NOW.timestamp() * 1000)), "2027-01-15")
        self.assertEqual(fetch.posting_day("unknown"), "")

    @patch("scrapers.fetch.download")
    def test_public_posts(self, get):
        titles = [
            "Hiring RTL Intern at Chip Co in Noida. Email your CV to hr@example.org",
            "Completed my summer internship at Chip Co in Noida",
            "I am looking for an internship in Noida. My resume for FPGA design",
            "Closed: Hiring FPGA interns in Delhi",
        ]
        items = "".join(
            f"<item><title>{title} - LinkedIn</title><link>https://example.org/{i}</link>"
            '<source url="https://www.linkedin.com">LinkedIn</source><pubDate>Thu, 14 Jan 2027 12:30:00 GMT</pubDate></item>'
            for i, title in enumerate(titles)
        )
        get.return_value = (
            URL,
            f'<rss version="2.0"><channel>{items}</channel></rss>'.encode(),
        )
        rows = list(fetch.feed(Source("LinkedIn", INDUSTRY, URL, kind="rss")))
        self.assertEqual(len(rows), 1)
        job = assess(rows[0], TODAY)
        self.assertEqual(job["organization"], "Chip Co")
        self.assertNotIn("hr@example.org", json.dumps(job))
        self.assertIn("Email application", notifier.message(job))
        self.assertIn("Open LinkedIn post", notifier.message(job))
        self.assertIsNone(assess(rows[0], TODAY + timedelta(days=32)))

    @patch("scrapers.fetch.download")
    def test_pdf(self, get):
        import io
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=600, height=800)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(
            b"BT /F1 12 Tf 12 700 Td (Summer 2027 RTL internship. No fees.) Tj ET"
        )
        page[NameObject("/Contents")] = stream
        buf = io.BytesIO()
        writer.write(buf)
        get.return_value = URL, buf.getvalue()
        self.assertIn("Summer 2027 RTL internship", fetch.detail(URL)[0])

    @patch("scrapers.fetch.detail", return_value=("Summer 2027", URL))
    @patch("scrapers.fetch.download")
    def test_aicte(self, get, _):
        get.return_value = (
            URL,
            b'<article><h3>Embedded firmware</h3><span class="company">Chip Co</span>Delhi<a href="/job">View</a></article>',
        )
        item = assess(
            next(fetch.aicte(Source("AICTE", INDUSTRY, URL, kind="aicte"))), TODAY
        )
        self.assertEqual(item["organization"], "Chip Co")
        self.assertEqual(item["domain_tags"], ["Embedded"])
