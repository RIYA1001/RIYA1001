"""Refresh the profile's external contributions from public GitHub PRs."""
import html
import json
import os
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

TOKEN = os.environ["GH_TOKEN"]
USER = "RIYA1001"
START = "<!-- external-prs:start -->"
END = "<!-- external-prs:end -->"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "riya-profile-readme",
    "X-GitHub-Api-Version": "2022-11-28",
}


def github(path):
    request = Request("https://api.github.com" + path, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def safe(value):
    return html.escape(str(value or "").replace("\n", " ").strip(), quote=True)


def short_description(value):
    value = " ".join(str(value or "Open-source project").split())
    return safe(value[:117] + "…" if len(value) > 120 else value)


def stars(count):
    return f"{count / 1000:.1f}k" if count >= 1000 else str(count)


prs = []
for page in range(1, 11):
    query = quote(f"is:pr author:{USER} sort:created-desc")
    result = github(f"/search/issues?q={query}&per_page=100&page={page}")
    prs.extend(result["items"])
    if len(result["items"]) < 100:
        break

owners = defaultdict(lambda: defaultdict(list))
for pr in prs:
    owner, repo = pr["html_url"].split("/")[3:5]
    if owner.casefold() == USER.casefold():
        continue
    if pr["state"] != "open" and not pr.get("pull_request", {}).get("merged_at"):
        continue
    owners[owner][repo].append(pr)

repo_meta = {}
for owner, repos in owners.items():
    for repo in repos:
        repo_meta[f"{owner}/{repo}"] = github(f"/repos/{owner}/{repo}")

def render_table(merged):
    selected = {}
    for owner, repos in owners.items():
        selected_repos = {}
        for repo, entries in repos.items():
            group = [pr for pr in entries if bool(pr.get("pull_request", {}).get("merged_at")) == merged]
            if group:
                selected_repos[repo] = group
        if selected_repos:
            selected[owner] = selected_repos
    ranked = sorted(selected, key=lambda owner: max(
        repo_meta[f"{owner}/{repo}"]["stargazers_count"] for repo in selected[owner]
    ), reverse=True)
    label = "Merged PRs" if merged else "Open PRs"
    lines = [f"<table><thead><tr><th>Organization</th><th>Repository</th><th>Stars</th><th>{label}</th></tr></thead><tbody>"]
    for owner in ranked:
        repos = sorted(selected[owner], key=lambda repo: repo_meta[f"{owner}/{repo}"]["stargazers_count"], reverse=True)
        for index, repo in enumerate(repos):
            meta = repo_meta[f"{owner}/{repo}"]
            entries = sorted(selected[owner][repo], key=lambda pr: pr["created_at"], reverse=True)
            repo_url = f"https://github.com/{quote(owner, safe='')}/{quote(repo, safe='')}"
            avatar = f"https://github.com/{quote(owner, safe='')}.png?size=48"
            links = " &nbsp;·&nbsp; ".join(f'<a href="{safe(pr["html_url"])}">#{pr["number"]}</a>' for pr in entries)
            lines.append("<tr>")
            if index == 0:
                lines.append(f'<td rowspan="{len(repos)}"><img src="{avatar}" width="24" height="24" alt=""><br><strong>{safe(owner)}</strong></td>')
            lines.append(f'<td><strong><a href="{repo_url}">{safe(repo)}</a></strong><br><em>{short_description(meta.get("description"))}</em></td>')
            lines.append(f'<td>{stars(meta["stargazers_count"])} stars</td><td>{links}</td></tr>')
    lines.append("</tbody></table>")
    return "\n".join(lines)


block = render_table(True) + '\n\n<details>\n<summary><strong>View open PRs</strong></summary>\n\n' + render_table(False) + '\n\n</details>'
readme = Path("README.md")
original = readme.read_text(encoding="utf-8")
original = original.replace("<details>\n<summary>Browse external projects and pull requests</summary>\n\n", "", 1)
original = original.replace(END + "\n\n</details>", END, 1)
if original.count(START) != 1 or original.count(END) != 1:
    raise SystemExit("README markers missing or duplicated")
begin = original.index(START) + len(START)
finish = original.index(END)
if begin >= finish:
    raise SystemExit("README markers out of order")
updated = original[:begin] + "\n" + block + "\n" + original[finish:]
if updated != original:
    readme.write_text(updated, encoding="utf-8")
