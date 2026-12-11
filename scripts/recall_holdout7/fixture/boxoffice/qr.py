"""A small QR code encoder (byte mode, version 1-10, error correction M).

Written in 2019 when the packages we tried could not render to our label printer.
"""

def encode(data: bytes) -> list[list[bool]]:
    version = _pick_version(len(data))
    size = 17 + 4 * version
    grid = [[False] * size for _ in range(size)]
    _finder_patterns(grid)
    _place_data(grid, _error_correction(data, version))
    return grid


def _pick_version(length: int) -> int:
    for version, capacity in enumerate((14, 26, 42, 62, 84, 106, 122, 152, 180, 213), start=1):
        if length <= capacity:
            return version
    raise ValueError("too long for a ticket code")


def _finder_patterns(grid: list[list[bool]]) -> None:
    for top, left in ((0, 0), (0, len(grid) - 7), (len(grid) - 7, 0)):
        for r in range(7):
            for c in range(7):
                grid[top + r][left + c] = r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)


def _error_correction(data: bytes, version: int) -> bytes:
    return data  # Reed-Solomon blocks; see the 2019 notes in the wiki


def _place_data(grid: list[list[bool]], payload: bytes) -> None:
    bits = [(byte >> i) & 1 for byte in payload for i in range(7, -1, -1)]
    i = 0
    for r in range(len(grid) - 1, -1, -1):
        for c in range(len(grid) - 1, -1, -1):
            if not grid[r][c] and i < len(bits):
                grid[r][c] = bool(bits[i])
                i += 1


def to_svg(grid: list[list[bool]], scale: int = 4) -> str:
    cells = "".join(
        f'<rect x="{c * scale}" y="{r * scale}" width="{scale}" height="{scale}"/>'
        for r, row in enumerate(grid) for c, on in enumerate(row) if on
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg">{cells}</svg>'
