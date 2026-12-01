"""Build the profile cards from GitHub's contribution and language data."""

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from html import escape
import json
from pathlib import Path
import subprocess
import sys


def github(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], encoding="utf-8"))


def contribution_days(login, today):
    first_day = today - timedelta(days=29)
    start = datetime.combine(first_day, time.min, timezone.utc)
    end = datetime.combine(today, time(23, 59, 59), timezone.utc)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    result = github(
        "graphql", "-f", f"query={query}", "-f", f"login={login}",
        "-f", f"from={start.isoformat()}", "-f", f"to={end.isoformat()}",
    )
    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    counts = {
        date.fromisoformat(day["date"]): day["contributionCount"]
        for week in calendar["weeks"] for day in week["contributionDays"]
    }
    days = [first_day + timedelta(days=i) for i in range(30)]
    return [(day, counts[day]) for day in days]


def language_bytes(login):
    totals = Counter()
    pages = github(f"users/{login}/repos?type=owner&per_page=100", "--paginate", "--slurp")
    for page in pages:
        for repo in page:
            if not repo["fork"] and not repo["private"] and repo["language"]:
                totals.update(github(f'repos/{repo["full_name"]}/languages'))
    return totals


def card(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">
  <title id="title">{title}</title>
  <rect width="{width}" height="{height}" rx="20" fill="#E4F2FC" stroke="#BED9EC"/>
  <g font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" fill="#193A53">
    {body.strip()}
  </g>
</svg>
"""


def activity_svg(days):
    peak = max(1, max(count for _, count in days))
    total = sum(count for _, count in days)
    bars = []
    for i, (day, count) in enumerate(days):
        height = round(88 * count / peak, 2) if count else 3
        color = "#1475B8" if count else "#719AB8"
        bars.append(
            f'<rect x="{26 + 22 * i}" y="{154 - height}" width="13" height="{height}" '
            f'rx="3" fill="{color}"><title>{day.isoformat()} · {count} 件</title></rect>'
        )
    bars_svg = "\n    ".join(bars)
    return card(700, 200, f"直近30日間のGitHub活動 · {total} 件", f"""
    <text x="26" y="36" font-size="21" font-weight="700">直近30日間のGitHub活動</text>
    <text x="674" y="36" text-anchor="end" font-size="21" font-weight="700" fill="#145F92">{total} 件</text>
    <path d="M26 66h648 M26 110h648 M26 156h648" stroke="#BED9EC" stroke-width="1"/>
    {bars_svg}
    <text x="26" y="180" font-size="14" fill="#3D5D75">{days[0][0]:%m/%d}</text>
    <text x="674" y="180" text-anchor="end" font-size="14" fill="#3D5D75">{days[-1][0]:%m/%d} · UTC</text>
    """)


def languages_svg(totals):
    title = '<text x="26" y="36" font-size="21" font-weight="700">よく使う言語</text>'
    if not totals:
        return card(700, 112, "よく使う言語 · 集計データはまだありません", title + """
    <circle cx="32" cy="74" r="5" fill="#145F92"/>
    <text x="46" y="80" font-size="16" fill="#3D5D75">公開リポジトリの言語集計データはまだありません。</text>
    """)
    total = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda entry: (-entry[1], entry[0]))[:5]
    colors = ("#1475B8", "#7651A3", "#007A72", "#145F92", "#9D5417")
    rows = []
    for i, (language, size) in enumerate(ranked):
        percent = 100 * size / total
        y = 64 + 29 * i
        rows.append(f"""
    <text x="26" y="{y + 12}" font-size="15">{escape(language)}</text>
    <rect x="190" y="{y}" width="420" height="12" rx="6" fill="#BED9EC"/>
    <rect x="190" y="{y}" width="{4.2 * percent:.2f}" height="12" rx="6" fill="{colors[i]}"/>
    <text x="674" y="{y + 12}" text-anchor="end" font-size="15">{percent:.1f}%</text>""")
    return card(700, 76 + 29 * len(ranked), "よく使う言語 · 公開リポジトリのコード量", title + "".join(rows))


if __name__ == "__main__":
    login = sys.argv[1]
    today = datetime.now(timezone.utc).date()
    activity = activity_svg(contribution_days(login, today))
    languages = languages_svg(language_bytes(login))
    Path("assets/activity.svg").write_text(activity, encoding="utf-8", newline="\n")
    Path("assets/languages.svg").write_text(languages, encoding="utf-8", newline="\n")
