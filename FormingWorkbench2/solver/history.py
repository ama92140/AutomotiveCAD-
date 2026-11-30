"""Solver event history with bounded size (decimation)."""
from dataclasses import asdict, dataclass


@dataclass
class SolverEvent:
    phase: str  # "cycle" | "iteration"
    index: int
    sub_index: int
    residual: float
    dt: float
    decision: str
    time: float


class SolverHistory:
    """Event log capped at ``max_events`` by progressive decimation."""

    def __init__(self, max_events: int = 5000):
        self.max_events = max(1, int(max_events))
        self._events = []
        self._stride = 1
        self._seen = 0

    def append(self, event: SolverEvent) -> None:
        keep = self._seen % self._stride == 0
        self._seen += 1
        if not keep:
            return
        self._events.append(event)
        if len(self._events) > self.max_events:
            # Halve the log (keep every other event) and double the stride.
            self._events = self._events[::2]
            self._stride *= 2

    def rows(self) -> list:
        return [asdict(e) for e in self._events]

    def __len__(self) -> int:
        return len(self._events)
