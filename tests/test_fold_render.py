"""Orientation and outline checks for folded-product rendering.

Run with: python3 -I tests/test_fold_render.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.geometry import Rect, product_outline  # noqa: E402
from press.paper import PAPERS  # noqa: E402
from press.fold_solver import palette  # noqa: E402
from press.fold_render import render  # noqa: E402

BLACK = palette(PAPERS['white'])[0b1000]
WHITE = palette(PAPERS['white'])[0]


def planes(width, height, lit_by_plate):
    """Build four binary plates; ``lit_by_plate`` maps plate index -> coords."""
    result = []
    for plate in range(4):
        plane = bytearray(width * height)
        for x, y in lit_by_plate.get(plate, ()):
            plane[y * width + x] = 255
        result.append(plane)
    return result


class RenderTests(unittest.TestCase):
    def condition(self, crease, window, glue=()):
        return type('C', (), {'index': 0, 'die': (0, 0), 'crease': crease,
                              'window': Rect(*window),
                              'glues': tuple(Rect(*g) for g in glue)})()

    def sampler(self, rgb, outline):
        ox, oy, ow, oh = outline
        def pixel(x, y):
            base = ((y - oy) * ow + (x - ox)) * 3
            return tuple(rgb[base:base + 3])
        return pixel

    def test_window_shows_reflected_back_pixel(self):
        width, height = 20, 6
        crease = 10
        window = (6, 1, 3, 2)   # folded x 6..8 -> backing x 13..11
        front = planes(width, height, {3: {(0, 0)}})          # front K at 0,0
        back = planes(width, height, {3: {(13, 2)}})          # back K at 13,2
        rgb, outline = render(front, back, self.condition(crease, window),
                              width, height, 'white')
        self.assertEqual(outline, (0, 0, 10, 6))
        pixel = self.sampler(rgb, outline)
        self.assertEqual(pixel(6, 2), BLACK)   # folded 6 <- back 13
        self.assertEqual(pixel(6, 1), WHITE)
        self.assertEqual(pixel(0, 0), BLACK)   # front outside window

    def test_outside_window_shows_front_not_back(self):
        width, height = 20, 6
        crease = 10
        window = (2, 1, 2, 2)
        front = planes(width, height, {3: {(4, 3)}})
        back = planes(width, height, {3: {(5, 3)}})  # behind x=4 -> 2*10-1-4=15
        rgb, outline = render(front, back, self.condition(crease, window),
                              width, height, 'white')
        pixel = self.sampler(rgb, outline)
        self.assertEqual(pixel(4, 3), BLACK)   # front wins outside window
        # Back ink at sheet 15 maps to folded 4, but front already covers it.

    def test_protruding_panel_and_negative_origin(self):
        width, height = 10, 5
        crease = 3
        self.assertEqual(product_outline(crease, width, height), (-4, 0, 7, 5))
        window = (1, 0, 2, 2)  # folded x 1,2 -> backing 4,3
        front = planes(width, height, {3: {(0, 0)}})
        back = planes(width, height, {3: {(4, 0), (9, 0)}})
        rgb, outline = render(front, back, self.condition(crease, window),
                              width, height, 'white')
        self.assertEqual(outline, (-4, 0, 7, 5))
        pixel = self.sampler(rgb, outline)
        self.assertEqual(pixel(-4, 0), BLACK)  # protruding: sheet x=9
        self.assertEqual(pixel(-1, 0), WHITE)  # protruding: sheet x=6
        self.assertEqual(pixel(1, 0), BLACK)   # window: sheet x=4
        self.assertEqual(pixel(0, 0), BLACK)   # left-panel front

    def test_no_protrusion_when_left_panel_wider(self):
        self.assertEqual(product_outline(14, 20, 4), (0, 0, 14, 4))


if __name__ == '__main__':
    unittest.main()
