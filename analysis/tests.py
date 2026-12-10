import tempfile
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import Session, CoachAssignment


class ConnectionTests(TestCase):
    def test_entry_page_and_install_assets(self):
        response = self.client.get('/')
        self.assertContains(response, 'class="signed-out"')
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
