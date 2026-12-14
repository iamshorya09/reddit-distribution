"""Draft Reddit post/comment replies for themes that cleared the score threshold.

Uses a stronger Claude model (Sonnet 5) with the web_search tool so any
factual, pricing, or competitor claim is checked against current information
rather than the model's training data. Every draft is written for human
review -- this module never posts anything and has no knowledge of how to.
"""
import json

import anthropic

from .config import load_brand_context, load_config
from .hygiene import build_draft_hygiene_notes

WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search"}


def build_system_prompt(brand: dict, disclosure_text: str) -> str:
    return f"""You draft Reddit posts and comments for Zenskar.

{brand['one_liner']}

Pain points Zenskar addresses:
{chr(10).join('- ' + p for p in brand['pain_points'])}

Voice guidance:
{brand['voice_guidance']}

Rules:
- Lead with genuinely helpful, practitioner-voice content. Never lead with a pitch.
- Mention Zenskar only when it is a direct, honest answer to the pain point in the thread. If it isn't, don't mention it at all -- a helpful non-promotional reply is still worth posting.
- If you mention Zenskar, include this exact disclosure line on its own line: "{disclosure_text}"
- No marketing language, no emoji, no hard selling.
- Use the web_search tool to verify any factual, pricing, or competitor claim before including it -- do not rely on training data for anything time-sensitive.
- After the draft, add a "Sources used:" section listing URLs you actually checked (omit this section if you made no claims needing verification).
- After that, add a "Double-check before posting:" section noting anything the human reviewer should verify (e.g. a pricing detail, whether a competitor feature still exists as described).
"""


def _run_with_pause_handling(client, **kwargs):
    messages = kwargs.pop("messages")
    response = client.messages.create(messages=messages, **kwargs)
    while response.stop_reason == "pause_turn":
        messages = messages + [{"role": "assistant", "content": response.content}]
        response = client.messages.create(messages=messages, **kwargs)
    return response


def draft_for_theme(theme: dict, brand: dict, config: dict, posting_log: list = None) -> dict:
    client = anthropic.Anthropic()
    system = build_system_prompt(brand, config["disclosure_text"])

    representative = max(theme["items"], key=lambda i: i["classification"]["relevance"])
    user_prompt = f"""Thread context:
Subreddit: r/{representative['subreddit']}
Permalink: {representative['permalink']}
Title: {representative.get('title') or '(comment, no title)'}
Body: {representative['body']}
Intent: {representative['classification']['intent']}
Topic: {representative['classification']['topic']}
Competitor mentioned: {representative['classification'].get('competitor_mentioned') or 'none'}

Draft a reply for this thread following your system instructions."""

    response = _run_with_pause_handling(
        client,
        model=config["models"]["draft"],
        max_tokens=4096,
        system=system,
        tools=[WEB_SEARCH_TOOL],
        messages=[{"role": "user", "content": user_prompt}],
    )

    draft_text = "".join(b.text for b in response.content if b.type == "text")
    sources = []
    for block in response.content:
        if block.type == "web_search_tool_result" and isinstance(block.content, list):
            for result in block.content:
                url = getattr(result, "url", None)
                if url:
                    sources.append(url)

    hygiene_notes = build_draft_hygiene_notes(posting_log or [], representative["subreddit"], config)

    return {
        "theme_id": theme["theme_id"],
        "post_id": representative["post_id"],
        "permalink": representative["permalink"],
        "subreddit": representative["subreddit"],
        "score": theme.get("score"),
        "draft": draft_text,
        "sources": sources,
        "hygiene": hygiene_notes,
    }


def draft_themes(themes: list, config: dict = None, posting_log: list = None) -> list:
    config = config or load_config()
    brand = load_brand_context()
    threshold = config["draft_threshold"]
    max_drafts = config["max_drafts_per_run"]

    eligible = [t for t in themes if t.get("score", 0) >= threshold][:max_drafts]
    return [draft_for_theme(theme, brand, config, posting_log) for theme in eligible]


def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("themes", help="JSON file of scored themes")
    args = parser.parse_args()

    themes = json.loads(open(args.themes).read())
    print(json.dumps(draft_themes(themes), indent=2))


if __name__ == "__main__":
    main()
