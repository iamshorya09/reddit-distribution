#!/usr/bin/env python3
"""Manage the local Reddit reply review queue (review-queue/queue.json).

This is the audit trail of draft replies: what was drafted, its status
(pending_review -> approved -> posted, or skipped), and why. It complements
the Zenskar MCP reddit_mark_engaged call (which only records that a candidate
was engaged, not the draft text or review history).

Usage:
    python tools/queue_draft.py add --post-id t3_abc123 --permalink /r/foo/... \
        --subreddit r/foo --bucket lead_signal --draft "reply text"
    python tools/queue_draft.py list [--status pending_review]
    python tools/queue_draft.py update --post-id t3_abc123 --status posted \
        --comment-url https://reddit.com/... --note "posted"
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

QUEUE_PATH = Path(__file__).resolve().parent.parent / "review-queue" / "queue.json"


def load_queue() -> list:
    if not QUEUE_PATH.exists():
        return []
    return json.loads(QUEUE_PATH.read_text())


def save_queue(queue: list) -> None:
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_PATH.write_text(json.dumps(queue, indent=2))


def cmd_add(args):
    queue = load_queue()
    if any(item["post_id"] == args.post_id for item in queue):
        print(f"post_id {args.post_id} already queued; use update instead", file=sys.stderr)
        sys.exit(1)
    queue.append(
        {
            "post_id": args.post_id,
            "permalink": args.permalink,
            "subreddit": args.subreddit,
            "bucket": args.bucket,
            "draft": args.draft,
            "status": "pending_review",
            "comment_url": None,
            "note": None,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
    )
    save_queue(queue)
    print(f"queued {args.post_id}")


def cmd_list(args):
    queue = load_queue()
    if args.status:
        queue = [item for item in queue if item["status"] == args.status]
    print(json.dumps(queue, indent=2))


def cmd_update(args):
    queue = load_queue()
    for item in queue:
        if item["post_id"] == args.post_id:
            item["status"] = args.status
            if args.comment_url:
                item["comment_url"] = args.comment_url
            if args.note:
                item["note"] = args.note
            item["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            save_queue(queue)
            print(f"updated {args.post_id} -> {args.status}")
            return
    print(f"post_id {args.post_id} not found in queue", file=sys.stderr)
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--post-id", required=True)
    p_add.add_argument("--permalink", required=True)
    p_add.add_argument("--subreddit", required=True)
    p_add.add_argument("--bucket", required=True)
    p_add.add_argument("--draft", required=True)
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list")
    p_list.add_argument("--status", default=None)
    p_list.set_defaults(func=cmd_list)

    p_update = sub.add_parser("update")
    p_update.add_argument("--post-id", required=True)
    p_update.add_argument(
        "--status", required=True, choices=["pending_review", "approved", "posted", "skipped"]
    )
    p_update.add_argument("--comment-url", default=None)
    p_update.add_argument("--note", default=None)
    p_update.set_defaults(func=cmd_update)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
