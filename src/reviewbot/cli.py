"""Entry point: `python -m reviewbot {review|fix}`.

- review (FR-1~3): collect diffs -> LLM review -> PR comment.
- fix (FR-4~7): baseline tests -> LLM fix proposal -> apply -> re-run tests ->
  deterministic gate -> open a fix PR only if it passes.

Both degrade gracefully on LLM/API failure (NFR-4): they report and exit 0 so a
flaky external service never fails the PR's checks. The fix flow runs inside a
checkout of the PR head (the consumer workflow checks it out).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import comment, config, fix, fix_pr, gate, github_pr, review, tests_runner
from .llm import LLMClient


# --------------------------------------------------------------------------- #
# review (FR-1~3)
# --------------------------------------------------------------------------- #
def run_review() -> int:
    cfg = config.Config.from_env()
    files = github_pr.fetch_changed_files(cfg)
    print(f"[reviewbot] PR #{cfg.pr_number} in {cfg.repo}: {len(files)} changed file(s)")

    llm = LLMClient(api_key=cfg.anthropic_api_key, model=cfg.model)
    try:
        review_md = review.review(files, llm)
    except Exception as exc:  # noqa: BLE001 — graceful degradation per NFR-4
        print(f"[reviewbot] LLM review unavailable: {type(exc).__name__}: {exc}", file=sys.stderr)
        _post_safely(cfg, _hold_notice("review"))
        return 0

    _post_safely(cfg, review_md + _cost_footer(llm))
    return 0


# --------------------------------------------------------------------------- #
# fix (FR-4~7)
# --------------------------------------------------------------------------- #
def run_fix() -> int:
    cfg = config.Config.from_env()
    repo_dir = os.environ.get("GITHUB_WORKSPACE", os.getcwd())
    workdir = os.path.join(repo_dir, cfg.test_workdir)
    print(f"[fix] PR #{cfg.pr_number}: baseline tests in {workdir}")

    baseline = tests_runner.run_pytest(workdir)
    print(f"[fix] baseline: {len(baseline.results)} tests, {len(baseline.failures)} failing")

    if not baseline.failures:
        _discard(cfg, "no failing test reproduces a defect — nothing to verify a fix against")
        return 0

    candidates = _read_candidates(repo_dir, github_pr.fetch_changed_files(cfg))
    if not candidates:
        _discard(cfg, "no editable (non-test) Python source files changed in this PR")
        return 0

    llm = LLMClient(api_key=cfg.anthropic_api_key, model=cfg.model)
    try:
        proposal = fix.propose_fix(baseline.failures, candidates, llm)
    except Exception as exc:  # noqa: BLE001 — NFR-4
        print(f"[fix] LLM unavailable: {type(exc).__name__}: {exc}", file=sys.stderr)
        _post_safely(cfg, _hold_notice("auto-fix"), comment.FIX_MARKER)
        return 0

    if not proposal.can_fix:
        _discard(cfg, f"no fix proposed: {proposal.summary}", llm)
        return 0

    # Apply the proposal in place, then re-run the suite — the gate decides.
    fix_pr.write_files(repo_dir, proposal.files)
    after = tests_runner.run_pytest(workdir)
    decision = gate.evaluate(baseline.results, after.results)
    print(f"[fix] gate publish={decision.publish}: {decision.reason}")

    if not decision.publish:
        _discard(cfg, decision.reason, llm)  # FR-5: failing fixes are discarded + logged
        return 0

    meta = github_pr.fetch_pr_meta(cfg)
    title = f"fix: verified auto-fix for PR #{cfg.pr_number}"
    body = _fix_pr_body(cfg.pr_number, proposal, decision, llm)
    try:
        url = fix_pr.publish_fix_pr(cfg, repo_dir, meta.head_ref, proposal.files, title, body)
    except Exception as exc:  # noqa: BLE001 — NFR-4
        print(f"[fix] verified but publish failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        _discard(cfg, f"fix verified, but opening the PR failed: {type(exc).__name__}", llm)
        return 0

    _post_safely(cfg, _fix_published(url, decision, llm), comment.FIX_MARKER)
    return 0


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _read_candidates(repo_dir: str, changed) -> dict[str, str]:
    """Read changed, non-test Python files' full content from the checkout."""
    out: dict[str, str] = {}
    for f in changed:
        if f.status == "removed" or not f.filename.endswith(".py"):
            continue
        if fix.is_test_path(f.filename):
            continue
        p = Path(repo_dir) / f.filename
        if p.exists() and p.stat().st_size < 100_000:
            out[f.filename] = p.read_text(encoding="utf-8")
    return out


def _cost_footer(llm: LLMClient) -> str:
    return (
        f"\n\n---\n_chesslab-review-bot · {llm.log.calls} LLM call(s) · "
        f"{llm.log.total_input_tokens}+{llm.log.total_output_tokens} tokens · "
        f"~${llm.log.total_cost_usd:.4f}_"
    )


def _fix_pr_body(
    pr_number: int, proposal: fix.FixProposal, decision: gate.GateDecision, llm: LLMClient
) -> str:
    fixed = "\n".join(f"  - `{t}`" for t in decision.fail_to_pass)
    return (
        f"### What & why\n{proposal.summary}\n\n"
        f"### Verification (deterministic gate — the LLM did not self-certify)\n"
        f"- **FAIL_TO_PASS**: {len(decision.fail_to_pass)} test(s) went red → green\n{fixed}\n"
        f"- **PASS_TO_PASS**: {decision.pass_to_pass_total} passing test(s) preserved, 0 regressions\n"
        f"- Gate: {decision.reason}\n\n"
        f"### Cost\n{_cost_footer(llm).strip()}\n\n"
        f"---\n_Auto-opened by chesslab-review-bot for #{pr_number}. "
        "Not auto-merged — a human reviews and merges._"
    )


def _fix_published(url: str, decision: gate.GateDecision, llm: LLMClient) -> str:
    return (
        f"✅ **Verified fix opened:** {url}\n\n"
        f"{len(decision.fail_to_pass)} failing test(s) now pass; no regression across "
        f"{decision.pass_to_pass_total} passing test(s). Not auto-merged."
        + _cost_footer(llm)
    )


def _discard(cfg: config.Config, reason: str, llm: LLMClient | None = None) -> None:
    print(f"[fix] discarded: {reason}")
    body = f"🚫 **No auto-fix opened.** {reason}"
    if llm is not None:
        body += _cost_footer(llm)
    _post_safely(cfg, body, comment.FIX_MARKER)


def _hold_notice(label: str) -> str:
    return (
        f"⏸️ **AI {label} on hold** — the LLM service was unavailable for this run. "
        "This does not block the PR; the bot retries on the next push."
    )


def _post_safely(cfg: config.Config, body: str, marker: str = comment.REVIEW_MARKER) -> None:
    try:
        comment.upsert_comment(cfg, body, marker)
    except Exception as exc:  # noqa: BLE001
        print(f"[reviewbot] failed to post comment: {type(exc).__name__}: {exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if argv and argv[0] == "review":
        return run_review()
    if argv and argv[0] == "fix":
        return run_fix()
    print("usage: python -m reviewbot {review|fix}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
