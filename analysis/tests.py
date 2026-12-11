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
