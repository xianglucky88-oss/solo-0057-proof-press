"""Reading-direction helpers shared by the delivery order and press simulation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """Axis-aligned rectangle in reading-direction pixel coordinates."""

    x: int
    y: int
    width: int
    height: int

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def as_dict(self):
        return {'x': self.x, 'y': self.y, 'width': self.width, 'height': self.height}


def clamp_region(x, y, width, height, image_width, image_height):
    """Intersect a proposed protection rectangle with the card's pixel grid."""
    left = max(0, min(image_width, x))
    top = max(0, min(image_height, y))
    right = max(0, min(image_width, x + width))
    bottom = max(0, min(image_height, y + height))
    if right <= left or bottom <= top:
        return None
    return Rect(left, top, right - left, bottom - top)
