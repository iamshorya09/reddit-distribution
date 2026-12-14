"""A/B content-angle tracker for owned channels (LinkedIn, X, blog) only.

This is explicitly NOT a Reddit posting mechanism. Track a content angle's
performance on owned channels; the single winning, human-reviewed angle is
what eventually gets posted to Reddit manually, via the draft/review workflow
in tools/pipeline/draft.py and workflows/reddit-distribution.md.
"""
from datetime import datetime, timezone

from .sheets_client import get_or_create_tab, get_spreadsheet

TAB_TITLE = "AB Content Tests"
HEADER = ["angle", "variant", "channel", "post_date", "engagement_metrics", "winner"]


def _get_tab():
    spreadsheet = get_spreadsheet()
    tab = get_or_create_tab(spreadsheet, TAB_TITLE)
    if not tab.row_values(1):
        tab.append_row(HEADER)
    return tab


def add_test(angle: str, variant: str, channel: str, post_date: str = None, engagement_metrics: str = "", winner: bool = False):
    tab = _get_tab()
    post_date = post_date or datetime.now(timezone.utc).date().isoformat()
    tab.append_row([angle, variant, channel, post_date, engagement_metrics, str(winner)])


def list_tests() -> list:
    tab = _get_tab()
    return tab.get_all_records()


def mark_winner(angle: str, variant: str):
    tab = _get_tab()
    records = tab.get_all_records()
    for i, row in enumerate(records, start=2):
        if row["angle"] == angle and row["variant"] == variant:
            tab.update_cell(i, HEADER.index("winner") + 1, "True")


def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--angle", required=True)
    p_add.add_argument("--variant", required=True)
    p_add.add_argument("--channel", required=True, choices=["linkedin", "x", "blog"])
    p_add.add_argument("--post-date", default=None)
    p_add.add_argument("--engagement-metrics", default="")
    p_add.set_defaults(func=lambda a: add_test(a.angle, a.variant, a.channel, a.post_date, a.engagement_metrics))

    p_list = sub.add_parser("list")
    p_list.set_defaults(func=lambda a: print(json.dumps(list_tests(), indent=2)))

    p_win = sub.add_parser("mark-winner")
    p_win.add_argument("--angle", required=True)
    p_win.add_argument("--variant", required=True)
    p_win.set_defaults(func=lambda a: mark_winner(a.angle, a.variant))

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
