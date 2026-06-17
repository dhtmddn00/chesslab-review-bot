# Installing the review bot on ChessLab

GitHub Actions `pull_request` workflows only run from the repo the PR targets,
so the bot's logic lives here and ChessLab calls it via one small workflow.

## 1. Add the Anthropic key to ChessLab secrets

`Settings → Secrets and variables → Actions → New repository secret`
- Name: `ANTHROPIC_API_KEY`
- Value: your Anthropic API key

(`GITHUB_TOKEN` is provided automatically; no need to create it.)

## 2. Add this workflow to ChessLab

Create `.github/workflows/ai-review.yml` in `dhtmddn00/chess-analysis-project`:

```yaml
name: AI Review

on:
  pull_request:
    types: [opened, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: dhtmddn00/chesslab-review-bot@main
        with:
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          github-token: ${{ secrets.GITHUB_TOKEN }}
```

## 3. Verify

Open a test PR. Within a minute the bot posts (or updates) a single review
comment, ending with a one-line cost/token footer. If the Anthropic API is
unavailable the comment reads "AI review on hold" and the check still passes
(NFR-4).

## Notes

- `pull-requests: write` is required for the bot to comment.
- Re-runs on new pushes **update** the same comment (hidden marker), they don't pile up.
- Pin to a release tag instead of `@main` once tagged.
