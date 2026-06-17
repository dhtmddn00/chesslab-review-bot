"""The verification gate — the deterministic heart of the bot (FR-5).

The LLM only proposes a fix. Whether that fix is published is decided here, by
comparing test results before and after the patch. No LLM is consulted.

- PASS_TO_PASS: every test passing before the fix still passes after (no regression).
- FAIL_TO_PASS: at least one test that was failing before now passes.

A fix is publishable only if PASS_TO_PASS holds AND FAIL_TO_PASS is non-empty —
i.e. it provably fixes a test-detected defect without breaking anything.

`TestResults` maps a stable test id ("classname::name") to one of
"pass" | "fail" | "skip". A test present in the baseline but missing after the
fix counts as a regression (the fix deleted or renamed it).
"""

from __future__ import annotations

from dataclasses import dataclass, field

TestResults = dict[str, str]


@dataclass
class GateDecision:
    publish: bool
    reason: str
    fail_to_pass: list[str] = field(default_factory=list)
    pass_to_pass_total: int = 0
    regressions: list[str] = field(default_factory=list)


def evaluate(baseline: TestResults, after: TestResults) -> GateDecision:
    baseline_passing = {name for name, status in baseline.items() if status == "pass"}
    baseline_failing = {name for name, status in baseline.items() if status in ("fail", "error")}

    # PASS_TO_PASS: everything green before must still be green after.
    regressions = sorted(
        name for name in baseline_passing if after.get(name) != "pass"
    )

    # FAIL_TO_PASS: something red before is now green.
    fail_to_pass = sorted(
        name for name in baseline_failing if after.get(name) == "pass"
    )

    if not baseline_failing:
        return GateDecision(
            publish=False,
            reason="no failing test reproduces the defect — cannot verify a fix (gate requires a test that goes red→green)",
            pass_to_pass_total=len(baseline_passing),
        )

    if regressions:
        return GateDecision(
            publish=False,
            reason=f"fix regressed {len(regressions)} previously-passing test(s): {', '.join(regressions[:5])}",
            fail_to_pass=fail_to_pass,
            pass_to_pass_total=len(baseline_passing),
            regressions=regressions,
        )

    if not fail_to_pass:
        return GateDecision(
            publish=False,
            reason="fix did not turn any failing test green (FAIL_TO_PASS empty)",
            pass_to_pass_total=len(baseline_passing),
        )

    return GateDecision(
        publish=True,
        reason=f"{len(fail_to_pass)} test(s) fixed, no regression across {len(baseline_passing)} passing test(s)",
        fail_to_pass=fail_to_pass,
        pass_to_pass_total=len(baseline_passing),
    )
