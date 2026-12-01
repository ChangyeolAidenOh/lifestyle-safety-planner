"""Collector for Seoul fire statistics (KOSIS Open API).

Source: 서울특별시 소방재난본부, 원인별 화재발생(동별) 2020년 이후
KOSIS table DT_201004_O160027_2020 (orgId 201). Rows are reported per
dong and per district; this collector keeps the 25 district rows and the
cause breakdown, so the output has one row per year, district and cause.

Casualty and property damage columns are not part of this table and are
written as 0 to keep the schema used by the loader and the dashboard.

Usage (from the project root):
    python -m collectors.fire
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging
import os

import pandas as pd

from collectors.kosis import fetch_table
from config import RAW_DIR, SAMPLE_DIR

logger = logging.getLogger(__name__)

ORG_ID = "201"
TABLE_ID = "DT_201004_O160027_2020"
DEFAULT_YEARS = [2020, 2021, 2022, 2023, 2024]
TOTAL_LABEL = "합계"

SEOUL_DISTRICTS = [
    "종로구", "중구", "용산구", "성동구", "광진구",
    "동대문구", "중랑구", "성북구", "강북구", "도봉구",
    "노원구", "은평구", "서대문구", "마포구", "양천구",
    "강서구", "구로구", "금천구", "영등포구", "동작구",
    "관악구", "서초구", "강남구", "송파구", "강동구",
]

OUTPUT_COLUMNS = ["year", "sido", "sigungu", "fire_count",
                  "death_count", "injury_count", "property_damage", "cause"]


def rows_to_frame(rows):
    """Keep district rows of one year's response and split cause rows from totals."""
    df = pd.DataFrame(rows)
    if df.empty:
        return df, df
    df = df[df["C1_NM"].isin(SEOUL_DISTRICTS)].copy()
    df["fire_count"] = pd.to_numeric(df["DT"], errors="coerce").fillna(0).astype(int)
    df["year"] = df["PRD_DE"].astype(int)
    df = df.rename(columns={"C1_NM": "sigungu", "C2_NM": "cause"})
    totals = df[df["cause"] == TOTAL_LABEL][["year", "sigungu", "fire_count"]]
    causes = df[df["cause"] != TOTAL_LABEL].copy()
    causes["sido"] = "서울특별시"
    for col in ["death_count", "injury_count", "property_damage"]:
        causes[col] = 0
    return causes[OUTPUT_COLUMNS], totals


def check_totals(causes, totals):
    """Return the number of (year, district) pairs whose cause rows do not add up to the total."""
    summed = causes.groupby(["year", "sigungu"])["fire_count"].sum().reset_index()
    merged = summed.merge(totals, on=["year", "sigungu"], suffixes=("_sum", "_total"))
    return int((merged["fire_count_sum"] != merged["fire_count_total"]).sum()), len(merged)


def collect_and_save(years=None, output_dir=None):
    """Fetch the fire table for each year and save district rows by cause."""
    years = years or DEFAULT_YEARS
    output_dir = Path(output_dir or RAW_DIR)
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(SAMPLE_DIR, exist_ok=True)

    frames, total_frames = [], []
    for year in years:
        rows = fetch_table(ORG_ID, TABLE_ID, year, levels=2)
        causes, totals = rows_to_frame(rows)
        print(f"{year}: {len(rows)} rows received, {len(causes)} district cause rows")
        frames.append(causes)
        total_frames.append(totals)

    df = pd.concat(frames, ignore_index=True)
    totals = pd.concat(total_frames, ignore_index=True)
    mismatches, pairs = check_totals(df, totals)
    print(f"total check: {pairs} year-district pairs, {mismatches} mismatched")

    districts = df["sigungu"].nunique()
    if districts != len(SEOUL_DISTRICTS):
        logger.warning("Expected 25 districts, found %d", districts)

    raw_path = output_dir / "fire_stats.csv"
    df.to_csv(raw_path, index=False, encoding="utf-8-sig")
    sample_path = SAMPLE_DIR / "safety_fire.csv"
    df.to_csv(sample_path, index=False, encoding="utf-8-sig")
    print(f"saved {raw_path} and {sample_path} ({len(df)} rows, {districts} districts, years {min(years)}-{max(years)})")
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = collect_and_save()
    latest = df[df["year"] == df["year"].max()]
    by_district = latest.groupby("sigungu")["fire_count"].sum().sort_values(ascending=False)
    print(f"\n{latest['year'].iloc[0]} fires by district (top 5):\n{by_district.head()}")
