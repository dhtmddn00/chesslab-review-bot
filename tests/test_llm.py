import pytest

from reviewbot.llm import CallLimitExceeded, CallLog, CallRecord, LLMClient, estimate_cost


def test_estimate_cost_opus():
    # 1M input + 1M output at $5/$25
    assert estimate_cost("claude-opus-4-8", 1_000_000, 1_000_000) == pytest.approx(30.0)


def test_estimate_cost_unknown_model_falls_back_to_opus():
    assert estimate_cost("mystery", 1_000_000, 0) == pytest.approx(5.0)


def test_call_log_totals():
    log = CallLog()
    log.records.append(CallRecord("claude-opus-4-8", 100, 50, 1.0, 0.002))
    log.records.append(CallRecord("claude-opus-4-8", 200, 60, 1.5, 0.003))
    assert log.calls == 2
    assert log.total_input_tokens == 300
    assert log.total_output_tokens == 110
    assert log.total_cost_usd == pytest.approx(0.005)


def test_call_cap_enforced(monkeypatch):
    # Build a client without touching the network, then trip the cap.
    client = LLMClient.__new__(LLMClient)
    client._client = None
    client._model = "claude-opus-4-8"
    client._max_calls = 0
    client.log = CallLog()
    with pytest.raises(CallLimitExceeded):
        client.complete("sys", "user")
