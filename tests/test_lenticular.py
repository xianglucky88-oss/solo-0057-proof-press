"""End-to-end checks for the lenticular black-plate workbench.

Run with: python3 -I tests/test_lenticular.py
"""

import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.lenticular import design_plate, import_plate  # noqa: E402
from press.lenticular_order import parse_order  # noqa: E402
from press.lenticular_press import build_constraints, ink_color, observe, register  # noqa: E402
from press.lenticular_rounding import half_even_div, round_mix  # noqa: E402
from press.lenticular_solver import solve  # noqa: E402
from press.png import encode_png  # noqa: E402
from press.png_decode import decode_png  # noqa: E402


def order(width, height, paper='white', offset=(0, 0), tol=2):
    return {
        'width': width, 'height': height, 'paper': paper,
        'offset': list(offset),
        'tolerance': [tol, tol, tol],
    }


def sample_at(x, y, weight=1):
    return {'x': x, 'y': y, 'weight': weight}


def two_angle(document, targets_a, targets_b, samples_a, samples_b, tol=2):
    document['angles'] = [
        {'target': targets_a, 'samples': samples_a, 'tolerance': [tol, tol, tol]},
        {'target': targets_b, 'samples': samples_b, 'tolerance': [tol, tol, tol]},
    ]
    return document


class RoundingTests(unittest.TestCase):
    def test_half_to_even(self):
        self.assertEqual(half_even_div(3, 2), 2)   # 1.5 -> 2
        self.assertEqual(half_even_div(5, 2), 2)   # 2.5 -> 2
        self.assertEqual(half_even_div(7, 2), 4)   # 3.5 -> 4
        self.assertEqual(half_even_div(0, 4), 0)
        self.assertEqual(half_even_div(8, 4), 2)

    def test_round_mix_matches_bankers_round(self):
        for paper, ink in ((250, 225), (241, 217), (0, 255), (100, 200)):
            for total in (1, 3, 7, 16):
                for black in range(total + 1):
                    expected = round(paper + (ink - paper) * black / total)
                    self.assertEqual(
                        round_mix(paper, ink, black, total), expected,
                        (paper, ink, total, black))


def single_cell_doc(targets, samples, tol=0):
    doc = order(1, 1, tol=tol)
    doc['angles'] = [
        {'target': targets[0], 'samples': samples[0], 'tolerance': [[tol] * 3]},
        {'target': targets[1], 'samples': samples[1], 'tolerance': [[tol] * 3]},
    ]
    return doc


class SolverTests(unittest.TestCase):
    def test_paper_only_target(self):
        white = (250, 249, 244)
        doc = single_cell_doc(
            ([list(white)], [list(white)]),
            ([[sample_at(0, 0)]], [[sample_at(0, 0)]]))
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 0)

    def test_ink_only_target_uses_one_black_cell(self):
        ink = ink_color((250, 249, 244))
        doc = single_cell_doc(
            ([list(ink)], [list(ink)]),
            ([[sample_at(0, 0, 4)]], [[sample_at(0, 0, 4)]]), tol=5)
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 1)

    def test_contradictory_targets_no_solution(self):
        white = (250, 249, 244)
        ink = ink_color((250, 249, 244))
        doc = single_cell_doc(
            ([list(white)], [list(ink)]),
            ([[sample_at(0, 0)]], [[sample_at(0, 0)]]), tol=0)
        self.assertIsNone(design_plate(doc))

    def test_minimum_ink_count_on_grid(self):
        # 2x2 sheet; both angles demand full ink at cell 0, paper elsewhere.
        width = height = 2
        white = (250, 249, 244)
        ink = ink_color(white)
        target_paper, target_ink = list(white), list(ink)
        targets = [target_ink, target_paper, target_paper, target_paper]
        samples = [[sample_at(x, y)] for y in range(height) for x in range(width)]
        doc = order(width, height, tol=5)
        doc = two_angle(doc, targets, targets, samples, samples, tol=5)
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 1)

    def test_weighted_blend_half_ink(self):
        white = (250, 249, 244)
        ink = ink_color(white)
        # Two positions equal weight: one ink, one paper -> midpoint.
        midpoint = [round((white[c] + ink[c]) / 2) for c in range(3)]
        doc = order(2, 1, tol=0)
        samples = [[sample_at(0, 0, 3), sample_at(1, 0, 3)],
                   [sample_at(1, 0, 1)]]
        doc['angles'] = [
            {'target': [midpoint, list(white)], 'samples': samples,
             'tolerance': [[0, 0, 0], [0, 0, 0]]},
            {'target': [midpoint, list(white)], 'samples': samples,
             'tolerance': [[0, 0, 0], [0, 0, 0]]},
        ]
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 1)

    def test_offset_drops_ink_past_edge(self):
        # Plate shifted one cell right: ink at plate x=0 lands off the sheet.
        white = (250, 249, 244)
        doc = order(1, 1, offset=(1, 0), tol=0)
        samples = [[sample_at(0, 0)]]
        doc['angles'] = [
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
        ]
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        # The only cell is unreachable by ink after the shift, so no ink needed.
        self.assertEqual(result['inkCells'], 0)

    def test_delivered_plate_is_pre_registration(self):
        # With a non-trivial offset, the delivered plate must still print the
        # registered target: re-register it and observe both angles directly.
        width, height = 4, 3
        offset = (2, -1)
        white = (250, 249, 244)
        ink = ink_color(white)
        source = [1 if (x + 2 * y) % 3 == 0 else 0
                  for y in range(height) for x in range(width)]
        plate = bytes(255 if v else 0 for v in source)
        shifted = register(plate, width, height, offset)
        angles = []
        for _ in range(2):
            samples, targets = [], []
            for index in range(width * height):
                tx, ty = index % width, index // width
                entries = [sample_at(tx + dx, ty, 1 + dx % 2)
                           for dx in (-1, 0, 1)]
                samples.append(entries)
                total = sum(e['weight'] for e in entries)
                black = sum(e['weight'] for e in entries
                            if 0 <= e['x'] < width and 0 <= e['y'] < height
                            and shifted[e['y'] * width + e['x']] == 255)
                targets.append([round_mix(white[c], ink[c], black, total)
                                for c in range(3)])
            angles.append({'samples': samples, 'target': targets,
                           'tolerance': [[0, 0, 0]] * (width * height)})
        doc = order(width, height, offset=offset, tol=0)
        doc['angles'] = angles
        result = design_plate(doc)
        self.assertIsNotNone(result)
        self.assertTrue(result['pass'])
        # Independently decode the delivered (pre-registration) plate, register
        # it again, and confirm both angle proofs hit every target exactly.
        plate_png = base64.b64decode(result['images']['plate'])
        _, _, gray = decode_png(plate_png)
        assignment = [1 if value < 128 else 0 for value in gray]
        parsed = parse_order(doc)
        re_registered = register(bytes(255 if v else 0 for v in assignment),
                                 width, height, offset)
        proofs = observe(parsed, re_registered, white, ink)
        for angle_index, angle in enumerate(parsed.angles):
            for cell in range(width * height):
                for channel in range(3):
                    observed = proofs[angle_index][cell * 3 + channel]
                    self.assertEqual(observed, angle.target[cell * 3 + channel])

    def test_out_of_bounds_sample_counts_as_paper(self):
        white = (250, 249, 244)
        doc = order(1, 1, tol=0)
        samples = [[sample_at(0, 0, 2), sample_at(1, 0, 2)]]  # second off-sheet
        doc['angles'] = [
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
        ]
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 0)

    def test_off_sheet_sample_with_offset_stays_paper(self):
        # Offset + an off-sheet sampling point: the off-sheet point must never
        # bind a plate variable even though its inverse mapping lands on-sheet.
        white = (250, 249, 244)
        doc = order(2, 1, offset=(1, 0), tol=0)
        # Cell 0 samples on-sheet (0,0) plus off-sheet (-1,0). Without the
        # guard, (-1,0) would map back to plate x=0 and could demand ink.
        samples = [
            [sample_at(0, 0, 2), sample_at(-1, 0, 2)],
            [sample_at(1, 0, 2)],
        ]
        targets = [list(white), list(white)]
        doc['angles'] = [
            {'target': targets, 'samples': samples, 'tolerance': [[0, 0, 0], [0, 0, 0]]},
            {'target': targets, 'samples': samples, 'tolerance': [[0, 0, 0], [0, 0, 0]]},
        ]
        result = design_plate(doc)
        self.assertTrue(result['pass'])
        self.assertEqual(result['inkCells'], 0)

    def test_tolerance_window_accepts_nearby_value(self):
        white = (250, 249, 244)
        # Demand a value only reachable by blending, with generous tolerance.
        target = [white[0] - 1, white[1] - 1, white[2] - 1]
        doc = order(2, 1, tol=5)
        samples = [[sample_at(0, 0, 4), sample_at(1, 0, 4)],
                   [sample_at(1, 0, 1)]]
        doc['angles'] = [
            {'target': [target, list(white)], 'samples': samples,
             'tolerance': [[5, 5, 5], [5, 5, 5]]},
            {'target': [target, list(white)], 'samples': samples,
             'tolerance': [[5, 5, 5], [5, 5, 5]]},
        ]
        result = design_plate(doc)
        self.assertTrue(result['pass'])

    def test_imported_plate_reports_failures(self):
        white = (250, 249, 244)
        ink = ink_color(white)
        doc = order(1, 1, tol=0)
        samples = [[sample_at(0, 0)]]
        doc['angles'] = [
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
            {'target': [list(white)], 'samples': samples, 'tolerance': [[0, 0, 0]]},
        ]
        # Import a fully inked plate against a paper-only target.
        plate = encode_png(1, 1, bytes([0]), color=False)
        doc['plate'] = base64.b64encode(plate).decode('ascii')
        result = import_plate(doc)
        self.assertFalse(result['pass'])
        self.assertEqual(len(result['angles'][0]['failures']), 1)
        self.assertEqual(result['angles'][0]['failures'][0]['cell'], [0, 0])
        self.assertEqual(result['inkCells'], 1)

    def test_png_round_trip(self):
        gray = bytes((x * 17) % 256 for x in range(16))
        png = encode_png(4, 4, gray, color=False)
        width, height, decoded = decode_png(png)
        self.assertEqual((width, height), (4, 4))
        self.assertEqual(decoded, gray)


class ValidationTests(unittest.TestCase):
    def test_sample_window_enforced(self):
        targets = [[0, 0, 0]] * 4
        bad = [[sample_at(x, y)] for y in range(2) for x in range(2)]
        bad[0] = [sample_at(2, 0)]  # distance 2 from cell (0,0)
        good = [[sample_at(x, y)] for y in range(2) for x in range(2)]
        doc = order(2, 2)
        doc = two_angle(doc, targets, targets, bad, good)
        with self.assertRaises(ValueError):
            parse_order(doc)

    def test_weight_range_enforced(self):
        doc = order(1, 1)
        samples = [[sample_at(0, 0, 17)]]
        doc['angles'] = [
            {'target': [[0, 0, 0]], 'samples': samples},
            {'target': [[0, 0, 0]], 'samples': samples},
        ]
        with self.assertRaises(ValueError):
            parse_order(doc)

    def test_unknown_paper_rejected(self):
        doc = order(1, 1, paper='neon')
        samples = [[sample_at(0, 0)]]
        doc['angles'] = [
            {'target': [[0, 0, 0]], 'samples': samples},
            {'target': [[0, 0, 0]], 'samples': samples},
        ]
        with self.assertRaises(ValueError):
            parse_order(doc)


class LargerGridTests(unittest.TestCase):
    def test_8x8_two_angles_optimum_and_proof(self):
        # Derive both angle targets from a known binary plate, then confirm the
        # solver recovers a plate using no more ink than the source.
        width = height = 8
        source = [1 if (x * 3 + y * 5 + x * y) % 4 == 0 else 0
                  for y in range(height) for x in range(width)]
        white = (250, 249, 244)
        ink = ink_color(white)
        plate = bytes(255 if value else 0 for value in source)
        doc = order(width, height, offset=(0, 0), tol=0)
        angle_docs = []
        for shift in (0, 1):
            samples = []
            for y in range(height):
                for x in range(width):
                    entries = []
                    for nx in (x - 1, x, x + 1):
                        if 0 <= nx < width:
                            entries.append(sample_at(nx, y, 1 + ((nx + y + shift) % 3)))
                    samples.append(entries[:5])
            parsed = parse_order({**doc, 'angles': [
                {'target': [[0, 0, 0]] * (width * height), 'samples': samples,
                 'tolerance': [[0, 0, 0]] * (width * height)},
                {'target': [[0, 0, 0]] * (width * height), 'samples': samples,
                 'tolerance': [[0, 0, 0]] * (width * height)}]})
            registered = register(plate, width, height, (0, 0))
            proof = observe(parsed, registered, white, ink)[0]
            targets = [list(proof[i * 3:i * 3 + 3]) for i in range(width * height)]
            angle_docs.append({'samples': samples, 'target': targets,
                               'tolerance': [[0, 0, 0]] * (width * height)})
        doc['angles'] = angle_docs
        result = design_plate(doc)
        self.assertIsNotNone(result)
        self.assertTrue(result['pass'])
        self.assertLessEqual(result['inkCells'], sum(source))


class SolverInternalTests(unittest.TestCase):
    def test_weighted_singleton_prefers_paper(self):
        from press.lenticular_solver import _solve_singleton
        # Variable with weight 4: ink weight 0 or 4. Interval [0,3] forces paper.
        self.assertEqual(_solve_singleton(0, [{'terms': [(0, 4)], 'lo': 0, 'hi': 3}]), [0])
        # Interval [4,4] forces ink.
        self.assertEqual(_solve_singleton(0, [{'terms': [(0, 4)], 'lo': 4, 'hi': 4}]), [1])
        # Loose interval accepts either value; minimum ink picks paper.
        self.assertEqual(_solve_singleton(0, [{'terms': [(0, 4)], 'lo': 0, 'hi': 4}]), [0])

    def test_weighted_singleton_contradiction(self):
        from press.lenticular_solver import _solve_singleton
        self.assertIsNone(_solve_singleton(0, [
            {'terms': [(0, 4)], 'lo': 4, 'hi': 4},
            {'terms': [(0, 4)], 'lo': 0, 'hi': 0}]))
        # Interval reachable by neither 0 nor 4.
        self.assertIsNone(_solve_singleton(0, [{'terms': [(0, 4)], 'lo': 5, 'hi': 7}]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
