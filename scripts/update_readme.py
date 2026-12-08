#!/usr/bin/env python3
"""Sync public GitHub repositories into README.md categorized by domain."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_OWNER", "girindrag")
README_PATH = Path(__file__).resolve().parent.parent / "README.md"
START_MARKER = "<!-- LIVE_REPOS:START -->"
END_MARKER = "<!-- LIVE_REPOS:END -->"

CATEGORY_ORDER = [
    ("IoT & Edge", "iot--edge"),
    ("DevOps & Automation", "devops--automation"),
    ("Cloud & Web", "cloud--web"),
    ("Open Source & Learning", "open-source--learning"),
]


def fetch_public_repos(username: str) -> list[dict]:
    """Fetch public non-fork owner repositories sorted by last push."""
    url = f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed&type=owner"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{username}-profile-sync",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    return [
        repo
        for repo in data
        if not repo.get("private")
        and not repo.get("fork")
        and repo.get("name", "").lower() != username.lower()
    ]


def classify_repo(repo: dict) -> str:
    """Assign a primary showcase category using topics, name, and description."""
    name = (repo.get("name") or "").lower()
    desc = (repo.get("description") or "").lower()
    topics = {t.lower() for t in (repo.get("topics") or [])}
    blob = f"{name} {desc} {' '.join(topics)}"

    if any(k in blob for k in ("iot", "edge", "android-tv", "tvos", "launcher", "mi-tv", "camera")):
        return "IoT & Edge"
    if any(k in blob for k in ("devops", "bash", "shell", "linux", "ansible", "terraform", "kubernetes", "docker", "sre")):
        return "DevOps & Automation"
    if any(k in blob for k in ("github.io", "portfolio", "cloud", "azure", "react", "web")):
        return "Cloud & Web"
    return "Open Source & Learning"


def format_date(iso_str: str | None) -> str:
    """Format an ISO-8601 timestamp into YYYY-MM-DD."""
    if not iso_str:
        return "—"
    try:
        return datetime.fromisoformat(iso_str.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except ValueError:
        return iso_str[:10]


def escape_cell(text: str) -> str:
    """Escape Markdown table pipes and normalize whitespace."""
    return " ".join(text.replace("|", "\\|").split())


def build_section(repos: list[dict]) -> str:
    """Render the live repository table and category-grouped breakdown."""
    grouped: dict[str, list[dict]] = {cat: [] for cat, _ in CATEGORY_ORDER}
    rows: list[str] = []

    for repo in repos:
        category = classify_repo(repo)
        grouped.setdefault(category, []).append(repo)

        name = repo["name"]
        url = repo["html_url"]
        lang = repo.get("language") or "Multi"
        stars = repo.get("stargazers_count", 0)
        star_suffix = f" (★ {stars})" if stars > 0 else ""
        desc = escape_cell(repo.get("description") or "Public repository")
        updated = format_date(repo.get("pushed_at") or repo.get("updated_at"))
        rows.append(
            f"| [`{name}`]({url}){star_suffix} | {category} | `{lang}` | {desc} | {updated} |"
        )

    lines = [
        "### All Public Repositories",
        "",
        "| Repository | Category | Language | Description | Last Pushed |",
        "| :--- | :--- | :--- | :--- | :--- |",
        *rows,
        "",
        "<details open>",
        "<summary><strong>Browse by Category (Click to Expand / Collapse)</strong></summary>",
        "",
    ]

    for category, _anchor in CATEGORY_ORDER:
        items = grouped.get(category, [])
        if not items:
            continue
        lines.append(f"#### {category}")
        for repo in items:
            name = repo["name"]
            url = repo["html_url"]
            lang = repo.get("language") or "Multi"
            topics = repo.get("topics") or []
            topic_str = f" · {', '.join(topics[:4])}" if topics else ""
            desc = escape_cell(repo.get("description") or "Public repository")
            lines.append(f"- **[`{name}`]({url})** (`{lang}`{topic_str}) — {desc}")
        lines.append("")

    synced_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines.append(f"<sub>Auto-synced from GitHub API · {len(repos)} public repositories · Last updated {synced_at}</sub>")
    lines.append("")
    lines.append("</details>")
    return "\n".join(lines)


def main() -> int:
    if not README_PATH.exists():
        print(f"README not found at {README_PATH}", file=sys.stderr)
        return 1

    repos = fetch_public_repos(USERNAME)
    if not repos:
        print("No public repositories returned; skipping README update.", file=sys.stderr)
        return 0

    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    if not pattern.search(content):
        print("LIVE_REPOS markers not found in README.md", file=sys.stderr)
        return 1

    rendered = f"{START_MARKER}\n{build_section(repos)}\n{END_MARKER}"
    updated = pattern.sub(rendered, content, count=1)
    if updated != content:
        README_PATH.write_text(updated, encoding="utf-8")
        print(f"Updated README.md with {len(repos)} public repositories.")
    else:
        print("README.md already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
