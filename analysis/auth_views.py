import json
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST


def identity_data(request):
    user = request.user
    return {
        'authenticated': user.is_authenticated,
        'user': {'username': user.get_username(), 'name': user.get_full_name() or user.get_username(), 'role': 'administrator' if user.is_staff else 'coach' if user.assigned_players.exists() else 'player'} if user.is_authenticated else None,
        'csrf_token': get_token(request),
    }


@require_GET
@ensure_csrf_cookie
def identity(request):
    response = JsonResponse(identity_data(request))
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@csrf_protect
def sign_in(request):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'detail': 'Invalid request.'}, status=400)
    if not isinstance(data, dict) or not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str):
        return JsonResponse({'detail': 'Username and password are required.'}, status=400)
    user = authenticate(request, username=data['username'], password=data['password'])
    if user is None:
        return JsonResponse({'detail': 'Invalid username or password.'}, status=401)
    login(request, user)
    response = JsonResponse(identity_data(request))
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@csrf_protect
def sign_out(request):
    logout(request)
    return JsonResponse(identity_data(request))


@require_POST
@csrf_protect
def register(request):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'detail': 'Invalid request.'}, status=400)
    if not isinstance(data, dict) or not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str):
        return JsonResponse({'detail': 'Username and password are required.'}, status=400)
    user = get_user_model()(username=data['username'].strip())
    try:
        user.full_clean(exclude=['password'])
        validate_password(data['password'], user)
        user.set_password(data['password'])
        user.save()
    except ValidationError as exc:
        return JsonResponse({'detail': ' '.join(exc.messages)}, status=400)
    except IntegrityError:
        return JsonResponse({'detail': 'Username is already in use.'}, status=400)
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return JsonResponse(identity_data(request), status=201)
