"""Where rooms and devices may stand."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

GAP = 1.6  # metres between devices
TOUCH = 0.01  # rooms may share a wall


def free_spot(width: float, depth: float, taken: Collection[tuple[float, float]]) -> tuple[float, float]:
    """The first grid position that no other device uses. A full room falls back to its centre."""
    row = GAP / 2 + 0.2
    while row < depth - 0.5:
        column = GAP / 2 + 0.2
        while column < width - 0.5:
            if all(abs(column - x) >= GAP * 0.75 or abs(row - z) >= GAP * 0.75 for x, z in taken):
                return round(column, 2), round(row, 2)
            column += GAP
        row += GAP
    return width / 2, depth / 2


@dataclass(frozen=True)
class Area:
    """A room on its floor, in metres."""

    x: float
    z: float
    width: float
    depth: float

    def overlaps(self, other: "Area") -> bool:
        return (
            self.x < other.x + other.width - TOUCH
            and other.x < self.x + self.width - TOUCH
            and self.z < other.z + other.depth - TOUCH
            and other.z < self.z + self.depth - TOUCH
        )


def layout_problem(floor: tuple[float, float], rooms: Mapping[str, Area]) -> str | None:
    """Why these rooms do not fit on a floor of this width and depth, or None."""
    width, depth = floor
    placed: list[tuple[str, Area]] = []
    for name, area in rooms.items():
        outside = area.x < -TOUCH or area.z < -TOUCH
        if outside or area.x + area.width > width + TOUCH or area.z + area.depth > depth + TOUCH:
            return f"{name} does not fit on the floor."
        for other_name, other in placed:
            if area.overlaps(other):
                return f"{name} overlaps {other_name}."
        placed.append((name, area))
    return None
