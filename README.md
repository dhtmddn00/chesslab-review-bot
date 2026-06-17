# chesslab-review-bot

**Problem:** PRs to [ChessLab](https://github.com/dhtmddn00/chess-analysis-project) get no automated review.
**How:** A GitHub Action sends each PR's diff to Claude for review and posts a comment — and (Phase 2) will only ever open *fix* PRs that pass the existing test suite. The LLM proposes; deterministic test gates decide.
**Status:** Phase 1 / FR-1~3 done — PR-triggered review comments with per-run LLM cost/token logging.

---

## Design principle

The LLM **only proposes**. Final judgment is always made by deterministic
checks (tests, static analysis, metrics) — never by asking the LLM to grade its
own work. (Self-correction without external feedback is unreliable —
[arXiv:2310.01798](https://arxiv.org/abs/2310.01798).) Phase 1 is review-only;
the auto-fix test gate lands in Phase 2.

## What runs today (Phase 1 / FR-1~3)

```
pull_request ──▶ collect changed files + diffs ──▶ Claude review ──▶ PR comment
                 (FR-2: per-file truncation,        (FR-3, cost/token logged)
                  file cap → token budget)
```

- **FR-1** trigger: `pull_request` (opened, synchronize)
- **FR-2** diff collection with per-file truncation and a file cap
- **FR-3** review lens — bugs, missing exception handling, logic errors, missing tests; style nits suppressed
- **FR-7 (partial)** every LLM call logs tokens, estimated cost, latency, and call count
- **NFR-3** per-run LLM call cap; **NFR-4** LLM/API failure → "review on hold", never fails the PR

Not yet built (Phase 1 / FR-4~7): fix-patch generation, the **test gate** (FAIL_TO_PASS + PASS_TO_PASS), fix-PR publishing.

## Install on ChessLab

The bot lives here; ChessLab triggers it. See [docs/INSTALL_ON_CHESSLAB.md](docs/INSTALL_ON_CHESSLAB.md).

## Local development

```bash
pip install -e ".[dev]"
pytest -q
```

Layout: `src/reviewbot/{config,llm,github_pr,review,comment,cli}.py` — one concern each, per the FR breakdown.
