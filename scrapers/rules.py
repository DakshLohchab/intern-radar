"""Conservative eligibility and cost checks. Never infer funding from a stipend alone."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .sources import ACADEMIC, INDUSTRY, LABS, Source

END = date(2027, 7, 31)
INTERN = re.compile(
    r"\b(?:intern(?:s|ships?)?|summer (?:research |industrial |student )?(?:trainings?|fellowships?|programm?es?|projects?)|SRF|SFP|SURGE|SPARK|SRIP|GRISHMA|SURE 2027)\b",
    re.IGNORECASE,
)
NCR = re.compile(r"\b(?:New Delhi|Delhi|Noida|Gurugram|Gurgaon|NCR)\b", re.IGNORECASE)
DOMAINS = {
    "VLSI/RTL": r"vlsi|rtl|verilog|system\s?verilog|uvm|asic|fpga|dft|soc design|semiconductor|design verification|physical design|digital design|ic design|chip design",
    "Embedded": r"embedded|firmware|hardware|microcontrollers?|rtos|pcb|iot|motor control",
    "Power/EE": r"power (?:systems?|electronics|engineering|grid|distribution|conversion)|controls? systems?|electrical|electronics|electric vehicles?|substations?|eee|ee|ece|smart grid|renewable energy",
}
FREE_FEES = r"\b(?:no|zero|without(?: any)?) (?:(?:internship|program(?:me)?|tuition|course|training|participation|academic|or|and) ){0,4}fees?\b|\bfees?\s*[:=-]?\s*(?:nil|none|zero|waived|₹?0\b)|\bfee[- ]free\b|internship (?:is )?free of (?:cost|charge)"
FREE_STAY = r"(?:free|complimentary|fully funded) (?:hostel |campus )?(?:housing|accommodation|lodging|hostel)|(?:housing|hostel|accommodation|lodging) (?:is |will be |provided ){0,3}free\b|(?:hostel|accommodation) (?:fees?|charges?)\s*:?\s*(?:nil|waived|zero|₹?0\b)|stipend (?:that |will |to )?covers? (?:all |the |full )?(?:stay|housing|hostel|accommodation|lodging|living expenses)"
PAID = r"\b(?:fees?|charges?)\s*(?:of |is |are |[:=–-]\s*){0,3}(?:rs\.?|inr|₹)?\s*[1-9]\d*|(?:₹|rs\.?|inr)\s*[1-9][\d,]* (?:\w+ ){0,2}fees?|fees? (?:is |are )?(?:required|payable|mandatory|applicable)|(?:must|shall|have to) pay (?:a |the )?(?:\w+ ){0,2}fees?"
CLOSED = r"(?:applications?|registrations?|submissions?|positions?) (?:are |have |is |now |been |already )*(?:closed|ended|filled|expired)|deadline (?:has )?passed|will open soon|no longer accepting|shortlisted candidates|list of selected|interview results"
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
DATE = rf"\b(?:\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|\d{{1,2}}(?:st|nd|rd|th)?[ .-]+{MONTH}[ ,.-]+\d{{4}}|{MONTH} \d{{1,2}}(?:st|nd|rd|th)?[ ,]+\d{{4}})\b"


@dataclass
class Notice:
    source: Source
    title: str
    url: str
    text: str = ""
    location: str = ""
    organization: str = ""
    posted_on: str = ""
    linkedin: bool = False
    application_note: str = ""


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value or "").split())


def identity(url, title):
    u = urlsplit(url)
    args = sorted(
        (k, v)
        for k, v in parse_qsl(u.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
        and k.lower() not in {"fbclid", "gclid", "ref_src"}
    )
    canonical = urlunsplit(
        (
            "https",
            u.netloc.lower().removesuffix(":443"),
            u.path.rstrip("/"),
            urlencode(args),
            "",
        )
    )
    return hashlib.sha256(
        f"{canonical}\n{clean(title).casefold()}".encode()
    ).hexdigest()


def deadline(text):
    found = None
    for match in re.finditer(
        rf"(?:deadline|last date|apply (?:by|before)|closing date|closes on|extended (?:to|till|until))[^.;]{{0,64}}?({DATE})",
        text,
        re.IGNORECASE,
    ):
        raw = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", match[1], flags=re.IGNORECASE)
        raw = re.sub(r"[, /.-]+", " ", raw)
        for fmt in (
            "%d %m %Y",
            "%Y %m %d",
            "%d %b %Y",
            "%d %B %Y",
            "%B %d %Y",
            "%b %d %Y",
        ):
            try:
                found = datetime.strptime(raw, fmt).date()
                break
            except ValueError:
                continue
    return found


def evidence(text, pattern):
    snippets = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        start = max(text.rfind(". ", 0, match.start()) + 2, match.start() - 55, 0)
        if start == 1:
            start = 0
        end = text.find(". ", match.end())
        excerpt = text[
            start : min(end + 1 if end >= 0 else len(text), match.end() + 120)
        ]
        if excerpt not in snippets:
            snippets.append(excerpt)
        if len(snippets) == 3:
            break
    return " … ".join(snippets)


def assess(n: Notice, today: date):
    s = n.source
    title = clean(n.title)
    text = clean(title + ". " + n.text)
    if today > END or not INTERN.search(text) or not title:
        return None
    if urlsplit(n.url).scheme not in {"http", "https"} or not urlsplit(n.url).hostname:
        return None
    if re.search(CLOSED, text, re.IGNORECASE) or re.search(
        r"\b(?:mentors? for|faculty|winter only|ph\.?d\.? only|postgraduates? only|final[- ]year (?:students? )?only|only (?:for )?final[- ]year|graduates only)\b",
        title,
        re.IGNORECASE,
    ):
        return None
    if re.search(
        r"\b(?:only (?:for )?(?:final[- ]year|postgraduate|ph\.?d)|(?:final[- ]year students?|postgraduates?|ph\.?d) only)\b",
        text,
        re.IGNORECASE,
    ):
        return None
    # A graduation year, copyright or application deadline alone is not a summer intake.
    intake = re.sub(
        rf"(?:deadline|last date|apply (?:by|before)|closing date|closes on|extended (?:to|till|until))[^.;]{{0,64}}?{DATE}",
        "",
        text,
        flags=re.IGNORECASE,
    )
    window = re.search(
        r"\bsummer\b[^.;]{0,40}?\b2027\b|\b2027\b[^.;]{0,30}?\bsummer\b"
        r"|\b(?:may|june?|july?)\s*(?:\d{1,2}(?:st|nd|rd|th)?)?[, –—/-]*(?:(?:to\s*)?(?:\d{1,2}\s*)?(?:june?|july?)\s*\d{0,2}[, ]+)?2027\b"
        r"|\b2027[-/]0[567][-/]\d\d\b",
        intake,
        re.IGNORECASE,
    )
    industry = s.category == INDUSTRY
    if not industry and not window:
        return None
    if s.category == INDUSTRY and not re.search(
        r"\bintern(?:s|ships?)?\b", title, re.IGNORECASE
    ):
        return None
    other_year = re.search(r"\b20(?:1\d|2[0-689])\b", title)
    other_season = re.search(r"\b(?:winter|autumn|spring|fall)\b", title, re.IGNORECASE)
    if (other_year or (other_season and not industry)) and not re.search(
        r"summer.{0,25}2027|2027.{0,25}summer", title, re.IGNORECASE
    ):
        return None
    if not industry and re.search(
        r"\b(?:[4-9]|1[0-2]|four|five|six|nine|twelve)[- ]months? (?:long )?(?:paid )?internship|\b(?:internship )?duration\s*[:=-]?\s*(?:[4-9]|1[0-2]|four|five|six|nine|twelve)[- ]months?\b",
        text,
        re.I,
    ):
        return None
    # Flag longer terms without assuming the employer will negotiate them.
    duration = None
    if industry:
        duration = re.search(
            r"\b(?:\d{1,2}\s*(?:to|[-–—])\s*)?(?P<months>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
            r"\+?[ -]+(?:months?|mos?)\b(?! (?:ago|of experience|experience))",
            text,
            re.IGNORECASE,
        )
    longer_term = bool(
        duration
        and duration["months"].lower() not in {"1", "2", "3", "one", "two", "three"}
    )
    due = deadline(text)
    if (
        n.linkedin
        and n.posted_on
        and (today - date.fromisoformat(n.posted_on)).days > 30
    ):
        return None
    if due and (due < today or due > END):
        return None
    academic = s.category == ACADEMIC
    tags = [
        name
        for name, pattern in DOMAINS.items()
        if re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE)
    ]
    if not tags and (
        not academic
        or re.search(
            r"\b(?:department of|only for|medical|chemistry|biology|computer science|mechanical|civil)\b",
            title,
            re.IGNORECASE,
        )
    ):
        return None
    lab = (
        next((lab for lab in LABS if re.search(rf"\b{lab}\b", text)), None)
        if s.category == "DRDO"
        else None
    )
    area = n.location or s.city or text
    if not n.location and not s.city:
        explicit = re.search(
            r"\b(?:job location|location|place of work|place of internship)\s*[:-]\s*([^.;|]{1,55})",
            text,
            re.IGNORECASE,
        )
        if explicit:
            area = explicit[1]
    cities = list(
        dict.fromkeys(
            {"new delhi": "Delhi", "gurgaon": "Gurugram", "ncr": "NCR"}.get(
                m[0].lower(), m[0].title()
            )
            for m in NCR.finditer(area)
        )
    )
    # "Noida, Delhi NCR" identifies one office within the metro area.
    if industry and re.search(
        r"\b(?:Noida|Gurugram|Gurgaon)[, /-]+(?:Delhi[ -])?NCR\b", area, re.I
    ):
        cities = [c for c in cities if c not in ("Delhi", "NCR")]
    if lab and not cities and not n.location and area == text:
        cities = ["Delhi"]
    local = any(c in ("Delhi", "Noida", "Gurugram") for c in cities)
    if s.category == INDUSTRY and not cities:
        return None
    terms = {
        key: evidence(text, p)
        for key, p in {
            "fees": r"\b(?:fees?|tuition|charges?|free of cost)\b",
            "hostel": r"\b(?:hostels?|housing|accommodation|lodging|stay|boarding)\b",
            "stipend": r"\b(?:stipends?|fellowship amount|remuneration|honorarium|unpaid)\b",
        }.items()
    }
    fee_text = re.sub(
        r"\b(?:hostel|accommodation|application|registration|processing|mess) fees?\b",
        "other cost",
        text,
        flags=re.IGNORECASE,
    )
    paid = re.search(
        PAID, re.sub(FREE_FEES, "", text, flags=re.IGNORECASE), re.IGNORECASE
    ) or re.search(
        r"\b(?:non[- ]refundable|nominal|mandatory|compulsory) (?:\w+ ){0,2}fees?\b",
        text,
        re.IGNORECASE,
    )
    free = re.search(FREE_FEES, fee_text, re.IGNORECASE) and not re.search(
        r"\b(?:no free|may be waived|not fee[- ]free)\b", text, re.IGNORECASE
    )
    funded = re.search(FREE_STAY, text, re.IGNORECASE) and not re.search(
        r"(?:no|without|not) (?:free |complimentary )?(?:hostel|housing|lodging|accommodation)|(?:hostel|accommodation) (?:is )?(?:not|unavailable|chargeable)|subject to availability|own expense|not free|stipend (?:does not|may not)",
        text,
        re.IGNORECASE,
    )
    if not academic and not INTERN.search(title):
        return None
    if s.category == INDUSTRY and re.search(
        r"\b(?:marketing|sales|human resources|hr)\b", title, re.IGNORECASE
    ):
        return None
    if paid or (not local and not funded and s.category != INDUSTRY):
        return None
    if academic and not free:
        return None
    campus = bool(academic and not local and funded and free)
    status = (
        "Delhi NCR commute"
        if local
        else "Stay covered"
        if funded
        else "Verify NCR commute"
    )
    if free:
        status += " · No fee"
    if terms["stipend"]:
        status += " · Check stipend"
    score = min(
        100,
        35
        + 12 * min(len(tags), 2)
        + 22 * local
        + 14 * campus
        + 12 * bool(free)
        + 5 * bool(lab)
        + 5 * bool(due),
    )
    return dict(
        id=identity(n.url, title),
        organization=n.organization or (f"DRDO · {lab}" if lab else s.org),
        title=title[:260],
        category=s.category,
        location=", ".join(cities) or n.location or s.city or "See notice",
        listed_locations=clean(n.location),
        domain_tags=tags,
        match_score=score,
        cost_hostel_status=status,
        zero_hostel_campus=campus,
        deadline=due.isoformat() if due else None,
        apply_url=n.url,
        terms=terms,
        eligibility=evidence(
            text,
            r"\b(?:eligibility|bachelor|third year|3rd year|B\.?\s?Tech|undergraduates?)\b",
        ),
        source=s.url,
        posted_on=n.posted_on
        if n.posted_on and n.posted_on <= today.isoformat()
        else None,
        linkedin=n.linkedin,
        application_note=n.application_note,
        needs_dates=not window or longer_term,
        duration=duration[0] if duration else "",
    )
