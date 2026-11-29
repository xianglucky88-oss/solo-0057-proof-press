"""Sheet-space geometry for a vertical fold-over window carton.

The flat sheet is indexed with the printed *front* side up.  Pixel ``(x, y)``
covers the half-open sheet area ``[x, x+1) x [y, y+1)``.  A crease on a cell
edge at ``x = c`` reflects sheet pixel ``x`` onto pixel ``2*c - 1 - x``.  That
reflected pixel is the sheet location of the right-hand panel's back side seen
from the front through a window on the fixed left-hand panel once the right
panel has been folded underneath it.

All rectangles are in flat-sheet coordinates (``x`` from the left edge, ``y``
from the top edge, front side up) unless a name says "folded".
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """An axis-aligned rectangle of sheet pixels (half-open right/bottom)."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self):
        for name, value in (('x', self.x), ('y', self.y),
                            ('width', self.width), ('height', self.height)):
            if type(value) is not int:
                raise ValueError(f'Rectangle {name} must be an integer.')

    @property
    def right(self):
        return self.x + self.width

    @property
    def bottom(self):
        return self.y + self.height

    @property
    def empty(self):
        return self.width <= 0 or self.height <= 0

    def moved(self, dx, dy):
        return Rect(self.x + dx, self.y + dy, self.width, self.height)

    def contains(self, x, y):
        return self.x <= x < self.right and self.y <= y < self.bottom

    def pixels(self):
        for y in range(self.y, self.bottom):
            for x in range(self.x, self.right):
                yield x, y

    def as_dict(self):
        return {'x': self.x, 'y': self.y,
                'width': self.width, 'height': self.height}


def fold_left_edge(crease, width):
    """Leftmost folded-view x of the right panel after folding it left."""
    return 2 * crease - width


def product_outline(crease, width, height):
    """Crop of the finished carton in folded-view pixels.

    Returns ``(origin_x, origin_y, width, height)``.  The image origin (the
    crop's top-left pixel) maps to flat-sheet coordinate
    ``(origin_x, origin_y)``.
    """
    left = min(0, fold_left_edge(crease, width))
    return left, 0, crease - left, height


def backing_x(folded_x, crease):
    """Sheet x of the right-panel dot seen at folded x through the window."""
    return 2 * crease - 1 - folded_x


def panel_issue(rect, crease, width, height):
    """First geometry problem for a window/glue rectangle, or ``None``.

    The returned dict carries a machine-readable ``reason``, the offending
    folded/sheet ``landing`` point and, where relevant, the ``backing`` sheet
    point that would have been needed.
    """
    if rect.empty:
        return {'reason': 'empty',
                'landing': [rect.x, rect.y], 'backing': None}
    if rect.y < 0:
        return {'reason': 'outside-sheet',
                'landing': [rect.x, rect.y], 'backing': None}
    if rect.bottom > height:
        return {'reason': 'outside-sheet',
                'landing': [rect.right - 1, rect.bottom - 1], 'backing': None}
    if rect.x < 0:
        return {'reason': 'outside-left-panel',
                'landing': [rect.x, rect.y], 'backing': None}
    if rect.right > crease:
        return {'reason': 'outside-left-panel',
                'landing': [rect.right - 1, rect.y], 'backing': None}
    if rect.x < fold_left_edge(crease, width):
        return {'reason': 'unbacked',
                'landing': [rect.x, rect.y],
                'backing': [backing_x(rect.x, crease), rect.y]}
    return None
