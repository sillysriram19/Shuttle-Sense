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
        self.assertEqual(session.results, {'old': True})

class ReproducibilityTests(TestCase):
    def test_unchanged_inputs_reuse_exact_results_and_changed_inputs_recompute(self):
        from .tasks import analyze_session
        owner = get_user_model().objects.create_user(username='repeat-check')
        session = Session.objects.create(owner=owner, name='Repeat', recording='unused.mp4', status='queued')
        with patch('analysis.reproducibility.analysis_fingerprint', side_effect=['same', 'same', 'changed']), patch('analysis.inference.analyze_video', return_value=({'fps': 30}, {'overall_score': 70, 'movement': {'peak_speed_mps': 2.0}})) as analyze:
            analyze_session(str(session.id))
            session.refresh_from_db()
            saved = session.results
            session.status = 'queued';session.save()
            analyze_session(str(session.id))
            session.refresh_from_db()
            self.assertEqual(session.results, saved)
            self.assertEqual(analyze.call_count, 1)
            session.status = 'queued';session.save()
            analyze_session(str(session.id))
            self.assertEqual(analyze.call_count, 2)

    def test_content_and_calibration_change_fingerprint(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from .reproducibility import analysis_fingerprint
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.avi';path.write_bytes(b'first')
            session = SimpleNamespace(recording=SimpleNamespace(path=str(path)),court='doubles',calibration={},player_id=1)
            first = analysis_fingerprint(session, 175)
            self.assertEqual(first, analysis_fingerprint(session, 175))
            self.assertNotEqual(first, analysis_fingerprint(session, 180))
            session.calibration = {'points': [[0, 0], [100, 0], [100, 100], [0, 100]]}
            self.assertNotEqual(first, analysis_fingerprint(session, 175))
            session.calibration={};path.write_bytes(b'other')
            self.assertNotEqual(first, analysis_fingerprint(session, 175))

class PlayerContinuityTests(SimpleTestCase):
    def test_invalid_tracking_hint_is_rejected_before_model_execution(self):
        from .inference import detect_live_pose
        for hint in ([float('nan'), .5], [True, .5], [2, .5], 'wrong', [.5]):
            with self.assertRaises(ValueError):
                detect_live_pose(b'', previous_center=hint)

    def test_invisible_outlier_does_not_move_player_center(self):
        from types import SimpleNamespace
        from .inference import _pose_bounds
        landmarks = [SimpleNamespace(x=.4, y=.5, visibility=.9) for _ in range(33)]
        landmarks[0] = SimpleNamespace(x=100, y=100, visibility=.01)
        cx, cy, area = _pose_bounds(landmarks)
        self.assertEqual((cx, cy), (.4, .5))
        self.assertEqual(area, 0)
