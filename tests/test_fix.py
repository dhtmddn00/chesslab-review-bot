from reviewbot.fix import build_fix_prompt, is_test_path, parse_fix_response


def test_is_test_path_variants():
    assert is_test_path("chess-analysis-worker/tests/test_main.py")
    assert is_test_path("src/test_foo.py")
    assert is_test_path("a/b/foo_test.py")
    assert is_test_path("frontend/x.spec.ts")
    assert not is_test_path("chess-analysis-worker/src/worker/main.py")
    assert not is_test_path("src/contesting.py")  # 'test' substring, not a test file


def test_parse_fix_response_plain_json():
    text = '{"can_fix": true, "summary": "fixed off-by-one", "files": [{"path": "src/a.py", "content": "x = 1\\n"}]}'
    p = parse_fix_response(text)
    assert p.can_fix
    assert p.files == {"src/a.py": "x = 1\n"}


def test_parse_fix_response_fenced_json_with_prose():
    text = "Sure, here is the fix:\n```json\n{\"can_fix\": true, \"summary\": \"s\", \"files\": [{\"path\": \"m.py\", \"content\": \"y=2\"}]}\n```\nDone."
    p = parse_fix_response(text)
    assert p.can_fix
    assert p.files["m.py"] == "y=2"


def test_parse_fix_response_strips_test_file_edits():
    # Integrity guard: edits to test files must be dropped.
    text = '{"can_fix": true, "summary": "s", "files": [{"path": "tests/test_x.py", "content": "assert True"}]}'
    p = parse_fix_response(text)
    assert not p.can_fix  # only file was a test → nothing editable left
    assert p.files == {}


def test_parse_fix_response_keeps_source_drops_test():
    text = (
        '{"can_fix": true, "summary": "s", "files": ['
        '{"path": "src/a.py", "content": "ok"},'
        '{"path": "tests/test_a.py", "content": "weakened"}]}'
    )
    p = parse_fix_response(text)
    assert p.can_fix
    assert p.files == {"src/a.py": "ok"}


def test_parse_fix_response_cannot_fix():
    p = parse_fix_response('{"can_fix": false, "summary": "too risky", "files": []}')
    assert not p.can_fix


def test_parse_fix_response_garbage():
    p = parse_fix_response("the model rambled with no json")
    assert not p.can_fix


def test_build_fix_prompt_includes_tests_and_files():
    prompt = build_fix_prompt(
        {"tests.test_a::test_bad": "assert 1 == 2"},
        {"src/a.py": "def f(): return 2"},
    )
    assert "tests.test_a::test_bad" in prompt
    assert "assert 1 == 2" in prompt
    assert "src/a.py" in prompt
    assert "def f(): return 2" in prompt
