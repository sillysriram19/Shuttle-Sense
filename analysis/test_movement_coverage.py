from django.test import SimpleTestCase
from .movement import _compute_court_zones, summarize_movement


class CourtCoverageTests(SimpleTestCase):
    def test_irregular_sampling_weights_time_and_excludes_detection_gap(self):
        samples = [(0, 3, 1), (.5, 3, 1), (1, 3, 1),
                   (2, 3, 6), (2.1, 3, 6), (2.2, 3, 6)]
        zones, grid = _compute_court_zones(samples, 'doubles', duration_seconds=3)
        self.assertEqual(zones['back_pct'], 83.3)
        self.assertEqual(zones['front_pct'], 16.7)
        self.assertEqual(zones['valid_seconds'], 1.2)
        self.assertEqual(zones['coverage_percent'], 40)
        self.assertAlmostEqual(sum(map(sum, grid)), 1.2, places=5)

    def test_boundary_crossing_splits_dwell_time_across_cells_and_thirds(self):
        samples = [(0, 0, 6.7), (.3, 3.05, 6.7), (.6, 6.1, 6.7)]
        zones, grid = _compute_court_zones(samples, 'doubles')
        self.assertEqual(zones['left_pct'], 33.3)
        self.assertEqual(zones['center_pct'], 33.3)
        self.assertEqual(zones['right_pct'], 33.3)
        self.assertEqual(zones['front_pct'], 100)
        self.assertAlmostEqual(sum(map(sum, grid)), .6, places=5)

    def test_off_court_samples_are_not_clamped_to_baseline_or_smoothed_inside(self):
        samples = [(i*.1, 3, -1) for i in range(8)]
        samples += [(1+i*.1, 3, 6.7) for i in range(8)]
        result = summarize_movement(samples, court='doubles')
        self.assertTrue(result['available'])
        self.assertEqual(result['zones']['front_pct'], 100)
        self.assertEqual(result['zones']['back_pct'], 0)

    def test_impossible_teleport_and_missing_positions_receive_no_dwell_time(self):
        zones, grid = _compute_court_zones(
            [(0, 0, 0), (.1, 6, 13), (.2, float('nan'), 0)], 'doubles')
        self.assertIsNone(zones)
        self.assertIsNone(grid)
