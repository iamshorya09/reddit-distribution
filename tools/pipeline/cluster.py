"""Group relevant classified items into discussion themes.

Local sentence-embeddings + scikit-learn clustering -- no paid embedding API
needed, runs inside the pipeline job.
"""
from collections import Counter

from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering

from .config import load_config

_MODEL = None


def _get_model() -> SentenceTransformer:
    global _MODEL
    if _MODEL is None:
        _MODEL = SentenceTransformer("all-MiniLM-L6-v2")
    return _MODEL


def _item_text(item: dict) -> str:
    title = item.get("title") or ""
    return f"{title}\n{item['body']}".strip()


def cluster_items(classified_items: list, config: dict = None) -> list:
    config = config or load_config()
    floor = config["relevance_floor"]
    relevant = [
        item for item in classified_items if item["classification"]["relevance"] >= floor
    ]

    if not relevant:
        return []

    if len(relevant) == 1:
        return [_build_theme(0, relevant)]

    model = _get_model()
    embeddings = model.encode([_item_text(item) for item in relevant])

    clustering = AgglomerativeClustering(
        n_clusters=None, distance_threshold=0.9, metric="cosine", linkage="average"
    )
    labels = clustering.fit_predict(embeddings)

    themes_by_label = {}
    for label, item in zip(labels, relevant):
        themes_by_label.setdefault(int(label), []).append(item)

    return [
        _build_theme(label, items) for label, items in sorted(themes_by_label.items())
    ]


def _build_theme(theme_id: int, items: list) -> dict:
    topics = Counter(item["classification"]["topic"] for item in items if item["classification"]["topic"])
    label = topics.most_common(1)[0][0] if topics else items[0]["classification"]["topic"]
    return {"theme_id": theme_id, "label": label, "items": items}


def main():
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", nargs="?", help="JSON file of classified items (default: stdin)", default=None
    )
    args = parser.parse_args()

    raw = open(args.input).read() if args.input else sys.stdin.read()
    items = json.loads(raw)
    print(json.dumps(cluster_items(items), indent=2))


if __name__ == "__main__":
    main()
