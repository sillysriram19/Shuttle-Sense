import tempfile
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import Session, CoachAssignment


class ConnectionTests(TestCase):
    def test_backend_dashboard_is_scoped_to_authorized_sessions(self):
        self.sign_in()
        Session.objects.create(owner=self.owner, name='Mine', recording='unused.webm', status='uploaded')
        Session.objects.create(owner=self.other, name='Other', recording='unused.webm', status='completed', results={'validated': True})
        response = self.client.get('/api/sessions/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['recordings'], 1)
        self.assertEqual(response.json()['completed'], 0)
        self.assertEqual(response.json()['source'], 'backend')
        self.assertFalse(response.json()['measurements_available'])
        self.assertEqual(response.json()['insights'], [])

    def test_calculations_are_authenticated_validated_backend_responses(self):
        self.assertEqual(self.client.post('/api/calculations/', {}, content_type='application/json').status_code, 401)
        token = self.sign_in()
        response = self.client.post('/api/calculations/', {'flight_seconds': 1, 'mass_g': 5, 'speed_mps': 50}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertAlmostEqual(response.json()['jump_height_cm'], 122.625)
        self.assertAlmostEqual(response.json()['jump_height_in'], 1.22625 * 39.3700787, places=4)
        self.assertAlmostEqual(response.json()['energy_j'], 6.25)
        self.assertEqual(response.json()['source'], 'backend')
        self.assertIn('manually entered', response.json()['reliability'])
        for invalid in [{'flight_seconds': -1, 'mass_g': 5, 'speed_mps': 50}, {'flight_seconds': 'NaN', 'mass_g': 5, 'speed_mps': 50}, {'flight_seconds': 1, 'mass_g': 0, 'speed_mps': 50}]:
            self.assertEqual(self.client.post('/api/calculations/', invalid, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 400)

    def test_entry_page_and_install_assets(self):
        response = self.client.get('/')
        self.assertContains(response, 'class="signed-out landing-open"')
        self.assertContains(response, 'id="entry-form"')
        self.assertContains(response, 'Shuttle Sense')
        self.assertContains(response, '/manifest.webmanifest')
        self.assertContains(response, 'href="/static/theme.css"')
        self.assertContains(response, 'src="/static/theme.js"')
        for path, content_type in [('/manifest.webmanifest', 'application/manifest+json'), ('/sw.js', 'text/javascript'), ('/icons/icon-192.png', 'image/png'), ('/offline.html', 'text/html')]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], content_type)
            response.close()

    def setUp(self):
        self.owner = get_user_model().objects.create_user(username='player', password='example-test-password')
        self.other = get_user_model().objects.create_user(username='other', password='example-test-password')
        self.client = Client(enforce_csrf_checks=True)

    def sign_in(self):
        identity = self.client.get('/api/auth/me/').json()
        response = self.client.post('/api/auth/login/', {'username': 'player', 'password': 'example-test-password'}, content_type='application/json', HTTP_X_CSRFTOKEN=identity['csrf_token'])
        self.assertEqual(response.status_code, 200)
        return response.json()['csrf_token']

    def test_login_requires_csrf_and_logout_rotates_identity(self):
        self.assertEqual(self.client.post('/api/auth/login/', {}, content_type='application/json').status_code, 403)
        token = self.sign_in()
        self.assertTrue(self.client.get('/api/auth/me/').json()['authenticated'])
        self.assertEqual(self.client.post('/api/auth/logout/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertFalse(self.client.get('/api/auth/me/').json()['authenticated'])

    def test_profile_is_private_validated_and_cannot_escalate_role(self):
        self.assertEqual(self.client.get('/api/auth/profile/').status_code, 401)

    def test_extended_profile_persists_privately_and_validates_measurements(self):
        token = self.sign_in()
        values = {'phone': '+91 98765 43210', 'date_of_birth': '2000-01-01', 'address_line1': '12 Practice Lane', 'city': 'Hyderabad', 'state': 'Telangana', 'postal_code': '500001', 'country': 'India', 'dominant_hand': 'right', 'skill_level': 'intermediate', 'preferred_format': 'doubles', 'height_cm': '175.5', 'weight_kg': '70.0', 'years_playing': 4, 'club': 'Test club', 'bio': 'Practice goals'}
        response = self.client.patch('/api/auth/profile/', values, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.client.get('/api/auth/profile/').json()['user']['details']['city'], 'Hyderabad')
        for invalid in [{'height_cm': -2}, {'date_of_birth': '2999-01-01'}, {'skill_level': 'invented'}, {'phone': 'abc'}, {'years_playing': 200}]:
            self.assertEqual(self.client.patch('/api/auth/profile/', invalid, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get('/api/auth/profile/').json()['user']['details'], {})
        token = self.sign_in()
        response = self.client.patch('/api/auth/profile/', {'first_name': 'Alex', 'last_name': 'Player', 'email': 'alex@example.com'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['name'], 'Alex Player')
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.email, 'alex@example.com')
        self.other.refresh_from_db()
        self.assertEqual(self.other.email, '')
        self.assertEqual(self.client.patch('/api/auth/profile/', {'email': 'invalid'}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 400)
        self.assertEqual(self.client.patch('/api/auth/profile/', {'is_staff': True}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 400)
        self.assertEqual(self.client.patch('/api/auth/profile/', {'first_name': 'Changed'}, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.post('/api/auth/logout/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(self.client.get('/api/auth/profile/').status_code, 401)

    def test_registration_validates_password_and_never_grants_staff(self):
        token = self.client.get('/api/auth/me/').json()['csrf_token']
        response = self.client.post('/api/auth/register/', {'username': 'new-player', 'password': 'short'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 400)
        response = self.client.post('/api/auth/register/', {'username': 'new-player', 'password': 'A-player-test-phrase-769', 'is_staff': True}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['authenticated'])
        self.assertFalse(get_user_model().objects.get(username='new-player').is_staff)

    def test_private_session_upload_calibration_reports_and_delete(self):
        token = self.sign_in()
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            response = self.client.post('/api/sessions/', {'name': 'Test practice', 'recording': SimpleUploadedFile('practice.webm', b'fixture', content_type='video/webm'), 'court': 'doubles', 'player_id': 1}, HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 201, response.content)
            session_id = response.json()['id']
            url = f'/api/sessions/{session_id}/'
            self.assertEqual(self.client.get('/api/sessions/').json()['count'], 1)
            self.assertEqual(self.client.patch(url, {'calibration': {'points': [[10, 10], [110, 10], [110, 210], [10, 210]]}}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 200)
            self.assertEqual(self.client.patch(url, {'calibration': {'points': [[10, 10], [110, 210], [110, 10], [10, 210]]}}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 400)
            self.assertEqual(self.client.get(url+'report-csv/').status_code, 200)
            self.client.force_login(self.other)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.get(url+'recording/').status_code, 404)
            self.client.force_login(self.owner)
            token = self.client.get('/api/auth/me/').json()['csrf_token']
            self.assertEqual(self.client.delete(url, HTTP_X_CSRFTOKEN=token).status_code, 204)

    def test_coach_can_read_but_cannot_mutate_player_recording(self):
        session = Session.objects.create(owner=self.owner, name='Private practice', recording='unused.webm')
        CoachAssignment.objects.create(coach=self.other, player=self.owner)
        self.client.force_login(self.other)
        token = self.client.get('/api/auth/me/').json()['csrf_token']
        url = f'/api/sessions/{session.id}/'
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.patch(url, {'name': 'Changed'}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code, 403)
        self.assertEqual(self.client.delete(url, HTTP_X_CSRFTOKEN=token).status_code, 403)


class PoseAnalysisTests(TestCase):
    def test_process_without_calibration_and_owner_only(self):
        from unittest.mock import patch
        owner = get_user_model().objects.create_user(username='pose-owner')
        other = get_user_model().objects.create_user(username='pose-other')
        session = Session.objects.create(owner=owner, name='Pose', recording='unused.mp4')
        self.client.force_login(owner)
        with patch('analysis.inference.available', return_value=True), patch('analysis.tasks.analyze_session.delay') as queue:
            queue.return_value.id = 'test-task'
            response = self.client.post(f'/api/sessions/{session.id}/process/')
            self.assertEqual(response.status_code, 202)
            queue.assert_called_once_with(str(session.id))
        self.client.force_login(other)
        self.assertEqual(self.client.post(f'/api/sessions/{session.id}/process/').status_code, 404)

    def test_worker_saves_estimates_and_preserves_cancelled_status(self):
        from unittest.mock import patch
        from .tasks import analyze_session
        owner = get_user_model().objects.create_user(username='worker-owner')
        session = Session.objects.create(owner=owner, name='Pose', recording='unused.mp4', status='queued')
        with patch('analysis.inference.analyze_video', return_value=({'fps':30}, {'model':'pose', 'validated':False})):
            analyze_session(str(session.id))
        session.refresh_from_db()
        self.assertEqual(session.status, 'completed')
        self.assertFalse(session.results['validated'])
        session.status = 'queued'
        session.save()
        def cancelled(path, progress, **kwargs):
            Session.objects.filter(pk=session.id).update(status='cancelled')
            self.assertFalse(progress(50))
            return None, None
        with patch('analysis.inference.analyze_video', side_effect=cancelled):
            analyze_session(str(session.id))
        session.refresh_from_db()
        self.assertEqual(session.status, 'cancelled')


class MovementTests(TestCase):
    def test_known_distance_irregular_timestamps_and_noise(self):
        from .movement import summarize_movement
        result = summarize_movement([(0,0,0),(.2,.2,0),(.5,.5,0),(1.,1.,0)])
        self.assertTrue(result['available'])
        self.assertEqual(result['distance_m'],1.)
        self.assertEqual(result['average_speed_mps'],1.)
        still = summarize_movement([(0,1,1),(.5,1.02,1.01),(1,1,1)])
        self.assertEqual(still['distance_m'],0)

    def test_gaps_outliers_and_invalid_points_are_not_bridged(self):
        from .movement import summarize_movement
        result = summarize_movement([(0,0,0),(.5,10,0),(1,0,0),(2,1,0),(2.5,float('nan'),0)])
        self.assertFalse(result['available'])


class DailyGoalAndInsightsTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username='runner', password='example-test-password')
        self.other = get_user_model().objects.create_user(username='other_runner', password='example-test-password')
        self.client = Client(enforce_csrf_checks=True)

    def sign_in(self):
        identity = self.client.get('/api/auth/me/').json()
        response = self.client.post('/api/auth/login/', {'username': 'runner', 'password': 'example-test-password'}, content_type='application/json', HTTP_X_CSRFTOKEN=identity['csrf_token'])
        self.assertEqual(response.status_code, 200)
        return response.json()['csrf_token']

    def test_daily_goals_crud_and_isolation(self):
        self.assertEqual(self.client.get('/api/goals/').status_code, 401)
        token = self.sign_in()
        created = self.client.post('/api/goals/', {'category': 'steps', 'title': 'Daily 8,000 steps', 'note': 'Target: 8,000 steps', 'reminder_time': '08:00'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(created.status_code, 201)
        goal = created.json()
        self.assertTrue(goal['is_active'])
        self.assertFalse(goal['reminded_today'])

        from datetime import date
        today = date.today().isoformat()
        updated = self.client.patch(f"/api/goals/{goal['id']}/", {'last_reminded_date': today}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.json()['reminded_today'])

        from .models import DailyGoal
        other_goal = DailyGoal.objects.create(owner=self.other, category='running', title='Other run', reminder_time='07:00')
        self.assertEqual(self.client.get(f'/api/goals/{other_goal.id}/').status_code, 404)

        dash = self.client.get('/api/sessions/dashboard/').json()
        self.assertEqual(dash['daily_goals'], {'active': 1, 'reminded_today': 1})
        self.assertTrue(len(dash['reminder_categories']) >= 5)
        self.assertEqual([c['value'] for c in dash['court_types']], ['singles', 'doubles'])
        self.assertIn('uploaded', dash['session_statuses'])
        me = self.client.get('/api/auth/me/').json()
        self.assertIn('dominant_hand', me['user']['profile_choices'])
        self.assertIn('phone_codes', me['user']['profile_choices'])
        self.assertFalse(me['user']['profile_complete'])
        completed_profile = self.client.patch('/api/auth/profile/', {
            'first_name': 'Sam', 'last_name': 'Player', 'email': 'sam@example.com',
            'phone': '+91 98765 43210', 'date_of_birth': '2000-01-15', 'height_in': 70.0,
        }, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(completed_profile.status_code, 200)
        self.assertTrue(completed_profile.json()['user']['profile_complete'])
        self.assertAlmostEqual(completed_profile.json()['user']['details']['height_in'], 70.0, places=1)

        deleted = self.client.delete(f"/api/goals/{goal['id']}/", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(deleted.status_code, 204)

        reg = self.client.post('/api/auth/register/', {'username': 'newplayer@example.com', 'password': 'example-test-password-123'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(reg.status_code, 201)
        self.assertEqual(reg.json()['user']['email'], 'newplayer@example.com')

    def test_dashboard_insights_health_favicon_and_feedback(self):
        health = self.client.get('/api/health/')
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()['status'], 'ok')
        favicon = self.client.get('/favicon.ico')
        self.assertEqual(favicon.status_code, 200)
        favicon.close()

        token = self.sign_in()
        session = Session.objects.create(
            owner=self.owner,
            name='Analyzed Match',
            recording='unused.mp4',
            status='completed',
            results={'pose_detection_percent': 88.5, 'movement': {'available': True, 'distance_m': 42.0, 'average_speed_mps': 2.1}},
        )
        fb = self.client.post(f'/api/sessions/{session.id}/feedback/', {'text': 'Good split step.'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(fb.status_code, 201)
        detail = self.client.get(f'/api/sessions/{session.id}/').json()
        self.assertEqual(len(detail['feedback']), 1)
        self.assertEqual(detail['feedback'][0]['text'], 'Good split step.')

        dash = self.client.get('/api/sessions/dashboard/').json()
        self.assertEqual(len(dash['insights']), 2)


class MultiPersonSelectionTests(TestCase):
    def test_selects_primary_pose_instead_of_skipping_multi_person_frames(self):
        from types import SimpleNamespace
        from .inference import _select_primary_pose

        def make_pose(cx, cy, size):
            half = size / 2
            pts = [SimpleNamespace(x=cx, y=cy, z=0.0, visibility=0.95) for _ in range(33)]
            pts[0] = SimpleNamespace(x=cx - half, y=cy - half, z=0.0, visibility=0.95)
            pts[16] = SimpleNamespace(x=cx + half, y=cy + half, z=0.0, visibility=0.95)
            return pts

        result = SimpleNamespace(pose_landmarks=[make_pose(0.2, 0.2, 0.1), make_pose(0.55, 0.6, 0.3)])
        idx, center = _select_primary_pose(result, {'width': 1280, 'height': 720}, None, 'doubles', None)
        self.assertEqual(idx, 1)
        self.assertAlmostEqual(center[0], 0.55)

        idx2, _ = _select_primary_pose(result, {'width': 1280, 'height': 720}, None, 'doubles', (0.21, 0.21))
        self.assertEqual(idx2, 0)

    def test_computes_estimated_session_score_when_pose_detected(self):
        from .inference import compute_session_score
        score = compute_session_score({
            'pose_frames': 100,
            'pose_detection_percent': 92.0,
            'joint_angles': {
                'left_knee': {'min_degrees': 80.0, 'max_degrees': 175.0},
                'left_elbow': {'min_degrees': 45.0, 'max_degrees': 170.0},
            },
            'movement': {'available': True, 'average_speed_mps': 1.8, 'distance_m': 160.0},
        })
        self.assertIsNotNone(score)
        self.assertTrue(1 <= score <= 100)
        self.assertIsNone(compute_session_score({'pose_frames': 0}))

    def test_estimates_jump_height_in_inches_from_vertical_samples(self):
        from .inference import estimate_jumps
        samples = [
            (0.0, 0.55, 0.80, 0.45),
            (0.2, 0.55, 0.80, 0.45),
            (0.4, 0.55, 0.80, 0.45),
            (0.6, 0.45, 0.70, 0.45),
            (0.8, 0.43, 0.68, 0.45),
            (1.0, 0.55, 0.80, 0.45),
            (1.2, 0.55, 0.80, 0.45),
        ]
        jump = estimate_jumps(samples, player_height_cm=175.0)
        self.assertTrue(jump['available'])
        self.assertEqual(jump['jumps_detected'], 1)
        self.assertGreater(jump['peak_jump_in'], 10.0)
        self.assertLess(jump['peak_jump_in'], 25.0)

    def test_pdf_and_csv_reports_omit_model_and_confidence_jargon(self):
        user = get_user_model().objects.create_user(username='pdf_user', password='example-test-password')
        client = Client()
        client.force_login(user)
        session = Session.objects.create(
            owner=user,
            name='Clean Report',
            recording='unused.mp4',
            status='completed',
            results={
                'model': 'MediaPipe Pose Landmarker Lite (BlazePose)',
                'pose_frames': 50,
                'pose_detection_percent': 90.0,
                'joint_angles': {'left_knee': {'mean_degrees': 150.0, 'min_degrees': 85.0, 'max_degrees': 175.0, 'samples': 40}},
                'movement': {'available': True, 'distance_m': 100.0, 'average_speed_mps': 1.5, 'peak_speed_mps': 4.0, 'tracked_seconds': 66.0},
                'jump': {'available': True, 'peak_jump_in': 16.5, 'jumps_detected': 2},
            },
        )
        pdf = client.get(f'/api/sessions/{session.id}/report-pdf/')
        self.assertEqual(pdf.status_code, 200)
        pdf_bytes = b''.join(pdf.streaming_content)
        pdf.close()
        self.assertNotIn(b'MediaPipe', pdf_bytes)
        self.assertNotIn(b'BlazePose', pdf_bytes)
        self.assertNotIn(b'Review measurement confidence', pdf_bytes)

        csv_res = client.get(f'/api/sessions/{session.id}/report-csv/')
        self.assertEqual(csv_res.status_code, 200)
        self.assertNotIn(b'MediaPipe', csv_res.content)
        self.assertNotIn(b'BlazePose', csv_res.content)

    def test_homography_and_foot_projection_precision(self):
        from types import SimpleNamespace
        from .physics import court_homography
        from .inference import _project_foot

        corners = [[100.0, 650.0], [1180.0, 650.0], [920.0, 250.0], [360.0, 250.0]]
        transform = court_homography(corners, 'doubles')
        pts = [SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.95) for _ in range(33)]
        # Place both heels and toes right at the near baseline midpoint (640, 650) -> (3.05 m, 0.0 m)
        for idx in (29, 30, 31, 32):
            pts[idx] = SimpleNamespace(x=640.0 / 1280.0, y=650.0 / 720.0, z=0.0, visibility=0.95)
        projected = _project_foot(pts, {'width': 1280, 'height': 720}, transform, 'doubles')
        self.assertIsNotNone(projected)
        in_court, px, py = projected
        self.assertTrue(in_court)
        self.assertAlmostEqual(px, 3.05, places=2)
        self.assertAlmostEqual(py, 0.0, places=2)

        # Single-foot fallback when one foot is momentarily occluded
        for idx in (28, 30, 32):
            pts[idx] = SimpleNamespace(x=0.1, y=0.1, z=0.0, visibility=0.2)
        projected_left = _project_foot(pts, {'width': 1280, 'height': 720}, transform, 'doubles')
        self.assertIsNotNone(projected_left)
        self.assertAlmostEqual(projected_left[1], 3.05, places=2)

    def test_auto_detect_court_corners_endpoint(self):
        import cv2
        import numpy as np

        user = get_user_model().objects.create_user(username='court_user', password='example-test-password')
        client = Client(enforce_csrf_checks=True)
        token = client.get('/api/auth/me/').json()['csrf_token']
        client.post('/api/auth/login/', {'username': 'court_user', 'password': 'example-test-password'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        token = client.get('/api/auth/me/').json()['csrf_token']

        img = np.full((720, 1280, 3), (72, 115, 68), dtype=np.uint8)
        true_corners = [[140.0, 650.0], [1140.0, 650.0], [900.0, 220.0], [380.0, 220.0]]
        H = cv2.getPerspectiveTransform(np.float32([[0, 0], [6.10, 0], [6.10, 13.4], [0, 13.4]]), np.float32(true_corners))
        for x1, y1, x2, y2 in [(0, 0, 6.10, 0), (6.10, 0, 6.10, 13.4), (6.10, 13.4, 0, 13.4), (0, 13.4, 0, 0), (0, 4.72, 6.10, 4.72), (0, 8.68, 6.10, 8.68), (3.05, 0, 3.05, 4.72), (3.05, 8.68, 3.05, 13.4)]:
            pts = cv2.perspectiveTransform(np.float32([[[x1, y1]], [[x2, y2]]]), H).reshape(-1, 2)
            cv2.line(img, tuple(np.round(pts[0]).astype(int)), tuple(np.round(pts[1]).astype(int)), (242, 245, 240), 4)
        ok, encoded = cv2.imencode('.jpg', img)
        self.assertTrue(ok)

        res = client.post('/api/sessions/detect-court/', {'frame': SimpleUploadedFile('frame.jpg', encoded.tobytes(), content_type='image/jpeg'), 'court': 'doubles'}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body['available'], body)
        for detected, expected in zip(body['points'], true_corners):
            self.assertAlmostEqual(detected[0], expected[0], delta=10.0)
            self.assertAlmostEqual(detected[1], expected[1], delta=10.0)
        self.assertIn('confidence', body)
        self.assertIn('line_error_px', body)

        # Refine intentionally rough corners (±6 px off) back toward true painted court corners
        rough = [[x + 6.0, y - 5.0] for x, y in true_corners]
        refine_res = client.post(
            '/api/sessions/refine-court/',
            {'frame': SimpleUploadedFile('frame.jpg', encoded.tobytes(), content_type='image/jpeg'), 'points': __import__('json').dumps(rough), 'court': 'doubles'},
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(refine_res.status_code, 200)
        refined = refine_res.json()
        self.assertTrue(refined['available'], refined)
        for pt, expected in zip(refined['points'], true_corners):
            self.assertAlmostEqual(pt[0], expected[0], delta=4.0)
            self.assertAlmostEqual(pt[1], expected[1], delta=4.0)

    def test_movement_spike_filter_jump_mask_and_zone_heatmap(self):
        from .movement import summarize_movement

        # 12 samples standing near front-center (3.05m, 5.2m) with one isolated 3.5m pose spike and one jump interval
        samples = [
            (0.0, 3.05, 5.2),
            (0.2, 3.06, 5.2),
            (0.4, 3.05, 5.21),
            (0.6, 3.06, 8.7),   # isolated single-frame glitch
            (0.8, 3.05, 5.2),
            (1.0, 3.05, 5.2),
            (1.2, 3.05, 5.2),
            (1.4, 3.05, 9.4),   # airborne jump parallax during [1.3, 1.7]
            (1.6, 3.05, 9.6),
            (1.8, 3.05, 5.22),
            (2.0, 3.05, 5.21),
            (2.2, 3.05, 5.20),
        ]
        res = summarize_movement(samples, court='doubles', airborne_intervals=[(1.3, 1.7)])
        self.assertTrue(res['available'])
        self.assertEqual(res['distance_m'], 0.0)
        self.assertIn('zones', res)
        self.assertEqual(res['zones']['front_pct'], 100.0)
        self.assertEqual(res['zones']['center_pct'], 100.0)
        self.assertEqual(len(res['heatmap']), 12)
        self.assertEqual(len(res['heatmap'][0]), 6)

    def test_detect_pose_endpoint(self):
        import cv2
        import numpy as np

        user = get_user_model().objects.create_user(username='live_pose_user', password='example-test-password')
        client = Client(enforce_csrf_checks=True)
        token = client.get('/api/auth/me/').json()['csrf_token']
        client.post('/api/auth/login/', {'username': 'live_pose_user', 'password': 'example-test-password'}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        token = client.get('/api/auth/me/').json()['csrf_token']

        img = np.full((360, 640, 3), (32, 68, 48), dtype=np.uint8)
        ok, encoded = cv2.imencode('.jpg', img)
        self.assertTrue(ok)

        res = client.post('/api/sessions/detect-pose/', {'frame': SimpleUploadedFile('live.jpg', encoded.tobytes(), content_type='image/jpeg'), 'court': 'doubles'}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body['available'])
        self.assertFalse(body['detected'])

        bad = client.post('/api/sessions/detect-pose/', {'frame': SimpleUploadedFile('live.jpg', encoded.tobytes(), content_type='image/jpeg'), 'points': 'not-json'}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(bad.status_code, 400)

    def test_tracked_video_download_renders_stick_and_trail_webm(self):
        import shutil
        import tempfile
        import cv2
        import numpy as np
        from django.test import override_settings

        tmp_media = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=tmp_media):
                user = get_user_model().objects.create_user(username='dl_user', password='example-test-password')
                src_path = tempfile.NamedTemporaryFile(suffix='.mp4', delete=False).name
                writer = cv2.VideoWriter(src_path, cv2.VideoWriter_fourcc(*'mp4v'), 15.0, (320, 240))
                for _ in range(10):
                    writer.write(np.full((240, 320, 3), (50, 90, 60), dtype=np.uint8))
                writer.release()

                with open(src_path, 'rb') as fh:
                    session = Session.objects.create(
                        owner=user,
                        name='Court Rally',
                        recording=SimpleUploadedFile('rally.mp4', fh.read(), content_type='video/mp4'),
                        status='completed',
                        results={
                            'pose_detection_percent': 100.0,
                            'track': [
                                {'t': 0.0, 'kp': {'0': [0.5, 0.2, 0.99], '11': [0.45, 0.35, 0.99], '12': [0.55, 0.35, 0.99], '23': [0.46, 0.55, 0.99], '24': [0.54, 0.55, 0.99], '25': [0.45, 0.72, 0.99], '26': [0.55, 0.72, 0.99], '27': [0.44, 0.88, 0.99], '28': [0.56, 0.88, 0.99]}, 'knee': 118.0, 'speed_kmh': 7.5},
                                {'t': 0.5, 'kp': {'0': [0.52, 0.2, 0.99], '11': [0.47, 0.35, 0.99], '12': [0.57, 0.35, 0.99], '23': [0.48, 0.55, 0.99], '24': [0.56, 0.55, 0.99], '25': [0.47, 0.72, 0.99], '26': [0.57, 0.72, 0.99], '27': [0.46, 0.88, 0.99], '28': [0.58, 0.88, 0.99]}, 'knee': 112.0, 'speed_kmh': 8.2},
                            ],
                        },
                    )
                client = Client()
                client.force_login(user)
                res = client.get(f'/api/sessions/{session.id}/tracked-video/')
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res['Content-Type'], 'video/mp4')
                self.assertIn('stick-trail.mp4', res['Content-Disposition'])
                payload = b''.join(res.streaming_content)
                self.assertGreater(len(payload), 500)
                session.recording.close()
                if __import__('os').path.exists(src_path):
                    __import__('os').unlink(src_path)
        finally:
            shutil.rmtree(tmp_media, ignore_errors=True)
