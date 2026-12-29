"""Where devices stand in a room."""

from collections.abc import Collection

GAP = 1.6  # metres between devices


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
