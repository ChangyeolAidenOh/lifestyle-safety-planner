"""Minimal client for the KOSIS Open API (kosis.kr).

KOSIS answers with JavaScript-style objects whose keys are not quoted,
so responses are normalised before JSON parsing. Only the statistics
data endpoint is wrapped here.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import logging
import re

import requests

from config import KOSIS_API_KEY

logger = logging.getLogger(__name__)

BASE_URL = "https://kosis.kr/openapi"
UNQUOTED_KEY = re.compile(r'([{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:')


class KosisError(Exception):
    pass


def parse_response(text):
    """Parse standard JSON first, then the unquoted-key variant KOSIS sends."""
    try:
        return json.loads(text)
    except ValueError:
        return json.loads(UNQUOTED_KEY.sub(r'\1"\2":', text))


def fetch_table(org_id, tbl_id, year, levels=2, api_key=None):
    """Return all rows of one table for one year as a list of dicts.

    levels is the number of classification dimensions the table has;
    each is requested with ALL.
    """
    api_key = api_key or KOSIS_API_KEY
    if not api_key:
        raise KosisError("KOSIS_API_KEY is not set")

    params = {
        "method": "getList", "apiKey": api_key, "orgId": org_id, "tblId": tbl_id,
        "itmId": "ALL", "prdSe": "Y", "startPrdDe": year, "endPrdDe": year,
        "format": "json", "jsonVD": "Y",
    }
    for i in range(1, 9):
        params[f"objL{i}"] = "ALL" if i <= levels else ""

    r = requests.get(f"{BASE_URL}/Param/statisticsParameterData.do", params=params, timeout=120)
    r.raise_for_status()
    data = parse_response(r.text)
    if isinstance(data, dict):
        raise KosisError(f"{tbl_id} {year}: error {data.get('err')} {data.get('errMsg')}")
    return data
