from .settings import *

# Explicit local development mode. The Supabase .env connection is preserved.
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != 'daphne']
DEBUG = True
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
CSRF_TRUSTED_ORIGINS = ['http://127.0.0.1:5173', 'http://localhost:5173']

# Local inference without Redis; production uses the Celery worker.
ANALYSIS_LOCAL_THREAD = True
