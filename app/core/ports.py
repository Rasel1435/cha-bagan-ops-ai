"""Ports (interfaces) owned by the core. Adapters live outside the core."""
from typing import Protocol


class Reasoning(Protocol):
    """The 'AI' port. One adapter uses an LLM, another uses plain rules,
    a third can inject faults. The core never knows which one it talks to."""

    def classify_log(self, message: str) -> dict:
        """-> {"failure_mode": str|None, "reason": str}"""

    def assess_intent(self, revision: dict, context: dict) -> dict:
        """-> {"intent": "emergency_declared"|"possible_deliberate"|"routine"|"unclear", "reason": str}"""

    def write_narrative(self, attribution: dict) -> str:
        """Operator-facing explanation with honest uncertainty."""
