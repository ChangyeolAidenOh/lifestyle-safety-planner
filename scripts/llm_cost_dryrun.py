"""Measure real token usage and cost of one '맞춤 가이드 생성' click.

Sends the same prompt the dashboard sends for the default profile
(home 강남구, work 종로구) to ANTHROPIC_MODEL once, then prints the
generated text, token counts and the cost per click.

Usage (from the project root):
    python -m scripts.llm_cost_dryrun
"""

from config import ANTHROPIC_MODEL
from llm.backend import AnthropicBackend
from llm.guide_generator import UserProfile, generate_llm_guide
from pipeline.db import load_csv
from pipeline.safety_scorer import DISTRICT_CENTROIDS, LocationInput, compute_safety_summaries

# USD per million tokens (input, output)
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

DATASETS = {
    "traffic": "safety_traffic",
    "crime": "safety_crime",
    "flood": "safety_flood",
    "air_quality": "safety_air_quality",
    "medical_access": "safety_medical_access",
    "fire": "safety_fire",
}


def main():
    backend = AnthropicBackend.from_config()
    if not backend.is_available():
        raise SystemExit("ANTHROPIC_API_KEY is not set in .env")
    if ANTHROPIC_MODEL not in PRICES:
        raise SystemExit(f"no price entry for {ANTHROPIC_MODEL}")

    datasets = {cat: load_csv(name) for cat, name in DATASETS.items()}
    locations = [
        LocationInput("home", *DISTRICT_CENTROIDS["강남구"], "강남구"),
        LocationInput("work", *DISTRICT_CENTROIDS["종로구"], "종로구"),
    ]
    summaries = compute_safety_summaries(locations, datasets)
    profile = UserProfile(
        home_area="강남구", work_area="종로구",
        transport_mode="car", age_group="30s", family_info="1person",
    )

    outputs = generate_llm_guide(profile, summaries, backend)

    for g in outputs:
        print(f"[{g.guide_type}]")
        print(g.content)
        print()

    usage = backend.usage
    price_in, price_out = PRICES[ANTHROPIC_MODEL]
    cost = (usage["input_tokens"] * price_in + usage["output_tokens"] * price_out) / 1_000_000
    print(f"model: {ANTHROPIC_MODEL}")
    print(f"calls: {usage['calls']}, input tokens: {usage['input_tokens']}, "
          f"output tokens: {usage['output_tokens']}")
    print(f"cost per click: ${cost:.6f}")
    if cost:
        print(f"clicks per $1: {int(1 / cost)}")


if __name__ == "__main__":
    main()
