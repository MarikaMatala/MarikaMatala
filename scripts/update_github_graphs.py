#!/usr/bin/env python3
"""Generate the three public GitHub profile SVG charts.

The charts use public, non-fork, non-archived repositories owned by USER.
The contribution-style calendar counts commits authored by USER on each
repository's default branch; it does not claim to include issues, reviews,
private-repository activity, or every contribution shown by GitHub itself.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

USER = "MarikaMatala"
API = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "MarikaMatala-GitHub-Profile-Graphs",
    "X-GitHub-Api-Version": "2022-11-28",
}


def get_json(path: str, params: dict[str, str] | None = None):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 403 and error.headers.get("X-RateLimit-Remaining") == "0":
                reset = int(error.headers.get("X-RateLimit-Reset", "0"))
                wait = max(1, min(reset - int(time.time()) + 1, 60))
                if attempt < 3:
                    time.sleep(wait)
                    continue
            raise RuntimeError(f"GitHub API request failed ({error.code}): {url}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == 3:
                raise RuntimeError(f"GitHub API request failed: {url}") from error
            time.sleep(2 ** attempt)
    raise RuntimeError(f"GitHub API request failed: {url}")


def get_repositories() -> list[dict]:
    repos = get_json(f"/users/{USER}/repos", {"per_page": "100", "type": "owner", "sort": "updated"})
    return [
        repo for repo in repos
        if repo.get("owner", {}).get("login", "").lower() == USER.lower()
        and repo.get("private") is False
        and repo.get("fork") is False
        and repo.get("archived") is False
    ]


def collect_commits(repos: list[dict], start: date, end: date) -> Counter:
    counts: Counter = Counter()
    since = datetime.combine(start, datetime.min.time(), timezone.utc).isoformat()
    until = datetime.combine(end + timedelta(days=1), datetime.min.time(), timezone.utc).isoformat()
    for repo in repos:
        page = 1
        while True:
            commits = get_json(
                f"/repos/{USER}/{repo['name']}/commits",
                {
                    "author": USER,
                    "since": since,
                    "until": until,
                    "per_page": "100",
                    "page": str(page),
                },
            )
            if not isinstance(commits, list) or not commits:
                break
            for item in commits:
                authored = item.get("commit", {}).get("author", {}).get("date")
                if not authored:
                    continue
                try:
                    day = datetime.fromisoformat(authored.replace("Z", "+00:00")).date()
                except ValueError:
                    continue
                if start <= day <= end:
                    counts[day] += 1
            if len(commits) < 100:
                break
            page += 1
    return counts


def collect_languages(repos: list[dict]) -> Counter:
    totals: Counter = Counter()
    for repo in repos:
        languages = get_json(f"/repos/{USER}/{repo['name']}/languages")
        if isinstance(languages, dict):
            totals.update(languages)
    return totals


def colour_for(value: int, maximum: int) -> str:
    if value <= 0:
        return "#21262d"
    if maximum <= 1:
        return "#9be9a8"
    ratio = value / maximum
    if ratio < 0.25:
        return "#0e4429"
    if ratio < 0.50:
        return "#006d32"
    if ratio < 0.75:
        return "#26a641"
    return "#39d353"


def contribution_svg(counts: Counter, start: date, end: date) -> str:
    first_sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    days = []
    cursor = first_sunday
    while cursor <= end:
        days.append(cursor)
        cursor += timedelta(days=1)
    maximum = max((counts.get(day, 0) for day in days), default=0)
    weeks = (len(days) + 6) // 7
    width = max(798, 56 + weeks * 14)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="170" viewBox="0 0 {width} 170">',
        '<rect width="100%" height="100%" rx="8" fill="#0d1117"/>',
        f'<text x="5" y="16" fill="#e6edf3" font-size="12" font-weight="600">Public repository commits · {sum(counts.values()):,} in the past year</text>',
    ]
    month_seen = set()
    for index, day in enumerate(days):
        col, row = divmod(index, 7)
        x, y = 42 + col * 14, 43 + row * 14
        if day.day <= 7 and day.month not in month_seen:
            month_seen.add(day.month)
            parts.append(f'<text x="{x}" y="29" fill="#9da7b3" font-size="10">{day.strftime("%b")}</text>')
        if day == end:
            break
    for label, row in [("Sun", 0), ("Tue", 2), ("Thu", 4)]:
        parts.append(f'<text x="5" y="{65 + row * 14}" fill="#9da7b3" font-size="9">{label}</text>')
    for index, day in enumerate(days):
        if day > end:
            continue
        col, row = divmod(index, 7)
        x, y = 42 + col * 14, 43 + row * 14
        value = counts.get(day, 0)
        parts.append(
            f'<rect x="{x}" y="{y}" width="11" height="11" rx="2" fill="{colour_for(value, maximum)}">'
            f'<title>{day.isoformat()}: {value} public commits</title></rect>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def activity_svg(counts: Counter, end: date) -> str:
    days = [end - timedelta(days=offset) for offset in range(30, -1, -1)]
    values = [counts.get(day, 0) for day in days]
    maximum = max(1, max(values, default=0))
    left, right, top, bottom = 48, 822, 40, 192
    step = (right - left) / (len(days) - 1)
    points = []
    for index, value in enumerate(values):
        x = left + index * step
        y = bottom - (value / maximum) * (bottom - top)
        points.append((x, y))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    area = f"{left},{bottom} " + line + f" {right},{bottom}"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="230" viewBox="0 0 840 230">',
        '<rect width="100%" height="100%" rx="8" fill="#0d1117"/>',
        '<text x="18" y="23" fill="#e6edf3" font-size="13" font-weight="600">Public repository commits · Last 31 days</text>',
    ]
    for fraction, label in [(0, "0"), (0.5, str(round(maximum / 2))), (1, str(maximum))]:
        y = bottom - fraction * (bottom - top)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#30363d"/>')
        parts.append(f'<text x="8" y="{y + 4:.1f}" fill="#9da7b3" font-size="10">{label}</text>')
    parts.append(f'<polygon points="{area}" fill="#cc5500" opacity="0.22"/>')
    parts.append(f'<polyline points="{line}" fill="none" stroke="#cc5500" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>')
    for (x, y), day, value in zip(points, days, values):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#79b8b8"><title>{day.isoformat()}: {value} public commits</title></circle>')
    parts.extend([
        f'<text x="{left}" y="220" fill="#9da7b3" font-size="10">{days[0].isoformat()}</text>',
        f'<text x="{right}" y="220" fill="#9da7b3" font-size="10" text-anchor="end">{days[-1].isoformat()}</text>',
        "</svg>",
    ])
    return "\n".join(parts) + "\n"


LANGUAGE_COLOURS = {
    "HTML": "#e34c26", "CSS": "#563d7c", "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6", "Python": "#3572a5", "PHP": "#4f5d95",
    "Java": "#b07219", "C#": "#178600", "C++": "#f34b7d",
    "Shell": "#89e051", "PLpgSQL": "#336790", "Kotlin": "#a97bff",
    "Dart": "#00b4ab", "Go": "#00add8", "Ruby": "#701516",
}


def languages_svg(languages: Counter, repo_count: int) -> str:
    selected = languages.most_common(8)
    total = sum(languages.values()) or 1
    height = max(150, 54 + len(selected) * 24)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{height}" viewBox="0 0 840 {height}">',
        '<rect width="100%" height="100%" rx="8" fill="#0d1117"/>',
        '<text x="18" y="25" fill="#e6edf3" font-size="13" font-weight="600">Most used languages · Public repositories</text>',
        f'<text x="18" y="43" fill="#9da7b3" font-size="10">Based on language bytes across {repo_count} non-fork, non-archived public repositories</text>',
    ]
    for index, (name, amount) in enumerate(selected):
        y = 58 + index * 24
        percent = amount / total * 100
        width = 320 * percent / 100
        colour = LANGUAGE_COLOURS.get(name, "#8b949e")
        parts.extend([
            f'<text x="18" y="{y + 13}" fill="#e6edf3" font-size="12">{escape(name)}</text>',
            f'<rect x="190" y="{y}" width="320" height="12" rx="4" fill="#21262d"/>',
            f'<rect x="190" y="{y}" width="{width:.2f}" height="12" rx="4" fill="{colour}"/>',
            f'<text x="525" y="{y + 11}" fill="#e6edf3" font-size="11">{percent:.1f}%</text>',
        ])
    if not selected:
        parts.append('<text x="18" y="75" fill="#9da7b3" font-size="12">No public language data available.</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).date()
    year_ago = today - timedelta(days=364)
    repos = get_repositories()
    commits = collect_commits(repos, year_ago, today)
    languages = collect_languages(repos)
    outputs = {
        ASSETS / "github-contributions.svg": contribution_svg(commits, year_ago, today),
        ASSETS / "github-activity.svg": activity_svg(commits, today),
        ASSETS / "github-languages.svg": languages_svg(languages, len(repos)),
    }
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        print(f"Updated {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
