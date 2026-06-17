from reviewbot.tests_runner import parse_failures, parse_junit

_XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="4">
  <testcase classname="tests.test_a" name="test_ok"/>
  <testcase classname="tests.test_a" name="test_bad">
    <failure message="assert 1 == 2">boom</failure>
  </testcase>
  <testcase classname="tests.test_b" name="test_err">
    <error message="ValueError">trace</error>
  </testcase>
  <testcase classname="tests.test_b" name="test_skipped">
    <skipped message="nope"/>
  </testcase>
</testsuite></testsuites>"""


def test_parse_junit_statuses():
    r = parse_junit(_XML)
    assert r["tests.test_a::test_ok"] == "pass"
    assert r["tests.test_a::test_bad"] == "fail"
    assert r["tests.test_b::test_err"] == "error"
    assert r["tests.test_b::test_skipped"] == "skip"


def test_parse_failures_collects_only_failing_with_messages():
    f = parse_failures(_XML)
    assert set(f) == {"tests.test_a::test_bad", "tests.test_b::test_err"}
    assert "assert 1 == 2" in f["tests.test_a::test_bad"]
    assert "ValueError" in f["tests.test_b::test_err"]


def test_parse_handles_nested_testsuites_root():
    # Root is <testsuites>; iter() must still find the cases.
    assert len(parse_junit(_XML)) == 4
