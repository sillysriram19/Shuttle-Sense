# Test Plan & Verification Matrix — Shuttle Sense

## Verification Pyramid
```mermaid
flowchart TD
  A["1. Unit & Security Tests: 39 Django Tests (analysis/tests.py)"] --> B["2. API & CSRF Contract Tests: 11 Node Tests (tests/api.test.mjs)"]
  B --> C["3. Static Syntax & Contrast Checks (node --check + WCAG AA script)"]
  C --> D["4. Archive & Live Server Checks (testzip() + :5173 / :8000 HTTP 200)"]
```

## 1. Backend Django Suite (`39` Tests)
Run command:
```powershell
.\.venv\Scripts\python.exe backend\manage.py test analysis --settings=config.test_settings
```
| Test Class / Area | Verified Behaviors |
|---|---|
| `ConnectionTests` & Auth | Session/CSRF login, scoped dashboard, backend calculations, `401` unauthenticated blocks, role escalation rejection, minimal profile saving |
| `SecurityChecksTest` | Auth blocks on `/api/sessions/`, `/api/goals/`, `/api/auth/profile/`, `/api/calculations/`; cross-user `404` isolation on read/delete/CSV/PDF/video; path traversal `404`; `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `SESSION_COOKIE_HTTPONLY` |
| Court & Moving Camera | `validate_corners`, homography accuracy, `test_moving_camera_court_auto_adjustment` (stationary stability + panned tracking within `4.5 px`) |
| Doubles & Strict Lock | `test_doubles_dual_tracking_and_strict_single_lock` (stable IDs, locked player never switches when partner/passerby appears) |
| Movement & Ground Projection | `test_planted_foot_and_dominant_half_reject_net_crossing_glitches`, Hampel/median spike filtering, court zones & heatmap |
| `ShuttleTrackerTest` | `test_tracks_flying_shuttle_and_ignores_player_box` (ignores player torso & ceiling glare), `test_detects_racket_shuttle_hit_and_stroke_power`, `test_core_metrics_are_deterministic_and_isolated_from_shuttle_features` |

## 2. Frontend & Node API Suite (`11` Tests + Syntax)
Run commands:
```powershell
node --test tests\api.test.mjs
Get-ChildItem frontend\*.js, server.mjs | ForEach-Object { node --check $_.FullName }
```
Verifies CSRF refresh on login, multipart upload headers, pagination on `/api/sessions/`, zero fake sample data on unprocessed sessions, `detectCourt`, `refineCourt`, `detectPose`, `trackedVideo`, and `prepareTrackedVideo`.

## 3. Archive & Live Endpoint Verification
- **Archives:** `Shuttle-Sense-frontend.zip` (`27` files), `Shuttle-Sense-backend.zip` (`43` files), and `Shuttle-Sense-total-code.zip` (`82` files) must all report `testzip() == None` and `0` `.env`/`db.sqlite3`/`.tmp` entries.
- **Live HTTP:** Verify `http://127.0.0.1:8000/api/health/` returns `{"status": "ok", "source": "backend"}` and `http://127.0.0.1:5173/` (`/`, `/privacy.html`, `/terms.html`, `/cookies.html`) returns `HTTP 200`.
