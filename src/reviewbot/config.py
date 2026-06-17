"""Runtime configuration, read from environment.

Secrets (ANTHROPIC_API_KEY, GITHUB_TOKEN) are never logged. See NFR-2.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Review model. Swappable via REVIEWBOT_MODEL; defaults to the latest Opus.
DEFAULT_MODEL = "claude-opus-4-8"

# Per-file diff cap (lines). Larger patches are truncated to respect the token
# budget (FR-2). Whole files beyond MAX_FILES are dropped from the prompt.
MAX_PATCH_LINES = 400
MAX_FILES = 40

# NFR-3: hard cap on LLM calls per PR run, to prevent runaway retries.
MAX_LLM_CALLS = 4

# Directory the verification suite (pytest) runs in, relative to the checkout.
DEFAULT_TEST_WORKDIR = "chess-analysis-worker"


@dataclass(frozen=True)
class Config:
    github_token: str
    repo: str  # "owner/name"
    pr_number: int
    anthropic_api_key: str
    model: str = DEFAULT_MODEL
    test_workdir: str = DEFAULT_TEST_WORKDIR

    @classmethod
    def from_env(cls) -> "Config":
        repo = _require("GITHUB_REPOSITORY")
        pr_number = _resolve_pr_number()
        return cls(
            github_token=_require("GITHUB_TOKEN"),
            repo=repo,
            pr_number=pr_number,
            anthropic_api_key=_require("ANTHROPIC_API_KEY"),
            model=os.environ.get("REVIEWBOT_MODEL", DEFAULT_MODEL),
            test_workdir=os.environ.get("REVIEWBOT_TEST_WORKDIR", DEFAULT_TEST_WORKDIR),
        )


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"missing required environment variable: {name}")
    return value


def _resolve_pr_number() -> int:
    """PR number from explicit input, else from the Actions event payload."""
    explicit = os.environ.get("PR_NUMBER")
    if explicit:
        return int(explicit)

    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and os.path.exists(event_path):
        import json

        with open(event_path, encoding="utf-8") as fh:
            event = json.load(fh)
        number = event.get("pull_request", {}).get("number")
        if number is not None:
            return int(number)

    raise SystemExit("could not resolve PR number (set PR_NUMBER or run on a pull_request event)")
