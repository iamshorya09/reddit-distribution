#!/usr/bin/env python3
"""Manage the owned-content index (content-library/index.json) used by the
distribution workflow to match a Reddit candidate's pain points/persona to a
piece of existing Zenskar content worth sharing (blog post, comparison page,
changelog, etc.).

Usage:
    python tools/content_library.py add --title "..." --url "https://..." \
        --type blog --tags usage-based-billing,metering
    python tools/content_library.py list
    python tools/content_library.py search --tag usage-based-billing
"""
import argparse
import json
import sys
from pathlib import Path

LIBRARY_PATH = Path(__file__).resolve().parent.parent / "content-library" / "index.json"


def load_library() -> list:
    if not LIBRARY_PATH.exists():
        return []
    return json.loads(LIBRARY_PATH.read_text())


def save_library(library: list) -> None:
    LIBRARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIBRARY_PATH.write_text(json.dumps(library, indent=2))


def cmd_add(args):
    library = load_library()
    if any(item["url"] == args.url for item in library):
        print(f"url already in library: {args.url}", file=sys.stderr)
        sys.exit(1)
    library.append(
        {
            "title": args.title,
            "url": args.url,
            "type": args.type,
            "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
        }
    )
    save_library(library)
    print(f"added: {args.title}")


def cmd_list(args):
    print(json.dumps(load_library(), indent=2))


def cmd_search(args):
    library = load_library()
    matches = [item for item in library if args.tag in item.get("tags", [])]
    print(json.dumps(matches, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--type", required=True, choices=["blog", "comparison", "changelog", "docs", "other"])
    p_add.add_argument("--tags", required=True, help="comma-separated tags/pain points")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list")
    p_list.set_defaults(func=cmd_list)

    p_search = sub.add_parser("search")
    p_search.add_argument("--tag", required=True)
    p_search.set_defaults(func=cmd_search)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
