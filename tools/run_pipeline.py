#!/usr/bin/env python3
"""Orchestrate the full Reddit research + drafting pipeline, end to end.

ingest -> classify -> cluster -> score -> synthesize -> hygiene -> draft -> sheets_output

Read-only Reddit access + human-reviewed manual posting only -- see README.md
for why this design exists. Nothing in this pipeline posts, comments, votes,
or logs into Reddit as a user.
"""
import argparse
import json
import sys

from pipeline.classify import classify_items
from pipeline.cluster import cluster_items
from pipeline.config import load_config
from pipeline.hygiene import build_hygiene_panel, load_posting_log
from pipeline.ingest_apify import fetch_items
from pipeline.score import score_themes
from pipeline.synthesize import build_brief


def run(lookback_days: int = None, dry_run: bool = False):
    config = load_config()

    print("Ingesting Reddit items...", file=sys.stderr)
    raw_items = fetch_items(config, lookback_days=lookback_days)
    print(f"  {len(raw_items)} items pulled", file=sys.stderr)

    print("Classifying...", file=sys.stderr)
    classified = classify_items(raw_items, config)

    print("Clustering into themes...", file=sys.stderr)
    themes = cluster_items(classified, config)
    print(f"  {len(themes)} themes", file=sys.stderr)

    print("Scoring themes...", file=sys.stderr)
    scored_themes = score_themes(themes, config)

    print("Synthesizing weekly brief...", file=sys.stderr)
    brief = build_brief(scored_themes, raw_items, config)

    if dry_run:
        posting_log = []
        hygiene_panel = build_hygiene_panel(posting_log, config)
    else:
        print("Loading posting log for hygiene checks...", file=sys.stderr)
        posting_log = load_posting_log(config=config)
        hygiene_panel = build_hygiene_panel(posting_log, config)

    print("Drafting replies for themes above threshold...", file=sys.stderr)
    from pipeline.draft import draft_themes

    drafts = draft_themes(scored_themes, config, posting_log)
    print(f"  {len(drafts)} drafts written", file=sys.stderr)

    if dry_run:
        output = {"hygiene_panel": hygiene_panel, "brief": brief, "drafts": drafts}
        print(json.dumps(output, indent=2, default=str))
        return

    from pipeline.sheets_output import write_run

    tab_title = write_run(hygiene_panel, brief, drafts, config)
    print(f"Wrote results to Sheet tab '{tab_title}'", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookback-days", type=int, default=None)
    parser.add_argument(
        "--dry-run", action="store_true", help="Skip Google Sheets write, print to stdout"
    )
    args = parser.parse_args()

    run(lookback_days=args.lookback_days, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
