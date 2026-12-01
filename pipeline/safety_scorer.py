"""Safety scoring engine.

Approach: Match user location to nearest district (sigungu),
then compare that district's metrics against all Seoul districts.

Every dataset is first normalized to Seoul rows with a 'district' column,
using the same rule as the staging SQL in scripts/load_to_postgres.py:
rows outside Seoul are dropped, and '서울특별시 종로구1', '서울 종로구'
and '종로구' all map to '종로구'.

Computes per-category safety levels using percentile ranking,
then applies time-weighted average across location types.
"""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import LOCATION_WEIGHTS, LEVEL_THRESHOLDS, SAFETY_CATEGORIES
from llm.guide_generator import SafetySummary

logger = logging.getLogger(__name__)


# Seoul district centroids for matching
DISTRICT_CENTROIDS = {
    "종로구": (37.5735, 126.9790), "중구": (37.5641, 126.9979),
    "용산구": (37.5326, 126.9909), "성동구": (37.5633, 127.0369),
    "광진구": (37.5385, 127.0823), "동대문구": (37.5744, 127.0396),
    "중랑구": (37.6063, 127.0928), "성북구": (37.5894, 127.0164),
    "강북구": (37.6396, 127.0257), "도봉구": (37.6688, 127.0471),
    "노원구": (37.6543, 127.0568), "은평구": (37.6027, 126.9291),
    "서대문구": (37.5791, 126.9368), "마포구": (37.5663, 126.9014),
    "양천구": (37.5170, 126.8665), "강서구": (37.5510, 126.8495),
    "구로구": (37.4954, 126.8874), "금천구": (37.4569, 126.8955),
    "영등포구": (37.5264, 126.8963), "동작구": (37.5124, 126.9393),
    "관악구": (37.4784, 126.9516), "서초구": (37.4837, 127.0324),
    "강남구": (37.5172, 127.0473), "송파구": (37.5145, 127.1050),
    "강동구": (37.5301, 127.1238),
}

DISTRICT_PATTERN = r"([가-힣]+구)"
DISTRICT_SOURCE_COLUMNS = ["sigungu", "gu", "station_name"]


@dataclass
class LocationInput:
    """User-specified location."""
    location_type: str   # home / work / other
    latitude: float
    longitude: float
    label: str = ""


def haversine_km(lat1, lon1, lat2, lon2):
    """Haversine distance between two points in km."""
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return R * 2 * np.arcsin(np.sqrt(a))


def match_district(lat, lng):
    """Find the nearest Seoul district to given coordinates.

    Returns:
        (district_name, distance_km)
    """
    best_name = None
    best_dist = float("inf")
    for name, (dlat, dlng) in DISTRICT_CENTROIDS.items():
        d = haversine_km(lat, lng, dlat, dlng)
        if d < best_dist:
            best_dist = d
            best_name = name
    return best_name, round(best_dist, 2)


def add_district(df):
    """Keep Seoul rows and add a normalized 'district' column.

    Rows without a sido are treated as Seoul (every dashboard dataset is
    Seoul-scoped except the nationwide traffic data, which carries sido).
    Rows whose district is not one of the 25 Seoul districts are dropped.
    Idempotent: a frame that already has 'district' is returned unchanged.
    """
    if df.empty or "district" in df.columns:
        return df

    out = df
    if "sido" in out.columns:
        sido = out["sido"].fillna("서울").astype(str)
        out = out[sido.str.startswith("서울")]

    source = next((c for c in DISTRICT_SOURCE_COLUMNS if c in out.columns), None)
    if source is None:
        return out.iloc[0:0]

    out = out.copy()
    out["district"] = out[source].astype(str).str.extract(DISTRICT_PATTERN, expand=False)
    return out[out["district"].isin(DISTRICT_CENTROIDS)]


def match_district_in_df(df, district_name):
    """Seoul rows of one district (exact match on the normalized name)."""
    df = add_district(df)
    if df.empty:
        return df
    return df[df["district"] == district_name].copy()


def district_distribution(df_all, value_col=None, agg="sum"):
    """Per-district values across Seoul, used as the percentile reference.

    For counts and sums, districts with no rows count as 0 so the reference
    always covers all 25 districts. For means, districts without data are
    left out, since a missing reading is not a zero reading.
    """
    df_all = add_district(df_all)
    if value_col is None:
        per_district = df_all.groupby("district").size()
    else:
        per_district = df_all.groupby("district")[value_col].agg(agg)

    if agg == "mean":
        return per_district.dropna().values
    return per_district.reindex(list(DISTRICT_CENTROIDS), fill_value=0).values


def percentile_level(value, distribution):
    """Assign green/yellow/red level based on percentile in distribution."""
    if len(distribution) == 0:
        return "green", 0.0
    pct = (np.searchsorted(np.sort(distribution), value) / len(distribution)) * 100
    for level, (lo, hi) in LEVEL_THRESHOLDS.items():
        if lo <= pct < hi:
            return level, round(pct, 1)
    return "red", round(pct, 1)


def rank_text(value, distribution, higher_word="많음"):
    """Describe a district's rank in Korean, computed here so the LLM never converts percentiles.

    Rank 1 is the largest value. Ties share the better rank.
    """
    dist = np.sort(np.asarray(distribution, dtype=float))
    total = len(dist)
    rank = total - np.searchsorted(dist, value, side="right") + 1
    if rank == 1:
        return f"서울 {total}개 구 중 가장 {higher_word}"
    return f"서울 {total}개 구 중 {rank}번째로 {higher_word}"


def score_traffic(df_district, df_all):
    if df_district.empty:
        return "green", 0.0, "교통사고 다발지점 기록 없음"
    count = int(df_district["accident_count"].sum())
    dist = district_distribution(df_all, "accident_count")
    level, pct = percentile_level(count, dist)
    return level, pct, f"교통사고 다발지점 사고 {count}건 ({rank_text(count, dist)})"


def score_crime(df_district, df_all):
    if df_district.empty:
        return "green", 0.0, "범죄 발생 기록 없음"
    count = int(df_district["occurrence"].sum())
    dist = district_distribution(df_all, "occurrence")
    level, pct = percentile_level(count, dist)
    return level, pct, f"범죄 발생 {count:,}건 ({rank_text(count, dist)})"


def score_air_quality(df_district, df_all):
    if df_district.empty:
        return "green", 0.0, "대기질 측정 기록 없음"
    avg_pm25 = df_district["pm25"].mean()
    all_avgs = district_distribution(df_all, "pm25", agg="mean")
    if len(all_avgs) == 0:
        return "yellow", 50.0, f"PM2.5 평균 {avg_pm25:.1f}㎍/㎥"
    level, pct = percentile_level(avg_pm25, all_avgs)
    rank = rank_text(avg_pm25, all_avgs, "높음").replace("서울 ", "측정값이 있는 서울 ")
    return level, pct, f"PM2.5 평균 {avg_pm25:.1f}㎍/㎥ ({rank})"


def score_medical_access(df_district, df_all):
    if df_district.empty:
        return "red", 90.0, "의료기관 기록 없음"
    count = len(df_district)
    dist = district_distribution(df_all)
    level, pct = percentile_level(count, dist)
    # More facilities means better access, so the scale is inverted.
    inv_level = {"green": "red", "yellow": "yellow", "red": "green"}.get(level, level)
    inv_pct = 100 - pct
    return inv_level, inv_pct, f"의료기관 {count}곳 ({rank_text(count, dist)})"


def score_flood(df_district, df_all):
    if df_district.empty:
        return "green", 0.0, "침수 기록 없음"
    count = len(df_district)
    dist = district_distribution(df_all)
    level, pct = percentile_level(count, dist)
    return level, pct, f"침수 기록 {count}건 ({rank_text(count, dist)})"


def score_fire(df_district, df_all):
    if df_district.empty:
        return "green", 0.0, "화재 발생 기록 없음"
    count = int(df_district["fire_count"].sum())
    dist = district_distribution(df_all, "fire_count")
    level, pct = percentile_level(count, dist)
    return level, pct, f"화재 발생 {count}건 ({rank_text(count, dist)})"


SCORERS = {
    "traffic": score_traffic,
    "crime": score_crime,
    "air_quality": score_air_quality,
    "medical_access": score_medical_access,
    "flood": score_flood,
    "fire": score_fire,
}


def compute_safety_summaries(locations, datasets, transport_mode="car"):
    """Compute safety summaries for all locations and categories.

    Strategy:
    1. Normalize every dataset to Seoul rows with a 'district' column.
    2. Match each location to its nearest district.
    3. Compare that district's metric against all 25 districts.
    """
    datasets = {cat: add_district(df) for cat, df in datasets.items()}
    summaries = []

    for loc in locations:
        district, dist_km = match_district(loc.latitude, loc.longitude)
        logger.info(
            "Location '%s' matched to %s (%.1f km)",
            loc.label or loc.location_type, district, dist_km,
        )

        for cat in SAFETY_CATEGORIES:
            df_all = datasets.get(cat, pd.DataFrame())
            if df_all.empty:
                continue

            df_district = match_district_in_df(df_all, district)
            scorer = SCORERS.get(cat)
            if scorer is None:
                continue

            level, score, detail = scorer(df_district, df_all)
            summaries.append(SafetySummary(
                category=cat,
                level=level,
                score=score,
                detail=f"{district} {detail}",
                location_type=loc.location_type,
            ))

    return summaries


def weighted_summary(summaries):
    """Compute time-weighted average safety level per category."""
    cat_scores = {}
    for s in summaries:
        w = LOCATION_WEIGHTS.get(s.location_type, 0.05)
        if s.category not in cat_scores:
            cat_scores[s.category] = {"weighted_score": 0.0, "total_weight": 0.0}
        cat_scores[s.category]["weighted_score"] += s.score * w
        cat_scores[s.category]["total_weight"] += w

    result = {}
    for cat, vals in cat_scores.items():
        if vals["total_weight"] > 0:
            avg = vals["weighted_score"] / vals["total_weight"]
        else:
            avg = 0.0
        for level, (lo, hi) in LEVEL_THRESHOLDS.items():
            if lo <= avg < hi:
                result[cat] = {"level": level, "score": round(avg, 1)}
                break
        else:
            result[cat] = {"level": "red", "score": round(avg, 1)}

    return result
