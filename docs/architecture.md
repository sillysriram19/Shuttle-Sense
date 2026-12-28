# System Architecture — Shuttle Sense

## 1. Separated Frontend & Backend Topology
Shuttle Sense runs as two independent processes that can be developed, tested, and packaged separately:
- **Frontend (`frontend/` + `server.mjs`):** Vanilla ES modules, CSS themes, PWA assets, and Node static/proxy server (`http://127.0.0.1:5173`) forwarding `/api/*` to Django (`http://127.0.0.1:8000`).
- **Backend (`backend/`):** Django 5.2, Django REST Framework, Channels/Daphne ASGI (`config/`), OpenCV + MediaPipe vision pipeline (`analysis/`), local `.task` pose models (`models/`), deployment configs (`deploy/`), and SQLite/PostgreSQL storage.

```mermaid
flowchart TD
  Browser["Browser UI (frontend/*.js, *.html, *.css)"] -->|Static + /api/*| NodeProxy["Node Server (server.mjs :5173)"]
  NodeProxy -->|HTTP Proxy| Django["Django + DRF (:8000)"]
  Browser -->|WebSocket /ws/sessions/<uuid>/| Daphne["Daphne ASGI (config/asgi.py)"]
  Django --> Views["analysis/views.py & auth_views.py"]
  Views --> Vision["Vision Pipeline (inference.py, court_vision.py, movement.py, shuttle.py)"]
  Vision --> Models["MediaPipe Pose (.task) + OpenCV"]
  Views --> DB[("SQLite (local) / PostgreSQL (prod) + media/")]
```

## 2. Backend Module Map (`backend/analysis/`)
| File | Key Symbols & Responsibility |
|---|---|
| `models.py` | `Session` (UUID, owner, court, calibration JSON, metadata, results, status, progress), `PlayerProfile` (`height_cm`, `dominant_hand`, `skill_level`), `DailyGoal`, `Feedback`, `CoachAssignment`. |
| `views.py` | `SessionViewSet`: `create`, `list`, `retrieve`, `destroy`, `dashboard`, `detect_court`, `refine_court`, `detect_pose`, `process`, `cancel`, `recording`, `tracked_video`, `prepare_tracked_video`, `tracked_video_status`, `report_csv`, `report_pdf`, `feedback`. |
| `auth_views.py` | `identity`, `sign_in`, `sign_out`, `register`, `profile` with CSRF protection and strict field allowlists. |
| `authentication.py` | `SupabaseAuthentication` — validates optional `Bearer` tokens via `SUPABASE_URL/auth/v1/user` (`timeout=8`). |
| `court_vision.py` | `_extract_white_line_map`, `_evaluate_court_homography`, `_net_tape_overshoot_penalty`, `_floor_color_match`, `_refine_quad_by_line_alignment` (`0.25 px`), `detect_court_corners`, `adjust_court_for_motion` (`phaseCorrelate`). |
| `inference.py` | `analyze_video` (4-worker parallel chunks or sequential when single-locked, `480 px`, `10–16 FPS`), `_project_foot`, `_select_locked_pose`, `_select_doubles_poses`, `_smooth_track_stream`, `detect_live_pose`, `render_tracked_video`. |
| `movement.py` | `_filter_airborne_and_spikes` (median + Hampel `0.70 m` + EMA smoothing), `summarize_movement` (`±0.28s` velocity windows, `<= 9.5 m/s` cap, `6×12` heatmap & zones). |
| `shuttle.py` | `ShuttleTracker` (C++ `inRange`, `diff >= 24`, center-surround `>= 20`, arrival brightness `>= 24`, `<= 62 px`) and `detect_shuttle_strokes` (sub-frame timing + torso-scale normalized power `0–100`). |
| `consumers.py` | `AnalysisConsumer` WebSocket consumer enforcing `IsAuthenticated` + owner/coach/staff check (`4403` close). |

## 3. Video Processing & Live Probe Flow
```mermaid
sequenceDiagram
  participant UI as Browser (app.js)
  participant API as Django Views
  participant INF as inference.py
  participant DB as Database
  UI->>API: POST /api/sessions/<id>/process/
  API->>DB: status='queued' -> 'processing'
  API->>INF: analyze_video(path, calibration, court, height_cm)
  INF->>INF: 4 parallel chunks (480px) or 1 stream (if locked)
  INF-->>API: metadata + movement + jump + strokes + track + score
  API->>DB: Save results, status='completed', progress=100
  loop Every 1200ms while active
    UI->>API: GET /api/sessions/<id>/
    API-->>UI: progress % / completed results
  end
```
