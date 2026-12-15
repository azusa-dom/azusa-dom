#!/usr/bin/env python3
"""Draw the profile dashboard (one SVG, rouge pink on ink black) from live GitHub data.

Usage: GH_TOKEN=... python3 scripts/dashboard.py dist/dashboard.svg [login]
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from xml.sax.saxutils import escape

PINK, INK, PALE, WHITE, GREY = "#FF7CA2", "#000000", "#FFD6E7", "#FFFFFF", "#BDBDBD"
LEVELS = ["#3A1C25", "#7A3B4E", "#C25F7C", "#FF7CA2"]
GH_LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 3}
W = 1200
STACK = ["py", "latex", "pytorch", "git", "linux", "bash", "obsidian", "ai"]
ART = [
    "███████  ██████  ██    ██  █████ ",
    "    ██  ██    ██  ██  ██  ██   ██",
    "  ██    ██    ██   ████   ███████",
    "██      ██    ██    ██    ██   ██",
    "███████  ██████     ██    ██   ██",
]
STAR = "M0-10Q1.6-1.6 10 0Q1.6 1.6 0 10Q-1.6 1.6-10 0Q-1.6-1.6 0-10Z"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        name url stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""


def graphql(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": "bearer " + token, "User-Agent": "profile-dashboard"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if "errors" in data:
        raise SystemExit(json.dumps(data["errors"]))
    return data["data"]["user"]


def repo_stats(repos):
    stats = {"added": 0, "removed": 0, "commits": 0, "hours": [0] * 24, "weekdays": [0] * 7}
    with tempfile.TemporaryDirectory() as tmp:
        for repo in repos:
            dest = os.path.join(tmp, repo["name"])
            if subprocess.run(["git", "clone", "--quiet", repo["url"], dest], capture_output=True).returncode:
                continue
            log = subprocess.run(
                ["git", "-C", dest, "log", "--no-merges", "--numstat", "--date=format:%H %u", "--pretty=tformat:@%ad"],
                capture_output=True, text=True, errors="replace").stdout
            for row in log.splitlines():
                if row.startswith("@"):
                    hour, dow = row[1:].split()
                    stats["commits"] += 1
                    stats["hours"][int(hour)] += 1
                    stats["weekdays"][int(dow) - 1] += 1
                    continue
                parts = row.split("\t")
                if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                    stats["added"] += int(parts[0])
                    stats["removed"] += int(parts[1])
    return stats


def uptime(created_at):
    born = datetime.datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").date()
    today = datetime.datetime.now(datetime.timezone.utc).date()
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    return "%d years, %d months" % divmod(months, 12)


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    tail = counts[:-1] if counts and counts[-1] == 0 else counts
    current = 0
    for c in reversed(tail):
        if not c:
            break
        current += 1
    return current, longest


def text(x, y, body, size, cls, fill, extra=""):
    return '<text x="%s" y="%s" font-size="%s" class="%s" fill="%s"%s>%s</text>' % (x, y, size, cls, fill, extra, body)


def heading(out, x, y, zh, en, zh_fill, en_fill):
    width = sum(30 if ord(ch) > 0x2E7F else 18 for ch in zh)
    out.append(text(x, y, escape(zh), 30, "zh", zh_fill))
    out.append(text(x + width + 14, y - 2, escape(en), 15, "mo", en_fill, ' letter-spacing="1"'))


def render(login, user, stats):
    repos = user["repositories"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"][-52:]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    commits = user["contributionsCollection"]["totalCommitContributions"]
    current, longest = streaks(days)
    active = sum(1 for d in days if d["contributionCount"])
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    out = []

    # ---- neofetch ----------------------------------------------------------
    y = 56
    heading(out, 50, y + 24, "终端自我介绍", "NEOFETCH CARD", PINK, GREY)
    out.append('<use href="#st" fill="%s" transform="translate(1128 %d) scale(1.8)" class="s"/>' % (PINK, y + 12))
    top = y + 48
    rows = [
        ("Host", "University of Manchester"),
        ("Kernel", "AI4Sci"),
        ("Shell", "Python · LaTeX"),
        ("Motto", "一点都不专业但全靠热爱发电"),
        ("Repos", "%d public" % repos["totalCount"]),
        ("Stars", "{:,}".format(stars)),
        ("Followers", "{:,}".format(user["followers"]["totalCount"])),
        ("Commits", "{:,} in the past year".format(commits)),
        ("Lines", "{:,} ( +{:,} / -{:,} )".format(stats["added"] - stats["removed"], stats["added"], stats["removed"])),
        ("Uptime", uptime(user["createdAt"])),
    ]
    card_h = 80 + len(rows) * 29 + 36
    out.append('<rect x="51.5" y="%s" width="1097" height="%s" fill="none" stroke="%s" stroke-width="3"/>' % (top + 1.5, card_h - 3, PINK))
    art_y = top + card_h / 2 - 52
    for i, line in enumerate(ART):
        col = 0
        while col < len(line):
            if line[col] != "█":
                col += 1
                continue
            run = col
            while run < len(line) and line[run] == "█":
                run += 1
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="17" fill="%s"/>'
                       % (92 + col * 10.3, art_y - 14 + i * 21, (run - col) * 10.3, PINK))
            col = run
    out.append(text(92, art_y + 5 * 21 + 26, "$ neofetch", 18, "mo", WHITE))
    out.append('<rect x="212" y="%.1f" width="10" height="19" fill="%s" class="bl"/>' % (art_y + 5 * 21 + 11, PINK))
    out.append(text(520, top + 50, "zoya@" + escape(login), 20, "mo", PINK))
    out.append('<rect x="520" y="%s" width="588" height="3" fill="%s"/>' % (top + 62, PINK))
    for i, (key, value) in enumerate(rows):
        out.append(
            '<text x="520" y="%s" font-size="18" xml:space="preserve" class="mz">'
            '<tspan fill="%s">%s</tspan><tspan fill="%s"> %s </tspan><tspan fill="%s">%s</tspan></text>'
            % (top + 96 + i * 29, PINK, escape(key), GREY, "." * (11 - len(key)), WHITE, escape(value)))
    y = top + card_h

    # ---- 3D calendar -------------------------------------------------------
    y += 64
    heading(out, 50, y, "3D 贡献日历", "3D CONTRIBUTION CALENDAR", PINK, GREY)
    out.append(text(1150, y - 2, "%s contributions · last 52 weeks" % format(cal["totalContributions"], ","), 15, "mo", GREY, ' text-anchor="end"'))
    base = y + 150
    peak = max([d["contributionCount"] for d in days] + [1])
    for dow in range(7):
        for wi, week in enumerate(weeks):
            for d in week["contributionDays"]:
                if d["weekday"] != dow:
                    continue
                n = d["contributionCount"]
                h = 13 + round(96 * (n / peak) ** 0.5)
                x = 72 + wi * 19.4 + dow * 9
                foot = base + dow * 17
                out.append('<rect x="%.1f" y="%.1f" width="13" height="%d" fill="%s"/>' % (x, foot - h, h, LEVELS[GH_LEVEL.get(d["contributionLevel"], 0)]))
                out.append('<rect x="%.1f" y="%.1f" width="13" height="4" fill="%s"/>' % (x, foot - h, PALE if n else "#5C2D3B"))
    y = base + 6 * 17 + 14
    out.append('<rect x="50" y="%d" width="1100" height="3" fill="%s"/>' % (y, PINK))
    y += 44

    # ---- habits band -------------------------------------------------------
    band = 286
    out.append('<rect x="0" y="%d" width="1200" height="%d" fill="%s"/>' % (y, band, PINK))
    heading(out, 50, y + 62, "提交习惯", "COMMIT HABITS", INK, INK)
    out.append(text(1150, y + 60, "%s commits · public repos" % format(stats["commits"], ","), 15, "mo", INK, ' text-anchor="end"'))
    floor = y + 222
    top_hour = max(stats["hours"] + [1])
    for hr, n in enumerate(stats["hours"]):
        h = 4 + round(108 * n / top_hour)
        out.append('<rect x="%d" y="%d" width="20" height="%d" fill="%s"/>' % (50 + hr * 27, floor - h, h, INK))
    for hr in (0, 6, 12, 18, 23):
        out.append(text(60 + hr * 27, floor + 26, "%02d" % hr, 15, "mo", INK, ' text-anchor="middle"'))
    top_dow = max(stats["weekdays"] + [1])
    for i, n in enumerate(stats["weekdays"]):
        h = 4 + round(108 * n / top_dow)
        out.append('<rect x="%d" y="%d" width="40" height="%d" fill="%s"/>' % (772 + i * 54, floor - h, h, INK))
        out.append(text(792 + i * 54, floor + 26, ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")[i], 15, "mo", INK, ' text-anchor="middle"'))
    y += band

    # ---- row A: arcade | pixel stats ---------------------------------------
    row_a = 404
    out.append('<rect x="600" y="%d" width="600" height="%d" fill="%s"/>' % (y - 1, row_a + 1, PINK))
    heading(out, 50, y + 62, "贡献格子小游戏", "ARCADE ×3", PINK, GREY)
    week_totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"][-24:]]
    top_week = max(week_totals + [1])
    shapes = [
        ("SNAKE", '<rect x="-52" y="-7.5" width="48" height="15" fill="%s"/>' % WHITE),
        ("PAC-MAN", '<path d="M-11 0L-3.2 -4.5A9 9 0 1 0 -3.2 4.5Z" fill="%s"/>' % WHITE),
        ("SPACE SHOOTER", '<path d="M-4 0L-24 -9V9Z" fill="%s"/>' % WHITE),
    ]
    for s, (label, shape) in enumerate(shapes):
        sy = y + 112 + s * 78
        out.append(text(50, sy, label, 15, "mo", PINK, ' letter-spacing="1"'))
        dur, x0 = 9 + s * 1.5, 114
        for i, total in enumerate(week_totals):
            colour = LEVELS[min(3, (4 * total) // (top_week + 1))] if total else LEVELS[0]
            t = (i + 1) / 26
            out.append('<rect x="%.1f" y="%d" width="14" height="14" fill="%s"><animate attributeName="fill" dur="%ss" '
                       'repeatCount="indefinite" values="%s;%s;#1C1C1C;#1C1C1C" keyTimes="0;%.3f;%.3f;1"/></rect>'
                       % (x0 + i * 18, sy + 16, colour, dur, colour, colour, t, t + 0.004))
        out.append('<g transform="translate(0 %s)"><g>%s<animateTransform attributeName="transform" type="translate" dur="%ss" '
                   'repeatCount="indefinite" values="%s 0;%s 0;%s 0" keyTimes="0;%.3f;1"/></g></g>'
                   % (sy + 23, shape, dur, x0, x0 + 25 * 18, x0 + 25 * 18, 25 / 26))
    out.append(text(50, y + row_a - 44, "蛇、吃豆人、太空战机轮流清空最近 24 周。", 17, "zb", WHITE))

    heading(out, 640, y + 62, "像素风数据卡", "PIXEL STATS", INK, INK)
    px, py = 640, y + 92
    out.append('<rect x="%d" y="%d" width="510" height="252" fill="%s"/>' % (px, py, INK))
    out.append('<rect x="%d" y="%d" width="490" height="232" fill="none" stroke="%s" stroke-width="5"/>' % (px + 10, py + 10, WHITE))
    years = int(uptime(user["createdAt"]).split()[0])
    blocks = min(8, round(8 * active / 365 + 0.49)) if active else 0
    stats = [
        (PINK, "> %s  LV.%d" % (login.upper(), years)),
        (WHITE, "STARS ......... %s" % format(stars, ",")),
        (WHITE, "COMMITS ....... %s" % format(commits, ",")),
        (WHITE, "PRS / ISSUES .. %s / %s" % (format(user["pullRequests"]["totalCount"], ","), format(user["issues"]["totalCount"], ","))),
        (PINK, "ACTIVE"),
    ]
    for i, (fill, line) in enumerate(stats):
        out.append(text(px + 40, py + 64 + i * 36, escape(line), 19, "mo", fill, ' xml:space="preserve"'))
    for i in range(8):
        out.append('<rect x="%d" y="%d" width="14" height="20" fill="%s" stroke="%s" stroke-width="2"/>'
                   % (px + 134 + i * 22, py + 192, PINK if i < blocks else INK, PINK))
    out.append(text(px + 324, py + 208, "%d days" % active, 19, "mo", PINK))
    y += row_a

    # ---- row B: streak | stack ---------------------------------------------
    row_b = 372
    out.append('<rect x="0" y="%d" width="600" height="%d" fill="%s"/>' % (y, row_b, PINK))
    heading(out, 50, y + 62, "连击与活跃曲线", "STREAK", INK, INK)
    boxes = [("年度贡献", cal["totalContributions"]), ("当前连击", current), ("最长连击", longest)]
    for i, (label, value) in enumerate(boxes):
        bx = 50 + i * 172
        out.append('<rect x="%d" y="%d" width="160" height="92" fill="%s"/>' % (bx, y + 92, INK))
        out.append(text(bx + 16, y + 124, label, 16, "zb", PINK))
        out.append(text(bx + 16, y + 164, format(value, ","), 28, "mo", WHITE))
    last = [d["contributionCount"] for d in days[-31:]]
    top_day = max(last + [1])
    pts = " ".join("%.1f,%.1f" % (52 + i * (500 / 30), y + 318 - 96 * c / top_day) for i, c in enumerate(last))
    out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>' % (pts, INK))
    out.append(text(554, y + 346, "LAST 31 DAYS", 15, "mo", INK, ' text-anchor="end" letter-spacing="1"'))

    heading(out, 640, y + 62, "技术栈与语言占比", "STACK", PINK, GREY)
    tx, ty = 640, y + 92
    for i, name in enumerate(STACK):
        w = 26 + len(name) * 10.2
        if tx + w > 1150:
            tx, ty = 640, ty + 52
        out.append('<rect x="%.1f" y="%d" width="%.1f" height="42" fill="%s"/>' % (tx, ty, w, PINK if i % 2 == 0 else PALE))
        out.append(text("%.1f" % (tx + 13), ty + 27, name, 16, "mo", INK))
        tx += w + 10
    sizes = {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
    total = sum(sizes.values()) or 1
    ly = ty + 76
    out.append(text(640, ly, "LANGUAGES", 15, "mo", PINK, ' letter-spacing="1"'))
    for name, size in sorted(sizes.items(), key=lambda kv: -kv[1])[:3]:
        ly += 28
        share = size / total
        out.append(text(640, ly, escape(name), 16, "mo", WHITE))
        out.append('<rect x="790" y="%d" width="290" height="14" fill="#3A1C25"/>' % (ly - 13))
        out.append('<rect x="790" y="%d" width="%.1f" height="14" fill="%s"/>' % (ly - 13, max(4, 290 * share), PINK))
        out.append(text(1150, ly, "%.0f%%" % (100 * share), 16, "mo", WHITE, ' text-anchor="end"'))
    ranked = sorted(repos["nodes"], key=lambda r: -r["stargazerCount"])
    if ranked and ly + 36 + 28 <= y + row_b - 26:
        ly += 36
        out.append(text(640, ly, "PUBLIC REPOS", 15, "mo", PINK, ' letter-spacing="1"'))
        for r in ranked:
            if ly + 28 > y + row_b - 26:
                break
            ly += 28
            out.append(text(640, ly, escape(r["name"]), 16, "mo", WHITE))
            out.append('<use href="#st" fill="%s" transform="translate(%d %d) scale(0.7)"/>' % (PINK, 1118, ly - 6))
            out.append(text(1150, ly, format(r["stargazerCount"], ","), 16, "mo", WHITE, ' text-anchor="end"'))
    y += row_b

    # ---- footer strip ------------------------------------------------------
    out.append(text(50, y + 40, "updated %s UTC · drawn by scripts/dashboard.py" % today, 15, "mo", GREY, ' letter-spacing="1"'))
    out.append(text(1150, y + 40, "#FF7CA2 / #000000", 15, "mo", GREY, ' text-anchor="end" letter-spacing="1"'))
    height = y + 68

    head = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" '
        'aria-label="Profile dashboard for %s: neofetch card, contribution calendar, stats, streak and stack">' % (W, height, escape(login)),
        "<style>"
        '.zh{font-family:"PingFang SC","Hiragino Sans GB","Noto Sans SC","Source Han Sans SC","Microsoft YaHei",sans-serif;font-weight:900}'
        '.zb{font-family:"PingFang SC","Hiragino Sans GB","Noto Sans SC","Source Han Sans SC","Microsoft YaHei",sans-serif;font-weight:700}'
        '.mo{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-weight:700}'
        '.mz{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"PingFang SC","Noto Sans SC","Microsoft YaHei",monospace;font-weight:600}'
        ".s{animation:tw 2.8s ease-in-out infinite}"
        ".bl{animation:bl 1.1s steps(1) infinite}"
        "@keyframes tw{0%,100%{opacity:1}50%{opacity:.35}}@keyframes bl{50%{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.s,.bl{animation:none}}"
        "</style>",
        '<defs><path id="st" d="%s"/></defs>' % STAR,
        '<rect width="%d" height="%d" fill="%s"/>' % (W, height, INK),
    ]
    return "\n".join(head + out + ["</svg>"]) + "\n"


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "dist/dashboard.svg"
    login = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("GH_USER", "azusa-dom")
    user = graphql(login, os.environ["GH_TOKEN"])
    stats = repo_stats(user["repositories"]["nodes"])
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(render(login, user, stats))
    print("wrote", target)


if __name__ == "__main__":
    main()
