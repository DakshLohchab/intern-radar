"""Public endpoints and stable program links. No logins or private job feeds."""

from dataclasses import dataclass
from urllib.parse import urlencode

ACADEMIC, INDUSTRY = "IIT/NIT/NSUT", "MNC/Startup"


@dataclass(frozen=True)
class Source:
    org: str
    category: str
    url: str
    city: str = ""
    kind: str = "html"
    program: str = ""


SOURCES = [
    Source("DRDO", "DRDO", "https://www.drdo.gov.in/drdo/whats-new"),
    Source("DRDO", "DRDO", "https://www.drdo.gov.in/drdo/careers"),
    Source("DRDO", "DRDO", "https://www.drdo.gov.in/drdo/offerings/vacancies"),
    Source("RAC", "DRDO", "https://rac.gov.in/"),
]
for org, url in [
    ("NTPC", "https://careers.ntpc.co.in/recruitment/"),
    ("POWERGRID", "https://www.powergrid.in/job-opportunities"),
    ("BHEL", "https://careers.bhel.in/"),
    ("IOCL", "https://iocl.com/latest-job-opening"),
    ("ONGC", "https://ongcindia.com/web/eng/career/recruitment-notice"),
    ("GAIL", "https://www.gailonline.com/CRCurrentOpenings.html"),
    ("Grid-India", "https://grid-india.in/careers/"),
    ("DMRC", "https://delhimetrorail.com/pages/en/career"),
    ("EIL", "https://recruitment.eil.co.in/"),
    ("NPCIL", "https://www.npcilcareers.co.in/"),
]:
    SOURCES.append(Source(org, "PSU", url))

for org, program, city, url in [
    ("IIT Delhi", "Summer Research Fellowship", "Delhi", "https://home.iitd.ac.in/"),
    ("NSUT", "Summer Internship", "Delhi", "https://www.nsut.ac.in/en"),
    ("NIT Delhi", "Summer Internship", "Delhi", "https://nitdelhi.ac.in/"),
    (
        "IIIT Delhi",
        "Summer Internship",
        "Delhi",
        "https://www.iiitd.ac.in/placement/summer-internships",
    ),
    ("IIT Kanpur", "SURGE", "Kanpur", "https://surge.iitk.ac.in/"),
    ("IIT Madras", "Summer Fellowship Programme", "Chennai", "https://ssp.iitm.ac.in/"),
    ("IIT Hyderabad", "SURE", "Hyderabad", "https://iith.ac.in/research/SURE/"),
    ("IIT Gandhinagar", "SRIP", "Gandhinagar", "https://srip.iitgn.ac.in/portal/"),
    ("IIT Kharagpur", "GRISHMA", "Kharagpur", "https://kriti.iitkgp.ac.in/"),
    ("IIT Roorkee", "SPARK", "Roorkee", "https://spark.iitr.ac.in/"),
    (
        "NIT Trichy",
        "Summer Internship",
        "Tiruchirappalli",
        "https://www.nitt.edu/home/other/jobs/",
    ),
    (
        "NPTEL",
        "Summer Internship",
        "Multiple campuses",
        "https://nptel.ac.in/internship",
    ),
]:
    SOURCES.append(Source(org, ACADEMIC, url, city, program=program))

SOURCES.append(
    Source(
        "AICTE",
        INDUSTRY,
        "https://internship.aicte-india.org/internships?sort=newest",
        kind="aicte",
    )
)
SOURCES.extend(
    [
        Source(
            "Astera Labs",
            INDUSTRY,
            "https://boards-api.greenhouse.io/v1/boards/asteralabs/jobs?content=true",
            kind="greenhouse",
        ),
        Source(
            "Aeva",
            INDUSTRY,
            "https://api.lever.co/v0/postings/aeva?mode=json",
            kind="lever",
        ),
        Source(
            "NXP",
            INDUSTRY,
            "https://nxp.myworkdayjobs.com/wday/cxs/nxp/careers/jobs",
            kind="workday",
        ),
    ]
)
for org, tenant, cluster, board in [
    ("NVIDIA", "nvidia", "wd5", "NVIDIAExternalCareerSite"),
    ("Intel", "intel", "wd1", "External"),
    ("Cadence", "cadence", "wd1", "External_Careers"),
    ("Analog Devices", "analogdevices", "wd1", "External"),
    ("Microchip", "microchiphr", "wd5", "External"),
    ("GE Vernova", "gevernova", "wd5", "Vernova_ExternalSite"),
]:
    SOURCES.append(
        Source(
            org,
            INDUSTRY,
            f"https://{tenant}.{cluster}.myworkdayjobs.com/wday/cxs/{tenant}/{board}/jobs",
            kind="workday",
        )
    )

COMPANIES = [
    "Texas Instruments",
    "Qualcomm",
    "AMD",
    "Intel",
    "NVIDIA",
    "Synopsys",
    "Cadence",
    "NXP",
    "STMicroelectronics",
    "MediaTek",
    "Samsung Semiconductor",
    "Renesas",
    "Infineon",
    "Analog Devices",
    "Microchip",
    "Siemens",
    "Schneider Electric",
    "ABB",
    "GE Vernova",
    "Hitachi Energy",
    "Euler Motors",
    "Exicom",
    "Okinawa",
    "Vecmocon",
    "Battery Smart",
    "Addverb",
    "ideaForge",
    "Havells",
]
LABS = ["SSPL", "SAG", "INMAS", "DIPAS", "ISSA", "CFEES", "DTRL", "LASTEC"]
PSUS = [s.org for s in SOURCES if s.category == "PSU"] + ["PGCIL", "POSOCO"]


def news(label, category, query, days=60):
    params = urlencode(dict(q=query + f" when:{days}d", hl="en-IN", gl="IN", ceid="IN:en"))
    SOURCES.append(
        Source(
            label, category, "https://news.google.com/rss/search?" + params, kind="rss"
        )
    )


# Public post excerpts only. No LinkedIn login, private messages or contact data.
for keywords in [
    '("VLSI" OR "embedded" OR "electrical" OR "FPGA")',
    '(RTL OR Verilog OR ASIC OR firmware OR hardware OR "power electronics")',
    '(electronics OR electrical OR embedded OR VLSI) (resume OR CV OR email)',
]:
    news("LinkedIn", INDUSTRY,
         f'site:linkedin.com/posts/ ("intern" OR "internship") {keywords} ("Delhi" OR "Noida" OR "Gurugram" OR "Gurgaon")',
         days=30)

news(
    "Academic",
    ACADEMIC,
    '("IIT Delhi" OR "NIT Delhi" OR "IIIT Delhi" OR NSUT) "summer internship"',
)
news(
    "Academic",
    ACADEMIC,
    '("IIT Roorkee" OR "IIT Madras" OR "IIT Kanpur" OR "IIT Kharagpur") (internship OR "summer fellowship")',
)
news(
    "AICTE",
    INDUSTRY,
    "AICTE internship (Delhi OR Noida OR Gurugram) (electrical OR embedded OR VLSI)",
)
news("DRDO", "DRDO", "(" + " OR ".join(["DRDO"] + LABS) + ") internship")
for group in (PSUS[:6], PSUS[6:]):
    news("PSU", "PSU", "(" + " OR ".join(group) + ') (internship OR "summer training")')
for i in range(0, len(COMPANIES), 5):
    names = " OR ".join(f'"{name}"' for name in COMPANIES[i : i + 5])
    news(
        "Industry",
        INDUSTRY,
        f"({names}) (intern OR internship) (Delhi OR Noida OR Gurgaon OR Gurugram OR NCR)",
    )
for topic in [
    "VLSI OR RTL OR Verilog OR ASIC OR FPGA",
    'Embedded OR firmware OR hardware OR "EV startup"',
    '"power systems" OR electrical',
]:
    news(
        "Industry",
        INDUSTRY,
        f"({topic}) (intern OR internship) (Delhi OR Noida OR Gurgaon OR Gurugram OR NCR)",
    )
SOURCES.append(
    Source(
        "Jobicy",
        INDUSTRY,
        "https://jobicy.com/?feed=job_feed&job_categories=engineering",
        kind="rss",
    )
)
