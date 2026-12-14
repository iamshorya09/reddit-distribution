"""Read-only Reddit ingest via Apify's `trudax/reddit-scraper-lite` actor.

Replaces `ingest.py` (PRAW + Reddit OAuth), which requires a Reddit developer
app -- out of scope per this project's rules (no Reddit API credentials, no
PRAW, no Reddit login). Apify reads public Reddit search/listing pages
through its own scraping infrastructure; no Reddit account or login is ever
used, here or by the actor.

Requires APIFY_API_TOKEN in .env (from the user's own Apify account -- see
.env.example for the signup link). Never authenticates to Reddit. Never
writes, votes, comments, or posts -- read-only by construction, same as the
PRAW version was.

Billing note (found 2026-07-15): this actor charges PAID_ACTORS_PER_EVENT --
roughly $0.12/run, not proportional to compute time or item count. The first
version of this script called the actor once per subreddit (8 runs/session,
~$1/session). It now issues ONE run covering all subreddits via `startUrls`,
so a full research session costs ~1 paid event instead of 8. Don't revert to
a per-subreddit loop without re-checking cost.

Guardrails (see config.yaml `apify` section): capped total items per run,
invoked manually per research session -- never on a schedule or loop.
"""
import os
import time
from urllib.parse import quote_plus

import requests

from .config import load_config

APIFY_BASE_URL = "https://api.apify.com/v2"
ACTOR_ID = "trudax~reddit-scraper-lite"


def _get_token() -> str:
    token = os.environ.get("APIFY_API_TOKEN")
    if not token:
        raise RuntimeError(
            "APIFY_API_TOKEN not set in .env. Sign up at https://apify.com "
            "(your own account), grab your token from Settings > Integrations, "
            "and add it to .env. See .env.example."
        )
    return token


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


def _build_search_urls(subreddits: list, search_query: str, time_filter: str) -> list:
    encoded_query = quote_plus(search_query)
    urls = []
    for subreddit in subreddits:
        url = (
            f"https://www.reddit.com/r/{subreddit}/search/"
            f"?q={encoded_query}&restrict_sr=1&sort=new&t={time_filter}"
        )
        urls.append({"url": url})
    return urls


def _run_actor_and_wait(
    payload: dict,
    poll_seconds: int = 8,
    max_wait_seconds: int = 1200,
) -> list:
    """Start the actor run async and poll for completion, instead of the
    run-sync-get-dataset-items endpoint -- a full multi-subreddit search+
    comments pull routinely takes longer than that endpoint's fixed timeout.

    Polling tolerates transient errors (2026-07-22 fix): a single 502 or
    dropped connection on a status poll previously killed the whole client
    while the PAID actor run kept going on Apify's side -- this happened
    twice for real (a local SSL timeout on 07-15, a gateway 502 on 07-22),
    orphaning runs that then had to be recovered by hand. Status polls are
    idempotent and free, so retrying them is safe and correct. This is NOT
    aggressive retrying against a block: if the run itself fails or Apify
    keeps erroring past the tolerance, we still stop and report.
    max_wait raised 420 -> 1200 for the 18-subreddit/400-item runs, which
    routinely exceed 7 minutes."""
    token = _get_token()
    start_resp = requests.post(
        f"{APIFY_BASE_URL}/acts/{ACTOR_ID}/runs",
        params={"token": token},
        json=payload,
        timeout=30,
    )
    start_resp.raise_for_status()
    run = start_resp.json()["data"]
    run_id = run["id"]

    elapsed = 0
    consecutive_poll_failures = 0
    status = run["status"]
    while status in ("READY", "RUNNING") and elapsed < max_wait_seconds:
        time.sleep(poll_seconds)
        elapsed += poll_seconds
        try:
            status_resp = requests.get(
                f"{APIFY_BASE_URL}/actor-runs/{run_id}",
                params={"token": token},
                timeout=30,
            )
            status_resp.raise_for_status()
        except (requests.RequestException, OSError) as exc:
            consecutive_poll_failures += 1
            if consecutive_poll_failures >= 5:
                raise RuntimeError(
                    f"5 consecutive status-poll failures for Apify run "
                    f"{run_id} (last: {exc}). The run may still be going -- "
                    f"recover it at https://console.apify.com/actors/runs/{run_id} "
                    f"rather than starting (and paying for) a new one."
                ) from exc
            continue
        consecutive_poll_failures = 0
        run = status_resp.json()["data"]
        status = run["status"]

    if status != "SUCCEEDED":
        raise RuntimeError(
            f"Apify run ended with status={status} after {elapsed}s "
            f"(run id {run_id}). Not retrying automatically -- check "
            f"https://console.apify.com/actors/runs/{run_id} for details."
        )

    dataset_id = run["defaultDatasetId"]
    items_resp = requests.get(
        f"{APIFY_BASE_URL}/datasets/{dataset_id}/items",
        params={"token": token, "format": "json"},
        timeout=60,
    )
    items_resp.raise_for_status()
    return items_resp.json()


def _dataset_item_to_item(raw: dict, competitors: list) -> dict:
    kind = "comment" if raw.get("dataType") == "comment" else "post"
    title = raw.get("title") if kind == "post" else None
    body = raw.get("body") or ""
    text = f"{title or ''}\n{body}"
    created = raw.get("createdAt")
    created_utc = None
    if created:
        try:
            created_utc = time.mktime(time.strptime(created[:19], "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, TypeError):
            created_utc = None
    return {
        "post_id": raw.get("id") or raw.get("parsedId"),
        "kind": kind,
        "subreddit": raw.get("communityName", "").lstrip("r/"),
        "permalink": raw.get("url"),
        "title": title,
        "body": body,
        "author": raw.get("username") or "[deleted]",
        "created_utc": created_utc,
        "score": raw.get("upVotes"),
        "num_comments": raw.get("numberOfComments") if kind == "post" else None,
        "competitor_mentions": flag_competitors(text, competitors),
    }


def fetch_items(config: dict = None, lookback_days: int = None) -> list:
    """Fetch items for every configured subreddit in a SINGLE Apify run
    (one `startUrls` entry per subreddit), rather than one run per
    subreddit -- this actor bills per run (~$0.12/event), so consolidating
    turns an 8-subreddit session into ~1 paid event instead of 8."""
    config = config or load_config()
    lookback_days = lookback_days or config.get("lookback_days", 7)
    apify_cfg = config.get("apify", {})
    max_items_total = apify_cfg.get("max_items_total", 150)

    time_filter = "week" if lookback_days <= 7 else "month"
    keywords = config["relevance_keywords"]
    competitors = config["competitors"]
    subreddits = config["subreddits"]
    search_query = " OR ".join(f'"{k}"' if " " in k else k for k in keywords[:8])

    start_urls = _build_search_urls(subreddits, search_query, time_filter)
    payload = {
        "startUrls": start_urls,
        "searchPosts": True,
        "searchComments": True,
        "sort": "new",
        "time": time_filter,
        "maxItems": max_items_total,
        "maxPostCount": max_items_total,
        "maxComments": 20,
        "includeNSFW": False,
    }

    raw_items = _run_actor_and_wait(payload)
    return [_dataset_item_to_item(raw, competitors) for raw in raw_items]


def recover_run(run_id: str, config: dict = None) -> list:
    """Fetch the dataset of an already-started (possibly orphaned) run by
    id, WITHOUT starting a new paid run. Waits if it's still running.
    Added 2026-07-22 after twice recovering orphaned runs by hand."""
    config = config or load_config()
    token = _get_token()
    while True:
        resp = requests.get(
            f"{APIFY_BASE_URL}/actor-runs/{run_id}",
            params={"token": token},
            timeout=30,
        )
        resp.raise_for_status()
        run = resp.json()["data"]
        if run["status"] not in ("READY", "RUNNING"):
            break
        time.sleep(10)
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Run {run_id} ended with status={run['status']}")
    items_resp = requests.get(
        f"{APIFY_BASE_URL}/datasets/{run['defaultDatasetId']}/items",
        params={"token": token, "format": "json"},
        timeout=60,
    )
    items_resp.raise_for_status()
    competitors = config["competitors"]
    return [_dataset_item_to_item(raw, competitors) for raw in items_resp.json()]


def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookback-days", type=int, default=None)
    parser.add_argument(
        "--recover-run-id",
        default=None,
        help="Fetch an existing run's dataset by id instead of starting a new paid run",
    )
    args = parser.parse_args()

    if args.recover_run_id:
        items = recover_run(args.recover_run_id)
    else:
        items = fetch_items(lookback_days=args.lookback_days)
    print(json.dumps(items, indent=2))


if __name__ == "__main__":
    main()
