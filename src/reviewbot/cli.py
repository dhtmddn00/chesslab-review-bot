"""Entry point: `python -m reviewbot review`.

Orchestrates FR-1~3: resolve PR context -> collect diffs -> LLM review ->
post comment. On LLM/API failure the run degrades to "review 보류" and exits 0
(NFR-4): a flaky external API must not fail the PR's checks.
"""

from __future__ import annotations

import sys

from . import comment, config, github_pr, review
from .llm import LLMClient


def run_review() -> int:
    cfg = config.Config.from_env()
    files = github_pr.fetch_changed_files(cfg)
    print(f"[reviewbot] PR #{cfg.pr_number} in {cfg.repo}: {len(files)} changed file(s)")

    llm = LLMClient(api_key=cfg.anthropic_api_key, model=cfg.model)

    try:
        review_md = review.review(files, llm)
    except Exception as exc:  # noqa: BLE001 — graceful degradation per NFR-4
        print(f"[reviewbot] LLM review unavailable: {type(exc).__name__}: {exc}", file=sys.stderr)
        _post_safely(cfg, _hold_notice())
        return 0

    footer = (
        f"\n\n---\n_Reviewed by chesslab-review-bot · {llm.log.calls} LLM call(s) · "
        f"{llm.log.total_input_tokens}+{llm.log.total_output_tokens} tokens · "
        f"~${llm.log.total_cost_usd:.4f}_"
    )
    _post_safely(cfg, review_md + footer)
    return 0


def _hold_notice() -> str:
    return (
        "⏸️ **AI review on hold** — the review service was unavailable for this run. "
        "This does not block the PR; the bot will retry on the next push."
    )


def _post_safely(cfg: config.Config, body: str) -> None:
    try:
        comment.upsert_comment(cfg, body)
    except Exception as exc:  # noqa: BLE001
        print(f"[reviewbot] failed to post comment: {type(exc).__name__}: {exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv or argv[0] != "review":
        print("usage: python -m reviewbot review", file=sys.stderr)
        return 2
    return run_review()


if __name__ == "__main__":
    raise SystemExit(main())
