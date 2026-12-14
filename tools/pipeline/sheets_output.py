"""Write a pipeline run's results to a dated tab in the output Google Sheet.

Section order: hygiene panel -> weekly brief -> best posting times -> ranked
opportunities table -> drafts (each with its hygiene notes attached).
Optionally pings a Slack webhook on completion.
"""
import os
from datetime import datetime, timezone

import requests

from .config import load_config
from .sheets_client import get_or_create_tab, get_spreadsheet


def _append_rows(tab, rows: list):
    if rows:
        tab.append_rows(rows, value_input_option="RAW")


def write_run(hygiene_panel: dict, brief: dict, drafts: list, config: dict = None) -> str:
    config = config or load_config()
    spreadsheet = get_spreadsheet()
    tab_title = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    tab = get_or_create_tab(spreadsheet, tab_title, rows=2000, cols=10)

    rows = []

    rows.append(["HYGIENE PANEL"])
    cadence = hygiene_panel["cadence"]
    promo = hygiene_panel["promo_ratio"]
    rows.append(["Trailing 7-day engagements", cadence["trailing_week_count"], f"cap {cadence['cap']}", "OVER CAP" if cadence["over_cap"] else "ok"])
    rows.append(["Promo ratio (7d)", promo["ratio"], f"ceiling {promo['ceiling']}", "OVER CEILING" if promo["over_ceiling"] else "ok"])
    rows.append([])

    rows.append(["WEEKLY BRIEF"])
    rows.append(["Trending topics", ", ".join(brief.get("trending_topics", []))])
    rows.append(["Recurring pain points", ", ".join(brief.get("recurring_pain_points", []))])
    rows.append(["Objections", ", ".join(brief.get("objections", []))])
    for comp in brief.get("competitor_sentiment", []):
        rows.append([f"Competitor: {comp['competitor']}", "Praise: " + "; ".join(comp["praise"]), "Criticism: " + "; ".join(comp["criticism"])])
    rows.append([])

    rows.append(["BEST POSTING TIMES (UTC)"])
    rows.append(["Hour", "Avg engagement", "Sample size"])
    for slot in brief.get("best_posting_time_utc", []):
        rows.append([slot["hour_utc"], slot["avg_engagement"], slot["sample_size"]])
    rows.append([])

    rows.append(["RANKED OPPORTUNITIES"])
    rows.append(["Theme", "Score", "Breakdown"])
    for theme in brief.get("top_opportunities", []):
        rows.append([theme["label"], theme["score"], json_compact(theme["score_breakdown"])])
    rows.append([])

    rows.append(["DRAFTS"])
    for d in drafts:
        rows.append([f"r/{d['subreddit']}", d["permalink"], f"score {d['score']}"])
        rows.append(["Draft:", d["draft"]])
        rows.append(["Sources:", ", ".join(d["sources"])])
        cooldown = d["hygiene"]["cooldown"]
        cooldown_note = "IN COOLDOWN" if cooldown["in_cooldown"] else "ok"
        rows.append(["Hygiene:", cooldown_note, d["hygiene"]["rules_link"], d["hygiene"]["reminder"]])
        rows.append([])

    _append_rows(tab, rows)

    if config.get("slack_notify_on_completion"):
        _notify_slack(tab_title, len(drafts))

    return tab_title


def json_compact(d: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items())


def _notify_slack(tab_title: str, draft_count: int):
    webhook = os.environ.get("SLACK_WEBHOOK_URL")
    if not webhook:
        return
    requests.post(
        webhook,
        json={"text": f"Reddit research pipeline finished. Tab: {tab_title}. Drafts: {draft_count}."},
        timeout=10,
    )


def main():
    print("This module is invoked by tools/run_pipeline.py, not standalone.")


if __name__ == "__main__":
    main()
