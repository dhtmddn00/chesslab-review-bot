# chesslab-review-bot

**Problem:** PRs to [ChessLab](https://github.com/dhtmddn00/chess-analysis-project) get no automated review.
**How:** A GitHub Action reviews each PR's diff with Claude, and proposes fixes that are published as a separate PR **only when the existing test suite proves them** (FAIL_TO_PASS + PASS_TO_PASS). The LLM proposes; a deterministic test gate decides.
**Status:** Phase 1 complete (FR-1~7) — review comments + verified auto-fix PRs, with per-run LLM cost/token logging.

---

## Design principle

The LLM **only proposes**. Final judgment is always made by deterministic
checks (tests, static analysis, metrics) — never by asking the LLM to grade its
own work. (Self-correction without external feedback is unreliable —
[arXiv:2310.01798](https://arxiv.org/abs/2310.01798).) Phase 1 is review-only;
the auto-fix test gate lands in Phase 2.

## What runs today (Phase 1 / FR-1~7)

**review** (FR-1~3):
```
pull_request ──▶ collect files + diffs ──▶ Claude review ──▶ PR comment
                 (per-file truncation, file cap)   (cost/token logged)
```

**fix** (FR-4~7):
```
baseline pytest ──▶ Claude fix proposal ──▶ apply ──▶ re-run pytest ──▶ GATE ──▶ fix PR
(record red/green)   (full-file rewrite,            (FAIL_TO_PASS +      (only if
                      never touches tests)            PASS_TO_PASS)        gate passes)
                                                          │
                                                          └─ fail ──▶ discard + log reason
```

- **FR-1** trigger: `pull_request` (opened, synchronize)
- **FR-2** diff collection with per-file truncation + file cap (token budget)
- **FR-3** review lens — bugs, exception handling, logic errors, missing tests; style nits suppressed
- **FR-4** fix proposal only when a test is actually red; full-file rewrite (no fragile diff apply); test files are off-limits
- **FR-5** the gate — `gate.py` compares before/after pytest results; publishes only on FAIL_TO_PASS ≥ 1 **and** zero PASS_TO_PASS regressions; everything else is discarded with a logged reason
- **FR-6** verified fixes open a separate PR (what/why + before/after + cost); never auto-merged
- **FR-7** every LLM call logs tokens, estimated cost, latency, call count; fix outcome (publish/discard + reason) logged
- **NFR-3** per-run LLM call cap; **NFR-4** LLM/API failure → "on hold", never fails the PR

The gate ([gate.py](src/reviewbot/gate.py)) is the only thing that authorizes a fix PR — the LLM is never asked whether its own fix is good. Next: Phase 2 (PR-history mini-benchmark).

## Install on ChessLab

The bot lives here; ChessLab triggers it. See [docs/INSTALL_ON_CHESSLAB.md](docs/INSTALL_ON_CHESSLAB.md).

## Local development

```bash
pip install -e ".[dev]"
pytest -q
```

Layout: `src/reviewbot/` — one concern each: `config`, `llm` (cost logging),
`github_pr` (diff/PR meta), `review`, `comment`, `tests_runner` (pytest+junit),
`gate` (the deterministic decision), `fix` (LLM proposal + test-file guard),
`fix_pr` (branch/commit/push/open PR), `cli` (review/fix orchestration).
