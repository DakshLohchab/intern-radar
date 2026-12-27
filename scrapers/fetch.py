"""Bounded downloads from public boards, official notices and RSS."""

import calendar
import html
import io
import ipaddress
import json
import logging
import os
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import feedparser
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .rules import DATE, INTERN, NCR, Notice, clean, deadline
from .sources import COMPANIES, INDUSTRY, PSUS, SOURCES

log = logging.getLogger(__name__)
MAX_BYTES = 10 * 1024 * 1024


def download(url, body=None):
    for _ in range(5):
        u = urlsplit(url)
        if (
            u.scheme not in ("https", "http")
            or not u.hostname
            or u.username
            or u.port not in (None, 80, 443)
        ):
            raise ValueError("invalid link")
        if any(
            not ipaddress.ip_address(x[4][0]).is_global
            for x in socket.getaddrinfo(u.hostname, 443)
        ):
            raise ValueError("non-public host")
        with requests.request(
            "POST" if body else "GET",
            url,
            json=body,
            timeout=(5, 14),
            stream=True,
            allow_redirects=False,
            headers={"User-Agent": "InternRadar/1.0 (public internship notices)"},
        ) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers["Location"])
                if r.status_code in (301, 302, 303):
                    body = None
                continue
            r.raise_for_status()
            if r.status_code != 200:
                raise ValueError("no document")
            data = bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise ValueError("document exceeds limit")
            return r.url, bytes(data)
    raise ValueError("redirect loop")


def soup(data):
    return BeautifulSoup(data, "lxml")


def visible(doc):
    for part in doc.select("header,footer,nav,script,style,noscript"):
        part.decompose()
    container = doc.select_one("article,main,[role=main]") or doc
    text = clean(container.get_text(" ", strip=True))
    return (text if len(text) > 90 else clean(doc.get_text(" ", strip=True)))[:80000]


def pdf_text(data):
    reader = PdfReader(io.BytesIO(data))
    return clean(" ".join(page.extract_text() or "" for page in reader.pages[:10]))[
        :80000
    ]


def detail(url):
    final, data = download(url)
    if data.startswith(b"%PDF"):
        return pdf_text(data), final
    doc = soup(data)
    extra = ""
    if urlsplit(final).hostname in ("drdo.gov.in", "www.drdo.gov.in"):
        for link in doc.select("main a[href], article a[href], [role=main] a[href]"):
            pdf = urljoin(final, link["href"])
            if urlsplit(pdf).path.lower().endswith(".pdf") and urlsplit(
                pdf
            ).hostname in ("drdo.gov.in", "www.drdo.gov.in"):
                try:
                    extra = " " + pdf_text(download(pdf)[1])
                except Exception:
                    log.warning("DRDO PDF unavailable")
                break
    return visible(doc) + extra, final


def published(text):
    """Accept only explicit publication labels. Multiple different dates are ambiguous."""
    values = set()
    for match in re.finditer(
        rf"\b(?:published date|publication date|date of (?:publication|issue|advertisement)|"
        rf"advertisement date|posted(?: on)?|published(?: on)?|issued on)\s*[:–-]?\s*({DATE})",
        text,
        re.I,
    ):
        day = deadline("Deadline " + match[1])
        if day:
            values.add(day.isoformat())
    return next(iter(values)) if len(values) == 1 else ""


def structured(doc):
    """Extract JobPosting records, including schema.org @graph containers."""

    def walk(obj):
        if isinstance(obj, list):
            for item in obj:
                yield from walk(item)
        if isinstance(obj, dict):
            if obj.get("@type") == "JobPosting":
                yield obj
            for key in ("@graph", "itemListElement", "item", "mainEntity"):
                if key in obj:
                    yield from walk(obj[key])

    for tag in doc.select('script[type="application/ld+json"]'):
        try:
            yield from walk(json.loads(tag.get_text()))
        except ValueError:
            continue


def listing(s, url, data, fallback):
    doc = soup(data)
    items = list(structured(doc))
    if len(items) > 1:
        return
    if items:
        item = items[0]
        title = clean(item.get("title") or fallback)
        if s.org == "Internshala" and not INTERN.search(title):
            title += " Internship"
        employer = item.get("hiringOrganization") or {}
        locations = item.get("jobLocation") or []
        if isinstance(locations, dict):
            locations = [locations]
        places = []
        for place in locations:
            addr = place.get("address", {})
            if isinstance(addr, dict):
                places.extend(
                    str(addr.get(k) or "") for k in ("addressLocality", "addressRegion")
                )
        text = html_text(item.get("description"))
        end = posting_day(item.get("validThrough"))
        if end:
            text += " Deadline " + end
        return Notice(
            s,
            title,
            url,
            text,
            clean(" ".join(places)),
            employer.get("name", "") if isinstance(employer, dict) else "",
            posted_on=posting_day(item.get("datePosted")),
        )
    body = visible(doc)
    if len(body) < 90 or not INTERN.search(body):
        return
    return Notice(s, fallback, url, body, posted_on=published(body[:1800]))


def careers(s):
    base, data = download(s.url)
    doc = soup(data)
    links = {}
    for a in doc.select("a[href]"):
        url = urljoin(base, a["href"]).split("#")[0].split("?")[0]
        if urlsplit(url).hostname != urlsplit(base).hostname:
            continue
        if s.org == "Internshala":
            if "/internship/detail/" not in url:
                continue
        elif "/job/" not in url or not INTERN.search(clean(a.get_text(" "))):
            continue
        title = clean(a.get_text(" ")) or "Internship"
        if not INTERN.search(title):
            title += " Internship"
        links.setdefault(url, title)
    if not links:
        raise ValueError("no readable listing links")
    count = 0
    for i, (url, title) in enumerate(list(links.items())[:8]):
        if i:
            time.sleep(1)
        try:
            final, page = download(url)
            row = listing(s, final, page, title)
            if row:
                count += 1
                yield row
        except requests.HTTPError as exc:
            if exc.response.status_code in (403, 429):
                raise
        except (ValueError, TypeError, AttributeError, requests.RequestException):
            log.warning("%s detail unreadable", s.org)
    if not count:
        raise ValueError("no readable listing details")


def official(s):
    base, data = download(s.url)
    doc = soup(data)
    body = visible(soup(data))
    if (
        len(body) < 90 and not INTERN.search(body)
    ) or "enable javascript" in body.lower()[:200]:
        raise ValueError("empty or script-only page")
    # Dedicated portals often announce the cycle in the body instead of a linked notice.
    if (
        s.program
        and s.org not in ("NIT Trichy", "NIT Delhi", "NSUT", "IIT Delhi")
        and re.search(
            r"(summer|SRIP|SURE|SPARK|GRISHMA|SURGE).{0,35}2027", body, re.IGNORECASE
        )
        and re.search(r"apply|applications?|registration", body, re.IGNORECASE)
    ):
        link = next(
            (
                a["href"]
                for a in doc.select("a[href]")
                if re.match(
                    r"apply (?:here|now|online)", clean(a.get_text()), re.IGNORECASE
                )
                and not a["href"].startswith(("#", "javascript:"))
            ),
            "",
        )
        yield Notice(
            s,
            f"{s.org} · {s.program} 2027",
            urljoin(base, link),
            body,
            posted_on=published(body),
        )
    visited = set()
    for a in doc.select("a[href]"):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urljoin(base, href)
        label = clean(a.get_text(" ", strip=True) or a.get("title"))
        row = a.find_parent(["tr", "li", "article"]) or a.find_parent(
            class_=re.compile("card|job-item|listing-item")
        )
        context = clean(row.get_text(" ", strip=True)) if row else ""
        if len(context) > 1300:
            context = ""
        title = (
            context
            if context and (len(label) < 12 or not INTERN.search(label))
            else label
        )
        if not INTERN.search(title) or url in visited or url == base:
            continue
        if s.category == "DRDO" and context:
            # The list contains dates and advertisement numbers, not just titles.
            title = re.split(r"Advertisement No|Published Date", title, flags=re.I)[
                0
            ].strip()
        if re.search(r"\b20(?:0\d|1\d|2[0-689])\b", title) and "2027" not in title:
            continue
        if re.search(
            "results?|archive|previous|faqs?|selected|shortlist|mentors?",
            title,
            re.IGNORECASE,
        ):
            continue
        if len(visited) >= 10:
            break
        visited.add(url)
        try:
            extra, final = detail(url)
            text = context + " " + extra
            if s.category == "DRDO":
                text = re.sub(r"End Date", "Deadline", text, flags=re.I)
            yield Notice(s, title[:260], final, text, posted_on=published(text))
        except Exception as exc:
            log.warning("%s detail unavailable (%s)", s.org, type(exc).__name__)
            if context and "2027" in context:
                yield Notice(s, title[:260], url, context)


def html_text(value):
    return clean(soup(html.unescape(value or "")).get_text(" ", strip=True))


def aicte(s):
    base, data = download(s.url)
    doc = soup(data)
    count = 0
    for card in doc.select(
        "article, .internship-card, .internship-item, [data-internship-id], a[href*='/internship/']"
    ):
        a = card if card.name == "a" else card.select_one("a[href]")
        if not a:
            continue
        text = clean(card.get_text(" ", strip=True))
        if not NCR.search(text):
            continue
        title = clean((card.select_one("h2,h3,h4") or a).get_text(" ", strip=True))
        if not INTERN.search(title):
            title = title + " Internship"
        company = card.select_one(".company, .company-name, [data-company]")
        url = urljoin(base, a["href"])
        count += 1
        try:
            extra, url = detail(url)
        except Exception:
            extra = ""
        yield Notice(
            s,
            title,
            url,
            text + " " + extra,
            organization=clean(company.get_text()) if company else "",
            posted_on=posting_day(
                card.get("data-posted-on") or card.get("data-date-posted")
            ),
        )
        if count >= 12:
            break
    if not count and not doc.select(
        "article, .internship-card, .internship-item, [data-internship-id], a[href*='/internship/']"
    ):
        raise ValueError("no server-rendered listings")


def posting_day(value):
    """Convert board timestamps, including Lever milliseconds, to an IST calendar day."""
    if not value:
        return ""
    try:
        zone = ZoneInfo("Asia/Kolkata")
        if isinstance(value, (float, int)):
            dt = datetime.fromtimestamp(value / 1000, zone)
        elif isinstance(value, tuple):
            dt = datetime.fromtimestamp(calendar.timegm(value), zone)
        else:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo:
                dt = dt.astimezone(zone)
        return dt.date().isoformat()
    except (ValueError, TypeError, OSError, OverflowError):
        return ""


def public_post(s, entry, org):
    """Keep recruiting posts and exclude job seekers and retrospective posts."""
    title = clean(re.sub(r"\s*- LinkedIn\s*$", "", entry.title, flags=re.I))
    if re.search(
        r"\b(?:closed|filled|completed|concluded|selected for|secured|joined|I(?: am|[’\x27]m) thrilled to share|"
        r"I(?: am|[’\x27]m) excited to share|I(?: am|[’\x27]m) happy to share|my internship|open to work|looking for an? internship|"
        r"seeking an? internship|seeking opportunities|internship experience|internship journey|"
        r"internship certificate|congratulations|success story|no longer accepting)\b",
        title,
        re.I,
    ):
        return None
    if not re.search(
        r"\b(?:hiring|openings?|vacanc(?:y|ies)|apply|recruiting|applications?|"
        r"looking for (?:an? )?(?:\w+ ){0,4}interns?|interns? (?:at|role|needed|required|wanted)|"
        r"internship (?:opportunit(?:y|ies)|at|program)|send|share your|resume|cv|join our team)\b",
        title,
        re.I,
    ):
        return None
    email = re.search(r"[\w.+-]+@[\w.-]+\.\w+", title)
    resume = re.search(r"\b(?:r[eé]sum[eé]s?|cvs?)\b", title, re.I)
    note = ""
    if resume and (email or re.search(r"\b(?:e-?mail|mail)\b", title, re.I)):
        note = "Email application · Check the original post for the résumé address and subject."
    elif resume:
        note = "Résumé requested · Check the original post for submission instructions."
    # Avoid publishing email addresses or phone numbers from snippets in the public repo.
    title = re.sub(r"[\w.+-]+@[\w.-]+", "[see post]", title)
    title = re.sub(
        r"(?<!\d)(?:\+?91[ -]?)?[6-9](?:[ -]?\d){9}(?!\d)", "[see post]", title
    )
    if not org:
        employer = re.search(
            r"\b(?:intern(?:ship)? at|company\s*:)\s+(.{2,65}?)(?: in | [|•]|,|$)",
            title,
            re.I,
        )
        org = employer[1] if employer else "LinkedIn hiring post"
    return Notice(
        s,
        title,
        entry.link,
        organization=org,
        linkedin=True,
        posted_on=posting_day(entry.get("published_parsed")),
        application_note=note,
    )


def feed(s):
    parsed = feedparser.parse(download(s.url)[1])
    if not parsed.version:
        raise ValueError("invalid feed")
    for e in parsed.entries:
        title = e.get("title", "")
        if not INTERN.search(title) or not e.get("link"):
            continue
        names = PSUS if s.category == "PSU" else COMPANIES
        org = next(
            (
                org
                for org in names
                if re.search(rf"\b{re.escape(org)}\b", title, re.IGNORECASE)
            ),
            "",
        )
        linkedin = e.get("source", {}).get("title", "").lower() == "linkedin"
        if s.org == "LinkedIn" and not linkedin:
            continue
        if linkedin and s.category == INDUSTRY:
            post = public_post(s, e, org)
            if post:
                yield post
            continue
        if s.category == "IIT/NIT/NSUT":
            org = next(
                (
                    school.org
                    for school in SOURCES
                    if school.program
                    and re.search(rf"\b{re.escape(school.org)}\b", title, re.I)
                ),
                "",
            )
            if not org:
                continue
        if not org and s.org == "PSU":
            continue
        yield Notice(
            s,
            title,
            e.link,
            html_text(e.get("summary", "")),
            posted_on=posting_day(e.get("published_parsed")),
            organization=org
            or (s.org if s.org in ("DRDO", "AICTE") else "")
            or e.get("job_company", "")
            or e.get("source", {}).get("title", ""),
        )


def board(s):
    raw = json.loads(download(s.url)[1])
    if s.kind == "greenhouse":
        for item in raw["jobs"]:
            if INTERN.search(item["title"]):
                yield Notice(
                    s,
                    item["title"],
                    item["absolute_url"],
                    html_text(item.get("content")),
                    item["location"]["name"],
                    posted_on=posting_day(item.get("first_published")),
                )
    else:
        for item in raw:
            if INTERN.search(item["text"]):
                yield Notice(
                    s,
                    item["text"],
                    item["hostedUrl"],
                    item.get("descriptionPlain", ""),
                    item["categories"].get("location", ""),
                    posted_on=posting_day(item.get("createdAt")),
                )


def local_facets(groups):
    for group in groups:
        children = group.get("values", [])
        ids = [
            c["id"]
            for c in children
            if c.get("id") and NCR.search(c.get("descriptor", ""))
        ]
        if ids:
            return {group["facetParameter"]: ids}
        nested = local_facets(children)
        if nested:
            return nested
    return {}


def workday(s):
    root = s.url.rsplit("/", 1)[0]
    public = s.url.split("/wday/")[0] + "/" + root.split("/")[-1]
    query = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": "intern"}
    page = json.loads(download(s.url, query)[1])
    facets = local_facets(page.get("facets", []))
    if facets:
        query["appliedFacets"] = facets
        page = json.loads(download(s.url, query)[1])
    total = page.get("total", 0)
    for offset in range(0, min(100, total), 20):
        if offset:
            page = json.loads(download(s.url, {**query, "offset": offset})[1])
        for item in page["jobPostings"]:
            path, name = item["externalPath"], item["title"]
            loc = item.get("locationsText", "")
            if (
                not path.startswith("/job/")
                or not INTERN.search(name)
                or not (facets or NCR.search(loc + " " + path))
            ):
                continue
            try:
                info = json.loads(download(root + path)[1])["jobPostingInfo"]
                locations = [
                    info.get("location") or loc,
                    *(info.get("additionalLocations") or []),
                ]
                text = html_text(info.get("jobDescription"))
                if info.get("endDate"):
                    text += " Deadline " + info["endDate"]
                yield Notice(
                    s,
                    name,
                    info.get("externalUrl") or public + path,
                    text,
                    " ".join(locations),
                    posted_on=posting_day(info.get("datePosted")),
                )
            except Exception as exc:
                log.warning("%s listing unavailable (%s)", s.org, type(exc).__name__)


def web_search(s):
    """Optional public web index. Never use snippets or indexing time as evidence."""
    response = requests.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": s.program, "country": "IN", "freshness": "pw", "count": 10},
        headers={"X-Subscription-Token": os.environ["BRAVE_SEARCH_API_KEY"]},
        timeout=(5, 12),
        allow_redirects=False,
    )
    response.raise_for_status()
    results = response.json().get("web", {}).get("results", [])
    attempted = set()
    readable = 0
    for item in results:
        url = item.get("url", "")
        host = urlsplit(url).hostname
        if not host or host in attempted or not url.startswith("https://"):
            continue
        if len(attempted) >= 4:
            break
        attempted.add(host)
        try:
            final, data = download(url)
            if data.startswith(b"%PDF"):
                if not host.endswith((".gov.in", ".nic.in")):
                    continue
                body = pdf_text(data)
                notice = Notice(
                    s,
                    clean(item.get("title")),
                    final,
                    body,
                    organization=host,
                    posted_on=published(body),
                )
            else:
                doc = soup(data)
                if not list(structured(doc)):
                    continue
                notice = listing(s, final, data, clean(item.get("title")))
            if notice:
                readable += 1
                yield notice
        except Exception as exc:
            log.warning("Web listing skipped (%s)", type(exc).__name__)
    if attempted and not readable:
        raise ValueError("no verifiable detail pages")


def collect(s):
    reader = {
        "aicte": aicte,
        "careers": careers,
        "web": web_search,
        "workday": workday,
        "greenhouse": board,
        "lever": board,
        "rss": feed,
    }.get(s.kind, official)
    meta = dict(
        name=s.org,
        url=s.url,
        category=s.category,
        kind=s.kind,
        program=s.program,
        city=s.city,
    )
    rows = []
    try:
        rows.extend(reader(s))
        meta["status"] = "ok"
    except Exception as exc:
        status = (
            f"HTTP {exc.response.status_code}"
            if isinstance(exc, requests.HTTPError)
            else type(exc).__name__
        )
        meta["status"] = status
        log.warning("%s (%s) unavailable: %s", s.org, s.kind, status)
    return rows, meta


def collect_all(sources=SOURCES):
    # Space out shared Workday infrastructure even when tenants have different hosts.
    groups = {}
    # Change tenant priority on each two-hour slot so one employer cannot
    # always consume a shared rate limit before the others get checked.
    for source in sources:
        group = "workday" if source.kind == "workday" else urlsplit(source.url).hostname
        groups.setdefault(group, []).append(source)

    if "workday" in groups:
        tenants = groups["workday"]
        start = int(time.time() // 7200) % len(tenants)
        groups["workday"] = tenants[start:] + tenants[:start]

    def per_host(group):
        started = time.monotonic()
        limited = set()
        records = []
        for i, s in enumerate(group):
            host = urlsplit(s.url).hostname
            exhausted = time.monotonic() - started > 480
            if host in limited or exhausted:
                records.append(
                    (
                        [],
                        dict(
                            name=s.org,
                            category=s.category,
                            url=s.url,
                            kind=s.kind,
                            status=(
                                "Time budget"
                                if exhausted
                                else "Skipped after HTTP block"
                            ),
                        ),
                    )
                )
                continue
            if i:
                time.sleep(3 if s.kind == "rss" else 6 if s.kind == "workday" else 1)
            rows, meta = collect(s)
            if meta["status"] in ("HTTP 429", "HTTP 403"):
                limited.add(host)
            records.append((rows, meta))
        return records

    with ThreadPoolExecutor(8) as pool:
        for group in pool.map(per_host, groups.values()):
            yield from group
