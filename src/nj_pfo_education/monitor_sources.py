"""Discover Princeton NJDOE reports and read the Advertised Appropriations table."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

import pymupdf


DISTRICT_ID = "4255"
DISTRICT_NAME = "Princeton Public Schools"
FIRST_YEAR = 2015
HUB = "https://www.nj.gov/education/budget/ufb/index.shtml"
# NJDOE still serves this index, although it has dropped out of the current hub navigation.
OLDER_INDEX = "https://www.nj.gov/education/budget/ufb/1920/index.shtml"
NJDOE_HOSTS = {"www.nj.gov", "nj.gov"}
INDEX_PATH = re.compile(r"/education/budget/ufb/(\d{4})/(?:index\.shtml)?")
REPORT_PATH = re.compile(r"/education/budget/ufb/(\d{4})/reports/21/UFB(\d{2})_4255\.pdf", re.I)
YEAR_TEXT = re.compile(r"\b\d{4}-\d{2}\b")
STAGES = ("actual", "revised_budget", "original_budget")
AMOUNT = re.compile(r"(?:-?\$?\d[\d,]*(?:\.\d{1,2})?|\(\$?\d[\d,]*(?:\.\d{1,2})?\)|[-–—])")
HEADER = re.compile(r"Account\s+Actual\s+Revised\s+(Proposed|Anticipated)\s*$")
DISTRICT_HEADER = re.compile(r"\bMercer\s+(?:Advertised Appropriations\s+)?Princeton\b", re.I)


@dataclass(frozen=True)
class ArchivedReport:
    original_url: str
    timestamp: str
    checksum: str

    @property
    def replay(self):
        return f"https://web.archive.org/web/{self.timestamp}id_/{self.original_url}"

    @property
    def captured_on(self):
        return datetime.strptime(self.timestamp, "%Y%m%d%H%M%S").date().isoformat()


# Original NJDOE Princeton PDFs from dated Wayback captures of the legacy state archive.
HISTORICAL_REPORTS = {
    2015: ArchivedReport(
        "http://nj.gov/education/finance/fp/ufb/2015/reports/21/4255/UFB16_4255.pdf",
        "20170429125702", "903bc37e0cf2c45435f2c213d91dbc21c4077b576689ea8e92ab554f3351f5f3",
    ),
    2016: ArchivedReport(
        "http://nj.gov/education/finance/fp/ufb/2016/reports/21/4255/UFB17_4255.pdf",
        "20170430002026", "3b0cb924238211cae57135942b18853ea9c2ee2ee8115ae51eae3df14a10d9ac",
    ),
    2017: ArchivedReport(
        "https://www.nj.gov/education/finance/fp/ufb/2017/reports/21/4255/UFB18_4255.pdf",
        "20211110121959", "14fcbd29adcf6afe81ffd50d22df575aa9f9c03b14ae239bbdbeb51e6dcce8ee",
    ),
    2018: ArchivedReport(
        "https://www.nj.gov/education/finance/fp/ufb/2018/reports/21/4255/UFB19_4255.pdf",
        "20211110115852", "1497e3aa5d85d41de7b9308a82fda4f3eff34df085ffc202e9a711fba4463499",
    ),
}
ARCHIVES_BY_URL = {report.replay: report for report in HISTORICAL_REPORTS.values()}


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    account: str
    source_label: str
    relevance: str


CATEGORIES = (
    Category("transportation", "Student transportation", "11-000-270-XXX",
             "Undistributed Expenditures-Student Transportation Services",
             "Transportation funds help pay for eligible students’ rides to school. Routes, ridership and contract prices are distinct things to ask about."),
    Category("regular-instruction", "Regular instruction", "11-1XX-100-XXX",
             "Regular Programs-Instruction",
             "This account covers regular classroom instruction. Staffing, schedules and classroom resources help show what families experience."),
    Category("special-education", "Special education instruction", "11-2XX-100-XXX",
             "Special Education-Instruction",
             "This line covers special education instruction. Families may want to ask about aggregate staffing and instructional supports."),
    Category("benefits", "Employee benefits", "11-XXX-XXX-2XX", "Personal Services-Employee Benefits",
             "Benefits include costs associated with staff coverage. Premium rates, enrollment and staffing can change independently."),
)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attributes):
        if tag == "a":
            href = dict(attributes).get("href")
            if href:
                self.urls.append(href)


def fiscal_year(start):
    return f"{start}-{(start + 1) % 100:02d}"


def directory_year(token):
    start = 2000 + int(token[:2])
    if token[2:] != fiscal_year(start)[-2:]:
        raise ValueError(f"Unexpected fiscal-year directory {token}")
    return start


def official_url(url, hosts):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.hostname in hosts
            and parsed.username is None and parsed.password is None)


def download(url, hosts=NJDOE_HOSTS):
    if not official_url(url, hosts):
        raise ValueError(f"Unexpected source host for {url}")
    request = Request(url, headers={"User-Agent": "NJ-PFO-Princeton-monitor/1.0"})
    with urlopen(request, timeout=15) as response:
        if not official_url(response.url, hosts):
            raise ValueError(f"Unexpected source redirect for {url}")
        content = response.read(20_000_001)
        if len(content) > 20_000_000:
            raise ValueError(f"Source exceeds the 20 MB limit: {url}")
        return content


def download_report(url):
    hosts = {"web.archive.org"} if url in ARCHIVES_BY_URL else NJDOE_HOSTS
    return download(url, hosts=hosts)


def source_provenance(url):
    archive = ARCHIVES_BY_URL.get(url)
    return {"original_url": archive.original_url if archive else url,
            "archived_at": archive.captured_on if archive else None}


def linked_urls(content, base):
    links = Links()
    links.feed(content.decode("utf-8-sig", errors="replace"))
    return [urljoin(base, url) for url in links.urls]


def discover_reports(fetch=download):
    """Combine dated legacy captures with links in the official current NJDOE indexes."""
    indices = {}
    for url in linked_urls(fetch(HUB), HUB):
        match = INDEX_PATH.fullmatch(urlsplit(url).path)
        if official_url(url, NJDOE_HOSTS) and match:
            start = directory_year(match[1])
            if start >= FIRST_YEAR:
                indices[start] = url
    if not indices:
        raise ValueError("The NJDOE hub did not contain recognizable fiscal-year indexes.")
    indices.setdefault(2019, OLDER_INDEX)
    reports = {year: archived.replay for year, archived in HISTORICAL_REPORTS.items()}
    for year, index in sorted(indices.items()):
        links = linked_urls(fetch(index), index)
        matches = set()
        for url in links:
            match = REPORT_PATH.fullmatch(urlsplit(url).path)
            if official_url(url, NJDOE_HOSTS) and match and directory_year(match[1]) == year:
                if match[2] != fiscal_year(year)[-2:]:
                    raise ValueError(f"Unexpected Princeton report filename in {index}")
                matches.add(url.split("#")[0])
        if len(matches) != 1:
            raise ValueError(f"Expected one Princeton report in {index}; found {len(matches)}.")
        reports[year] = matches.pop()
    return reports


def normalize_label(value):
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def matches_description(category, description, year):
    normalized = normalize_label(description)
    # The 2015–16 through 2018–19 tables abbreviate the transportation label in
    # the same General Fund section and retain the same printed account code.
    if category.key == "transportation" and year <= 2018:
        if normalized == "undist expend student transportation serv":
            return True
    return normalized == normalize_label(category.source_label)


def read_amount(token):
    if not AMOUNT.fullmatch(token):
        raise ValueError(f"Unrecognized appropriations amount {token!r}")
    if token in {"-", "–", "—"}:
        return None
    clean = token.replace("$", "").replace(",", "").replace("(", "-").replace(")", "")
    return str(Decimal(clean))


def extract_report(content, year):
    """Read source labels, page numbers and amounts; fail closed on structural changes."""
    if not content.startswith(b"%PDF-"):
        raise ValueError("The report response is not a PDF.")
    observations = []
    warnings = []
    seen = set()
    generated_dates = set()
    categories = {category.account: category for category in CATEGORIES}
    fiscal_years = [fiscal_year(year + offset) for offset in (-2, -1, 0)]
    account_pattern = re.compile(r"\b11-[0-9X]{3}-[0-9X]{3}-[0-9X]{3}\b", re.I)
    with pymupdf.open(stream=content, filetype="pdf") as document:
        for page_number, page in enumerate(document, start=1):
            lines = page.get_text(sort=True).splitlines()
            text = "\n".join(lines)
            if "Advertised Appropriations" not in text:
                continue
            candidates = [line for line in lines if account_pattern.search(line)]
            if not candidates:
                continue
            if not DISTRICT_HEADER.search("\n".join(lines[:4])):
                raise ValueError(f"Page {page_number}: expected Mercer / Princeton header.")
            if f"{fiscal_year(year)} User Friendly Budget Summary" not in text:
                raise ValueError(f"Page {page_number}: PDF edition does not match {fiscal_year(year)}.")
            header = next((index for index, line in enumerate(lines) if HEADER.search(line)), None)
            if header is None or YEAR_TEXT.findall("\n".join(lines[max(0, header - 3):header + 1])) != fiscal_years:
                raise ValueError(f"Page {page_number}: unexpected fiscal-year or column headers.")
            printed_stage = HEADER.search(lines[header])[1]
            if printed_stage == "Anticipated" and year > 2017:
                raise ValueError(f"Page {page_number}: unexpected use of the Anticipated column heading.")
            printed_stages = ("Actual", "Revised", printed_stage)

            date_match = re.search(r"Generated on ([A-Za-z]+ \d{1,2}, \d{4})", text)
            if date_match:
                generated_dates.add(datetime.strptime(date_match[1], "%B %d, %Y").date().isoformat())
            for line in candidates:
                account = account_pattern.search(line)
                code = account[0].upper()
                description = re.split(r"\s{2,}", line[:account.start()].strip())[-1]
                category = categories.get(code)
                if category is None:
                    for expected in CATEGORIES:
                        if matches_description(expected, description, year):
                            warnings.append(f"{expected.label} appears with a different account code ({code}) on page {page_number}.")
                    continue
                if code in seen:
                    raise ValueError(f"Repeated {code} in the Advertised Appropriations table.")
                seen.add(code)
                tokens = line[account.end():].split()
                if len(tokens) != len(STAGES):
                    raise ValueError(f"Page {page_number}: ambiguous amount columns for {code}.")
                definition_review = not matches_description(category, description, year)
                if definition_review:
                    warnings.append(f"{category.label} has a changed source description on page {page_number}.")
                for fy, stage, column, token in zip(fiscal_years, STAGES, printed_stages, tokens):
                    observations.append({
                        "year": fy, "stage": stage, "column": column, "category": category.key,
                        "amount": read_amount(token), "account": code, "source_label": description,
                        "page": page_number, "definition_review": definition_review,
                    })
    if not seen:
        raise ValueError("No target accounts found in Princeton’s Advertised Appropriations table.")
    for category in CATEGORIES:
        if category.account not in seen:
            warnings.append(f"{category.label} ({category.account}) is absent from the report.")
    if len(generated_dates) > 1:
        raise ValueError("Conflicting generation dates on the appropriations pages.")
    return {"generated": next(iter(generated_dates), None), "rows": observations, "warnings": warnings}
