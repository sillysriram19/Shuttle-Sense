from django.contrib import admin
from django.urls import include, path
from django.http import FileResponse
from django.conf import settings
from django.http import Http404
from rest_framework.routers import DefaultRouter
from analysis.views import SessionViewSet
from analysis.auth_views import identity, sign_in, sign_out, register, profile
from analysis.calculation_views import calculate

router = DefaultRouter()
router.register('sessions', SessionViewSet, basename='session')
def index(request):
    from django.http import HttpResponse
    html = (settings.BASE_DIR / 'frontend/index.html').read_text(encoding='utf-8')
    html = html.replace('href="styles.css"', 'href="/static/styles.css"').replace('src="app.js"', 'src="/static/app.js"').replace('src="pwa.js"', 'src="/static/pwa.js"').replace('src="landing.js"', 'src="/static/landing.js"')
    return HttpResponse(html)

def pwa_asset(request, asset):
    allowed = {'sw.js': 'text/javascript', 'manifest.webmanifest': 'application/manifest+json', 'offline.html': 'text/html', 'icons/icon.svg': 'image/svg+xml', 'icons/icon-192.png': 'image/png', 'icons/icon-512.png': 'image/png', 'icons/maskable-512.png': 'image/png', 'icons/apple-touch-icon.png': 'image/png'}
    if asset not in allowed:
        raise Http404
    response = FileResponse((settings.BASE_DIR / 'frontend' / asset).open('rb'), content_type=allowed[asset])
    response['Cache-Control'] = 'no-cache' if asset in ['sw.js', 'manifest.webmanifest'] else 'public, max-age=3600'
    return response

urlpatterns = [path('admin/', admin.site.urls), path('api/auth/me/', identity), path('api/auth/login/', sign_in), path('api/auth/register/', register), path('api/auth/logout/', sign_out), path('api/', include(router.urls)), path('', index)]
urlpatterns += [path(asset, pwa_asset, {'asset': asset}) for asset in ['sw.js', 'manifest.webmanifest', 'offline.html', 'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/maskable-512.png', 'icons/apple-touch-icon.png']]
urlpatterns += [path('api/auth/profile/', profile)]
urlpatterns += [path('api/calculations/', calculate)]
