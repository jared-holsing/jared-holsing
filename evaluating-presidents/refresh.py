#!/usr/bin/env python3
"""Rebuild the Evaluating Presidents charts from public source files.

    pip install openpyxl python-calamine pymupdf
    python3 evaluating-presidents/refresh.py

The page reads evaluating-presidents/data/series.json. It does not call these sources
itself, so a later quarter is updated by running this script and committing
the new JSON. Known published values are checked before the file is written.
"""

from __future__ import annotations

import csv
import io
import json
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
import pymupdf
from python_calamine import CalamineWorkbook

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "series.json"
MANIFEST_PATH = ROOT / "data" / "manifest.json"
UA = "Mozilla/5.0 (compatible; jaredholsing-evaluating-presidents/1.0; +https://jaredholsing.com/evaluating-presidents/)"

BLS_SERIES = {
    "unemployment": "LNS14000000",
    "payrolls": "CES0000000001",
    "manufacturing": "CES3000000001",
    "cpi_nsa": "CUUR0000SA0",
    "cpi_sa": "CUSR0000SA0",
    "food_nsa": "CUUR0000SAF11",
    "food_sa": "CUSR0000SAF11",
    "rent_sa": "CUSR0000SEHA",
    "gasoline": "APU000074714",
    "hourly": "CES0500000008",
}

# Inclusive windows of at most ten years, the public BLS API limit.
BLS_WINDOWS = [
    (1939, 1948),
    (1949, 1958),
    (1959, 1968),
    (1969, 1978),
    (1979, 1988),
    (1989, 1998),
    (1999, 2008),
    (2009, 2018),
    (2019, 2026),
]


def fetch(url: str, data: bytes | None = None, timeout: int = 60) -> bytes:
    headers = {"User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def bls_history() -> dict[str, list[tuple[str, float]]]:
    combined: dict[str, dict[str, float]] = {key: {} for key in BLS_SERIES}
    ids = list(BLS_SERIES.values())
    id_to_key = {value: key for key, value in BLS_SERIES.items()}
    for start, end in BLS_WINDOWS:
        body = json.dumps(
            {"seriesid": ids, "startyear": str(start), "endyear": str(end)}
        ).encode()
        payload = json.loads(
            fetch("https://api.bls.gov/publicAPI/v2/timeseries/data/", body)
        )
        if payload.get("status") != "REQUEST_SUCCEEDED":
            raise SystemExit(f"BLS refused {start}-{end}: {payload.get('message')}")
        messages = payload.get("message") or []
        if any("reduced" in message.lower() for message in messages):
            raise SystemExit(f"BLS shortened {start}-{end}: {messages}")
        for series in payload["Results"]["series"]:
            key = id_to_key[series["seriesID"]]
            for row in series.get("data") or []:
                period = row["period"]
                if not period.startswith("M") or period == "M13":
                    continue
                value = row["value"]
                if value in ("", "-"):
                    continue
                stamp = f"{row['year']}-{period[1:]}-01"
                combined[key][stamp] = float(value)
        time.sleep(0.35)
    return {key: sorted(points.items()) for key, points in combined.items()}


def month_mean(rows: list[tuple[str, float]]) -> list[tuple[str, float]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for stamp, value in rows:
        grouped[stamp[:7]].append(value)
    return [
        (f"{month}-01", round(statistics.fmean(values), 4))
        for month, values in sorted(grouped.items())
    ]


def mortgage_rates() -> list[tuple[str, float]]:
    raw = fetch("https://www.freddiemac.com/pmms/docs/historicalweeklydata.xlsx")
    workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    weekly = []
    for row in sheet.iter_rows(min_row=8, max_col=2, values_only=True):
        week, rate = row
        if isinstance(week, datetime) and isinstance(rate, (int, float)):
            weekly.append((week.strftime("%Y-%m-%d"), float(rate)))
    if not weekly:
        raise SystemExit("Freddie Mac file had no 30-year rate rows.")
    return month_mean(weekly)


def house_prices() -> list[tuple[str, float]]:
    raw = fetch("https://www.fhfa.gov/hpi/download/monthly/hpi_po_monthly_hist.csv")
    workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    header = [cell.value for cell in next(sheet.iter_rows(min_row=4, max_row=4))]
    try:
        column = header.index("USA\n\n(SA)")
    except ValueError as error:
        raise SystemExit(f"FHFA file has no USA seasonally adjusted column: {header}") from error
    points = []
    for row in sheet.iter_rows(min_row=5, values_only=True):
        month, value = row[0], row[column]
        if isinstance(month, datetime) and isinstance(value, (int, float)):
            points.append((month.strftime("%Y-%m-%d"), float(value)))
    return points


def shiller_month(value: object) -> str | None:
    try:
        text = f"{float(value):.2f}"
    except (TypeError, ValueError):
        return None
    year_text, month_text = text.split(".")
    month = int(month_text)
    if not 1 <= month <= 12:
        return None
    return f"{int(year_text):04d}-{month:02d}-01"


def stock_prices() -> list[tuple[str, float]]:
    raw = fetch("http://www.econ.yale.edu/~shiller/data/ie_data.xls", timeout=90)
    workbook = CalamineWorkbook.from_filelike(io.BytesIO(raw))
    rows = workbook.get_sheet_by_name("Data").to_python()
    shiller = []
    for row in rows:
        if len(row) < 2:
            continue
        stamp = shiller_month(row[0])
        try:
            price = float(row[1])
        except (TypeError, ValueError):
            continue
        if stamp:
            shiller.append((stamp, price))
    shiller = [point for point in shiller if point[0] <= "2023-08-01"]
    anchor_date, anchor_price = shiller[-1]
    if anchor_date != "2023-08-01":
        raise SystemExit(f"Shiller series no longer ends at August 2023 ({anchor_date}).")

    yahoo_url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC"
        "?period1=0&period2=2000000000&interval=1mo"
    )
    chart = json.loads(fetch(yahoo_url))["chart"]["result"][0]
    closes = []
    for stamp, close in zip(chart["timestamp"], chart["indicators"]["quote"][0]["close"]):
        if close is None:
            continue
        month = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-01")
        closes.append((month, float(close)))
    august = dict(closes).get("2023-08-01")
    if august is None:
        raise SystemExit("Yahoo monthly S&P history has no August 2023 close.")
    # Join the published month-end close after Shiller's last complete month
    # so the right edge matches the index people look up. August 2023 stays
    # the monthly average; September 2023 onward is the month-end close.
    extended = list(shiller)
    for month, close in closes:
        if month > "2023-08-01":
            extended.append((month, close))
    return extended


def bea_series(dataset: str, series_code: str) -> list[tuple[str, float]]:
    url = (
        "https://api.db.nomics.world/v22/series/BEA/"
        f"{dataset}/{series_code}?observations=1&metadata=false"
    )
    document = json.loads(fetch(url))["series"]["docs"][0]
    quarter_end = {"Q1": "03", "Q2": "06", "Q3": "09", "Q4": "12"}
    points = []
    for period, value in zip(document["period"], document["value"]):
        if value is None:
            continue
        year, quarter = period.split("-")
        points.append((f"{year}-{quarter_end[quarter]}-01", float(value)))
    return points


def debt_ratio() -> list[tuple[str, float]]:
    page = fetch(
        "https://www.whitehouse.gov/omb/information-resources/budget/historical-tables/"
    ).decode("utf-8", "replace")
    marker = "hist07z1_"
    start = page.find(marker)
    if start < 0:
        raise SystemExit("OMB historical-tables page has no Table 7.1 file.")
    href_start = page.rfind("https://", 0, start)
    href_end = page.find(".xlsx", start) + len(".xlsx")
    url = page[href_start:href_end]
    workbook = openpyxl.load_workbook(io.BytesIO(fetch(url)), data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    points = []
    for row in sheet.iter_rows(min_row=5, max_col=7, values_only=True):
        year, *_, gross_percent = row
        if isinstance(year, str) and year.isdigit() and isinstance(gross_percent, (int, float)):
            # The stock is measured at the fiscal year-end. Since 1976 that is
            # September 30; earlier fiscal years ended June 30. September is
            # close enough for an annual line and keeps one date rule.
            points.append((f"{year}-09-01", float(gross_percent)))
    return points


def change_from_year_ago(points: list[tuple[str, float]], steps: int) -> list[tuple[str, float]]:
    values = dict(points)
    changed = []
    for index, (stamp, value) in enumerate(points):
        if index < steps:
            continue
        base_stamp, base = points[index - steps]
        if base == 0 or values.get(base_stamp) is None:
            continue
        changed.append((stamp, (value / base - 1) * 100))
    return changed


def real_hourly(
    nominal: list[tuple[str, float]], cpi: list[tuple[str, float]]
) -> list[tuple[str, float]]:
    prices = dict(cpi)
    points = []
    for stamp, wage in nominal:
        price = prices.get(stamp)
        if price:
            # CPI 1982-84 = 100, so this is 1982-84 dollars.
            points.append((stamp, wage * 100 / price))
    return points


def scale(points: list[tuple[str, float]], divisor: float) -> list[tuple[str, float]]:
    return [(stamp, value / divisor) for stamp, value in points]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def value_on(points: list[tuple[str, float]], stamp: str) -> float | None:
    return dict(points).get(stamp)


def osf_file(node: str, filename: str) -> bytes:
    queue = [
        f"https://api.osf.io/v2/nodes/{node}/files/osfstorage/?page[size]=20"
    ]
    while queue:
        document = json.loads(fetch(queue.pop(0)))
        for item in document["data"]:
            name = item["attributes"]["name"]
            if item["attributes"]["kind"] == "folder":
                queue.append(item["relationships"]["files"]["links"]["related"]["href"])
            elif name == filename:
                return fetch(item["links"]["download"])
        nxt = (document.get("links") or {}).get("next")
        if nxt:
            queue.append(nxt)
    raise SystemExit(f"OSF node {node} has no file named {filename}")


def abortion_history() -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
    text = osf_file("kthnf", "NationalAndStatePregnancy_PublicUse.csv").decode("utf-8-sig")
    counts = []
    rates = []
    for row in csv.DictReader(io.StringIO(text)):
        if row["state"] != "US":
            continue
        stamp = f"{int(row['year']):04d}-07-01"
        counts.append((stamp, float(row["abortionstotal"])))
        rates.append((stamp, float(row["abortionratetotal"])))
    counts.sort()
    rates.sort()
    return counts, rates


def abortion_recent() -> list[tuple[str, float]]:
    raw = osf_file("k4x7t", "Summary_Table_Annual_2023_2024_2025.xlsx")
    workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    header = None
    for row in sheet.iter_rows(min_row=1, max_row=6, values_only=True):
        if row[0] is None and isinstance(row[1], int):
            header = row
            break
    if header is None:
        raise SystemExit("Guttmacher annual summary has no year header.")
    years = {}
    for index, cell in enumerate(header):
        if isinstance(cell, str) and cell.startswith("Difference"):
            break
        if isinstance(cell, int) and 2000 <= cell <= 2100 and cell not in years:
            years[cell] = index
    points = []
    for row in sheet.iter_rows(min_row=1, max_col=max(years.values()) + 1, values_only=True):
        if row[0] != "US":
            continue
        for year, index in sorted(years.items()):
            points.append((f"{year}-07-01", float(row[index])))
        break
    if len(points) < 3:
        raise SystemExit(f"Guttmacher recent abortion totals were {points}")
    return points


def _fbi_year(cell: object) -> int | None:
    if isinstance(cell, (int, float)) and 1900 <= float(cell) <= 2100 and float(cell).is_integer():
        return int(cell)
    text = str(cell).strip()
    if text.isdigit() and 4 <= len(text) <= 5:
        year = int(text[:4])
        if 1900 <= year <= 2100:
            return year
    return None


def _fbi_xls_rates(raw: bytes) -> dict[int, float]:
    workbook = CalamineWorkbook.from_filelike(io.BytesIO(raw))
    rates = {}
    for row in workbook.get_sheet_by_index(0).to_python():
        if not row or len(row) < 6:
            continue
        year = _fbi_year(row[0])
        value = row[5]
        if year and isinstance(value, (int, float)) and 0 < float(value) < 30:
            rates[year] = float(value)
    return rates


def murder_rates() -> list[tuple[str, float]]:
    early = _fbi_xls_rates(fetch("https://www2.fbi.gov/ucr/cius_00/xl/00tbl01.xls"))
    middle = _fbi_xls_rates(
        fetch(
            "https://ucr.fbi.gov/crime-in-the-u.s/2019/crime-in-the-u.s.-2019/"
            "tables/table-1/table-1.xls/output.xls"
        )
    )
    document = pymupdf.open(stream=fetch(
        "https://cde.ucr.cjis.gov/LATEST/resources/reports/"
        "UCR_Summary_of_Reported_Crimes_in_the_Nation_2025.pdf"
    ), filetype="pdf")
    lines = [line.strip() for page in document for line in page.get_text().splitlines() if line.strip()]
    marker = lines.index("Murder Rate")
    years = [int(line) for line in lines[marker - 30:marker] if line.isdigit() and len(line) == 4]
    values = []
    for line in lines[marker + 1:]:
        try:
            values.append(float(line))
        except ValueError:
            break
    if len(years) != len(values) or not years or years[0] != 2006:
        raise SystemExit(f"FBI 2025 murder table did not parse: {list(zip(years, values))[:3]} ... {list(zip(years, values))[-2:]}")
    rates = {year: early[year] for year in range(1981, 2006) if year in early}
    for year, value in middle.items():
        if 2001 <= year <= 2005 and year not in rates:
            rates[year] = value
    for year, value in zip(years, values):
        rates[year] = value
    return [(f"{year}-07-01", rates[year]) for year in sorted(rates)]


def socrata(dataset: str, select: str, where: str, order: str, limit: int = 500) -> list:
    query = urllib.parse.urlencode({
        "$select": select,
        "$where": where,
        "$order": order,
        "$limit": str(limit),
    })
    return json.loads(fetch(f"https://data.cdc.gov/resource/{dataset}.json?{query}"))


def overdose_deaths() -> list[tuple[str, float]]:
    months = {
        "January": "01", "February": "02", "March": "03", "April": "04",
        "May": "05", "June": "06", "July": "07", "August": "08",
        "September": "09", "October": "10", "November": "11", "December": "12",
    }
    rows = socrata(
        "xkb8-kh2a",
        "year,month,data_value",
        "state='US' AND indicator='Number of Drug Overdose Deaths'",
        "year,month",
    )
    points = []
    for row in rows:
        month = months.get(row["month"])
        value = row.get("data_value")
        if month and value not in (None, ""):
            points.append((f"{row['year']}-{month}-01", float(value)))
    points.sort()
    return points


def uninsured_rate() -> list[tuple[str, float]]:
    raw = fetch(
        "https://www2.census.gov/programs-surveys/demo/tables/"
        "health-insurance/time-series/hic/hhi01.xlsx"
    )
    sheet = openpyxl.load_workbook(io.BytesIO(raw), data_only=True).active
    rows = list(sheet.iter_rows(values_only=True))
    in_block = False
    in_percent = False
    points = []
    for row in rows:
        label = row[0]
        if label == "All Races -- Both Sexes":
            in_block = True
            in_percent = False
            continue
        if in_block and isinstance(label, str) and label.startswith("All Races --"):
            break
        if in_block and label == "Percent":
            in_percent = True
            continue
        if not in_percent or label is None:
            continue
        text = str(label).split()[0]
        if text.isdigit() and isinstance(row[3], (int, float)) and 50 < float(row[3]) <= 100:
            points.append((f"{text}-03-01", round(100 - float(row[3]), 1)))
    points.sort()
    return points


def nhis_under65_uninsured() -> list[tuple[str, float]]:
    urls = [
        "https://www.cdc.gov/nchs/nhis/health-insurance/Trend-HealthInsurance1968-2024.pdf",
        "https://portugues.cdc.gov/nchs/nhis/health-insurance/Trend-HealthInsurance1968-2024.pdf",
    ]
    raw = None
    for url in urls:
        try:
            candidate = fetch(url)
        except urllib.error.URLError:
            continue
        if candidate[:4] == b"%PDF":
            raw = candidate
            break
    if raw is None:
        raise SystemExit("NHIS long-term insurance table could not be downloaded.")
    document = pymupdf.open(stream=raw, filetype="pdf")
    points = []
    for page in document[:2]:
        years = []
        rates = []
        for word in page.get_text("words"):
            text = str(word[4])
            if word[0] < 90 and text.isdigit() and len(text) == 4:
                years.append((word[1], int(text)))
            elif 660 <= word[0] <= 730 and text.replace(".", "", 1).isdigit() and "." in text:
                rates.append((word[1], float(text)))
        for y_pos, year in years:
            nearby = [value for rate_y, value in rates if abs(rate_y - y_pos) <= 2]
            if len(nearby) == 1 and 0 < nearby[0] < 40:
                points.append((f"{year}-07-01", nearby[0]))
    points.sort()
    if len(points) < 40:
        raise SystemExit(f"NHIS uninsured table parsed only {len(points)} years")
    return points


def care_cost() -> list[tuple[str, float]]:
    rows = socrata(
        "dmzy-x2ad",
        "year,estimate",
        "panel='Delay or nonreceipt of needed medical care due to cost' "
        "AND stub_label='All persons' AND age='All ages'",
        "year",
        limit=50,
    )
    return [(f"{row['year']}-07-01", float(row["estimate"])) for row in rows]


def southwest_border() -> list[tuple[str, float]]:
    document = pymupdf.open(stream=fetch(
        "https://www.cbp.gov/sites/default/files/assets/documents/2021-Aug/US59B8~1.PDF"
    ), filetype="pdf")
    lines = [line.strip().replace(",", "") for page in document for line in page.get_text().splitlines()]
    points = []
    index = 0
    while index < len(lines):
        if lines[index].isdigit() and 1960 <= int(lines[index]) <= 2020:
            year = int(lines[index])
            numbers = []
            cursor = index + 1
            while cursor < len(lines) and len(numbers) < 10:
                token = lines[cursor].replace(",", "")
                if token.isdigit():
                    numbers.append(int(token))
                cursor += 1
            if len(numbers) == 10:
                points.append((f"{year}-09-01", float(numbers[-1])))
            index = cursor
        else:
            index += 1
    points.sort()
    raw = fetch(
        "https://ohss.dhs.gov/system/files/2026-08/2026_0806_ohss_yearbook_enforcement_fy2023.xlsx"
    )
    sheet = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)["Table 35"]
    header = [cell.value for cell in sheet[6]]
    southwest = next(row for row in sheet.iter_rows(values_only=True) if row[0] == "Southwest sectors")
    have = {int(stamp[:4]) for stamp, _ in points}
    for year, value in zip(header[1:], southwest[1:]):
        if isinstance(year, int) and year not in have and isinstance(value, (int, float)):
            points.append((f"{year}-09-01", float(value)))
    points.sort()
    return points


def border_preliminary() -> dict:
    page = fetch("https://www.cbp.gov/document/stats/southwest-land-border-encounters").decode("utf-8", "replace")
    links = re.findall(r'href="(/sites/default/files/\d{4}-\d{2}/sbo-encounters[^"]+\.csv)"', page)
    if not links:
        raise SystemExit("CBP southwest encounters page has no dated CSV.")
    raw = fetch("https://www.cbp.gov" + max(links)).decode("utf-8-sig")
    totals: dict[int, int] = {}
    for row in csv.DictReader(io.StringIO(raw)):
        year_text = row["Fiscal Year"].strip()
        if not year_text.isdigit() or int(year_text) <= 2023:
            continue
        if row["Component"] != "U.S. Border Patrol":
            continue
        year = int(year_text)
        totals[year] = totals.get(year, 0) + int(row["Encounter Count"])
    points = [[f"{year}-09-01", totals[year]] for year in sorted(totals)]
    if len(points) < 3:
        raise SystemExit(f"CBP later border years were {points}")
    return {
        "source": "U.S. Customs and Border Protection, Southwest Land Border Encounters",
        "sourceUrl": "https://www.cbp.gov/newsroom/stats/southwest-land-border-encounters",
        "note": "Open diamonds are Border Patrol counts from CBP’s own southwest-border file, for fiscal years the yearbook does not include yet. Ports of entry are still left out. CBP says the counts can be revised.",
        "points": points,
    }


def repatriations() -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
    raw = fetch(
        "https://ohss.dhs.gov/system/files/2026-08/2026_0806_ohss_yearbook_enforcement_fy2023.xlsx"
    )
    sheet = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)["Table 39"]
    removals = []
    returns = []
    for row in sheet.iter_rows(min_row=7, values_only=True):
        year, _admin, enforcement, removed = row[:4]
        if not isinstance(year, int) or year < 1950:
            continue
        if isinstance(removed, (int, float)):
            removals.append((f"{year}-09-01", float(removed)))
        if isinstance(enforcement, (int, float)):
            returns.append((f"{year}-09-01", float(enforcement)))
    return removals, returns


def marker(source: str, source_url: str, note: str, points: list) -> dict:
    if len(points) < 1:
        raise SystemExit(f"No preliminary points for {source}")
    return {"source": source, "sourceUrl": source_url, "note": note, "points": points}


def osf_named(node: str, folder: str, filename: str) -> bytes:
    root = json.loads(fetch(f"https://api.osf.io/v2/nodes/{node}/files/osfstorage/?page[size]=50"))
    folder_item = next((item for item in root["data"] if item["attributes"]["name"] == folder), None)
    if folder_item is None:
        raise SystemExit(f"OSF node {node} has no folder {folder}")
    listing = json.loads(fetch(folder_item["relationships"]["files"]["links"]["related"]["href"]))
    file_item = next((item for item in listing["data"] if item["attributes"]["name"] == filename), None)
    if file_item is None:
        raise SystemExit(f"OSF folder {folder} has no file {filename}")
    return fetch(file_item["links"]["download"])


def debt_preliminary() -> dict:
    def debt_on(day: str) -> float:
        query = urllib.parse.urlencode({
            "filter": f"record_date:eq:{day}",
            "fields": "record_date,tot_pub_debt_out_amt",
        })
        document = json.loads(fetch(
            "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny?" + query
        ))
        if not document["data"]:
            raise SystemExit(f"Treasury has no debt figure for {day}")
        return float(document["data"][0]["tot_pub_debt_out_amt"]) / 1_000_000

    bea = json.loads(fetch(
        "https://api.db.nomics.world/v22/series/BEA/NIPA-T10105/A191RC-Q?observations=1&metadata=false"
    ))
    doc = bea["series"]["docs"][0]
    quarters = {
        period: value
        for period, value in zip(doc["period"], doc["value"])
        if isinstance(value, (int, float))
    }

    def fiscal_gdp(year: int) -> float:
        keys = [f"{year - 1}-Q4", f"{year}-Q1", f"{year}-Q2", f"{year}-Q3"]
        return sum(quarters[key] for key in keys) / 4

    check = debt_on("2025-09-30") / fiscal_gdp(2025) * 100
    require(123.2 <= check <= 123.8, f"FY2025 debt check was {check:.2f}, not about 123.3")
    ratio = round(debt_on("2026-09-30") / fiscal_gdp(2026) * 100, 1)
    require(118 <= ratio <= 135, f"FY2026 debt ratio was {ratio}")
    return marker(
        "U.S. Treasury, Debt to the Penny, and Bureau of Economic Analysis Table 1.1.5",
        "https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/debt-to-the-penny",
        "Open diamond is gross federal debt on September 30, 2026, divided by the average of that fiscal year’s four quarters of GDP. "
        f"The same calculation for fiscal 2025 is {check:.1f} percent, beside 123.3 in the budget table.",
        [["2026-09-01", ratio]],
    )


def abortion_preliminary(recent: list[tuple[str, float]]) -> tuple[dict, dict]:
    text = osf_named("k4x7t", "CSV and Excel", "MonthlyAbortionProvisionMonthly.csv").decode("utf-8-sig")
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in csv.DictReader(io.StringIO(text)):
        if row["state"] == "US":
            grouped[row["month"][:4]].append(row)
    for rows in grouped.values():
        rows.sort(key=lambda row: row["month"])
    prior = grouped.get("2025") or []
    current = grouped.get("2026") or []
    require(len(prior) == 12, f"2025 monthly abortion rows were {len(prior)}")
    months = [int(row["month"][5:7]) for row in current]
    require(months == list(range(1, len(months) + 1)) and len(months) >= 6, f"2026 abortion months were {months}")
    short = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    full = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

    def total(rows: list[dict[str, str]]) -> int:
        return sum(int(row["median"]) for row in rows)

    if len(months) == 12:
        pace = total(current)
        pace_note = "The 2026 diamond is that study’s full year, from the monthly medians."
        recent_note = "Open diamond is the 2026 total from the same monthly file."
        pace_point = ["2026-07-01", pace]
    else:
        covered = {row["month"][5:7] for row in current}
        part = total([row for row in prior if row["month"][5:7] in covered])
        raw_pace = total(current) * total(prior) / part
        pace = int(round(raw_pace / 1000) * 1000)
        span = f"{full[0]}–{full[months[-1] - 1]}"
        pace_note = (
            f"The 2026 diamond is {span} only, scaled by the share those months were of 2025 "
            "and rounded to the nearest thousand. It is not a full year."
        )
        recent_note = (
            f"Open diamond is {span} 2026 from the same study, scaled by the share those months were of 2025 "
            "and rounded to the nearest thousand. It is not a full year."
        )
        pace_point = ["2026-07-01", pace, f"{short[0]}–{short[months[-1] - 1]} pace"]
    require(pace == 1_151_000, f"2026 abortion pace was {pace}")
    census_points = [[stamp, value] for stamp, value in recent]
    census_points.append(pace_point)
    source = "Guttmacher Institute, Monthly Abortion Provision Study"
    url = "https://www.guttmacher.org/monthly-abortion-provision-study"
    census = marker(
        source, url,
        "Open diamonds are the Monthly Abortion Provision Study, not the provider census, and they leave out self-managed abortions. "
        "There is no study total for 2021 or 2022. " + pace_note,
        census_points,
    )
    recent_marker = marker(source, url, recent_note, [pace_point])
    return census, recent_marker


def murder_preliminary(annual_2025: float) -> dict:
    document = json.loads(fetch(
        "https://cde.ucr.cjis.gov/LATEST/summarized/national/HOM?from=01-2025&to=12-2026"
    ))
    rates = document["offenses"]["rates"]["United States Offenses"]
    covered = document["populations"]["participated_population"]["United States"]
    population = document["populations"]["population"]["United States"]
    included = []
    for month in range(1, 13):
        key = f"{month:02d}-2026"
        prev = f"{month:02d}-2025"
        if key not in rates or prev not in rates or key not in covered:
            break
        if covered[key] / population[key] < 0.80:
            break
        included.append(month)
    require(len(included) >= 8, f"FBI murder months with coverage were {included}")
    this_year = sum(rates[f"{month:02d}-2026"] for month in included)
    last_year = sum(rates[f"{month:02d}-2025"] for month in included)
    pace = round(annual_2025 * this_year / last_year, 1)
    require(3.0 <= pace <= 3.8, f"2026 murder pace was {pace}")
    short = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    full = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    last = included[-1]
    share = covered[f"{last:02d}-2026"] / population[f"{last:02d}-2026"]
    return marker(
        "Federal Bureau of Investigation, Crime Data Explorer",
        "https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/home",
        "Open diamond is the 2025 annual rate scaled by the "
        f"{full[0]}–{full[last - 1]} change in the FBI’s monthly murder rates. "
        f"Agencies reporting {full[last - 1]} 2026 covered {round(share * 100)} percent of the population. "
        "Later months were left out because coverage fell below 80 percent. This is not the FBI’s annual estimate.",
        [["2026-07-01", pace, f"{short[0]}–{short[last - 1]} pace"]],
    )


def uninsured_preliminary() -> dict:
    raw = None
    for url in (
        "https://portugues.cdc.gov/nchs/data/nhis/earlyrelease/insur202612.pdf",
        "https://www.cdc.gov/nchs/data/nhis/earlyrelease/insur202612.pdf",
    ):
        try:
            raw = fetch(url)
            break
        except urllib.error.URLError:
            continue
    if raw is None:
        raise SystemExit("NHIS early-release insurance PDF did not download.")
    document = pymupdf.open(stream=raw, filetype="pdf")
    text = "\n".join(page.get_text() for page in document).replace("\u2013", "-").replace("\u2014", "-")
    start = text.find("Younger than 65")
    end = text.find("0-17", start)
    if start < 0 or end < 0:
        raise SystemExit("NHIS early release has no under-65 block.")
    found = {}
    for year, value, low, high in re.findall(
        r"(20\d\d(?: \(Feb-Jun\))?)\s+([0-9]+\.[0-9])\s+\(([0-9]+\.[0-9])-([0-9]+\.[0-9])\)",
        text[start:end],
    ):
        found[year] = (float(value), float(low), float(high))
    require(found.get("2024") == (9.9, 9.3, 10.5), f"NHIS 2024 under-65 check was {found.get('2024')}")
    full = found.get("2025")
    partial = found.get("2026 (Feb-Jun)")
    require(full == (10.0, 9.3, 10.7), f"NHIS 2025 under-65 was {full}")
    require(partial == (10.7, 9.8, 11.7), f"NHIS early 2026 under-65 was {partial}")
    return marker(
        "National Center for Health Statistics, National Health Interview Survey early release",
        "https://www.cdc.gov/nchs/nhis/early-release/health-insurance-coverage.html",
        "Open diamonds continue the under-65, point-in-time uninsured rate. The bars are the published 95 percent confidence intervals. "
        "The 2025 diamond is the full early-release year. The later diamond is February–June 2026 only, before final weighting.",
        [
            ["2025-07-01", full[0], full[1], full[2]],
            ["2026-04-01", partial[0], partial[1], partial[2], "Feb–Jun 2026"],
        ],
    )


def repatriation_preliminary() -> tuple[dict, dict]:
    page = fetch("https://ohss.dhs.gov/khsm/dhs-repatriations").decode("utf-8", "replace")
    links = re.findall(r'href="(/sites/default/files/\d{4}-\d{2}/[^"]*Repatriations[^"]+\.xlsx)"', page, re.I)
    if not links:
        raise SystemExit("OHSS repatriations page has no dated workbook.")
    workbook = openpyxl.load_workbook(io.BytesIO(fetch("https://ohss.dhs.gov" + max(links))), data_only=True)
    months: dict[int, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for year, month, kind, qty in workbook["Monthly Repatriation Type"].iter_rows(min_row=2, values_only=True):
        if isinstance(year, int) and isinstance(kind, str) and isinstance(qty, (int, float)):
            months[year][kind].add(str(month))
    totals: dict[int, dict[str, float]] = defaultdict(dict)
    for year, kind, qty in workbook["Annual Repatriation Type"].iter_rows(min_row=2, values_only=True):
        if isinstance(year, int) and isinstance(kind, str) and isinstance(qty, (int, float)):
            totals[year][kind] = float(qty)
    require(170_000 <= totals[2023]["Removals"] <= 190_000, f"Workbook FY2023 removals were {totals[2023]['Removals']}")
    require(280_000 <= totals[2023]["Enforcement Returns"] <= 295_000, f"Workbook FY2023 returns were {totals[2023]['Enforcement Returns']}")
    removal_points = []
    return_points = []
    for year in sorted(totals):
        if year <= 2023:
            continue
        if len(months[year]["Removals"]) >= 12:
            removal_points.append([f"{year}-09-01", int(round(totals[year]["Removals"]))])
        if len(months[year]["Enforcement Returns"]) >= 12:
            return_points.append([f"{year}-09-01", int(round(totals[year]["Enforcement Returns"]))])
    require(removal_points == [["2024-09-01", 329990]], f"Later removals were {removal_points}")
    require(return_points == [["2024-09-01", 355290]], f"Later returns were {return_points}")
    source = "Office of Homeland Security Statistics, repatriations workbook"
    url = "https://ohss.dhs.gov/khsm/dhs-repatriations"
    removals_marker = marker(
        source, url,
        "Open diamond is fiscal 2024 removals from the OHSS workbook, the same measure as the yearbook. "
        f"That workbook’s fiscal 2023 removals are {int(round(totals[2023]['Removals'])):,}, beside 183,360 in the later yearbook. "
        "Fiscal 2025 in the file is only October and November, so it is not drawn.",
        removal_points,
    )
    returns_marker = marker(
        source, url,
        "Open diamond is fiscal 2024 enforcement returns from the same workbook. "
        f"Its fiscal 2023 total is {int(round(totals[2023]['Enforcement Returns'])):,}, beside 289,070 in the yearbook. "
        "A partial fiscal 2025 is not drawn.",
        return_points,
    )
    return removals_marker, returns_marker


def build() -> dict:
    bls = bls_history()
    wages = real_hourly(bls["hourly"], bls["cpi_sa"])
    cpi_change = change_from_year_ago(bls["cpi_nsa"], 12)
    food_change = change_from_year_ago(bls["food_nsa"], 12)
    pce = bea_series("NIPA-T20304", "DPCERG-Q")
    pce_change = change_from_year_ago(pce, 4)
    income = bea_series("NIPA-T70100", "A229RX-Q")
    product = bea_series("NIPA-T70100", "A939RX-Q")
    prices = stock_prices()
    rates = mortgage_rates()
    houses = house_prices()
    debt = debt_ratio()
    abortion_counts, abortion_rates = abortion_history()
    recent_abortions = abortion_recent()
    murders = murder_rates()
    overdoses = overdose_deaths()
    uninsured = uninsured_rate()
    uninsured_long = nhis_under65_uninsured()
    delayed_care = care_cost()
    border = southwest_border()
    border_later = border_preliminary()
    debt_later = debt_preliminary()
    abortion_census_later, abortion_recent_later = abortion_preliminary(recent_abortions)
    murder_later = murder_preliminary(value_on(murders, "2025-07-01"))
    uninsured_later = uninsured_preliminary()
    removals, returns = repatriations()
    removal_later, return_later = repatriation_preliminary()

    june_2022 = value_on(cpi_change, "2022-06-01")
    require(june_2022 is not None and 8.9 <= june_2022 <= 9.3, f"CPI June 2022 was {june_2022}, not about 9.1")
    require(value_on(bls["unemployment"], "2020-04-01") == 14.8, "April 2020 unemployment was not 14.8")
    payrolls_april = value_on(bls["payrolls"], "2020-04-01")
    require(payrolls_april is not None and 128_000 <= payrolls_april <= 133_000, f"April 2020 payrolls {payrolls_april}")
    gas_june = value_on(bls["gasoline"], "2022-06-01")
    require(gas_june is not None and 4.8 <= gas_june <= 5.3, f"June 2022 gasoline {gas_june}")
    mortgage_jan = value_on(rates, "2021-01-01")
    require(mortgage_jan is not None and 2.5 <= mortgage_jan <= 2.9, f"January 2021 mortgage {mortgage_jan}")
    require(value_on(income, "2026-09-01") == 53607, "Real disposable income per capita, 2026 Q3, was not 53,607")
    require(value_on(product, "2026-09-01") == 71909, "Real GDP per capita, 2026 Q3, was not 71,909")
    require(value_on(debt, "1946-09-01") == 118.9, "FY1946 gross debt was not 118.9 percent of GDP")
    require(value_on(debt, "2020-09-01") == 126.1, "FY2020 gross debt was not 126.1 percent of GDP")
    require(abs(value_on(prices, "1871-01-01") - 4.44) < 0.001, "Shiller January 1871 price was not 4.44")
    latest_stock = prices[-1][1]
    require(6500 <= latest_stock <= 7500, f"Extended S&P level looks wrong: {latest_stock}")
    wage_now = wages[-1][1]
    require(8 <= wage_now <= 12, f"Real hourly earnings look wrong: {wage_now}")
    require(bls["manufacturing"][0][0] <= "1939-02-01", "Manufacturing employment does not reach 1939")
    require(max(value for _, value in bls["manufacturing"]) > 18_000, "Manufacturing peak is missing")
    require(value_on(abortion_counts, "1973-07-01") == 744610, "1973 abortions were not 744,610")
    require(value_on(abortion_rates, "1973-07-01") == 16.3, "1973 abortion rate was not 16.3")
    require(value_on(abortion_counts, "2020-07-01") == 930160, "2020 abortions were not 930,160")
    require(value_on(abortion_rates, "2020-07-01") == 14.4, "2020 abortion rate was not 14.4")
    recent_2024 = value_on(recent_abortions, "2024-07-01")
    recent_2025 = value_on(recent_abortions, "2025-07-01")
    require(recent_2024 is not None and 1_100_000 <= recent_2024 <= 1_150_000, f"2024 abortions {recent_2024}")
    require(recent_2025 is not None and abs(recent_2025 / recent_2024 - 1) < 0.03, f"2025 abortions {recent_2025}")
    require(9.7 <= value_on(murders, "1991-07-01") <= 9.9, "1991 murder rate was not about 9.8")
    require(value_on(murders, "2014-07-01") == 4.4, "2014 murder rate was not 4.4")
    require(value_on(murders, "2020-07-01") == 6.6, "2020 murder rate was not 6.6")
    require(value_on(murders, "2025-07-01") == 4.1, "2025 murder rate was not 4.1")
    require(value_on(overdoses, "2022-12-01") > 100_000, "December 2022 overdose deaths were not above 100,000")
    require(value_on(overdoses, "2024-12-01") < value_on(overdoses, "2023-12-01"), "2024 overdoses did not fall")
    require(value_on(overdoses, "2025-12-01") < value_on(overdoses, "2024-12-01"), "2025 overdoses did not fall")
    require(value_on(uninsured, "2025-03-01") == 7.9, "2025 uninsured rate was not 7.9")
    require(value_on(uninsured_long, "1972-07-01") == 16.7, "1972 under-65 uninsured rate was not 16.7")
    require(value_on(uninsured_long, "1980-07-01") == 12.0, "1980 under-65 uninsured rate was not 12.0")
    require(value_on(uninsured_long, "2010-07-01") == 18.2, "2010 under-65 uninsured rate was not 18.2")
    require(value_on(uninsured_long, "2024-07-01") == 9.9, "2024 under-65 uninsured rate was not 9.9")
    require(value_on(uninsured_long, "1968-07-01") is None, "1968 should not have an uninsured rate")
    require(value_on(delayed_care, "2010-07-01") == 10.9, "2010 cost-related care gap was not 10.9")
    require(value_on(border, "1960-09-01") == 21022, "FY1960 southwest border total was not 21,022")
    require(value_on(border, "2020-09-01") == 400651, "FY2020 southwest border total was not 400,651")
    require(value_on(border, "2022-09-01") > 2_000_000, "FY2022 southwest border total is missing")
    later = {point[0]: point[1] for point in border_later["points"]}
    require(later.get("2024-09-01") == 1_530_523, f"FY2024 Border Patrol total was {later.get('2024-09-01')}")
    require(later.get("2025-09-01") == 237_538, f"FY2025 Border Patrol total was {later.get('2025-09-01')}")
    require(later.get("2026-09-01") == 98_705, f"FY2026 Border Patrol total was {later.get('2026-09-01')}")
    require(value_on(removals, "1950-09-01") == 10200, "FY1950 removals were not 10,200")
    require(value_on(returns, "1954-09-01") == 1074280, "FY1954 enforcement returns were not 1,074,280")

    series = [
        series_record(
            "cpi-level", "prices", "Consumer prices",
            "Index, 1982–84 = 100", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, CPI-U, all items",
            "https://data.bls.gov/timeseries/CUSR0000SA0",
            "The price level. A lower 12-month inflation rate does not put this line back.",
            1, bls["cpi_sa"],
        ),
        series_record(
            "cpi-change", "prices", "Consumer price inflation",
            "Percent change from a year earlier", "Monthly", "Not seasonally adjusted",
            "U.S. Bureau of Labor Statistics, CPI-U, all items",
            "https://data.bls.gov/timeseries/CUUR0000SA0",
            "This is the headline inflation rate.",
            1, cpi_change,
        ),
        series_record(
            "food-level", "prices", "Food at home",
            "Index, 1982–84 = 100", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, CPI food at home",
            "https://data.bls.gov/timeseries/CUSR0000SAF11",
            "Groceries. The index stays up after the inflation rate falls.",
            1, bls["food_sa"],
        ),
        series_record(
            "food-change", "prices", "Food at home inflation",
            "Percent change from a year earlier", "Monthly", "Not seasonally adjusted",
            "U.S. Bureau of Labor Statistics, CPI food at home",
            "https://data.bls.gov/timeseries/CUUR0000SAF11",
            "The grocery inflation rate.",
            1, food_change,
        ),
        series_record(
            "gasoline", "prices", "Regular gasoline",
            "Dollars per gallon, U.S. city average", "Monthly", "Not seasonally adjusted",
            "U.S. Bureau of Labor Statistics, average price of unleaded regular gasoline",
            "https://data.bls.gov/timeseries/APU000074714",
            "The city-average pump price, not a world energy index.",
            2, bls["gasoline"],
        ),
        series_record(
            "rent", "prices", "Rent of primary residence",
            "Index, 1982–84 = 100", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, CPI rent of primary residence",
            "https://data.bls.gov/timeseries/CUSR0000SEHA",
            "Rent in the consumer price index. It starts later than the all-items index.",
            1, bls["rent_sa"],
        ),
        series_record(
            "mortgage", "prices", "30-year mortgage rate",
            "Percent, monthly average of the weekly rate", "Monthly", "Not seasonally adjusted",
            "Freddie Mac Primary Mortgage Market Survey",
            "https://www.freddiemac.com/pmms",
            "National average 30-year fixed rate. Weekly survey, averaged within each month.",
            2, rates,
        ),
        series_record(
            "houses", "prices", "House prices",
            "Index, January 1991 = 100", "Monthly", "Seasonally adjusted",
            "Federal Housing Finance Agency, purchase-only house price index, United States",
            "https://www.fhfa.gov/data/hpi",
            "Repeat purchase prices of single-family houses. This series begins in 1991.",
            1, houses,
        ),
        series_record(
            "pce-change", "prices", "Consumption price inflation",
            "Percent change from a year earlier", "Quarterly", "Seasonally adjusted",
            "Bureau of Economic Analysis, NIPA Table 2.3.4, line 1, PCE price index",
            "https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&nipa_table_list=2.3.4&categories=survey",
            "The PCE price index. It usually runs lower than CPI inflation.",
            1, pce_change,
        ),
        series_record(
            "unemployment", "jobs", "Unemployment rate",
            "Percent of the labor force", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, U-3",
            "https://data.bls.gov/timeseries/LNS14000000",
            "The official unemployment rate.",
            1, bls["unemployment"],
        ),
        series_record(
            "payrolls", "jobs", "Nonfarm payroll employment",
            "Millions of jobs", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, total nonfarm employment",
            "https://data.bls.gov/timeseries/CES0000000001",
            "Jobs on employer payrolls.",
            1, scale(bls["payrolls"], 1000),
        ),
        series_record(
            "manufacturing", "jobs", "Manufacturing employment",
            "Millions of jobs", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, manufacturing employment",
            "https://data.bls.gov/timeseries/CES3000000001",
            "Factory jobs. The postwar peak is near the end of the 1970s.",
            1, scale(bls["manufacturing"], 1000),
        ),
        series_record(
            "wages", "pay", "Real hourly earnings",
            "1982–84 dollars per hour", "Monthly", "Seasonally adjusted",
            "U.S. Bureau of Labor Statistics, production and nonsupervisory workers, deflated by CPI-U",
            "https://data.bls.gov/timeseries/CES0500000008",
            "Average hourly earnings of production and nonsupervisory workers, divided by the CPI. This is an average, not a median, and it leaves out supervisors.",
            2, wages,
        ),
        series_record(
            "income", "pay", "Real disposable income per person",
            "Chained 2017 dollars", "Quarterly", "Seasonally adjusted annual rate",
            "Bureau of Economic Analysis, NIPA Table 7.1, line 12",
            "https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&nipa_table_list=7.1&categories=survey",
            "Income after taxes, adjusted for prices and population. Plotted at the last month of the quarter.",
            0, income,
        ),
        series_record(
            "gdp", "pay", "Real GDP per person",
            "Chained 2017 dollars", "Quarterly", "Seasonally adjusted annual rate",
            "Bureau of Economic Analysis, NIPA Table 7.1, line 10",
            "https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&nipa_table_list=7.1&categories=survey",
            "Output per person, adjusted for prices. Plotted at the last month of the quarter.",
            0, product,
        ),
        series_record(
            "spx", "markets", "S&P composite",
            "Index level", "Monthly", "Not seasonally adjusted",
            "Robert Shiller, U.S. stock markets, 1871–present, extended with the S&P 500 month-end close",
            "http://www.econ.yale.edu/~shiller/data.htm",
            "Through August 2023 this is Shiller’s monthly average of the S&P composite, which uses predecessor indexes before the modern S&P 500. From September 2023 it is the S&P 500 close at each month-end. The last point is the latest close if that month is still underway.",
            0, prices,
        ),
        series_record(
            "debt", "markets", "Gross federal debt",
            "Percent of GDP", "Fiscal year", "Not seasonally adjusted",
            "Office of Management and Budget, Historical Table 7.1",
            "https://www.whitehouse.gov/omb/information-resources/budget/historical-tables/",
            "Gross federal debt at the end of the fiscal year, divided by GDP. This includes debt held by government accounts.",
            1, debt,
        ),
        series_record(
            "abortions", "abortion", "Abortions",
            "Number of abortions", "Annual", "Not seasonally adjusted",
            "Guttmacher Institute, Abortion Provider Census, national estimates, 1973–2020",
            "https://www.guttmacher.org/report/pregnancies-births-abortions-in-united-states-1973-2020",
            "Clinician-provided abortions from the provider census. This count stops in 2020. It does not include self-managed abortions.",
            0, abortion_counts,
        ),
        series_record(
            "abortion-rate", "abortion", "Abortion rate",
            "Abortions per 1,000 women aged 15–44", "Annual", "Not seasonally adjusted",
            "Guttmacher Institute, Abortion Provider Census, national estimates, 1973–2020",
            "https://www.guttmacher.org/report/pregnancies-births-abortions-in-united-states-1973-2020",
            "The same provider census as the count above. The monthly study’s later rate is not plotted on this line.",
            1, abortion_rates,
        ),
        series_record(
            "abortions-recent", "abortion", "Abortions since 2023",
            "Number of clinician-provided abortions", "Annual", "Not seasonally adjusted",
            "Guttmacher Institute, Monthly Abortion Provision Study",
            "https://www.guttmacher.org/monthly-abortion-provision-study",
            "A separate count from the 1973–2020 line. It includes telehealth, including care delivered into states with bans, and it excludes self-managed abortions.",
            0, recent_abortions,
        ),
        series_record(
            "uninsured-long", "healthcare", "People under 65 without insurance",
            "Percent of people under 65", "Annual", "Not seasonally adjusted",
            "National Center for Health Statistics, National Health Interview Survey, long-term trends, 1968–2024",
            "https://www.cdc.gov/nchs/nhis/health-insurance/Trend-HealthInsurance1968-2024.pdf",
            "Uninsured at the time of the interview, for people under 65. The published uninsured column starts in 1972, and some early years were skipped. This is not the Census series below, and a 2019 questionnaire redesign means the ends of the line are not perfectly comparable.",
            1, uninsured_long,
        ),
        series_record(
            "uninsured", "healthcare", "People without health insurance",
            "Percent of all people", "Annual", "Not seasonally adjusted",
            "U.S. Census Bureau, Current Population Survey, Table HHI-01",
            "https://www.census.gov/data/tables/time-series/demo/health-insurance/historical-series/hic.html",
            "The share of people of all ages without health insurance for the whole year. Census redesigned this question, so the comparable series starts in 2017. It is not joined to the under-65 line above.",
            1, uninsured,
        ),
        series_record(
            "care-cost", "healthcare", "Care skipped because of cost",
            "Percent of people", "Annual", "Not seasonally adjusted",
            "National Center for Health Statistics, National Health Interview Survey",
            "https://data.cdc.gov/NCHS/DQS-Delay-or-nonreceipt-of-needed-medical-care-no/dmzy-x2ad",
            "People who delayed or did not get needed medical care in the past year because of cost. The published table currently ends in 2018.",
            1, delayed_care,
        ),
        series_record(
            "homicide", "crime", "Murder rate",
            "Murders per 100,000 people", "Annual", "Not seasonally adjusted",
            "Federal Bureau of Investigation, Uniform Crime Reports",
            "https://cde.ucr.cjis.gov/LATEST/resources/reports/UCR_Summary_of_Reported_Crimes_in_the_Nation_2025.pdf",
            "Murder and nonnegligent manslaughter known to the police. Through 2005 this is the rate in the older Crime in the United States tables. From 2006 it is the FBI’s latest revised estimate. The FBI says the 2021 estimate is not comparable with other years.",
            1, murders,
        ),
        series_record(
            "overdose", "crime", "Drug overdose deaths",
            "Deaths in the 12 months ending that month", "Monthly", "Not seasonally adjusted",
            "National Center for Health Statistics, provisional vital statistics",
            "https://data.cdc.gov/NCHS/VSRR-Provisional-Drug-Overdose-Death-Counts/xkb8-kh2a",
            "Provisional counts of drug overdose deaths. Each point is the 12-month period ending that month, not an age-adjusted rate.",
            0, overdoses,
        ),
        series_record(
            "border", "immigration", "Southwest border encounters",
            "Border Patrol encounters", "Fiscal year", "Not seasonally adjusted",
            "U.S. Border Patrol, southwest border sectors, extended with DHS yearbook Table 35",
            "https://www.cbp.gov/document/stats/us-border-patrol-fiscal-year-southwest-border-sector-apprehensions-fy-1960-fy-2020",
            "Southwest Border Patrol sectors only, not people arriving at ports of entry. From March 2020 the published total includes Title 42 expulsions as well as Title 8 apprehensions. Years after 2020 are rounded to the nearest ten.",
            0, border,
        ),
        series_record(
            "removals", "immigration", "Removals",
            "People removed", "Fiscal year", "Not seasonally adjusted",
            "Office of Homeland Security Statistics, Yearbook Table 39",
            "https://ohss.dhs.gov/topics/immigration/yearbook/2023/table39",
            "Formal removals, based on an order of removal. This is not the count of people turned back at the border.",
            0, removals,
        ),
        series_record(
            "returns", "immigration", "Enforcement returns",
            "People returned", "Fiscal year", "Not seasonally adjusted",
            "Office of Homeland Security Statistics, Yearbook Table 39",
            "https://ohss.dhs.gov/topics/immigration/yearbook/2023/table39",
            "Returns without an order of removal. The large totals in the 1950s are here, not in the removals series.",
            0, returns,
        ),
    ]
    later_markers = {
        "debt": debt_later,
        "abortions": abortion_census_later,
        "abortions-recent": abortion_recent_later,
        "uninsured-long": uninsured_later,
        "homicide": murder_later,
        "border": border_later,
        "removals": removal_later,
        "returns": return_later,
    }
    for record in series:
        if record["id"] in later_markers:
            record["preliminary"] = later_markers[record["id"]]
    return {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "series": series,
    }


def series_record(
    series_id: str,
    tab: str,
    title: str,
    unit: str,
    frequency: str,
    adjustment: str,
    source: str,
    source_url: str,
    note: str,
    decimals: int,
    points: list[tuple[str, float]],
) -> dict:
    require(len(points) >= 3, f"{series_id} has too few points ({len(points)})")
    cleaned = [[stamp, round(value, 4)] for stamp, value in points]
    return {
        "id": series_id,
        "tab": tab,
        "title": title,
        "unit": unit,
        "frequency": frequency,
        "adjustment": adjustment,
        "source": source,
        "sourceUrl": source_url,
        "note": note,
        "decimals": decimals,
        "points": cleaned,
    }


def main() -> None:
    payload = build()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    manifest = {
        "updated": payload["updated"],
        "series": [
            {
                "id": series["id"],
                "points": len(series["points"]),
                "start": series["points"][0][0],
                "end": series["points"][-1][0],
                "sourceUrl": series["sourceUrl"],
            }
            for series in payload["series"]
        ],
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {DATA_PATH} ({DATA_PATH.stat().st_size:,} bytes)")
    for series in manifest["series"]:
        print(f"{series['id']:16} {series['start']}  {series['end']}  {series['points']:5}")


if __name__ == "__main__":
    main()
