#!/usr/bin/env python3
"""Rebuild the Economics charts from public source files.

    pip install openpyxl python-calamine
    python3 economics/refresh.py

The page reads economics/data/series.json. It does not call these sources
itself, so a later quarter is updated by running this script and committing
the new JSON. Known published values are checked before the file is written.
"""

from __future__ import annotations

import io
import json
import statistics
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
from python_calamine import CalamineWorkbook

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "series.json"
MANIFEST_PATH = ROOT / "data" / "manifest.json"
UA = "Mozilla/5.0 (compatible; jaredholsing-economics/1.0; +https://jaredholsing.com/economics/)"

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
    ]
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
    require(len(points) > 12, f"{series_id} has too few points ({len(points)})")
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
