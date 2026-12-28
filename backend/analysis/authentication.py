import uuid
import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

class SupabaseAuthentication(BaseAuthentication):
    """Validate bearer tokens with Supabase Auth; never trust client role metadata."""
    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header or header[0].lower() != b'bearer':
            return None
        if len(header) != 2 or not settings.SUPABASE_URL:
            raise AuthenticationFailed('Supabase authentication is not configured.')
        try:
            response = requests.get(f'{settings.SUPABASE_URL}/auth/v1/user', headers={'Authorization': header.decode(), 'apikey': settings.SUPABASE_ANON_KEY}, timeout=8)
            if response.status_code != 200:
                raise AuthenticationFailed('Invalid or expired access token.')
            identity = response.json()
            subject = str(uuid.UUID(identity['id']))
        except (requests.RequestException, ValueError, KeyError):
            raise AuthenticationFailed('Unable to validate authentication.')
        user, _ = get_user_model().objects.get_or_create(username=f'supabase:{subject}', defaults={'email': identity.get('email', '')})
        if not user.is_active:
            raise AuthenticationFailed('Account disabled.')
        return user, None

    def authenticate_header(self, request):
        return 'Bearer'
