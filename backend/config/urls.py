from django.contrib import admin
from django.urls import include, path
from django.http import FileResponse, Http404, JsonResponse
from django.conf import settings
from rest_framework.routers import DefaultRouter
from analysis.views import SessionViewSet
from analysis.goal_views import DailyGoalViewSet
from analysis.auth_views import identity, sign_in, sign_out, register, profile
from analysis.calculation_views import calculate

router = DefaultRouter()
router.register('sessions', SessionViewSet, basename='session')
router.register('goals', DailyGoalViewSet, basename='goal')

def health(request):
    return JsonResponse({'status': 'ok', 'source': 'backend'})
def index(request):
    from django.http import HttpResponse
    html = (settings.FRONTEND_DIR / 'index.html').read_text(encoding='utf-8')
    for css in ('styles.css', 'theme.css'):
        html = html.replace(f'href="{css}"', f'href="/static/{css}"')
        html = html.replace(f'href="{css}?', f'href="/static/{css}?')
    for js in ('app.js', 'pwa.js', 'landing.js', 'theme.js', 'consent.js', 'motion-effects.js'):
        html = html.replace(f'src="{js}"', f'src="/static/{js}"')
        html = html.replace(f'src="{js}?', f'src="/static/{js}?')
    return HttpResponse(html)

def pwa_asset(request, asset):
    allowed = {'privacy.html': 'text/html', 'terms.html': 'text/html', 'cookies.html': 'text/html', 'sw.js': 'text/javascript', 'manifest.webmanifest': 'application/manifest+json', 'offline.html': 'text/html', 'icons/icon.svg': 'image/svg+xml', 'icons/icon-192.png': 'image/png', 'icons/icon-512.png': 'image/png', 'icons/maskable-512.png': 'image/png', 'icons/apple-touch-icon.png': 'image/png'}
    if asset not in allowed:
        raise Http404
    response = FileResponse((settings.FRONTEND_DIR / asset).open('rb'), content_type=allowed[asset])
    response['Cache-Control'] = 'no-cache' if asset in ['sw.js', 'manifest.webmanifest'] else 'public, max-age=3600'
    return response

urlpatterns = [path('admin/', admin.site.urls), path('api/auth/me/', identity), path('api/auth/login/', sign_in), path('api/auth/register/', register), path('api/auth/logout/', sign_out), path('api/', include(router.urls)), path('', index)]
urlpatterns += [path(asset, pwa_asset, {'asset': asset}) for asset in ['privacy.html', 'terms.html', 'cookies.html', 'sw.js', 'manifest.webmanifest', 'offline.html', 'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/maskable-512.png', 'icons/apple-touch-icon.png']]
urlpatterns += [path('api/auth/profile/', profile)]
urlpatterns += [path('api/calculations/', calculate)]
urlpatterns += [path('api/health/', health)]
urlpatterns += [path('favicon.ico', pwa_asset, {'asset': 'icons/icon.svg'})]
