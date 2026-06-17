"""LLM wrapper with token / cost / latency / call-count logging (FR-7).

Every call is logged. A call cap (NFR-3) prevents runaway retries. The wrapper
is provider-thin on purpose: it exposes one `complete()` method so the review
and (later) fix-generation modules don't embed SDK details.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import anthropic

from . import config

# USD per 1M tokens (input, output). Used only for cost *estimation* in logs.
_PRICING = {
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


@dataclass
class CallRecord:
    model: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    cost_usd: float


@dataclass
class CallLog:
    """Accumulates per-call usage so the run can report totals (FR-7)."""

    records: list[CallRecord] = field(default_factory=list)

    @property
    def calls(self) -> int:
        return len(self.records)

    @property
    def total_cost_usd(self) -> float:
        return sum(r.cost_usd for r in self.records)

    @property
    def total_input_tokens(self) -> int:
        return sum(r.input_tokens for r in self.records)

    @property
    def total_output_tokens(self) -> int:
        return sum(r.output_tokens for r in self.records)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = _PRICING.get(model, _PRICING["claude-opus-4-8"])
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000


class CallLimitExceeded(RuntimeError):
    pass


class LLMClient:
    def __init__(self, api_key: str, model: str, max_calls: int = config.MAX_LLM_CALLS):
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._max_calls = max_calls
        self.log = CallLog()

    def complete(self, system: str, user: str, max_tokens: int = 4000) -> str:
        if self.log.calls >= self._max_calls:
            raise CallLimitExceeded(f"LLM call cap reached ({self._max_calls})")

        started = time.monotonic()
        response = self._client.messages.create(
            model=self._model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        latency = time.monotonic() - started

        usage = response.usage
        cost = estimate_cost(self._model, usage.input_tokens, usage.output_tokens)
        self.log.records.append(
            CallRecord(
                model=self._model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_s=latency,
                cost_usd=cost,
            )
        )
        print(
            f"[llm] call {self.log.calls} model={self._model} "
            f"in={usage.input_tokens} out={usage.output_tokens} "
            f"latency={latency:.1f}s cost=${cost:.4f}"
        )

        return "".join(b.text for b in response.content if b.type == "text")
