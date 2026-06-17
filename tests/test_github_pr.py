from reviewbot.github_pr import ChangedFile, truncate_patch


def _file(patch: str) -> ChangedFile:
    return ChangedFile("a.py", "modified", 1, 0, patch)


def test_short_patch_is_untouched():
    f = truncate_patch(_file("line1\nline2"), max_lines=10)
    assert not f.truncated
    assert f.patch == "line1\nline2"


def test_long_patch_is_truncated_with_notice():
    patch = "\n".join(f"+ line {i}" for i in range(50))
    f = truncate_patch(_file(patch), max_lines=10)
    assert f.truncated
    assert f.patch.count("\n") == 10  # 10 kept lines + notice line
    assert "truncated 40 more lines" in f.patch


def test_empty_patch_binary_file():
    f = truncate_patch(_file(""), max_lines=10)
    assert not f.truncated
    assert f.patch == ""
