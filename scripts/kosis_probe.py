"""Check which Seoul district safety tables the KOSIS Open API returns.

Searches KOSIS for the crime and fire tables published by Seoul (orgId 201),
then fetches the latest year of each matching table and prints its structure
(classification names, item names, row count, sample rows). Nothing is saved.

Usage (from the project root):
    python -m scripts.kosis_probe
"""

import json
import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("KOSIS_API_KEY", "")
BASE = "https://kosis.kr/openapi"
SEOUL_ORG = "201"

SEARCHES = [
    ("crime", "5대 범죄"),
    ("crime", "범죄 발생"),
    ("crime", "범죄"),
    ("fire", "화재발생"),
    ("fire", "장소별 화재발생"),
]

UNQUOTED_KEY = re.compile(r'([{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:')


def get_json(url, params):
    """Return parsed JSON, or None after printing the raw body when it is not JSON."""
    r = requests.get(url, params=params, timeout=60)
    print(f"  HTTP {r.status_code}, {len(r.text)} chars")
    try:
        return r.json()
    except ValueError:
        pass
    # KOSIS returns JavaScript-style objects with unquoted keys
    try:
        return json.loads(UNQUOTED_KEY.sub(r'\1"\2":', r.text))
    except ValueError:
        print("  raw body:", r.text[:500].replace("\n", " "))
        return None


def search(name):
    data = get_json(f"{BASE}/statisticsSearch.do", {
        "method": "getList", "apiKey": API_KEY, "searchNm": name,
        "orgId": SEOUL_ORG, "resultCount": 20, "format": "json",
    })
    if not isinstance(data, list):
        print(f"  search error: {data}")
        return []
    return data


def fetch_latest(tbl_id, levels=4):
    """Try objL1..objL{levels} = ALL until the API accepts the request."""
    for n in range(1, levels + 1):
        params = {
            "method": "getList", "apiKey": API_KEY, "orgId": SEOUL_ORG, "tblId": tbl_id,
            "itmId": "ALL", "prdSe": "Y", "newEstPrdCnt": 1, "format": "json", "jsonVD": "Y",
        }
        for i in range(1, levels + 1):
            params[f"objL{i}"] = "ALL" if i <= n else ""
        data = get_json(f"{BASE}/Param/statisticsParameterData.do", params)
        if data is None:
            return n, data
        if isinstance(data, list):
            return n, data
        err = data.get("err") or data.get("errMsg")
        print(f"  objL1..objL{n}=ALL -> error {data.get('err')}: {data.get('errMsg')}")
        if str(err) != "20":
            return n, data
    return levels, data


def describe(rows):
    cols = sorted({k for row in rows for k in row})
    print(f"  rows: {len(rows)}")
    print(f"  columns: {cols}")
    for key in ("C1_NM", "C2_NM", "C3_NM", "ITM_NM", "PRD_DE", "UNIT_NM"):
        if key in cols:
            vals = sorted({row.get(key, "") for row in rows})
            shown = vals if len(vals) <= 30 else vals[:30] + [f"... ({len(vals)} values)"]
            print(f"  {key}: {shown}")
    for row in rows[:5]:
        print("  sample:", {k: row.get(k) for k in ("C1_NM", "C2_NM", "ITM_NM", "PRD_DE", "DT", "UNIT_NM") if k in row})


def main():
    if not API_KEY:
        raise SystemExit("KOSIS_API_KEY is not set in .env")

    candidates = {}
    seen = set()
    for tag, name in SEARCHES:
        print(f"[search] {name}")
        hits = search(name)
        for h in hits:
            tbl_id, tbl_nm = h.get("TBL_ID"), h.get("TBL_NM", "")
            if tbl_id in seen:
                continue
            seen.add(tbl_id)
            print(f"  {tbl_id} | {tbl_nm} | {h.get('STRT_PRD_DE')}~{h.get('END_PRD_DE')} | {h.get('MT_ATITLE', '')[-40:]}")
            if tag == "crime" and "범죄" in tbl_nm:
                candidates.setdefault(f"crime:{tbl_id}", tbl_id)
            if tag == "fire" and "화재발생" in tbl_nm and ("구별" in tbl_nm or "동별" in tbl_nm):
                candidates.setdefault(f"fire:{tbl_id}", tbl_id)
        print()

    for tag, tbl_id in candidates.items():
        print(f"[fetch] {tag}: {tbl_id}")
        levels, data = fetch_latest(tbl_id)
        if isinstance(data, list) and data:
            print(f"  accepted with objL1..objL{levels}=ALL")
            describe(data)
        else:
            print(f"  no data: {data}")
        print()


if __name__ == "__main__":
    main()
