"""Load public safety data into PostgreSQL: raw -> staging -> mart.

    data/sample/*.csv                    -> raw.*  (one table per source, same columns)
    raw.*                                -> staging.location_safety  (Seoul district metrics, long format)
    llm.guide_generator.REWARD_TEMPLATES -> mart.reward_mission

Every run truncates and reloads the target tables inside one transaction,
so it is safe to re-run. Creates the schemas from scripts/init_db.sql when
they are missing (e.g. after the local database was wiped).

Usage (from the project root):
    python -m scripts.load_to_postgres
"""

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

from config import DB_CONFIG, PROJECT_ROOT, SAMPLE_DIR
from llm.guide_generator import REWARD_TEMPLATES

INIT_SQL = PROJECT_ROOT / "scripts" / "init_db.sql"

# csv name -> (target table, {column: type}, required columns, key columns)
#   required columns: must exist in the CSV header, otherwise the load fails
#   key columns: must be non-null in a row, otherwise that row is skipped.
#   Measurement columns stay nullable so a missing reading does not drop the row.
RAW_SPECS = {
    "safety_traffic": (
        "raw.traffic_accidents",
        {"year": "int", "sido": "str", "sigungu": "str", "spot_name": "str",
         "latitude": "float", "longitude": "float", "accident_count": "int",
         "death_count": "int", "injury_count": "int", "road_type": "str"},
        ["year", "sigungu", "latitude", "longitude", "accident_count"],
        ["year", "sigungu"],
    ),
    "safety_crime": (
        "raw.crime_stats",
        {"year": "int", "sido": "str", "sigungu": "str", "crime_type": "str",
         "occurrence": "int", "arrest": "int"},
        ["year", "sigungu", "occurrence"],
        ["year", "sigungu"],
    ),
    "safety_flood": (
        "raw.flood_history",
        {"year": "int", "gu": "str", "dong": "str", "address": "str",
         "latitude": "float", "longitude": "float", "flood_depth_cm": "int"},
        ["year", "gu"],
        ["year", "gu"],
    ),
    "safety_medical_access": (
        "raw.medical_facilities",
        {"facility_name": "str", "facility_type": "str", "sido": "str",
         "sigungu": "str", "address": "str", "latitude": "float",
         "longitude": "float", "bed_count": "int", "emergency_yn": "bool"},
        ["facility_name", "sigungu"],
        ["facility_name", "sigungu"],
    ),
    "safety_air_quality": (
        "raw.air_quality",
        {"measure_date": "timestamp", "station_name": "str", "sido": "str",
         "pm10": "float", "pm25": "float", "o3": "float", "no2": "float",
         "co": "float", "so2": "float", "aqi": "int"},
        ["measure_date", "station_name", "pm25"],
        ["measure_date", "station_name"],
    ),
    "safety_fire": (
        "raw.fire_stats",
        {"year": "int", "sido": "str", "sigungu": "str", "fire_count": "int",
         "death_count": "int", "injury_count": "int",
         "property_damage": "int", "cause": "str"},
        ["year", "sigungu", "fire_count"],
        ["year", "sigungu"],
    ),
}

# District name is extracted with a regex so that '서울특별시 종로구1',
# '서울 종로구' and '종로구' all map to '종로구'. Rows without a sido are
# treated as Seoul because every dashboard dataset is Seoul-scoped.
STAGING_SQL = """
TRUNCATE staging.location_safety RESTART IDENTITY;

WITH d AS (
    SELECT substring(r.sigungu FROM '([가-힣]+구)') AS district, r.*
    FROM raw.traffic_accidents r
    WHERE COALESCE(r.sido, '서울') LIKE '서울%'
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, AVG(latitude), AVG(longitude),
       'traffic', 'accident_count', SUM(accident_count), year
FROM d WHERE district IS NOT NULL GROUP BY district, year
UNION ALL
SELECT '서울특별시', district, AVG(latitude), AVG(longitude),
       'traffic', 'death_count', SUM(death_count), year
FROM d WHERE district IS NOT NULL GROUP BY district, year;

WITH d AS (
    SELECT substring(r.sigungu FROM '([가-힣]+구)') AS district, r.*
    FROM raw.crime_stats r
    WHERE COALESCE(r.sido, '서울') LIKE '서울%'
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'crime', 'occurrence', SUM(occurrence), year
FROM d WHERE district IS NOT NULL GROUP BY district, year
UNION ALL
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'crime', 'arrest', SUM(arrest), year
FROM d WHERE district IS NOT NULL GROUP BY district, year;

WITH d AS (
    SELECT substring(r.sigungu FROM '([가-힣]+구)') AS district, r.*
    FROM raw.fire_stats r
    WHERE COALESCE(r.sido, '서울') LIKE '서울%'
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'fire', 'fire_count', SUM(fire_count), year
FROM d WHERE district IS NOT NULL GROUP BY district, year
UNION ALL
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'fire', 'death_count', SUM(death_count), year
FROM d WHERE district IS NOT NULL GROUP BY district, year;

WITH d AS (
    SELECT substring(r.gu FROM '([가-힣]+구)') AS district, r.*
    FROM raw.flood_history r
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, AVG(latitude), AVG(longitude),
       'flood', 'flood_records', COUNT(*), year
FROM d WHERE district IS NOT NULL GROUP BY district, year;

WITH d AS (
    SELECT substring(r.sigungu FROM '([가-힣]+구)') AS district, r.*
    FROM raw.medical_facilities r
    WHERE COALESCE(r.sido, '서울') LIKE '서울%'
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, AVG(latitude), AVG(longitude),
       'medical_access', 'facility_count', COUNT(*), NULL::int
FROM d WHERE district IS NOT NULL GROUP BY district
UNION ALL
SELECT '서울특별시', district, AVG(latitude), AVG(longitude),
       'medical_access', 'emergency_count', COUNT(*) FILTER (WHERE emergency_yn), NULL::int
FROM d WHERE district IS NOT NULL GROUP BY district;

WITH d AS (
    SELECT substring(r.station_name FROM '([가-힣]+구)') AS district,
           EXTRACT(YEAR FROM r.measure_date)::int AS measure_year, r.*
    FROM raw.air_quality r
    WHERE COALESCE(r.sido, '서울') LIKE '서울%'
)
INSERT INTO staging.location_safety
    (sido, sigungu, latitude, longitude, category, metric_name, metric_value, year)
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'air_quality', 'pm25_avg', AVG(pm25), measure_year
FROM d WHERE district IS NOT NULL GROUP BY district, measure_year
UNION ALL
SELECT '서울특별시', district, NULL::double precision, NULL::double precision,
       'air_quality', 'pm10_avg', AVG(pm10), measure_year
FROM d WHERE district IS NOT NULL GROUP BY district, measure_year;
"""


def read_csv(path):
    """Read a CSV written by the collectors (utf-8-sig) or a raw KOSIS export (cp949)."""
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="cp949")


def to_db_values(series, kind):
    """Convert a column to plain Python values, with None for missing entries."""
    if kind == "int":
        num = pd.to_numeric(series, errors="coerce").round()
        return [None if pd.isna(v) else int(v) for v in num]
    if kind == "float":
        num = pd.to_numeric(series, errors="coerce")
        return [None if pd.isna(v) else float(v) for v in num]
    if kind == "bool":
        return [
            None if pd.isna(v) else str(v).strip().lower() in ("true", "1", "y", "yes")
            for v in series
        ]
    if kind == "timestamp":
        ts = pd.to_datetime(series, errors="coerce")
        return [None if pd.isna(v) else v.to_pydatetime() for v in ts]
    return [None if pd.isna(v) else str(v) for v in series]


def ensure_schema(cur):
    """Create schemas when missing and apply column fixes made after the first release."""
    cur.execute("SELECT to_regclass('raw.traffic_accidents') IS NOT NULL")
    if not cur.fetchone()[0]:
        cur.execute(INIT_SQL.read_text(encoding="utf-8"))
        print("created schemas from scripts/init_db.sql")
    # AirKorea returns hourly readings; DATE would drop the hour.
    cur.execute("ALTER TABLE raw.air_quality ALTER COLUMN measure_date TYPE TIMESTAMP")


def load_raw(cur):
    """Truncate and reload every raw table from data/sample/*.csv."""
    counts = {}
    for name, (table, columns, required, keys) in RAW_SPECS.items():
        cur.execute(f"TRUNCATE {table} RESTART IDENTITY")
        path = SAMPLE_DIR / f"{name}.csv"
        if not path.exists():
            print(f"skip {name}: {path} not found")
            counts[table] = (0, 0)
            continue

        df = read_csv(path)
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {missing}")

        values = [
            to_db_values(df[col], kind) if col in df.columns else [None] * len(df)
            for col, kind in columns.items()
        ]
        all_rows = list(zip(*values))

        # Rows whose key values could not be parsed are skipped and reported,
        # never loaded with a guessed value.
        key_idx = [list(columns).index(c) for c in keys]
        rows = [r for r in all_rows if all(r[i] is not None for i in key_idx)]
        skipped = len(all_rows) - len(rows)

        if rows:
            execute_values(
                cur,
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s",
                rows,
                page_size=1000,
            )
        counts[table] = (len(rows), skipped)
    return counts


def load_mart(cur):
    """Seed mart.reward_mission from the mission catalog used by the dashboard."""
    cur.execute("TRUNCATE mart.reward_mission RESTART IDENTITY")
    rows = []
    for category, missions in REWARD_TEMPLATES.items():
        trigger_level = None if category == "general" else "yellow"
        for m in missions:
            rows.append((category, trigger_level, m["mission"], None, m["points"], True))
    execute_values(
        cur,
        "INSERT INTO mart.reward_mission "
        "(category, trigger_level, mission_title, mission_desc, points, is_active) VALUES %s",
        rows,
    )
    return len(rows)


def main():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:
            ensure_schema(cur)
            raw_counts = load_raw(cur)
            cur.execute(STAGING_SQL)
            mission_count = load_mart(cur)
            cur.execute(
                "SELECT category, COUNT(*), COUNT(DISTINCT sigungu) "
                "FROM staging.location_safety GROUP BY category ORDER BY category"
            )
            staging_counts = cur.fetchall()
    finally:
        conn.close()

    print("raw")
    for table, (n, skipped) in raw_counts.items():
        note = f", {skipped} skipped (missing key values)" if skipped else ""
        print(f"  {table}: {n} rows{note}")
    print("staging.location_safety")
    for category, n, districts in staging_counts:
        print(f"  {category}: {n} rows, {districts} districts")
    print(f"mart.reward_mission: {mission_count} rows")


if __name__ == "__main__":
    main()
