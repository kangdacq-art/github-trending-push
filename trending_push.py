#!/usr/bin/env python3
"""Fetch GitHub Trending repositories and push a daily digest to your phone."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

TRENDING_BASE_URL = "https://github.com/trending"
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def parse_trending_html(html: str, top_n: int = 10) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    repos: list[dict[str, str]] = []

    for article in soup.select("article.Box-row")[:top_n]:
        title_link = article.select_one("h2 a")
        if not title_link or not title_link.get("href"):
            continue

        href = title_link["href"].strip()
        repo_name = href.lstrip("/")
        repo_url = f"https://github.com/{repo_name}"

        desc_tag = article.select_one("p")
        description = " ".join(desc_tag.get_text().split()) if desc_tag else "No description."

        lang_tag = article.select_one('span[itemprop="programmingLanguage"]')
        language = lang_tag.get_text(strip=True) if lang_tag else "Unknown"

        total_stars_tag = article.select_one('a[href$="/stargazers"]')
        total_stars = (
            " ".join(total_stars_tag.get_text().split()) if total_stars_tag else ""
        )

        stars_today_tag = article.select_one("span.d-inline-block.float-sm-right")
        stars_today = (
            " ".join(stars_today_tag.get_text().split()) if stars_today_tag else ""
        )

        repos.append(
            {
                "name": repo_name,
                "url": repo_url,
                "description": description,
                "language": language,
                "total_stars": total_stars,
                "stars_today": stars_today,
            }
        )

    return repos


def fetch_trending(
    language: str = "",
    since: str = "daily",
    top_n: int = 10,
    timeout: int = 20,
) -> list[dict[str, str]]:
    lang_path = f"/{quote(language.strip().lower())}" if language.strip() else ""
    url = f"{TRENDING_BASE_URL}{lang_path}?since={quote(since)}"
    resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
    resp.raise_for_status()
    return parse_trending_html(resp.text, top_n=top_n)


def format_markdown(
    repos: list[dict[str, str]],
    language: str = "",
    since: str = "daily",
) -> tuple[str, str]:
    today = dt.datetime.now(dt.timezone.utc).astimezone().strftime("%Y-%m-%d")
    lang_label = f" · {language}" if language else ""
    title = f"GitHub Trending ({today}{lang_label})"

    lines: list[str] = []
    for idx, r in enumerate(repos, start=1):
        meta_parts = [p for p in [r["language"], r["stars_today"]] if p]
        meta = " | ".join(meta_parts)
        lines.append(f"{idx}. [{r['name']}]({r['url']}) ({meta})")
        lines.append(f"   {r['description']}")

    if not lines:
        return title, "今日未抓取到热门项目，请检查网络或页面结构是否变化。"

    return title, "\n".join(lines)


def push_feishu(webhook: str, title: str, markdown_body: str, jump_url: str) -> None:
    payload: dict[str, Any] = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "markdown", "content": markdown_body},
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "打开 GitHub Trending"},
                            "type": "primary",
                            "url": jump_url,
                        }
                    ],
                },
            ],
        },
    }
    resp = requests.post(webhook, json=payload, timeout=15)
    resp.raise_for_status()
    print("[OK] Pushed via Feishu.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch GitHub Trending and push to Feishu.")
    parser.add_argument("--dry-run", action="store_true", help="Print digest without pushing.")
    args = parser.parse_args()

    language = os.getenv("TRENDING_LANGUAGE", "").strip()
    since = os.getenv("TRENDING_SINCE", "daily").strip() or "daily"
    top_n = int(os.getenv("TOP_N", "10"))

    repos = fetch_trending(language=language, since=since, top_n=top_n)
    title, markdown_body = format_markdown(repos, language=language, since=since)
    lang_path = f"/{quote(language.lower())}" if language else ""
    jump_url = f"{TRENDING_BASE_URL}{lang_path}?since={quote(since)}"

    if args.dry_run:
        print(f"=== {title} ===\n{markdown_body}")
        return 0

    if feishu_webhook := os.getenv("FEISHU_WEBHOOK", "").strip():
        push_feishu(feishu_webhook, title, markdown_body, jump_url)
    else:
        print("[INFO] FEISHU_WEBHOOK not configured. Printing digest to logs:\n")
        print(f"=== {title} ===\n{markdown_body}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
