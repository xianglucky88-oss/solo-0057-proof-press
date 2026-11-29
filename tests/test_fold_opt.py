"""Optimality, recompute and outcome checks for the fold-over work order.

Run with: python3 -I tests/test_fold_opt.py
"""

import base64
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.geometry import Rect  # noqa: E402
from press.paper import PAPERS  # noqa: E402
from press.raster import Raster  # noqa: E402
from press.settings import Settings  # noqa: E402
from press.fold_solver import (ALL_COMBOS, optimise, palette)  # noqa: E402
from press.fold_render import render  # noqa: E402
from press.fold_workflow import FoldRejected, solve  # noqa: E402


def solid(width, height, rgba):
    return Raster(width, height, bytes(rgba) * (width * height))


def settings(**over):
    base = dict(black=75, ink=260, paper='white', cell=2, offsets=[[0, 0]] * 4)
    base.update(over)
    return Settings.parse(base)


def doc(crease, window, glue, signature, tol=3, patch=None,
        dies=None, creases=None):
    document = {
        'crease': crease,
        'window': {'x': window[0], 'y': window[1],
                   'width': window[2], 'height': window[3]},
        'glue': [{'x': g[0], 'y': g[1], 'width': g[2], 'height': g[3]}
                 for g in (glue if isinstance(glue, list) else [glue])],
        'signature': [list(rgb) for rgb in signature],
        'tolerance': [tol, tol, tol],
    }
    if patch is not None:
        document['patch'] = [{'x': p[0], 'y': p[1], 'width': p[2], 'height': p[3]}
                             for p in patch]
    if dies is not None:
        document['dies'] = [list(d) for d in dies]
    if creases is not None:
        document['creases'] = creases
    return document


PAPER = PAPERS['white']
WHITE = palette(PAPER)[0]
CYAN = palette(PAPER)[0b0001]
MAGENTA = palette(PAPER)[0b0010]
YELLOW = palette(PAPER)[0b0100]
BLUE = palette(PAPER)[0b0011]
BLACK = palette(PAPER)[0b1000]


class SolverOptimalityTests(unittest.TestCase):
    """Direct checks on the exact retouch solver."""

    def solve(self, allowed, base, patch):
        addressed = {i: mask for i, mask in enumerate(allowed) if mask != ALL_COMBOS}
        # ensure indices with explicit masks are the only constrained ones
        result = optimise(addressed if isinstance(allowed, list) else allowed,
                          base, patch, 1)
        return result

    def test_prefers_fewer_plates_over_fewer_dots(self):
        # One pixel, base 0000, could reach target with one C dot or with
        # M+Y (two dots).  Fewest re-imaged plates must win.
        base = [0]
        allowed = {0: (1 << 0b0001) | (1 << 0b0110)}  # C or (M,Y)
        patch = bytearray([1])
        choices, cost, subset = optimise(allowed, base, patch, 1)
        self.assertEqual(subset, (0,))
        self.assertEqual(choices[0], 0b0001)

    def test_then_minimises_dots_within_plate_count(self):
        # Two ways to reach the target changing exactly one plate but a
        # different number of dots: one C dot beats C+M dots.
        base = [0b0001]
        allowed = {0: (1 << 0b0001) | (1 << 0b0011)}
        patch = bytearray([1])
        choices, cost, subset = optimise(allowed, base, patch, 1)
        self.assertEqual(cost, 0)
        self.assertEqual(choices[0], 0b0001)

    def test_frozen_pixel_must_stay(self):
        base = [0b0001]
        allowed = {0: 1 << 0b0010}  # target needs M, base is C and frozen
        patch = bytearray([0])
        from press.fold_solver import failures_from_masks
        tracker = {0: [{'condition': 0, 'item': 'window', 'landing': [0, 0],
                        'backing': [0, 0]}]}
        problems = failures_from_masks(allowed, base, patch, tracker)
        self.assertEqual(problems[0]['reason'], 'outside-patch')


class EndToEndTests(unittest.TestCase):
    def blank(self, width, height):
        return solid(width, height, (255, 255, 255, 255))

    def check(self, signature, expect_plates):
        width, height = 24, 8
        crease, window, glue = 12, (5, 2, 3, 3), (4, 6, 2, 1)
        document = doc(crease, window, glue, [signature] * 9, tol=3,
                       patch=[(12, 0, 12, height)])
        result = solve(self.blank(width, height), self.blank(width, height),
                       settings(), document)
        self.assertEqual(result['retouch']['plates'], expect_plates)
        self.assertTrue(all(c['pass'] for c in result['conditions']))
        return result

    def test_white_zero(self):
        self.check(WHITE, [])

    def test_cyan_one(self):
        self.check(CYAN, ['C'])

    def test_magenta_one(self):
        self.check(MAGENTA, ['M'])

    def test_yellow_one(self):
        self.check(YELLOW, ['Y'])

    def test_black_one(self):
        self.check(BLACK, ['K'])

    def test_blue_two(self):
        self.check(BLUE, ['C', 'M'])


class RecomputeTests(unittest.TestCase):
    def test_downloaded_plates_recompute_carton(self):
        width, height = 24, 10
        crease, window, glue = 12, (5, 2, 3, 3), (4, 6, 2, 1)
        signature = [BLUE] * 9
        document = doc(crease, window, glue, signature, tol=3,
                       dies=[[0, 0]], creases=[11, 12],
                       patch=[(12, 0, 12, height)])
        result = solve(solid(width, height, (255, 255, 255, 255)),
                       solid(width, height, (255, 255, 255, 255)),
                       settings(), document)
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(result['zip'])))
        manifest = json.loads(archive.read('fold-order.json'))

        from press.png_decode import decode_png
        back_plates, front_plates = [], []
        for name in 'CMYK':
            width2, height2, _ch, pixels = decode_png(archive.read(f'back-{name}.png'))
            self.assertEqual((width2, height2), (width, height))
            back_plates.append(bytearray(255 - value for value in pixels))
            _w, _h, _c, pixels = decode_png(archive.read(f'front-{name}.png'))
            front_plates.append(bytearray(255 - value for value in pixels))

        for entry in manifest['conditions']:
            condition = type('C', (), {
                'index': entry['index'], 'die': tuple(entry['die']),
                'crease': entry['crease'],
                'window': Rect(**entry['window']),
                'glues': tuple(Rect(**g) for g in entry['glue'])})()
            rgb, outline = render(front_plates, back_plates, condition,
                                  width, height, 'white')
            self.assertEqual(list(outline[:2]), entry['origin'])
            self.assertEqual([outline[2], outline[3]],
                             [entry['outline']['width'], entry['outline']['height']])
            _w, _h, _c, pixels = decode_png(
                archive.read(f"carton-{entry['index']}.png"))
            self.assertEqual(bytes(pixels), rgb)


class OutcomeTests(unittest.TestCase):
    def blank(self, width, height):
        return solid(width, height, (255, 255, 255, 255))

    def test_unmatchable_reports_condition_and_landing(self):
        width, height = 24, 8
        crease, window, glue = 12, (5, 2, 2, 2), (4, 6, 2, 1)
        impossible = (0, 128, 255)
        document = doc(crease, window, glue, [impossible] * 4, tol=0,
                       patch=[(12, 0, 12, height)])
        with self.assertRaises(FoldRejected) as caught:
            solve(self.blank(width, height), self.blank(width, height),
                  settings(), document)
        failure = caught.exception.failures[0]
        self.assertEqual(failure['item'], 'window')
        self.assertIn('landing', failure)
        self.assertIn('backing', failure)

    def test_geometry_failure_identifies_glue(self):
        width, height = 24, 8
        crease, window, glue = 12, (5, 2, 2, 2), (11, 6, 3, 1)
        document = doc(crease, window, glue, [WHITE] * 4,
                       patch=[(12, 0, 12, height)])
        with self.assertRaises(FoldRejected) as caught:
            solve(self.blank(width, height), self.blank(width, height),
                  settings(), document)
        failure = caught.exception.failures[0]
        self.assertEqual(failure['item'], 'glue')
        self.assertEqual(failure['reason'], 'outside-left-panel')

    def test_glue_and_window_overlap_both_apply(self):
        width, height = 24, 8
        crease, window, glue = 12, (4, 1, 4, 4), (5, 2, 2, 2)
        document = doc(crease, window, glue, [BLUE] * 16, tol=3,
                       patch=[(12, 0, 12, height)])
        with self.assertRaises(FoldRejected):
            solve(self.blank(width, height), self.blank(width, height),
                  settings(), document)

    def test_crease_moves_along_cell_edges(self):
        width, height = 24, 8
        crease, window, glue = 12, (5, 2, 3, 2), (4, 6, 2, 1)
        document = doc(crease, window, glue, [BLUE] * 6, tol=3,
                       creases=[10, 11, 12, 13], patch=[(12, 0, 12, height)])
        result = solve(self.blank(width, height), self.blank(width, height),
                       settings(), document)
        self.assertEqual({c['crease'] for c in result['conditions']},
                         {10, 11, 12, 13})

    def test_window_and_glue_follow_die(self):
        width, height = 24, 10
        crease, window, glue = 12, (5, 2, 3, 2), (4, 6, 2, 1)
        document = doc(crease, window, glue, [BLUE] * 6, tol=3,
                       dies=[[0, 0], [2, 1]], patch=[(12, 0, 12, height)])
        result = solve(self.blank(width, height), self.blank(width, height),
                       settings(), document)
        moved = [c for c in result['conditions'] if c['die'] == [2, 1]][0]
        self.assertEqual(moved['window'],
                         {'x': 7, 'y': 3, 'width': 3, 'height': 2})
        self.assertEqual(moved['glue'],
                         [{'x': 6, 'y': 7, 'width': 2, 'height': 1}])


if __name__ == '__main__':
    unittest.main()
