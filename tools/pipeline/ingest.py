"""Read-only Reddit ingest via PRAW.

Pulls posts + top comments from configured subreddits over a lookback
window, and flags competitor-name mentions. This is the only stage that
talks to Reddit, and it never authenticates as a user or writes anything --
`praw.Reddit(...)` is constructed with no username/password/refresh_token,
which puts the client in read-only mode.
"""
import os
import time

import praw

from .config import load_config

REDDIT_USER_AGENT = os.environ.get(
    "REDDIT_USER_AGENT", "reddit-distribution:zenskar:0.1 (by u/unknown)"
)


def get_reddit_client() -> praw.Reddit:
    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError(
            "REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET not set in .env. "
            "Create a 'script' app at https://www.reddit.com/prefs/apps."
        )
    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent=REDDIT_USER_AGENT,
    )
    reddit.read_only = True
    return reddit


def flag_competitors(text: str, competitors: list) -> list:
    if not text:
        return []
    lower = text.lower()
    return [c for c in competitors if c.lower() in lower]


def matches_relevance_keywords(text: str, keywords: list) -> bool:
    if not text:
        return False
    lower = text.lower()
    return any(k.lower() in lower for k in keywords)


def _post_to_item(post, competitors: list) -> dict:
    text = f"{post.title}\n{post.selftext or ''}"
    return {
        "post_id": post.fullname,
        "kind": "post",
        "subreddit": str(post.subreddit),
        "permalink": f"https://www.reddit.com{post.permalink}",
        "title": post.title,
        "body": post.selftext or "",
        "author": str(post.author) if post.author else "[deleted]",
        "created_utc": post.created_utc,
        "score": post.score,
        "num_comments": post.num_comments,
        "competitor_mentions": flag_competitors(text, competitors),
    }


def _comment_to_item(comment, competitors: list) -> dict:
    return {
        "post_id": comment.fullname,
        "kind": "comment",
        "subreddit": str(comment.subreddit),
        "permalink": f"https://www.reddit.com{comment.permalink}",
        "title": None,
        "body": comment.body or "",
        "author": str(comment.author) if comment.author else "[deleted]",
        "created_utc": comment.created_utc,
        "score": comment.score,
        "num_comments": None,
        "competitor_mentions": flag_competitors(comment.body or "", competitors),
    }


def fetch_items(config: dict = None, lookback_days: int = None) -> list:
    config = config or load_config()
    lookback_days = lookback_days or config["lookback_days"]
    cutoff = time.time() - lookback_days * 86400

    reddit = get_reddit_client()
    keywords = config["relevance_keywords"]
    competitors = config["competitors"]

    items = []
    for subreddit_name in config["subreddits"]:
        subreddit = reddit.subreddit(subreddit_name)
        for post in subreddit.new(limit=200):
            if post.created_utc < cutoff:
                break
            text = f"{post.title}\n{post.selftext or ''}"
            if not matches_relevance_keywords(text, keywords) and not flag_competitors(
                text, competitors
            ):
                continue
            items.append(_post_to_item(post, competitors))

            post.comments.replace_more(limit=0)
            for comment in post.comments[:20]:
                if comment.created_utc < cutoff:
                    continue
                if matches_relevance_keywords(
                    comment.body or "", keywords
                ) or flag_competitors(comment.body or "", competitors):
                    items.append(_comment_to_item(comment, competitors))

    return items


def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookback-days", type=int, default=None)
    args = parser.parse_args()

    items = fetch_items(lookback_days=args.lookback_days)
    print(json.dumps(items, indent=2))


if __name__ == "__main__":
    main()
