import json
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from .models import PlayerProfile
from .profile_serializer import PlayerProfileSerializer
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST, require_http_methods


def identity_data(request):
    user = request.user
    details = PlayerProfile.objects.filter(user=user).first() if user.is_authenticated else None
    profile_choices = {
        **{
            name: [['', '']] + [
                [value, label] for value, label in PlayerProfile._meta.get_field(name).choices
                if value != ''
            ]
            for name in ('dominant_hand', 'skill_level', 'preferred_format')
        },
        'phone_codes': [
            ['+91', 'India (+91)'],
            ['+1', 'USA / Canada (+1)'],
            ['+44', 'UK (+44)'],
            ['+61', 'Australia (+61)'],
            ['+65', 'Singapore (+65)'],
            ['+60', 'Malaysia (+60)'],
            ['+81', 'Japan (+81)'],
            ['+82', 'South Korea (+82)'],
            ['+86', 'China (+86)'],
            ['+971', 'UAE (+971)'],
            ['+49', 'Germany (+49)'],
            ['+33', 'France (+33)'],
        ],
    } if user.is_authenticated else {}
    profile_complete = bool(user.is_authenticated)
    return {
        'authenticated': user.is_authenticated,
        'user': {'username': user.get_username(), 'name': user.get_full_name() or user.get_username(), 'first_name': user.first_name, 'last_name': user.last_name, 'email': user.email, 'joined_at': user.date_joined.isoformat(), 'role': 'administrator' if user.is_staff else 'coach' if user.assigned_players.exists() else 'player', 'details': PlayerProfileSerializer(details).data if details else {}, 'profile_choices': profile_choices, 'profile_complete': profile_complete} if user.is_authenticated else None,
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
    if not data['username'].strip() or not data['password']:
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


@require_http_methods(['GET', 'PATCH'])
@csrf_protect
def profile(request):
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Sign in to access your profile.'}, status=401)
    if request.method == 'PATCH':
        try:
            data = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'detail': 'Invalid request.'}, status=400)
        user_fields = {'first_name', 'last_name', 'email'}
        detail_fields = set(PlayerProfileSerializer().fields)
        allowed = user_fields | detail_fields
        if not isinstance(data, dict) or set(data) - allowed:
            return JsonResponse({'detail': 'Unknown profile field. Account permissions cannot be changed here.'}, status=400)
        if any(not isinstance(value, str) for key, value in data.items() if key in user_fields):
            return JsonResponse({'detail': 'Profile values must be text.'}, status=400)
        user_data = {key: value for key, value in data.items() if key in user_fields}
        detail_data = {key: value for key, value in data.items() if key in detail_fields}
        record = PlayerProfile.objects.filter(user=request.user).first()
        detail_serializer = PlayerProfileSerializer(record, data=detail_data, partial=True)
        if not detail_serializer.is_valid():
            return JsonResponse(detail_serializer.errors, status=400)
        for field, value in user_data.items():
            setattr(request.user, field, value.strip())
        try:
            request.user.full_clean(exclude=['password'])
        except ValidationError as exc:
            return JsonResponse({'detail': ' '.join(exc.messages)}, status=400)
        with transaction.atomic():
            if user_data:
                request.user.save(update_fields=list(user_data))
            if detail_data:
                detail_serializer.save(user=request.user)
    payload = identity_data(request)
    if request.method == 'PATCH':
        payload['detail'] = 'Profile updated.'
    response = JsonResponse(payload)
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
@csrf_protect
def register(request):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'detail': 'Invalid request.'}, status=400)
    if not isinstance(data, dict) or not isinstance(data.get('username'), str) or not isinstance(data.get('password'), str):
        return JsonResponse({'detail': 'Username and password are required.'}, status=400)
    username = data['username'].strip()
    if not username or not data['password']:
        return JsonResponse({'detail': 'Username and password are required.'}, status=400)
    email = ''
    if '@' in username:
        try:
            validate_email(username)
            email = username
        except ValidationError:
            pass
    user = get_user_model()(username=username, email=email)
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
