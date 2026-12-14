#!/usr/bin/env python3
"""Render a neofetch-style SVG card from live GitHub data.

Usage: GH_TOKEN=... python3 scripts/neofetch.py dist/neofetch.svg [login]
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes { name url stargazerCount }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
  }
}
"""

ART = [
    "███████  ██████  ██    ██  █████ ",
    "    ██  ██    ██  ██  ██  ██   ██",
    "  ██    ██    ██   ████   ███████",
    "██      ██    ██    ██    ██   ██",
    "███████  ██████     ██    ██   ██",
]


def graphql(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": "bearer " + token, "User-Agent": "profile-neofetch"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if "errors" in data:
        raise SystemExit(json.dumps(data["errors"]))
    return data["data"]["user"]


def lines_of_code(repos):
    added = removed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for repo in repos:
            dest = os.path.join(tmp, repo["name"])
            got = subprocess.run(["git", "clone", "--quiet", repo["url"], dest], capture_output=True)
            if got.returncode != 0:
                continue
            log = subprocess.run(
                ["git", "-C", dest, "log", "--numstat", "--pretty=tformat:"],
                capture_output=True, text=True, errors="replace",
            ).stdout
            for row in log.splitlines():
                parts = row.split("\t")
                if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                    added += int(parts[0])
                    removed += int(parts[1])
    return added, removed


def uptime(created_at):
    born = datetime.datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").date()
    today = datetime.datetime.now(datetime.timezone.utc).date()
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    return "%d years, %d months" % divmod(months, 12)


def render(login, user, loc):
    repos = user["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    rows = [
        ("Host", "University of Manchester"),
        ("Kernel", "AI4Sci"),
        ("Shell", "Python · LaTeX"),
        ("Motto", "一点都不专业但全靠热爱发电"),
        ("Repos", "%d public" % repos["totalCount"]),
        ("Stars", "{:,}".format(stars)),
        ("Followers", "{:,}".format(user["followers"]["totalCount"])),
        ("Commits", "{:,} this year".format(user["contributionsCollection"]["totalCommitContributions"])),
        ("Lines", "{:,} ( +{:,} / -{:,} )".format(loc[0] - loc[1], loc[0], loc[1])),
        ("Uptime", uptime(user["createdAt"])),
    ]
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 400" role="img" '
        'aria-label="neofetch card for %s: live GitHub numbers">' % escape(login),
        "<style>"
        '.mo{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-weight:600}'
        '.zh{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"PingFang SC","Noto Sans SC","Microsoft YaHei",monospace;font-weight:600}'
        ".p{fill:#FF7CA2}.w{fill:#FFFFFF}.g{fill:#BDBDBD}"
        ".bl{animation:bl 1.1s steps(1) infinite}@keyframes bl{50%{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.bl{animation:none}}"
        "</style>",
        '<rect width="1200" height="400" rx="28" fill="#000000"/>',
        '<rect x="6" y="6" width="1188" height="388" rx="24" fill="none" stroke="#FF7CA2" stroke-width="3"/>',
        '<path d="M0-10Q1.6-1.6 10 0Q1.6 1.6 0 10Q-1.6 1.6-10 0Q-1.6-1.6 0-10Z" class="p" transform="translate(1140 60) scale(2)"/>',
    ]
    for i, line in enumerate(ART):
        out.append('<text x="56" y="%d" font-size="17" xml:space="preserve" class="mo p">%s</text>' % (128 + i * 21, line))
    out.append('<text x="56" y="286" font-size="20" class="mo w">$ neofetch<tspan class="p bl"> ▮</tspan></text>')
    out.append('<text x="56" y="322" font-size="16" class="mo g">updated %s UTC</text>'
               % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
    out.append('<text x="500" y="62" font-size="22" class="mo p">zoya@%s</text>' % escape(login))
    out.append('<rect x="500" y="76" width="640" height="3" class="p"/>')
    for i, (key, value) in enumerate(rows):
        y = 114 + i * 28
        dots = "." * (11 - len(key))
        out.append(
            '<text x="500" y="%d" font-size="20" xml:space="preserve" class="zh">'
            '<tspan class="p">%s</tspan><tspan class="g"> %s </tspan><tspan class="w">%s</tspan></text>'
            % (y, escape(key), dots, escape(value))
        )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "dist/neofetch.svg"
    login = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("GH_USER", "azusa-dom")
    token = os.environ["GH_TOKEN"]
    user = graphql(login, token)
    loc = lines_of_code(user["repositories"]["nodes"])
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(render(login, user, loc))
    print("wrote", target)


if __name__ == "__main__":
    main()
