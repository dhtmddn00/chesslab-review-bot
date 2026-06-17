"""LLM fix-proposal generation (FR-4).

Given the failing tests and the current content of candidate source files, ask
the LLM for corrected *full file contents*. Full-file replacement avoids fragile
diff application — the patch either parses into concrete files or it doesn't.

Integrity guard: the bot must never edit test files. Letting the LLM weaken or
delete a test would defeat the verification gate, so test-path edits are dropped
here and the gate would reject them anyway (a removed test reads as a regression).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

_SYSTEM = """You fix a clear, test-detected defect in the ChessLab codebase.

You are given the names and output of failing tests, plus the current full \
content of candidate source files. Return corrected FULL file contents for the \
files you need to change.

Hard rules:
- Fix only the defect the failing tests point to. Do not refactor unrelated code.
- NEVER modify test files. If the only way to make a test pass is to change the \
test, you cannot fix it — set can_fix to false.
- Return the complete file content, not a diff or a fragment.
- If you cannot fix the defect with confidence, set can_fix to false.

Respond with ONLY a JSON object, no prose, in this shape:
{"can_fix": true/false, "summary": "one paragraph: what was wrong and what you changed",
 "files": [{"path": "relative/path.py", "content": "<full corrected file>"}]}
"""


@dataclass
class FixProposal:
    can_fix: bool
    summary: str
    files: dict[str, str]  # path -> full new content


def is_test_path(path: str) -> bool:
    """Paths the bot refuses to edit (pure; unit-tested)."""
    norm = path.replace("\\", "/").lower()
    base = norm.rsplit("/", 1)[-1]
    return (
        "/tests/" in norm
        or "/test/" in norm
        or base.startswith("test_")
        or base.endswith("_test.py")
        or base.endswith(".test.ts")
        or base.endswith(".spec.ts")
    )


def parse_fix_response(text: str) -> FixProposal:
    """Extract the JSON proposal from an LLM response (pure; unit-tested).

    Test-file edits are stripped here as a hard integrity guard.
    """
    payload = _extract_json(text)
    if payload is None:
        return FixProposal(can_fix=False, summary="could not parse a fix proposal", files={})

    if not payload.get("can_fix"):
        return FixProposal(
            can_fix=False,
            summary=payload.get("summary", "model declined to propose a fix"),
            files={},
        )

    files: dict[str, str] = {}
    for entry in payload.get("files", []):
        path = entry.get("path")
        content = entry.get("content")
        if not path or content is None:
            continue
        if is_test_path(path):
            continue  # refuse to touch tests
        files[path] = content

    if not files:
        return FixProposal(
            can_fix=False,
            summary="proposal contained no editable (non-test) source files",
            files={},
        )

    return FixProposal(can_fix=True, summary=payload.get("summary", ""), files=files)


def _extract_json(text: str) -> dict | None:
    # Prefer a fenced ```json block; otherwise take the outermost {...}.
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        candidate = text[start : end + 1]
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def build_fix_prompt(failing: dict[str, str], file_contents: dict[str, str]) -> str:
    """Render failing tests + candidate file contents into a prompt (pure)."""
    parts = ["## Failing tests\n"]
    for test_id, output in failing.items():
        parts.append(f"### {test_id}\n```\n{output.strip()}\n```")
    parts.append("\n## Candidate source files (full current content)\n")
    for path, content in file_contents.items():
        parts.append(f"### {path}\n```\n{content}\n```")
    return "\n".join(parts)


def propose_fix(failing: dict[str, str], file_contents: dict[str, str], llm) -> FixProposal:
    if not failing or not file_contents:
        return FixProposal(can_fix=False, summary="no failing tests or candidate files", files={})
    prompt = build_fix_prompt(failing, file_contents)
    raw = llm.complete(system=_SYSTEM, user=prompt, max_tokens=8000)
    return parse_fix_response(raw)
