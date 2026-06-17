"""Turn collected diffs into an LLM review comment (FR-3).

Review lens: bug potential, missing exception handling, clear logic errors,
missing tests. Style/taste nits are explicitly deprioritized as noise.
"""

from __future__ import annotations

from .github_pr import ChangedFile

_SYSTEM = """You are a senior code reviewer for the ChessLab project \
(Spring API + Python analysis worker + Next.js frontend).

Review the pull request diff for real defects, in priority order:
1. Bugs and clear logic errors
2. Missing or incorrect exception/error handling
3. Edge cases that will break at runtime
4. Missing test coverage for changed behavior

Rules:
- Style, formatting, and naming preferences are noise — do NOT report them.
- Only flag issues you can point to in the diff. Do not speculate about code you cannot see.
- If the change looks correct, say so briefly rather than inventing concerns.
- Be concise. Lead with the finding, then the reason.

Output GitHub-flavored Markdown:
- A one-line summary verdict.
- Then a bulleted list of findings, each as: `file:line` — finding (severity: high/medium/low).
- If there are no real issues, output just the summary line.
"""


def build_prompt(files: list[ChangedFile]) -> str:
    """Render the changed files into a single review prompt (pure; unit-tested)."""
    parts: list[str] = []
    for f in files:
        header = f"### {f.filename} ({f.status}, +{f.additions}/-{f.deletions})"
        if f.patch:
            body = f"```diff\n{f.patch}\n```"
        else:
            body = "_(no textual diff — binary or too large)_"
        parts.append(f"{header}\n{body}")
    return "\n\n".join(parts)


def review(files: list[ChangedFile], llm) -> str:
    """Ask the LLM for a review. Returns Markdown for a PR comment."""
    if not files:
        return "No changed files detected — nothing to review."
    prompt = build_prompt(files)
    return llm.complete(system=_SYSTEM, user=prompt, max_tokens=4000)
