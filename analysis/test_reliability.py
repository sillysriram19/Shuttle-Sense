from types import SimpleNamespace
from unittest.mock import patch
from django.test import SimpleTestCase
from .inference import angle, estimate_jumps, summarize_angles, _jump_events, _cached_court_transform


class AnalysisReliabilityTests(SimpleTestCase):
    def test_invalid_geometry_never_produces_an_angle(self):
        a = SimpleNamespace(x=float('nan'), y=0, z=0)
        b = SimpleNamespace(x=0, y=0, z=0)
        c = SimpleNamespace(x=1, y=0, z=0)
        self.assertIsNone(angle(a, b, c))
        self.assertIsNone(angle(b, b, c))

    def test_jump_height_requires_measured_player_height(self):
        samples = [(i*.1, .5, .9, .7) for i in range(10)]
        self.assertFalse(estimate_jumps(samples)['available'])
        self.assertFalse(estimate_jumps(samples, player_height_cm=float('nan'))['available'])

    def test_robust_angles_reject_nonfinite_values_and_limit_single_extreme_influence(self):
        values = [120.0]*100+[1.0, float('nan'), float('inf')]
        summary = summarize_angles({'left_knee': values})['left_knee']
        self.assertEqual(summary['samples'], 101)
        self.assertEqual(summary['min_degrees'], 1)
        self.assertEqual(summary['p05_degrees'], 120)
        self.assertEqual(summary['median_degrees'], 120)

    def test_jump_window_does_not_scan_entire_collection_per_frame(self):
        # Stationary long footage must not generate jumps.
        peaks, intervals = _jump_events([(i*.1, .5, .9, .7) for i in range(3000)], 175)
        self.assertEqual(peaks, [])
        self.assertEqual(intervals, [])

    def test_repeated_live_calibration_reuses_transform(self):
        _cached_court_transform.cache_clear()
        points = ((0, 100), (100, 100), (100, 0), (0, 0))
        with patch('analysis.physics.court_homography', return_value=object()) as build:
            self.assertIs(_cached_court_transform(points, 'doubles'), _cached_court_transform(points, 'doubles'))
            self.assertEqual(build.call_count, 1)
        _cached_court_transform.cache_clear()

from django.test import TestCase
from django.contrib.auth import get_user_model
from .models import Session


class ReanalysisTests(TestCase):
    def test_completed_recording_can_be_reanalysed_but_active_job_cannot_duplicate(self):
        owner = get_user_model().objects.create_user(username='reanalysis-check')
        session = Session.objects.create(owner=owner, name='Test', recording='unused.mp4', status='completed', results={'old': True})
        self.client.force_login(owner)
        with patch('analysis.inference.available', return_value=True), patch('analysis.tasks.analyze_session.delay') as queue:
            queue.return_value.id = 'test-reanalysis'
            url = f'/api/sessions/{session.id}/process/'
            self.assertEqual(self.client.post(url).status_code, 202)
            self.assertEqual(self.client.post(url).status_code, 409)
            self.assertEqual(queue.call_count, 1)
        session.refresh_from_db()
        self.assertEqual(session.status, 'queued')
        self.assertEqual(session.results, {})
