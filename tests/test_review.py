from reviewbot.github_pr import ChangedFile
from reviewbot.review import build_prompt, review


class FakeLLM:
    def __init__(self):
        self.calls = []

    def complete(self, system, user, max_tokens=4000):
        self.calls.append((system, user))
        return "Looks good."


def test_build_prompt_includes_diff_and_header():
    files = [ChangedFile("worker/main.py", "modified", 3, 1, "+ x = 1")]
    prompt = build_prompt(files)
    assert "worker/main.py (modified, +3/-1)" in prompt
    assert "```diff" in prompt
    assert "+ x = 1" in prompt


def test_build_prompt_marks_binary_files():
    files = [ChangedFile("logo.png", "added", 0, 0, "")]
    prompt = build_prompt(files)
    assert "no textual diff" in prompt


def test_review_no_files_short_circuits():
    llm = FakeLLM()
    out = review([], llm)
    assert "nothing to review" in out.lower()
    assert llm.calls == []


def test_review_calls_llm_when_files_present():
    llm = FakeLLM()
    files = [ChangedFile("a.py", "modified", 1, 0, "+ y = 2")]
    out = review(files, llm)
    assert out == "Looks good."
    assert len(llm.calls) == 1
