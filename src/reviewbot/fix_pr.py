"""Publish a verified fix as a new PR (FR-6).

Only called after the gate approves. Writes the corrected files into the
checkout, commits them to a new branch, pushes, and opens a PR targeting the
original PR's head branch. Never auto-merges — a human reviews and merges.

Fork caveat: pushing the fix branch requires write access to the repo the PR
head lives in. For same-repo PRs this works; cross-fork PRs are out of scope
for this slice (the publish step will fail to push and is logged as such).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import requests

from . import config

_API = "https://api.github.com"


def _git(args: list[str], cwd: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def write_files(repo_dir: str, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = Path(repo_dir) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def publish_fix_pr(
    cfg: config.Config,
    repo_dir: str,
    head_ref: str,
    files: dict[str, str],
    title: str,
    body: str,
) -> str:
    """Commit files to a new branch, push, open a PR. Returns the PR URL."""
    branch = f"reviewbot/fix-pr{cfg.pr_number}"

    write_files(repo_dir, files)
    _git(["config", "user.name", "chesslab-review-bot"], repo_dir)
    _git(["config", "user.email", "bot@users.noreply.github.com"], repo_dir)
    _git(["checkout", "-B", branch], repo_dir)
    _git(["add", *files.keys()], repo_dir)
    _git(["commit", "-m", title], repo_dir)

    token_url = f"https://x-access-token:{cfg.github_token}@github.com/{cfg.repo}.git"
    _git(["push", "--force", token_url, f"HEAD:refs/heads/{branch}"], repo_dir)

    resp = requests.post(
        f"{_API}/repos/{cfg.repo}/pulls",
        headers={
            "Authorization": f"Bearer {cfg.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        json={"title": title, "head": branch, "base": head_ref, "body": body},
        timeout=30,
    )
    if resp.status_code == 422 and "already exists" in resp.text:
        # A fix PR for this branch is already open — find and return it.
        existing = requests.get(
            f"{_API}/repos/{cfg.repo}/pulls",
            headers={"Authorization": f"Bearer {cfg.github_token}"},
            params={"head": f"{cfg.repo.split('/')[0]}:{branch}", "state": "open"},
            timeout=30,
        )
        existing.raise_for_status()
        items = existing.json()
        if items:
            return items[0]["html_url"]
    resp.raise_for_status()
    return resp.json()["html_url"]
