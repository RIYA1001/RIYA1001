"""Refresh the marked README block with public upstream pull requests."""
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


prs = []
for page in range(1, 11):
    query = quote(f"is:pr author:{USER} sort:created-desc")
    result = github(f"/search/issues?q={query}&per_page=100&page={page}")
    prs.extend(result["items"])
    if len(result["items"]) < 100:
        break

owners = defaultdict(list)
for pr in prs:
    parts = pr["html_url"].split("/")
    owner, repo = parts[3:5]
    if owner.casefold() == USER.casefold():
        continue
    if pr["state"] != "open" and not pr.get("pull_request", {}).get("merged_at"):
        continue
    owners[owner].append((repo, pr))

repo_meta = {}
for entries in owners.values():
    for repo, pr in entries:
        full_name = "/".join(pr["html_url"].split("/")[3:5])
        if full_name not in repo_meta:
            repo_meta[full_name] = github(f"/repos/{full_name}")

ranked = sorted(owners.items(), key=lambda group: (
    max(repo_meta[f"{group[0]}/{repo}"]["stargazers_count"] for repo, _ in group[1]),
    max(pr["created_at"] for _, pr in group[1]),
), reverse=True)

lines = [
    "| Organization | Repo name | PR link | PR status | Repo language |",
    "| :-- | :-- | :-- | :-- | :-- |",
]
for owner, entries in ranked:
    entries.sort(key=lambda item: item[1]["created_at"], reverse=True)
    for repo, pr in entries:
        full_name = f"{owner}/{repo}"
        language = repo_meta[full_name].get("language") or "—"
        status = "Open" if pr["state"] == "open" else "Merged"
        number = pr["number"]
        lines.append(
            f"| {owner} | {repo} | [#{number}]({pr['html_url']}) | {status} | {language} |"
        )

if len(lines) == 2:
    lines.append("| — | — | No public upstream PRs yet | — | — |")
lines.extend(["", f"[View all PRs on GitHub](https://github.com/pulls?q=is%3Apr+author%3A{USER}+-user%3A{USER})"])
block = "\n".join(lines).rstrip()
readme = Path("README.md")
original = readme.read_text(encoding="utf-8")
if original.count(START) != 1 or original.count(END) != 1:
    raise SystemExit("README markers missing or duplicated")
begin = original.index(START) + len(START)
finish = original.index(END)
if begin >= finish:
    raise SystemExit("README markers out of order")
updated = original[:begin] + "\n" + block + "\n" + original[finish:]
if updated != original:
    readme.write_text(updated, encoding="utf-8")
