"""Collect a PR's changed files and diffs from the GitHub REST API (FR-2).

Large patches are truncated per file and the file list is capped, so a huge PR
doesn't blow the token budget. Binary files (no patch) are listed but carry no
diff text.
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

from . import config

_API = "https://api.github.com"


@dataclass
class ChangedFile:
    filename: str
    status: str  # added | modified | removed | renamed
    additions: int
    deletions: int
    patch: str  # may be "" for binary/large files
    truncated: bool = False


@dataclass
class PRMeta:
    head_ref: str  # branch the PR is merging FROM (fix PR targets this)
    base_ref: str
    head_sha: str


def fetch_pr_meta(cfg: config.Config) -> PRMeta:
    resp = requests.get(
        f"{_API}/repos/{cfg.repo}/pulls/{cfg.pr_number}",
        headers=_headers(cfg.github_token),
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    return PRMeta(
        head_ref=data["head"]["ref"],
        base_ref=data["base"]["ref"],
        head_sha=data["head"]["sha"],
    )


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def fetch_changed_files(cfg: config.Config) -> list[ChangedFile]:
    """Page through /pulls/{n}/files and return capped, truncated diffs."""
    files: list[ChangedFile] = []
    page = 1
    while True:
        resp = requests.get(
            f"{_API}/repos/{cfg.repo}/pulls/{cfg.pr_number}/files",
            headers=_headers(cfg.github_token),
            params={"per_page": 100, "page": page},
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for item in batch:
            files.append(_to_changed_file(item))
        if len(batch) < 100:
            break
        page += 1

    return files[: config.MAX_FILES]


def _to_changed_file(item: dict) -> ChangedFile:
    return truncate_patch(
        ChangedFile(
            filename=item["filename"],
            status=item["status"],
            additions=item.get("additions", 0),
            deletions=item.get("deletions", 0),
            patch=item.get("patch", "") or "",
        )
    )


def truncate_patch(f: ChangedFile, max_lines: int = config.MAX_PATCH_LINES) -> ChangedFile:
    """Cap a patch to max_lines (pure; unit-tested)."""
    if not f.patch:
        return f
    lines = f.patch.splitlines()
    if len(lines) <= max_lines:
        return f
    kept = "\n".join(lines[:max_lines])
    f.patch = kept + f"\n... [truncated {len(lines) - max_lines} more lines]"
    f.truncated = True
    return f
