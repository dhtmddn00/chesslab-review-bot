from reviewbot.gate import evaluate


def test_publish_when_failing_goes_green_and_no_regression():
    baseline = {"t_a": "pass", "t_b": "fail", "t_c": "pass"}
    after = {"t_a": "pass", "t_b": "pass", "t_c": "pass"}
    d = evaluate(baseline, after)
    assert d.publish
    assert d.fail_to_pass == ["t_b"]
    assert d.pass_to_pass_total == 2
    assert d.regressions == []


def test_discard_on_regression_even_if_target_fixed():
    baseline = {"t_a": "pass", "t_b": "fail"}
    after = {"t_a": "fail", "t_b": "pass"}  # fixed t_b but broke t_a
    d = evaluate(baseline, after)
    assert not d.publish
    assert "regress" in d.reason
    assert d.regressions == ["t_a"]


def test_discard_when_no_failing_test_to_begin_with():
    baseline = {"t_a": "pass", "t_b": "pass"}
    after = {"t_a": "pass", "t_b": "pass"}
    d = evaluate(baseline, after)
    assert not d.publish
    assert "no failing test" in d.reason


def test_discard_when_fix_does_not_turn_anything_green():
    baseline = {"t_a": "pass", "t_b": "fail"}
    after = {"t_a": "pass", "t_b": "fail"}
    d = evaluate(baseline, after)
    assert not d.publish
    assert "FAIL_TO_PASS empty" in d.reason


def test_deleted_test_counts_as_regression():
    # The fix removed t_a (gaming the gate) — it's missing in `after`.
    baseline = {"t_a": "pass", "t_b": "fail"}
    after = {"t_b": "pass"}
    d = evaluate(baseline, after)
    assert not d.publish
    assert d.regressions == ["t_a"]


def test_error_status_treated_as_failing():
    baseline = {"t_a": "pass", "t_b": "error"}
    after = {"t_a": "pass", "t_b": "pass"}
    d = evaluate(baseline, after)
    assert d.publish
    assert d.fail_to_pass == ["t_b"]
