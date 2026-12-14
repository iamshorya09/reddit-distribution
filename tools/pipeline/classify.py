"""Classify ingested Reddit items with a cheap/fast Claude model (Haiku 4.5).

Batches items into single requests (structured JSON output) to control cost,
per the pipeline spec. Tags: sentiment, intent, competitor mentioned, a 0-10
relevance-to-Zenskar score, and a short topic label.
"""
import json

import anthropic

from .config import load_config

BATCH_SIZE = 10

INTENTS = [
    "pain_point",
    "feature_request",
    "comparison",
    "question",
    "recommendation_request",
    "complaint",
    "other",
]

CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "classifications": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "sentiment": {
                        "type": "string",
                        "enum": ["positive", "neutral", "negative"],
                    },
                    "intent": {"type": "string", "enum": INTENTS},
                    "competitor_mentioned": {
                        "type": "string",
                        "description": "Competitor name if one is discussed, else empty string",
                    },
                    "relevance": {
                        "type": "integer",
                        "description": "0-10 relevance to Zenskar's product",
                    },
                    "topic": {"type": "string"},
                },
                "required": [
                    "index",
                    "sentiment",
                    "intent",
                    "competitor_mentioned",
                    "relevance",
                    "topic",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["classifications"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You classify Reddit posts/comments for relevance to Zenskar, an \
AI-native revenue automation platform (billing, revenue recognition, collections, \
usage-based metering, analytics) for B2B SaaS/cloud/fintech companies.

For each item, determine:
- sentiment: positive, neutral, or negative (about whatever topic the item discusses)
- intent: pain_point, feature_request, comparison, question, recommendation_request, \
complaint, or other
- competitor_mentioned: name of a billing/revenue competitor if discussed (Chargebee, \
Stripe Billing, Orb, Zuora, Maxio, Recurly, Metronome, Togai), else empty string
- relevance: 0-10, how relevant this item is to Zenskar's product (billing, revenue \
recognition, usage-based pricing, invoicing, collections, finance ops) -- 0 if unrelated
- topic: a short (3-6 word) topic label
"""


def _batch(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def classify_items(items: list, config: dict = None) -> list:
    config = config or load_config()
    client = anthropic.Anthropic()
    model = config["models"]["classify"]

    classified = []
    for batch in _batch(items, BATCH_SIZE):
        listing = "\n\n".join(
            f"[{i}] subreddit={item['subreddit']} kind={item['kind']}\n"
            f"title={item.get('title') or ''}\nbody={item['body'][:1500]}"
            for i, item in enumerate(batch)
        )
        response = client.messages.create(
            model=model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            output_config={"format": {"type": "json_schema", "schema": CLASSIFY_SCHEMA}},
            messages=[{"role": "user", "content": f"Classify these items:\n\n{listing}"}],
        )
        text = next(b.text for b in response.content if b.type == "text")
        result = json.loads(text)
        by_index = {c["index"]: c for c in result["classifications"]}

        for i, item in enumerate(batch):
            c = by_index.get(i, {})
            classified.append(
                {
                    **item,
                    "classification": {
                        "sentiment": c.get("sentiment", "neutral"),
                        "intent": c.get("intent", "other"),
                        "competitor_mentioned": c.get("competitor_mentioned") or None,
                        "relevance": c.get("relevance", 0),
                        "topic": c.get("topic", ""),
                    },
                }
            )

    return classified


def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", nargs="?", help="JSON file of items (default: stdin)", default=None
    )
    args = parser.parse_args()

    raw = open(args.input).read() if args.input else sys.stdin.read()
    items = json.loads(raw)
    print(json.dumps(classify_items(items), indent=2))


if __name__ == "__main__":
    main()
