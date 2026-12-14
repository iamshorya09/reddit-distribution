#!/usr/bin/env python3
"""Fetch a Reddit thread's post + top comments via Reddit's OAuth API
(read-only, script-app credentials).

Reddit blocks anonymous requests to the public .json endpoints from most
cloud/datacenter IPs, so this uses a client_credentials token against a
"script" type app instead (REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET in .env).
Create a free app at https://www.reddit.com/prefs/apps ("script" type,
no redirect URI needed) — read-only access, no posting permissions required.

Usage:
    python tools/fetch_reddit_thread.py <permalink-or-url> [--max-comments N]
"""
import argparse
import json
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

REDDIT_USER_AGENT = os.environ.get(
    "REDDIT_USER_AGENT", "reddit-distribution:zenskar:0.1 (by u/unknown)"
)
REDDIT_CLIENT_ID = os.environ.get("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = os.environ.get("REDDIT_CLIENT_SECRET")


def get_access_token() -> str:
    if not REDDIT_CLIENT_ID or not REDDIT_CLIENT_SECRET:
        raise RuntimeError(
            "REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET not set in .env. "
            "Create a 'script' app at https://www.reddit.com/prefs/apps "
            "and add its client id + secret to .env."
        )
    resp = requests.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": REDDIT_USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def normalize_path(permalink_or_url: str) -> str:
    path = permalink_or_url.strip()
    if path.startswith("http"):
        path = "/" + path.split("://", 1)[1].split("/", 1)[1]
    path = path.split("?")[0].rstrip("/")
    if not path.endswith(".json"):
        path += ".json"
    return path


def flatten_comments(children, depth=0, max_comments=15, out=None):
    if out is None:
        out = []
    for child in children:
        if len(out) >= max_comments:
            break
        if child.get("kind") != "t1":
            continue
        data = child["data"]
        if data.get("body") in (None, "[deleted]", "[removed]"):
            continue
        out.append(
            {
                "depth": depth,
                "author": data.get("author"),
                "score": data.get("score"),
                "body": data.get("body"),
            }
        )
        replies = data.get("replies")
        if isinstance(replies, dict):
            flatten_comments(
                replies["data"]["children"], depth + 1, max_comments, out
            )
    return out


def fetch_thread(permalink_or_url: str, max_comments: int = 15) -> dict:
    token = get_access_token()
    path = normalize_path(permalink_or_url)
    resp = requests.get(
        f"https://oauth.reddit.com{path}",
        headers={
            "User-Agent": REDDIT_USER_AGENT,
            "Authorization": f"Bearer {token}",
        },
        timeout=15,
    )
    resp.raise_for_status()
    payload = resp.json()

    post_data = payload[0]["data"]["children"][0]["data"]
    comments_root = payload[1]["data"]["children"]

    return {
        "subreddit": post_data.get("subreddit_name_prefixed"),
        "title": post_data.get("title"),
        "author": post_data.get("author"),
        "selftext": post_data.get("selftext"),
        "score": post_data.get("score"),
        "num_comments": post_data.get("num_comments"),
        "permalink": "https://www.reddit.com" + post_data.get("permalink", ""),
        "comments": flatten_comments(comments_root, max_comments=max_comments),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("permalink", help="Reddit permalink or full URL")
    parser.add_argument("--max-comments", type=int, default=15)
    args = parser.parse_args()

    try:
        thread = fetch_thread(args.permalink, args.max_comments)
    except (requests.HTTPError, RuntimeError) as e:
        print(f"Error fetching thread: {e}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(thread, indent=2))


if __name__ == "__main__":
    main()
