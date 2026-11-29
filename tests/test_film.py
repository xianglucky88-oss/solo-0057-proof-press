import base64
import itertools
import random
import re
import struct
import unittest
import zlib

from press import workflow
from press.chart import chart
from press.density import transmittance
from press.film import (POP, SCALE, baseline_plate, optimize_plate)
from press.paper import PAPERS
from press.raster import Raster
from press.screen import ANGLES
from press.separation import separate
from press.settings import Settings


def decode_png(data):
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    pos, idat, meta = 8, b'', None
    while pos < len(data):
        length, = struct.unpack('!I', data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if kind == b'IHDR':
            meta = struct.unpack('!IIBBBBB', body)
        elif kind == b'IDAT':
            idat += body
        pos += 12 + length
    width, height, depth, color = meta[:4]
    channels = 3 if color == 2 else 1
    raw = zlib.decompress(idat)
    pixels = bytearray()
    for y in range(height):
        row = raw[y * (width * channels + 1):(y + 1) * (width * channels + 1)]
        assert row[0] == 0
        pixels += row[1:]
    return width, height, channels, bytes(pixels)


def plate_from_strings(*rows):
    data = bytearray()
    for row in rows:
        assert len(row) == len(rows[0])
        for char in row:
            data.append(255 if char == '#' else 0)
    return data, len(rows[0]), len(rows)


def change_cost(baseline, result):
    flips = removals = 0
    for before, after in zip(baseline, result):
        if (before > 0) != (after > 0):
            flips += 1
            if before > 0:
                removals += 1
    return flips, removals


ISOLATED = re.compile(rb'(?<!\xff)\xff(?!\xff)')


def check_valid_plate(case, baseline, result, fine_width, fine_height):
    """Frozen blocks identical, mixed blocks within one, runs of two plus."""
    for by in range(fine_height // SCALE):
        for bx in range(fine_width // SCALE):
            counts = []
            for plate in (baseline, result):
                counts.append(sum(
                    plate[(by * SCALE + k) * fine_width + bx * SCALE:
                          (by * SCALE + k) * fine_width + bx * SCALE + SCALE].count(255)
                    for k in range(SCALE)))
            if counts[0] in (0, 16):
                case.assertEqual(counts[0], counts[1])
                for k in range(SCALE):
                    row = (by * SCALE + k) * fine_width + bx * SCALE
                    case.assertEqual(baseline[row:row + SCALE], result[row:row + SCALE])
            else:
                case.assertLessEqual(abs(counts[1] - counts[0]), 1)
    for y in range(fine_height):
        row = bytes(result[y * fine_width:(y + 1) * fine_width])
        for match in ISOLATED.finditer(row):
            case.fail(f'one-cell run at row {y} column {match.start()}')


def valid_row(pattern):
    bits = [(pattern >> c) & 1 for c in range(4)]
    return all(not (bits[c] and not (bits[c - 1] if c else 0)
                    and not (bits[c + 1] if c < 3 else 0)) for c in range(4))


VALID_ROWS = [p for p in range(16) if valid_row(p)]


def brute_force_block(baseline):
    """Least (changes, removals) for a lone 4x4 block with blank surround."""
    base = [sum((1 if baseline[r * 4 + c] else 0) << c for c in range(4))
            for r in range(4)]
    total = sum(POP[p] for p in base)
    live = 0 < total < 16
    best = None
    for combo in itertools.product(VALID_ROWS, repeat=4):
        count = sum(POP[p] for p in combo)
        if live and abs(count - total) > 1:
            continue
        if not live and count != total:
            continue
        flips = sum(POP[combo[r] ^ base[r]] for r in range(4))
        removals = sum(POP[base[r] & (15 ^ combo[r])] for r in range(4))
        if best is None or (flips, removals) < best:
            best = (flips, removals)
    return best


class OptimizePlateTest(unittest.TestCase):
    def test_empty_and_full_bands_stay_untouched(self):
        for fill in (0, 255):
            baseline = bytearray([fill] * 32)
            result = optimize_plate(baseline, 8, 4)
            self.assertEqual(bytes(result), bytes(baseline))

    def test_single_dot_is_paired_not_removed(self):
        baseline, fw, fh = plate_from_strings('....', '.#..', '....', '....')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (1, 0))
        self.assertEqual(result[fw + 1], 255)  # original dot kept
        check_valid_plate(self, baseline, result, fw, fh)

    def test_gap_between_dots_is_filled(self):
        baseline, fw, fh = plate_from_strings('....', '#.#.', '....', '....')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (1, 0))
        self.assertEqual(bytes(result[fw:fw + 4]), plate_from_strings('###.')[0])

    def test_two_dots_at_block_edges_need_two_changes(self):
        baseline, fw, fh = plate_from_strings('....', '#..#', '....', '....')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (2, 1))
        check_valid_plate(self, baseline, result, fw, fh)

    def test_block_sum_tension_forces_add_remove_pair(self):
        baseline, fw, fh = plate_from_strings('....', '.#..', '.#..', '....')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (2, 1))
        check_valid_plate(self, baseline, result, fw, fh)

    def test_chain_across_block_boundary_fills_once(self):
        baseline, fw, fh = plate_from_strings('........', '..#.#...', '........', '........')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (1, 0))
        self.assertEqual(bytes(result[fw:fw + 8]), plate_from_strings('..###...')[0])

    def test_frozen_neighbour_blocks_untouched(self):
        baseline, fw, fh = plate_from_strings('........', '..#.....', '........',
                                              '........')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (1, 0))
        self.assertEqual(bytes(result[fw + 4:fw + 8]), b'\x00' * 4)
        check_valid_plate(self, baseline, result, fw, fh)

    def test_run_crossing_region_edge_survives(self):
        baseline, fw, fh = plate_from_strings('............', '.#.....##...',
                                              '............', '............')
        result = optimize_plate(baseline, fw, fh)
        self.assertEqual(change_cost(baseline, result), (1, 0))
        self.assertEqual(result[fw + 7], 255)
        self.assertEqual(result[fw + 8], 255)
        check_valid_plate(self, baseline, result, fw, fh)

    def test_brute_force_single_blocks(self):
        rng = random.Random(20261128)
        for _ in range(60):
            roll = rng.random()
            if roll < 0.1:
                block = bytearray(16)
            elif roll < 0.2:
                block = bytearray([255] * 16)
            else:
                block = bytearray(255 if rng.random() < 0.4 else 0
                                  for _ in range(16))
            result = optimize_plate(block, 4, 4)
            self.assertEqual(change_cost(block, result), brute_force_block(block))
            check_valid_plate(self, block, result, 4, 4)

    def test_random_bands_stay_valid(self):
        rng = random.Random(40517)
        for _ in range(30):
            fw = 4 * rng.randint(2, 8)
            rows = []
            for _ in range(4):
                row = bytearray()
                for _ in range(fw // 4):
                    roll = rng.random()
                    if roll < 0.15:
                        row += b'\x00' * 4
                    elif roll < 0.25:
                        row += b'\xff' * 4
                    else:
                        row += bytes(255 if rng.random() < 0.4 else 0
                                     for _ in range(4))
                rows.append(row)
            baseline = bytearray().join(rows)
            result = optimize_plate(baseline, fw, 4)
            check_valid_plate(self, baseline, result, fw, 4)

    def test_random_tall_plate_stays_valid(self):
        rng = random.Random(777)
        fw, fh = 24, 12
        baseline = bytearray(255 if rng.random() < 0.35 else 0
                             for _ in range(fw * fh))
        result = optimize_plate(baseline, fw, fh)
        check_valid_plate(self, baseline, result, fw, fh)


def reference_composite(grids, offsets4, pair, overprint, paper, width, height):
    """Independent recompute: shift, crop, colour every fine cell, average."""
    fw, fh = width * SCALE, height * SCALE
    shifted = []
    for p in range(4):
        dx, dy = offsets4[p]
        grid = [[0] * fw for _ in range(fh)]
        for y in range(fh):
            for x in range(fw):
                sy, sx = y - dy, x - dx
                if 0 <= sy < fh and 0 <= sx < fw:
                    grid[y][x] = grids[p][sy][sx]
        shifted.append(grid)
    out = bytearray(width * height * 3)
    for py in range(height):
        for px in range(width):
            sr = sg = sb = 0.0
            for k in range(16):
                fx, fy = px * SCALE + k % SCALE, py * SCALE + k // SCALE
                printed = [shifted[p][fy][fx] for p in range(4)]
                if printed[pair[0]] and printed[pair[1]]:
                    rgb = [float(v) for v in overprint]
                    rest = [p for p in range(4) if p not in pair and printed[p]]
                else:
                    rgb = [float(v) for v in paper]
                    rest = [p for p in range(4) if printed[p]]
                for p in rest:
                    for channel in range(3):
                        rgb[channel] *= transmittance(p, channel, 255)
                sr, sg, sb = sr + rgb[0], sg + rgb[1], sb + rgb[2]
            i = (py * width + px) * 3
            out[i] = round(sr / 16)
            out[i + 1] = round(sg / 16)
            out[i + 2] = round(sb / 16)
    return bytes(out)


class FilmProofTest(unittest.TestCase):
    def make_proof(self, raster, document):
        settings = Settings.parse(document)
        result = workflow.proof(raster, settings)
        images = {name: decode_png(base64.b64decode(data))
                  for name, data in result['images'].items()}
        return settings, result, images

    def test_end_to_end_recompute(self):
        width, height = 9, 7
        rgba = bytearray()
        for y in range(height):
            for x in range(width):
                rgba += bytes(((x * 37 + y * 11) % 256, (x * 17 + y * 29) % 256,
                               (x * 13 + y * 7) % 256, 255))
        raster = Raster(width, height, bytes(rgba))
        document = {'cell': 3, 'paper': 'warm',
                    'offsets': [[0.25, -0.5], [0, 0.75], [1, 0], [-0.25, 0.5]],
                    'film': {'pair': ['C', 'Y'], 'overprint': [12, 100, 200]}}
        settings, result, images = self.make_proof(raster, document)
        pw, ph, pch, proof = images['proof']
        self.assertEqual((pw, ph, pch), (width, height, 3))
        fw, fh = width * SCALE, height * SCALE
        grids = []
        for index, name in enumerate('CMYK'):
            gw, gh, gch, data = images[name]
            self.assertEqual((gw, gh, gch), (fw, fh, 1))
            self.assertTrue(set(data) <= {0, 255})
            grids.append([[1 if data[y * fw + x] == 0 else 0 for x in range(fw)]
                          for y in range(fh)])
        offsets4 = [(int(round(dx * SCALE)), int(round(dy * SCALE)))
                    for dx, dy in settings.offsets]
        reference = reference_composite(grids, offsets4, (0, 2), (12, 100, 200),
                                        PAPERS['warm'], width, height)
        self.assertEqual(proof, reference)
        # Delivered plates meet the platemaking rules against the baseline.
        separations = separate(raster, settings.black, settings.ink)
        for index, name in enumerate('CMYK'):
            baseline = baseline_plate(separations[index], width, height,
                                      settings.cell, ANGLES[index])
            delivered = bytearray(255 if value == 0 else 0
                                  for value in images[name][3])
            check_valid_plate(self, baseline, delivered, fw, fh)
        # Coverage is re-verified on the cells that reach the paper.
        registered = result['coverage']['registered']
        self.assertEqual(len(registered['means']), 4)
        self.assertGreaterEqual(registered['maximum'], 0.0)

    def test_chart_film_proof(self):
        settings, result, images = self.make_proof(
            chart(), {'film': {'pair': ['M', 'K'], 'overprint': [40, 30, 90]}})
        self.assertEqual(images['proof'][:3], (360, 240, 3))
        for name in 'CMYK':
            self.assertEqual(images[name][:3], (360 * SCALE, 240 * SCALE, 1))
        self.assertIn('separated', result['coverage'])
        self.assertIn('registered', result['coverage'])

    def test_regular_proof_layout_unchanged(self):
        _, result, images = self.make_proof(chart(), {})
        self.assertEqual(images['proof'][:3], (360, 240, 3))
        for name in 'CMYK':
            self.assertEqual(images[name][:3], (360, 240, 1))
        self.assertIn('zip', result)


class FilmSettingsTest(unittest.TestCase):
    def test_valid_work_order(self):
        settings = Settings.parse({'offsets': [[0.25, -1.5]] * 4,
                                   'film': {'pair': ['C', 'Y'],
                                            'overprint': [1, 2, 3]}})
        self.assertEqual(settings.film.pair, (0, 2))
        self.assertEqual(settings.film.overprint, (1, 2, 3))

    def test_work_order_defaults_to_none(self):
        self.assertIsNone(Settings.parse({}).film)

    def test_bad_work_orders_rejected(self):
        bad = [{'film': {'pair': ['C', 'C'], 'overprint': [1, 2, 3]}},
               {'film': {'pair': ['C', 'Z'], 'overprint': [1, 2, 3]}},
               {'film': {'pair': ['C'], 'overprint': [1, 2, 3]}},
               {'film': {'pair': 'CY', 'overprint': [1, 2, 3]}},
               {'film': {'pair': ['C', 'Y'], 'overprint': [1, 2]}},
               {'film': {'pair': ['C', 'Y'], 'overprint': [1, 2, 256]}},
               {'film': {'pair': ['C', 'Y'], 'overprint': [1, 2, 3.5]}},
               {'film': {'pair': ['C', 'Y']}},
               {'film': 7}]
        for document in bad:
            with self.assertRaises(ValueError, msg=document):
                Settings.parse(document)

    def test_quarter_offsets_only_for_film(self):
        with self.assertRaises(ValueError):
            Settings.parse({'offsets': [[0.5, 0]] * 4})
        with self.assertRaises(ValueError):
            Settings.parse({'offsets': [[0.3, 0]] * 4,
                            'film': {'pair': ['C', 'Y'], 'overprint': [1, 2, 3]}})
        with self.assertRaises(ValueError):
            Settings.parse({'offsets': [[33, 0]] * 4,
                            'film': {'pair': ['C', 'Y'], 'overprint': [1, 2, 3]}})
        settings = Settings.parse({'offsets': [[-32, 31.75]] * 4,
                                   'film': {'pair': ['C', 'Y'],
                                            'overprint': [1, 2, 3]}})
        self.assertEqual(settings.offsets[0], [-32, 31.75])

    def test_film_needs_active_screen(self):
        with self.assertRaises(ValueError):
            Settings.parse({'cell': 1,
                            'film': {'pair': ['C', 'Y'], 'overprint': [1, 2, 3]}})
        settings = Settings.parse({'cell': 2,
                                   'film': {'pair': ['C', 'Y'],
                                            'overprint': [1, 2, 3]}})
        self.assertIsNotNone(settings.film)


if __name__ == '__main__':
    unittest.main()
