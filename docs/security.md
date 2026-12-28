# Security Architecture & Pre-Launch Audit — Shuttle Sense

## Trust Boundary Flow
```mermaid
flowchart LR
  Client["Browser Client"] -->|Session + CSRF or Bearer| Gate["IsAuthenticated + AllowedHosts + CSRF"]
  Gate --> Scope["Per-User get_queryset() Isolation"]
  Scope --> Server["Server-Authoritative Roles, Physics & Exports"]
```

## 1. Active Security Controls
- **Authentication & Authorization:**
  - `REST_FRAMEWORK` enforces `IsAuthenticated` globally (`backend/config/settings.py`).
  - `SessionViewSet` and `DailyGoalViewSet` isolate records per owner via `get_queryset()`.
  - `register` and `profile` reject any client-supplied `role`, `is_staff`, or `is_superuser` fields (`400`).
  - Password policy enforces `>= 10` characters with at least one number and symbol (`config/password_validators.py`).
- **HTTP & Transport Hardening (`backend/config/settings.py`):**
  - `SESSION_COOKIE_HTTPONLY = True`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, `X_FRAME_OPTIONS = 'DENY'`, `SECURE_REFERRER_POLICY = 'same-origin'`, `SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'`.
  - When `DJANGO_DEBUG=false`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS=31536000`, `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`, and `SECURE_HSTS_PRELOAD=True` activate automatically.
- **WebSocket & File Path Safety:**
  - `config/asgi.py` wraps WebSockets with `AllowedHostsOriginValidator` + `AuthMiddlewareStack`; `AnalysisConsumer` verifies owner/coach/staff access (`4403` otherwise).
  - `server.mjs` validates resolved paths inside `frontend/` (`file.startsWith(root + path.sep)`), and `config/urls.py` uses an explicit asset allowlist.
- **Third-Party SDK & Secrets Hygiene:**
  - `0` third-party JS/npm dependencies in `package.json` or browser scripts; all Python CV runs locally.
  - All secrets (`DJANGO_SECRET_KEY`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `DATABASE_URL`) stay strictly in `backend/.env` and are excluded from all zip archives.

## 2. Pre-Launch Checklist (Before Going Live Publicly)
| Priority | Item | Recommended Action |
|---|---|---|
| **High** | Rate limiting on auth & CV endpoints | Add DRF throttling + proxy rate limits on `/api/auth/login/`, `/api/auth/register/`, `detect-court`, `detect-pose`, `process`. |
| **Medium** | CSV formula injection (`report_csv`) | Prefix string cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` with `'`. |
| **Medium** | `Content-Security-Policy` header | Enforce `default-src 'self'; object-src 'none'; frame-ancestors 'none'` at proxy or middleware. |
| **Low** | Production environment config | Set `DJANGO_DEBUG=false`, rotate `DJANGO_SECRET_KEY`, configure `DJANGO_ALLOWED_HOSTS` & `DJANGO_CSRF_TRUSTED_ORIGINS` (`https://...`), run `daphne` behind HTTPS proxy. |
