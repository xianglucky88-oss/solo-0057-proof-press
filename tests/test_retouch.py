"""Solver tests for the screen-film retouch job."""
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from press.retouch import (parse_kernel, numeric, scaled_light, solve_retouch,
                           expose, common_scale, retouch)
from press.settings import Settings


def film_from(width, height, openings):
    film = bytearray(width * height)
    for index in openings:
        film[index] = 255
    return film


def flat(width, points):
    return [y * width + x for x, y in points]


def light_grid(film, width, height, weights):
    scale = common_scale([*sum(weights, []), Fraction(1)])
    values = scaled_light(film, width, height, weights, scale)
    return [values[y * width:(y + 1) * width] for y in range(height)]


class RetouchSolverTests(unittest.TestCase):
    def setUp(self):
        self.ones = [[Fraction(1)] * 3 for _ in range(3)]
        self.settings = Settings(0.75, 2.6, 'white', 5,
                                 [[0, 0], [0, 0], [0, 0], [0, 0]])

    def test_light_sums_neighbourhood_only(self):
        # 3x3 grid with a single opening in the centre.
        film = film_from(3, 3, flat(3, [(1, 1)]))
        grid = light_grid(film, 3, 3, self.ones)
        self.assertEqual(grid, [[1, 1, 1], [1, 1, 1], [1, 1, 1]])
        # Off-film neighbours count as zero: a corner opening reaches 4 cells.
        film = film_from(3, 3, flat(3, [(0, 0)]))
        grid = light_grid(film, 3, 3, self.ones)
        self.assertEqual(grid, [[1, 1, 0], [1, 1, 0], [0, 0, 0]])

    def test_weighted_kernel_is_positioned(self):
        weights = [[Fraction(1), Fraction(2), Fraction(3)],
                   [Fraction(4), Fraction(5), Fraction(6)],
                   [Fraction(7), Fraction(8), Fraction(9)]]
        film = film_from(2, 2, flat(2, [(0, 0)]))
        grid = light_grid(film, 2, 2, weights)
        # The kernel indexes the target cell's offset from the opening.
        # Target (0,0) is the opening itself -> centre weight 5.
        self.assertEqual(grid[0][0], 5)
        # Target (1,0) is one cell right of the opening -> kernel[1][0].
        self.assertEqual(grid[0][1], 6)
        # Target (0,1) is one cell below -> kernel[0][1].
        self.assertEqual(grid[1][0], 8)
        # Target (1,1) is diagonal -> kernel[1][1].
        self.assertEqual(grid[1][1], 9)

    def test_no_black_needed_when_conditions_already_hold(self):
        film = film_from(5, 5, flat(5, [(2, 2)]))
        chosen = solve_retouch(film, 5, 5, self.ones, Fraction(1),
                               Fraction(1), flat(5, [(2, 2)]),
                               flat(5, [(1, 1)]), flat(5, [(0, 0)]))
        self.assertEqual(chosen, [])

    def test_blacking_saves_a_clogged_hole(self):
        # Hole cell (2,2) has light 3 at threshold 3 so it is clogged at the
        # high exposure until one neighbouring marked opening is blacked.
        openings = flat(5, [(1, 1), (2, 1), (2, 2)])
        film = film_from(5, 5, openings)
        chosen = solve_retouch(film, 5, 5, self.ones, Fraction(1),
                               Fraction(3), openings, [], flat(5, [(2, 2)]))
        self.assertEqual(len(chosen), 1)
        for index in chosen:
            film[index] = 0
        plate = expose(film, 5, 5, self.ones, Fraction(3))
        self.assertEqual(plate[2 * 5 + 2], 0)

    def test_infeasible_when_hole_has_no_marked_neighbour(self):
        film = film_from(5, 5, flat(5, [(1, 1), (2, 1), (2, 2)]))
        # No blackable openings are offered at all.
        chosen = solve_retouch(film, 5, 5, self.ones, Fraction(1),
                               Fraction(3), [], [], flat(5, [(2, 2)]))
        self.assertIsNone(chosen)

    def test_fine_stroke_unsaveable_when_base_light_too_low(self):
        # A fine stroke cell whose base light already misses the low threshold
        # can never be repaired by blacking.
        film = film_from(5, 5, flat(5, [(2, 2)]))
        chosen = solve_retouch(film, 5, 5, self.ones, Fraction(2),
                               Fraction(1), [], flat(5, [(0, 0)]), [])
        self.assertIsNone(chosen)

    def test_same_film_satisfies_both_conditions(self):
        points = [(x, y) for y in range(0, 4) for x in range(0, 4)]
        film = film_from(6, 6, flat(6, points))
        blackable = flat(6, points)
        fine = flat(6, [(0, 0)])       # corner sees four openings
        holes = flat(6, [(3, 3)])      # interior sees nine openings
        chosen = solve_retouch(film, 6, 6, self.ones, Fraction(4),
                               Fraction(6), blackable, fine, holes)
        self.assertIsNotNone(chosen)
        for index in chosen:
            film[index] = 0
        low = expose(film, 6, 6, self.ones, Fraction(4))
        high = expose(film, 6, 6, self.ones, Fraction(6))
        self.assertEqual(low[0], 255)                  # fine stroke survives
        self.assertEqual(high[3 * 6 + 3], 0)           # hole stays open
        self.assertTrue(set(chosen).issubset(set(blackable)))

    def test_minimum_black_count_is_returned(self):
        # A 5x5 opening block: the interior hole sees light 9 against cut 9.
        # Blacking one neighbour drops it to 8, strictly below the cut.
        points = [(x, y) for y in range(1, 6) for x in range(1, 6)]
        film = film_from(8, 8, flat(8, points))
        blackable = flat(8, points)
        chosen = solve_retouch(film, 8, 8, self.ones, Fraction(1),
                               Fraction(9), blackable, [], flat(8, [(3, 3)]))
        self.assertEqual(len(chosen), 1)
        # A stricter cut of 8 forces two blackings (light must fall below 8).
        chosen = solve_retouch(film, 8, 8, self.ones, Fraction(1),
                               Fraction(8), blackable, [], flat(8, [(3, 3)]))
        self.assertEqual(len(chosen), 2)

    def test_blacking_must_target_existing_openings(self):
        film = film_from(3, 3, flat(3, [(1, 1)]))
        with self.assertRaises(ValueError):
            solve_retouch(film, 3, 3, self.ones, Fraction(1), Fraction(1),
                          [0], [], [])

    def test_decimal_weights_use_exact_arithmetic(self):
        # kernel[0][0] weights a target cell one step up-left of the opening.
        weights = parse_kernel({'weights': [[0.1, 0, 0], [0, 0, 0],
                                            [0, 0, 0]]})
        film = film_from(3, 3, flat(3, [(1, 1)]))
        # Only cell (0,0) sits up-left of the single opening.
        plate = expose(film, 3, 3, weights, Fraction(1, 10))
        self.assertEqual(plate[0], 255)
        self.assertEqual(sum(plate), 255)
        plate = expose(film, 3, 3, weights, numeric(0.2, 't'))
        self.assertEqual(plate[0], 0)

    def test_sixteen_candidates_enumerate_all_subsets(self):
        # Sixteen markable openings surround the hole; the interior hole sees
        # all nine neighbours against cut 9, so removing one cell frees it.
        points = [(x, y) for y in range(1, 5) for x in range(1, 5)]
        width = 8
        openings = flat(width, points)
        film = film_from(width, width, openings)
        chosen = solve_retouch(film, width, width, self.ones, Fraction(1),
                               Fraction(9), openings, [],
                               flat(width, [(3, 3)]))
        self.assertEqual(len(chosen), 1)

    def test_threshold_order_is_validated_in_retouch(self):
        from press.chart import chart
        document = {'plate': 'K',
                    'weights': [[1, 1, 1], [1, 1, 1], [1, 1, 1]],
                    'lowThreshold': 2, 'highThreshold': 3,
                    'blackable': [], 'fine': [], 'holes': []}
        with self.assertRaises(ValueError):
            retouch(chart(), self.settings, document)

    def test_retouch_requires_binary_screen(self):
        from press.chart import chart
        settings = Settings(0.75, 2.6, 'white', 0,
                            [[0, 0], [0, 0], [0, 0], [0, 0]])
        document = {'plate': 'K',
                    'weights': [[1, 1, 1], [1, 1, 1], [1, 1, 1]],
                    'lowThreshold': 2, 'highThreshold': 1,
                    'blackable': [], 'fine': [], 'holes': []}
        with self.assertRaises(ValueError):
            retouch(chart(), settings, document)

    def test_healthy_fine_stroke_is_still_guarded_while_blacking(self):
        # Full 7x7 opening sheet: interior cells see light 9 (ones kernel).
        width = 7
        points = [(x, y) for y in range(width) for x in range(width)]
        film = film_from(width, width, flat(width, points))
        hole = flat(width, [(3, 3)])       # interior, light 9, cut 9 -> clogged
        fine = flat(width, [(1, 1)])       # interior, light 9, must stay >= 9
        # A=(2,2) touches BOTH the hole and the fine cell; B=(4,4) frees the
        # hole alone because it is two steps away from the fine cell.
        a = flat(width, [(2, 2)])[0]
        b = flat(width, [(4, 4)])[0]
        chosen = solve_retouch(film, width, width, self.ones, Fraction(9),
                               Fraction(9), [a, b], fine, hole)
        self.assertEqual(chosen, [b])      # A would break the fine stroke
        for index in chosen:
            film[index] = 0
        exposed = expose(film, width, width, self.ones, Fraction(9))
        self.assertEqual(exposed[fine[0]], 255)
        self.assertEqual(exposed[hole[0]], 0)

    def test_solver_agrees_with_naive_enumeration(self):
        from itertools import combinations
        import random
        rng = random.Random(11)
        for trial in range(40):
            width = height = 12
            film = bytearray(width * height)
            openings = [i for i in range(width * height) if rng.random() < .4]
            for index in openings:
                film[index] = 255
            blackable = openings[:rng.randint(0, min(10, len(openings)))]
            fine = rng.sample(openings, k=min(3, len(openings)))
            holes = rng.sample(openings, k=min(3, len(openings)))
            low, high = Fraction(rng.randint(1, 6)), Fraction(rng.randint(1, 6))
            if high > low:
                low, high = high, low
            chosen = solve_retouch(film, width, height, self.ones, low,
                                   high, blackable, fine, holes)
            # Naive reference over every subset, smallest first.
            reference = None
            for size in range(0, len(blackable) + 1):
                for subset in combinations(range(len(blackable)), size):
                    candidate = bytearray(film)
                    for bit in subset:
                        candidate[blackable[bit]] = 0
                    scale = common_scale([*sum(self.ones, []), low, high])
                    light = scaled_light(candidate, width, height,
                                         self.ones, scale)
                    ok = all(light[i] >= int(low * scale) for i in fine) \
                        and all(light[i] < int(high * scale) for i in holes)
                    if ok:
                        reference = size
                        break
                if reference is not None:
                    break
            expected = None if reference is None else reference
            self.assertEqual(None if chosen is None else len(chosen),
                             expected, f'trial {trial}')


if __name__ == '__main__':
    unittest.main()
