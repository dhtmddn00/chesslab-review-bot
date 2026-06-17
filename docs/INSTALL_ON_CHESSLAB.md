# Installing the review bot on ChessLab

GitHub Actions `pull_request` workflows only run from the repo the PR targets,
so the bot's logic lives here and ChessLab calls it via one small workflow.

## 1. Add the Anthropic key to ChessLab secrets

`Settings → Secrets and variables → Actions → New repository secret`
- Name: `ANTHROPIC_API_KEY`
- Value: your Anthropic API key

(`GITHUB_TOKEN` is provided automatically.)

## 2. Add this workflow to ChessLab

Create `.github/workflows/ai-review.yml` in `dhtmddn00/chess-analysis-project`:

```yaml
name: AI Review

on:
  pull_request:
    types: [opened, synchronize]

permissions:
  contents: write        # fix mode pushes a branch
  pull-requests: write   # both modes comment / open the fix PR

jobs:
  # FR-1~3 — review comment. No checkout needed (diff comes from the API).
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: dhtmddn00/chesslab-review-bot@main
        with:
          mode: review
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          github-token: ${{ secrets.GITHUB_TOKEN }}

  # FR-4~7 — propose a fix, verify it against the worker's pytest suite,
  # open a fix PR only if FAIL_TO_PASS + PASS_TO_PASS both hold.
  autofix:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ github.event.pull_request.head.ref }}
          fetch-depth: 0        # needed to branch + push the fix
      - uses: dhtmddn00/chesslab-review-bot@main
        with:
          mode: fix
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          github-token: ${{ secrets.GITHUB_TOKEN }}
```

## 3. Verify

- **Review:** open any PR → within a minute the bot posts/updates one review
  comment with a cost/token footer.
- **Auto-fix:** open a PR that makes an existing worker test **fail**. The bot
  proposes a fix, re-runs the suite, and:
  - opens a **separate fix PR** (targeting your branch) only if the failing
    test goes green with no regression — never auto-merged;
  - otherwise posts "No auto-fix opened" with the gate's reason.

If the Anthropic API is down, comments read "on hold" and checks still pass (NFR-4).

## Notes & limits

- The verification suite is **pytest in `chess-analysis-worker`** for this slice.
  Point it elsewhere with the `test-workdir` / `test-requirements` inputs;
  gradle/npm suites are a later extension.
- The bot **never edits test files** — a fix that could only pass by weakening a
  test is rejected (the gate also treats a deleted test as a regression).
- Auto-fix pushes a branch, so it needs `contents: write`. Cross-fork PRs can't
  be pushed to and are out of scope for this slice.
- Pin to a release tag instead of `@main` once tagged.
