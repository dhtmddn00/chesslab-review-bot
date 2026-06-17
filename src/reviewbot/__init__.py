"""ChessLab AI code review & auto-fix bot.

Design principle: the LLM only *proposes*. Final judgment is always made by
deterministic gates (tests, static analysis, metrics) — never by asking the
LLM to grade itself.

Phase 1 / FR-1~3 implemented here: PR trigger -> diff collection -> LLM review
comment. FR-4~7 (fix generation, test gate, fix-PR, full logging) come next.
"""

__version__ = "0.1.0"
