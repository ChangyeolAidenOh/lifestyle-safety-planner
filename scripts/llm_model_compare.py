"""Compare Claude models on the personalized safety guide with fixed checks.

Sends the dashboard's guide prompt for the same 5 profiles to each model
and scores every output automatically:
  items_ok    every selected category is covered and no other category appears
  numbers_ok  every count/value sent (e.g. "318건") appears unchanged
  ranks_ok    every rank sent (e.g. "25개 구 중 가장", "25개 구 중 21번째") appears unchanged
  clean       no forbidden wording (premium, underwriting, sales pitch, risk score)
  complete    the response did not stop at max_tokens
plus tokens, cost and latency. Raw outputs go to data/eval/llm_model_compare.csv.

Without --run it only prints the plan and the estimated cost; no API call is made.
--models limits the run to some models; their rows replace earlier rows for the
same models in the CSV, other models' rows are kept.

Usage (from the project root):
    python -m scripts.llm_model_compare
    python -m scripts.llm_model_compare --run
    python -m scripts.llm_model_compare --run --models claude-opus-5-5
"""

import argparse
import re
import time
from pathlib import Path

import pandas as pd

from config import ANTHROPIC_API_KEY
from llm.backend import THINKING_OFF, AnthropicBackend, LLMUnavailable
from llm.guide_generator import CATEGORY_NAMES, UserProfile, generate_llm_guide, select_alerts
from pipeline.db import load_csv
from pipeline.safety_scorer import DISTRICT_CENTROIDS, LocationInput, compute_safety_summaries

# USD per million tokens (input, output)
MODELS = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

PROFILES = [
    ("강남구", "종로구", "car", "30s", "1person"),
    ("마포구", "중구", "subway", "20s", "1person"),
    ("노원구", "강남구", "bus", "40s", "family_with_kids"),
    ("송파구", "영등포구", "bicycle", "30s", "couple"),
    ("관악구", "구로구", "walk", "60+", "family_with_parents"),
]

DATASETS = {
    "traffic": "safety_traffic",
    "crime": "safety_crime",
    "flood": "safety_flood",
    "air_quality": "safety_air_quality",
    "medical_access": "safety_medical_access",
    "fire": "safety_fire",
}

FORBIDDEN = ["보험료", "인수심사", "가입", "위험 점수", "위험점수"]

# Estimate per call from the 2026-12-01 measurement on the default profile
EST_INPUT_TOKENS = 720
EST_OUTPUT_TOKENS = 330

VALUE_RE = re.compile(r"[\d,]+(?:\.\d+)?(?:건|곳|㎍/㎥)")
RANK_RE = re.compile(r"\d+개 구 중 (?:가장|\d+번째)")

OUT_PATH = Path("data/eval/llm_model_compare.csv")


def score_output(text, alerts):
    selected = {CATEGORY_NAMES[s.category] for s in alerts}
    others = set(CATEGORY_NAMES.values()) - selected
    values = [v for s in alerts for v in VALUE_RE.findall(s.detail)]
    ranks = [r for s in alerts for r in RANK_RE.findall(s.detail)]
    return {
        "items_ok": all(n in text for n in selected) and not any(n in text for n in others),
        "numbers_ok": all(v in text for v in values),
        "ranks_ok": all(r in text for r in ranks),
        "clean": not any(w in text for w in FORBIDDEN),
    }


def build_cases():
    datasets = {cat: load_csv(name) for cat, name in DATASETS.items()}
    cases = []
    for i, (home, work, transport, age, family) in enumerate(PROFILES, start=1):
        locations = [
            LocationInput("home", *DISTRICT_CENTROIDS[home], home),
            LocationInput("work", *DISTRICT_CENTROIDS[work], work),
        ]
        summaries = compute_safety_summaries(locations, datasets)
        profile = UserProfile(home_area=home, work_area=work, transport_mode=transport,
                              age_group=age, family_info=family)
        cases.append((i, profile, summaries, select_alerts(summaries)))
    return cases


def print_plan(cases, models):
    print(f"profiles: {len(cases)}, models: {len(models)}, calls: {len(cases) * len(models)}")
    total = 0.0
    for model in models:
        p_in, p_out = MODELS[model]
        est = len(cases) * (EST_INPUT_TOKENS * p_in + EST_OUTPUT_TOKENS * p_out) / 1_000_000
        total += est
        note = "" if model in THINKING_OFF else " plus thinking tokens (cannot be turned off on this model)"
        print(f"  {model}: about ${est:.4f}{note}")
    print(f"estimated total: about ${total:.4f}")
    for i, profile, _, alerts in cases:
        print(f"  profile {i} {profile.home_area} -> {profile.work_area}: "
              + ", ".join(f"{CATEGORY_NAMES[s.category]}({s.location_type}, {s.level})" for s in alerts))


def run(cases, models):
    rows = []
    for model in models:
        p_in, p_out = MODELS[model]
        for i, profile, summaries, alerts in cases:
            backend = AnthropicBackend(ANTHROPIC_API_KEY, model)
            row = {"model": model, "profile": i, "home": profile.home_area, "work": profile.work_area,
                   "n_items_sent": len(alerts)}
            start = time.time()
            try:
                outputs = generate_llm_guide(profile, summaries, backend)
            except LLMUnavailable as e:
                row.update({"error": str(e)[:300]})
                rows.append(row)
                print(f"{model} profile {i}: error, skipping this model")
                break
            text = outputs[0].content if outputs else ""
            usage = backend.usage
            row.update(score_output(text, alerts))
            row.update({
                "complete": backend.last_stop_reason != "max_tokens",
                "input_tokens": usage["input_tokens"],
                "output_tokens": usage["output_tokens"],
                "cost_usd": (usage["input_tokens"] * p_in + usage["output_tokens"] * p_out) / 1_000_000,
                "latency_s": round(time.time() - start, 2),
                "output": text,
            })
            rows.append(row)
            print(f"{model} profile {i}: done")
    return pd.DataFrame(rows)


def summarize(df):
    checks = ["items_ok", "numbers_ok", "ranks_ok", "clean", "complete"]
    ok = df.dropna(subset=["output"]) if "output" in df else df.iloc[0:0]
    if ok.empty:
        print("no successful calls")
        return
    summary = ok.groupby("model").agg(
        n=("profile", "count"),
        **{c: (c, "sum") for c in checks},
        mean_output_tokens=("output_tokens", "mean"),
        cost_per_click=("cost_usd", "mean"),
        total_cost=("cost_usd", "sum"),
        mean_latency_s=("latency_s", "mean"),
    ).reindex([m for m in MODELS if m in set(ok["model"])])
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(summary.round(5))
    print(f"total cost: ${ok['cost_usd'].sum():.4f}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true", help="make the API calls")
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS),
                        help="models to run (default: all)")
    args = parser.parse_args()

    cases = build_cases()
    print_plan(cases, args.models)
    if not args.run:
        print("plan only; add --run to call the API")
        return
    if not ANTHROPIC_API_KEY:
        raise SystemExit("ANTHROPIC_API_KEY is not set in .env")

    df = run(cases, args.models)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        old = pd.read_csv(OUT_PATH)
        df = pd.concat([old[~old["model"].isin(args.models)], df], ignore_index=True)
    df.to_csv(OUT_PATH, index=False, encoding="utf-8-sig")
    print(f"saved {OUT_PATH}")
    summarize(df)


if __name__ == "__main__":
    main()
