"""The alert lifecycle and severity order from docs/SECURITY-DESIGN.md."""

from enum import StrEnum


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Status(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"


ACTIVE = frozenset({Status.OPEN, Status.ACKNOWLEDGED, Status.IN_PROGRESS})
CLOSED = frozenset(Status) - ACTIVE

MOVES: dict[Status, frozenset[Status]] = {
    Status.OPEN: frozenset({Status.ACKNOWLEDGED, Status.FALSE_POSITIVE}),
    Status.ACKNOWLEDGED: frozenset({Status.IN_PROGRESS, Status.RESOLVED, Status.FALSE_POSITIVE}),
    Status.IN_PROGRESS: frozenset({Status.RESOLVED, Status.FALSE_POSITIVE}),
    Status.RESOLVED: frozenset({Status.OPEN}),
    Status.FALSE_POSITIVE: frozenset({Status.OPEN}),
}

_ORDER = list(Severity)


def may_move(current: Status, target: Status) -> bool:
    return target in MOVES[current]


def needs_note(current: Status, target: Status) -> bool:
    """Closing and reopening must be explained."""
    return target in CLOSED or current in CLOSED


def worst(first: Severity, second: Severity) -> Severity:
    return max(first, second, key=_ORDER.index)
