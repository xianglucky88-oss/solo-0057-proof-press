"""Checks for the fold-over window work order.

Run with: python3 -I tests/test_fold.py
"""

import base64
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.geometry import Rect, backing_x, panel_issue, product_outline  # noqa: E402
from press.paper import PAPERS  # noqa: E402
from press.raster import Raster  # noqa: E402
from press.settings import Settings  # noqa: E402
from press.fold_solver import palette  # noqa: E402
from press.fold_workflow import FoldRejected, solve  # noqa: E402


def solid(width, height, rgba):
    return Raster(width, height, bytes(rgba) * (width * height))


def settings(**over):
    base = dict(black=75, ink=260, paper='white', cell=2, offsets=[[0, 0]] * 4)
    base.update(over)
    return Settings.parse(base)


class GeometryTests(unittest.TestCase):
    def test_backing_reflection(self):
        # crease at 4 reflects pixel 4 (first right-panel pixel) onto 3.
        self.assertEqual(backing_x(3, 4), 4)
        self.assertEqual(backing_x(0, 4), 7)

    def test_outline_when_right_panel_wider(self):
        # sheet 10 wide, crease 3 -> right panel 7 wide sticks out 4 to the
        # left of the sheet. Folded view spans sheet x -4 .. 2 (7 px).
        self.assertEqual(product_outline(3, 10, 5), (-4, 0, 7, 5))

    def test_outline_when_left_panel_wider(self):
        self.assertEqual(product_outline(8, 10, 5), (0, 0, 8, 5))

    def test_window_leaves_left_panel(self):
        issue = panel_issue(Rect(5, 0, 4, 4), 6, 20, 20)
        self.assertEqual(issue['reason'], 'outside-left-panel')

    def test_window_unbacked(self):
        # crease 18, sheet width 20 -> right panel only 2 wide, fold edge 16.
        issue = panel_issue(Rect(0, 0, 2, 2), 18, 20, 20)
        self.assertEqual(issue['reason'], 'unbacked')


class ColourTests(unittest.TestCase):
    def test_palette_matches_composite(self):
        from press.composite import composite
        for name, paper in PAPERS.items():
            for combo in range(16):
                plates = [bytearray([255 if combo >> p & 1 else 0]) for p in range(4)]
                rgb = palette(paper)[combo]
                self.assertEqual(tuple(composite(plates, paper)), rgb,
                                 (name, combo))


def document(width, height, crease, window, glue, signature, tol=2,
             patch=None, dies=None, creases=None):
    doc = {
        'crease': crease,
        'window': {'x': window[0], 'y': window[1],
                   'width': window[2], 'height': window[3]},
        'glue': ({'x': glue[0], 'y': glue[1], 'width': glue[2], 'height': glue[3]}
                 if isinstance(glue, tuple) else
                 [{'x': g[0], 'y': g[1], 'width': g[2], 'height': g[3]} for g in glue]),
        'signature': [list(rgb) for rgb in signature],
        'tolerance': list(tol) if isinstance(tol, list) else [tol, tol, tol],
    }
    if patch is not None:
        doc['patch'] = [{'x': p[0], 'y': p[1], 'width': p[2], 'height': p[3]}
                        for p in patch]
    if dies is not None:
        doc['dies'] = [list(d) for d in dies]
    if creases is not None:
        doc['creases'] = creases
    return doc


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.paper = PAPERS['white']
        self.white = palette(self.paper)[0]
        self.blue = palette(self.paper)[0b0011]  # C+M

    def blank(self, width, height):
        return solid(width, height, (255, 255, 255, 255))

    def test_trivial_window_transparent(self):
        width, height = 24, 8
        crease, window, glue = 12, (4, 2, 4, 3), (3, 6, 2, 1)
        signature = [self.white] * (4 * 3)
        doc = document(width, height, crease, window, glue, signature)
        front = self.blank(width, height)
        back = self.blank(width, height)
        result = solve(front, back, settings(), doc)
        self.assertTrue(all(c['pass'] for c in result['conditions']))
        self.assertEqual(result['retouch']['dotChanges'], 0)

    def test_window_needs_back_ink_and_glue_stays_clean(self):
        width, height = 24, 8
        crease, window, glue = 12, (4, 2, 4, 3), (3, 6, 2, 1)
        signature = [self.blue] * (4 * 3)
        doc = document(width, height, crease, window, glue, signature,
                       dies=[[0, 0], [1, 0]], creases=[11, 12])
        front = self.blank(width, height)
        back = self.blank(width, height)
        patch = [(12, 0, 12, height)]  # right-panel backing region only
        doc['patch'] = [{'x': p[0], 'y': p[1], 'width': p[2], 'height': p[3]}
                        for p in patch]
        result = solve(front, back, settings(), doc)
        self.assertEqual(result['retouch']['plateIndexes'], [0, 1])
        self.assertTrue(all(c['pass'] for c in result['conditions']))

    def test_outside_patch_cannot_be_retouched(self):
        width, height = 24, 8
        crease, window, glue = 12, (4, 2, 4, 3), (3, 6, 2, 1)
        signature = [self.blue] * 12
        doc = document(width, height, crease, window, glue, signature)
        doc['patch'] = [{'x': 18, 'y': 0, 'width': 2, 'height': height}]
        front = self.blank(width, height)
        back = self.blank(width, height)
        with self.assertRaises(FoldRejected) as caught:
            solve(front, back, settings(), doc)
        self.assertTrue(caught.exception.failures)

    def test_geometry_failure_reports_landing(self):
        width, height = 24, 8
        # window sticks past the crease
        window = (10, 2, 4, 3)
        doc = document(width, height, 12, window, (2, 6, 2, 1),
                       [self.white] * 12)
        with self.assertRaises(FoldRejected) as caught:
            solve(self.blank(width, height), self.blank(width, height),
                  settings(), doc)
        self.assertEqual(caught.exception.failures[0]['item'], 'window')
        self.assertEqual(caught.exception.failures[0]['reason'],
                         'outside-left-panel')

    def test_no_screen_rejected(self):
        doc = document(24, 8, 12, (4, 2, 4, 3), (3, 6, 2, 1), [self.white] * 12)
        with self.assertRaises(ValueError):
            solve(self.blank(24, 8), self.blank(24, 8), settings(cell=0), doc)

    def test_zip_and_manifest(self):
        width, height = 24, 8
        doc = document(width, height, 12, (4, 2, 4, 3), (3, 6, 2, 1),
                       [self.white] * 12)
        result = solve(self.blank(width, height), self.blank(width, height),
                       settings(), doc)
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(result['zip'])))
        names = set(archive.namelist())
        self.assertIn('fold-order.json', names)
        for plate in 'CMYK':
            self.assertIn(f'front-{plate}.png', names)
            self.assertIn(f'back-{plate}.png', names)
        manifest = json.loads(archive.read('fold-order.json'))
        self.assertEqual(manifest['sheet'], {'width': width, 'height': height})


if __name__ == '__main__':
    unittest.main()
