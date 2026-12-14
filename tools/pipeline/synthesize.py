"""Synthesize the weekly brief and compute the best-posting-time estimate.

The qualitative brief (trending topics, pain points, objections, competitor
sentiment, top opportunities) is a single cheap-model summarization call over
the scored themes. Best posting time is computed programmatically from when
high-engagement raw items actually landed (hour, UTC) -- no model needed.
"""
import json
from collections import defaultdict
from datetime import datetime, timezone

import anthropic

from .config import load_config

SYNTHESIZE_SCHEMA = {
    "type": "object",
    "properties": {
        "trending_topics": {"type": "array", "items": {"type": "string"}},
        "recurring_pain_points": {"type": "array", "items": {"type": "string"}},
        "objections": {"type": "array", "items": {"type": "string"}},
        "competitor_sentiment": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "competitor": {"type": "string"},
                    "praise": {"type": "array", "items": {"type": "string"}},
                    "criticism": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["competitor", "praise", "criticism"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["trending_topics", "recurring_pain_points", "objections", "competitor_sentiment"],
    "additionalProperties": False,
}


def compute_best_posting_time(raw_items: list, top_n: int = 5) -> list:
    engagement_by_hour = defaultdict(list)
    for item in raw_items:
        hour = datetime.fromtimestamp(item["created_utc"], tz=timezone.utc).hour
        engagement = (item.get("score") or 0) + (item.get("num_comments") or 0)
        engagement_by_hour[hour].append(engagement)

    ranked = sorted(
        (
            {"hour_utc": hour, "avg_engagement": round(sum(vals) / len(vals), 1), "sample_size": len(vals)}
            for hour, vals in engagement_by_hour.items()
        ),
        key=lambda x: x["avg_engagement"],
        reverse=True,
    )
    return ranked[:top_n]


def build_brief(scored_themes: list, raw_items: list, config: dict = None) -> dict:
    config = config or load_config()

    if not scored_themes:
        return {
            "trending_topics": [],
            "recurring_pain_points": [],
            "objections": [],
            "competitor_sentiment": [],
            "top_opportunities": [],
            "best_posting_time_utc": compute_best_posting_time(raw_items),
        }

    client = anthropic.Anthropic()
    theme_summary = "\n\n".join(
        f"Theme: {t['label']} (score {t['score']}/10)\n"
        + "\n".join(f"- {i.get('title') or i['body'][:200]}" for i in t["items"][:5])
        for t in scored_themes
    )

    response = client.messages.create(
        model=config["models"]["classify"],
        max_tokens=2048,
        system=(
            "Summarize these Reddit discussion themes about billing/revenue "
            "automation for a weekly marketing brief. Identify trending topics, "
            "recurring pain points, common objections/hesitations, and "
            "competitor sentiment (who's praised/criticized and why)."
        ),
        output_config={"format": {"type": "json_schema", "schema": SYNTHESIZE_SCHEMA}},
        messages=[{"role": "user", "content": theme_summary}],
    )
    text = next(b.text for b in response.content if b.type == "text")
    summary = json.loads(text)

    threshold = config["draft_threshold"]
    top_opportunities = [t for t in scored_themes if t["score"] >= threshold]

    return {
        **summary,
        "top_opportunities": top_opportunities,
        "best_posting_time_utc": compute_best_posting_time(raw_items),
    }


def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("themes", help="JSON file of scored themes")
    parser.add_argument("raw_items", help="JSON file of raw ingested items")
    args = parser.parse_args()

    themes = json.loads(open(args.themes).read())
    raw_items = json.loads(open(args.raw_items).read())
    print(json.dumps(build_brief(themes, raw_items), indent=2))


if __name__ == "__main__":
    main()
