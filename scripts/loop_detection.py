"""Conservative output-side loop detection for streamed text generation.

This is deliberately separate from sampler penalties: it observes the visible
stream and never changes model sampling settings.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

ANSI_ESCAPE = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


@dataclass(frozen=True)
class LoopMatch:
    repetitions: int
    cycle_chars: int
    excerpt: str


class OutputLoopDetector:
    """Flag three or more consecutive copies of a substantial output segment."""

    def __init__(self, *, minimum_cycle_chars: int = 80, maximum_cycle_chars: int = 1024) -> None:
        if minimum_cycle_chars < 1 or maximum_cycle_chars < minimum_cycle_chars:
            raise ValueError("Invalid loop detector cycle bounds")
        self.minimum_cycle_chars = minimum_cycle_chars
        self.maximum_cycle_chars = maximum_cycle_chars
        self._buffer = ""
        self._match: LoopMatch | None = None

    @property
    def match(self) -> LoopMatch | None:
        return self._match

    def feed(self, chunk: bytes) -> LoopMatch | None:
        """Consume one output chunk and return the first high-confidence loop."""
        if self._match is not None or not chunk:
            return None
        decoded = ANSI_ESCAPE.sub("", chunk.decode("utf-8", errors="replace"))
        # Ignore ANSI color/control sequences and collapse spacing so harmless
        # line-wrap changes do not hide a verbatim repeated code block.
        self._buffer = (self._buffer + decoded)[-8192:]
        normalized = re.sub(r"\s+", " ", self._buffer).strip()
        upper = min(self.maximum_cycle_chars, len(normalized) // 3)
        for cycle_size in range(self.minimum_cycle_chars, upper + 1):
            cycle = normalized[-cycle_size:]
            if (
                cycle == normalized[-2 * cycle_size : -cycle_size]
                and cycle == normalized[-3 * cycle_size : -2 * cycle_size]
            ):
                excerpt = cycle[:240]
                self._match = LoopMatch(
                    repetitions=3,
                    cycle_chars=cycle_size,
                    excerpt=excerpt,
                )
                return self._match
        return None
