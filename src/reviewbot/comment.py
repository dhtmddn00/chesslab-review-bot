"""Post (or update) the review as a PR comment (FR-3).

Uses a hidden marker so re-runs on `synchronize` update the existing comment
instead of spamming a new one each push.
"""

from __future__ import annotations

import requests

from . import config

_API = "https://api.github.com"
REVIEW_MARKER = "<!-- chesslab-review-bot -->"
FIX_MARKER = "<!-- chesslab-review-bot:fix -->"


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def upsert_comment(cfg: config.Config, body_md: str, marker: str = REVIEW_MARKER) -> None:
    body = f"{marker}\n{body_md}"
    existing_id = _find_existing(cfg, marker)
    if existing_id is not None:
        resp = requests.patch(
            f"{_API}/repos/{cfg.repo}/issues/comments/{existing_id}",
            headers=_headers(cfg.github_token),
            json={"body": body},
            timeout=30,
        )
    else:
        resp = requests.post(
            f"{_API}/repos/{cfg.repo}/issues/{cfg.pr_number}/comments",
            headers=_headers(cfg.github_token),
            json={"body": body},
            timeout=30,
        )
    resp.raise_for_status()


def _find_existing(cfg: config.Config, marker: str) -> int | None:
    resp = requests.get(
        f"{_API}/repos/{cfg.repo}/issues/{cfg.pr_number}/comments",
        headers=_headers(cfg.github_token),
        params={"per_page": 100},
        timeout=30,
    )
    resp.raise_for_status()
    for comment in resp.json():
        if marker in comment.get("body", ""):
            return comment["id"]
    return None
