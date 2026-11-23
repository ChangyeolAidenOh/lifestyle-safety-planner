"""Database access with CSV fallback.

Locally, with USE_CSV_FALLBACK=false, datasets are read from the PostgreSQL
raw schema (filled by scripts/load_to_postgres.py). On Streamlit Cloud, or
when the database is unreachable, the same datasets are read from CSV files
under data/.
"""

import logging
from contextlib import contextmanager

import pandas as pd
import streamlit as st

try:
    import psycopg2
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False

from config import DATA_DIR, DB_CONFIG, USE_CSV_FALLBACK

logger = logging.getLogger(__name__)

# Dataset name used by the dashboard -> raw table with the same columns
RAW_TABLES = {
    "safety_traffic": "raw.traffic_accidents",
    "safety_crime": "raw.crime_stats",
    "safety_flood": "raw.flood_history",
    "safety_medical_access": "raw.medical_facilities",
    "safety_air_quality": "raw.air_quality",
    "safety_fire": "raw.fire_stats",
}


@contextmanager
def get_conn():
    """Context manager for a PostgreSQL connection."""
    if not HAS_PSYCOPG2:
        raise RuntimeError("psycopg2 is not installed.")
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_df(sql, params=None):
    """Execute SQL and return the result as a DataFrame."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        columns = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columns)


def _coerce_numeric(df):
    """Convert object columns holding only ints/floats (NULLs allowed) to numeric dtype."""
    for col in df.columns:
        if df[col].dtype != object:
            continue
        values = df[col].dropna()
        if values.empty:
            continue
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
            df[col] = pd.to_numeric(df[col])
    return df


def _parse_dates(df):
    for col in df.columns:
        if "date" in col.lower():
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def _read_csv(name, subdir):
    path = DATA_DIR / subdir / f"{name}.csv"
    if not path.exists():
        logger.warning("CSV not found: %s", path)
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8-sig")


@st.cache_data
def load_csv(name, subdir="sample"):
    """Load a dashboard dataset by name.

    Reads the matching raw table when USE_CSV_FALLBACK is off; otherwise, or
    when the database read fails, reads data/<subdir>/<name>.csv.
    """
    table = RAW_TABLES.get(name)
    if table and not USE_CSV_FALLBACK and HAS_PSYCOPG2:
        try:
            df = query_df(f"SELECT * FROM {table}")
            df = df.drop(columns=["id", "collected_at"], errors="ignore")
            return _parse_dates(_coerce_numeric(df))
        except Exception as e:
            logger.warning("DB read failed for %s, using CSV: %s", table, e)
    return _parse_dates(_read_csv(name, subdir))


def load_safety_data(category):
    """District-level metrics for one category from staging.location_safety."""
    return query_df(
        "SELECT sigungu, metric_name, metric_value, year "
        "FROM staging.location_safety WHERE category = %s "
        "ORDER BY sigungu, metric_name, year",
        (category,),
    )
