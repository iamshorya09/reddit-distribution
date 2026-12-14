"""Posting-cadence hygiene checks -- a first-class guardrail, not an afterthought.

Reads the human-maintained "Posting Log" tab (date, subreddit, type, whether
Zenskar was mentioned, link) and surfaces warnings before every draft:
trailing-week engagement cap, promo ratio ceiling, per-subreddit cooldown.
This exists because the account has a prior ban history from over-automation
and needs conservative guardrails -- see README.md.
"""
from datetime import datetime, timedelta, timezone

from .config import load_config
from .sheets_client import get_spreadsheet, read_all_records


def _parse_date(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def load_posting_log(spreadsheet=None, config: dict = None) -> list:
    config = config or load_config()
    spreadsheet = spreadsheet or get_spreadsheet()
    return read_all_records(spreadsheet, config["posting_log_tab"])


def check_cadence(log: list, config: dict = None) -> dict:
    config = config or load_config()
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    trailing = [row for row in log if row.get("date") and _parse_date(row["date"]) >= cutoff]
    cap = config["hygiene"]["weekly_engagement_cap"]
    return {
        "trailing_week_count": len(trailing),
        "cap": cap,
        "over_cap": len(trailing) > cap,
    }


def check_promo_ratio(log: list, config: dict = None) -> dict:
    config = config or load_config()
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    trailing = [row for row in log if row.get("date") and _parse_date(row["date"]) >= cutoff]
    if not trailing:
        return {"ratio": 0.0, "ceiling": config["hygiene"]["promo_ratio_ceiling"], "over_ceiling": False}
    mentions = sum(1 for row in trailing if str(row.get("mentioned_zenskar", "")).lower() in ("true", "yes", "1"))
    ratio = mentions / len(trailing)
    ceiling = config["hygiene"]["promo_ratio_ceiling"]
    return {"ratio": round(ratio, 3), "ceiling": ceiling, "over_ceiling": ratio > ceiling}


def check_cooldown(log: list, subreddit: str, config: dict = None) -> dict:
    config = config or load_config()
    cooldown_days = config["hygiene"]["cooldown_days"]
    subreddit_rows = [
        row for row in log if row.get("subreddit", "").lower().lstrip("r/") == subreddit.lower().lstrip("r/")
    ]
    if not subreddit_rows:
        return {"last_posted": None, "days_since": None, "cooldown_days": cooldown_days, "in_cooldown": False}

    last_posted = max(_parse_date(row["date"]) for row in subreddit_rows if row.get("date"))
    days_since = (datetime.now(timezone.utc) - last_posted).days
    return {
        "last_posted": last_posted.date().isoformat(),
        "days_since": days_since,
        "cooldown_days": cooldown_days,
        "in_cooldown": days_since < cooldown_days,
    }


def rules_link(subreddit: str) -> str:
    name = subreddit.lstrip("r/")
    return f"https://www.reddit.com/r/{name}/about/rules/"


def build_hygiene_panel(log: list, config: dict = None) -> dict:
    config = config or load_config()
    return {
        "cadence": check_cadence(log, config),
        "promo_ratio": check_promo_ratio(log, config),
    }


def build_draft_hygiene_notes(log: list, subreddit: str, config: dict = None) -> dict:
    config = config or load_config()
    return {
        "cooldown": check_cooldown(log, subreddit, config),
        "rules_link": rules_link(subreddit),
        "reminder": (
            "Read the live thread and post manually from a normal logged-in session. "
            "Never on a schedule, never automated."
        ),
    }


def main():
    import json

    log = load_posting_log()
    print(json.dumps(build_hygiene_panel(log), indent=2))


if __name__ == "__main__":
    main()
