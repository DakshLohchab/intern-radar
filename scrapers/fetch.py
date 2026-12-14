"""Bounded downloads from public boards, official notices and RSS."""

import calendar
import html
import io
import ipaddress
import json
import logging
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

from .rules import INTERN, NCR, Notice, clean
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


def detail(url):
    final, data = download(url)
    if data.startswith(b"%PDF"):
        reader = PdfReader(io.BytesIO(data))
        return clean(" ".join(page.extract_text() or "" for page in reader.pages[:10]))[
            :80000
        ], final
    return visible(soup(data)), final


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
        yield Notice(s, f"{s.org} · {s.program} 2027", urljoin(base, link), body)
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
            yield Notice(s, title[:260], final, context + " " + extra)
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
                    posted_on=posting_day(
                        info.get("datePosted") or info.get("startDate")
                    ),
                )
            except Exception as exc:
                log.warning("%s listing unavailable (%s)", s.org, type(exc).__name__)


def collect(s):
    reader = {
        "aicte": aicte,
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
    for source in sources:
        group = "workday" if source.kind == "workday" else urlsplit(source.url).hostname
        groups.setdefault(group, []).append(source)

    def per_host(group):
        limited = set()
        records = []
        for i, s in enumerate(group):
            host = urlsplit(s.url).hostname
            if host in limited:
                records.append(
                    (
                        [],
                        dict(
                            name=s.org,
                            category=s.category,
                            url=s.url,
                            kind=s.kind,
                            status="Rate limited",
                        ),
                    )
                )
                continue
            if i:
                time.sleep(3 if s.kind == "rss" else 2 if s.kind == "workday" else 1)
            rows, meta = collect(s)
            if meta["status"] == "HTTP 429":
                limited.add(host)
            records.append((rows, meta))
        return records

    with ThreadPoolExecutor(8) as pool:
        for group in pool.map(per_host, groups.values()):
            yield from group
