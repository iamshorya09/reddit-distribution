"""Score each discussion theme 0-10, with a visible weighted breakdown.

Components (weights in config.yaml, default sum to 1.0):
- topical_relevance: mean classify-stage relevance / 10
- discussion_volume: min-max normalized item count across this run's themes
- intent_quality: mean per-item intent weight (config.yaml intent_weights)
- engagement: min-max normalized (score + num_comments) across this run's themes
- competitor_discussion: fraction of items in the theme mentioning a competitor
"""
from .config import load_config


def _normalize(values: list) -> list:
    lo, hi = min(values), max(values)
    if hi == lo:
        return [1.0 if hi > 0 else 0.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def _theme_engagement(theme: dict) -> float:
    return sum((item.get("score") or 0) + (item.get("num_comments") or 0) for item in theme["items"])


def score_themes(themes: list, config: dict = None) -> list:
    config = config or load_config()
    weights = config["scoring_weights"]
    intent_weights = config["intent_weights"]

    if not themes:
        return []

    volumes = [len(t["items"]) for t in themes]
    engagements = [_theme_engagement(t) for t in themes]
    norm_volumes = _normalize(volumes)
    norm_engagements = _normalize(engagements)

    scored = []
    for theme, norm_volume, norm_engagement in zip(themes, norm_volumes, norm_engagements):
        items = theme["items"]

        topical_relevance = sum(i["classification"]["relevance"] for i in items) / (10 * len(items))
        intent_quality = sum(
            intent_weights.get(i["classification"]["intent"], 0.2) for i in items
        ) / len(items)
        competitor_discussion = sum(
            1 for i in items if i["classification"].get("competitor_mentioned")
        ) / len(items)

        breakdown = {
            "topical_relevance": round(topical_relevance, 3),
            "discussion_volume": round(norm_volume, 3),
            "intent_quality": round(intent_quality, 3),
            "engagement": round(norm_engagement, 3),
            "competitor_discussion": round(competitor_discussion, 3),
        }
        final_score = 10 * sum(breakdown[k] * weights[k] for k in weights)

        scored.append(
            {
                **theme,
                "score": round(final_score, 2),
                "score_breakdown": breakdown,
            }
        )

    return sorted(scored, key=lambda t: t["score"], reverse=True)


def main():
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", nargs="?", help="JSON file of themes (default: stdin)", default=None
    )
    args = parser.parse_args()

    raw = open(args.input).read() if args.input else sys.stdin.read()
    themes = json.loads(raw)
    print(json.dumps(score_themes(themes), indent=2))


if __name__ == "__main__":
    main()
