# Shuttle Sense

The application opens on a dedicated login page. Sign in or create a player account to open the main workspace. Signing out returns to the login page.

## Installable app

Shuttle Sense includes a web app manifest, home-screen icons, standalone display mode and a service worker with a public offline fallback. Open it in a supported browser and select **Install app** after signing in, or use the browser's install menu. On iOS, use Safari's Share → Add to Home Screen. A phone requires the hosted HTTPS URL; this computer's localhost address cannot be used from a phone. Hosting is still pending.

Authentication, uploads and analysis require an online backend. The service worker caches only the public offline page and app icons; it never caches accounts, API responses or private recordings. Native installation and device-specific offline behavior have not been tested on physical phones.

Local application foundation for camera-based badminton analysis. The supplied brief ends at “15. Machine”; this implementation covers a usable player preview and a Django analysis API scaffold. It is not a validated computer-vision system.

## Backend responses

All account and session data, dashboard counts, calibration persistence, job states, report files, and manual physics estimates come from authenticated Django endpoints. The frontend has no sample sessions, synthetic charts, localStorage session fallback, browser-generated CSV reports, or client-side physics calculations. When the backend fails, the UI reports the failure and does not generate replacement results. `/api/sessions/dashboard/` provides authorized aggregate counts and analysis capability messages. `/api/calculations/` validates manual inputs and returns flight-time jump estimates and shuttlecock kinetic energy; these are labelled estimates, not automatic video measurements.

The browser still handles UI interactions, camera permissions, capture telemetry, video preview and recording. With consent, stopping a recording uploads it to Django; no saved session is claimed before server confirmation. On upload failure, a local recording backup is downloaded without creating a fake account session. The profile includes private optional contact details, address and playing preferences. No AI inference models are configured yet.

## Run the frontend

Requires Node.js 20+; no package installation needed.

```sh
npm run dev
```

If npm is unavailable, run `node server.mjs` directly. Open http://127.0.0.1:5173 and run Django on port 8000 as described below. Account data and results require the backend; the frontend never substitutes sample sessions. Camera capture requires localhost or HTTPS. Fonts fall back to system fonts offline.

## Django API

Python 3.11 or 3.12, PostgreSQL, Redis and FFmpeg are recommended. A bundled Python 3.12 runtime was found and dependencies were installed in `.venv`. Backend startup is currently blocked by Windows Application Control refusing to load the psycopg binary driver, including outside the sandbox. Supabase connectivity and migrations remain unverified. Use an environment where the PostgreSQL driver is permitted before starting the backend.

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
pip install -r requirements.txt
# Create .env using .env.example, or set deployment environment variables.
# Django loads .env automatically; existing environment variables take precedence.
python manage.py makemigrations analysis
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
celery -A config worker -l info --pool=solo
```

The frontend is connected to this API. The Node server proxies `/api/` to `127.0.0.1:8000`, keeping session cookies, CSRF protection, and uploads on the same browser origin. Django also serves the same frontend at `/` with development static assets.

### Run the connected app locally

Windows Application Control currently blocks this machine's PostgreSQL driver. To run the application with a separate local SQLite database while preserving the Supabase configuration:

```powershell
.\.venv\Scripts\python.exe manage.py migrate --settings=config.local_settings
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --settings=config.local_settings --noreload
# In a second terminal:
node server.mjs
```

Open http://127.0.0.1:5173 and click **Sign in** in the profile area. Create a player account with a password of at least 10 characters or sign in with an existing Django account. This local mode uses Django accounts and local storage; it does not use Supabase Auth or the Supabase database. Use the default settings to connect to Supabase once the PostgreSQL driver can load. No default password is created.

Uploads are sent as multipart requests. Sessions, calibration, authenticated recording playback, deletion, CSV/PDF downloads, job submission, cancellation and polling use the API. Signed-in screens hide sample performance data. Uploads and job failures display server errors; unsuccessful requests do not create fake server sessions. Live camera capture still records locally and can be uploaded afterward; live inference is unavailable. Redis and a Celery worker are required for background processing. The bundled MediaPipe Pose Landmarker Lite model enables calibration-free pose analysis.

API routes: `/api/sessions/` (list, create, retrieve, delete), `/{id}/process/`, `/{id}/cancel/`, `/{id}/feedback/`, `/{id}/report-csv/`, and `/{id}/report-pdf/`. Multipart create accepts `name`, `recording`, `court`, `player_id` and optionally a `calibration` JSON object containing four ordered `[x,y]` pairs. Coach assignments and staff permissions are controlled in Django admin. Bearer tokens are validated against Supabase Auth's user endpoint; client-supplied roles are never trusted. Session authentication is also available. WebSocket status at `/ws/sessions/{id}/` uses Django session authentication and origin validation. Do not put bearer tokens in query strings.

## Measurement behavior

Backend video analysis uses MediaPipe 0.10.32 and the official Pose Landmarker Lite model in models/pose_landmarker_lite.task. It samples at up to 10 frames/second, detects one person and summarizes visible elbow and knee angles from estimated 3D landmarks. No court calibration is required. Results include detection coverage, model identity, sample counts and limitations; they are estimates, not validated physical measurements. Player identity tracking, shot classification, shuttle/racket detection, real distances and automatic jump height remain unavailable. Videos must have a readable frame rate and be no longer than 30 minutes. Local development runs jobs in a background thread; production requires a Celery worker using the same media storage and model bundle. Restarting the local server interrupts local jobs. Official model: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task. Documentation: https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker.

Ground-plane homography validates convex court corners. Jump estimates use `h = gt²/8` with the equal takeoff/landing centre-of-mass assumption. Energy is `½mv²` in Joules. Racket impact power/force and unvalidated airborne shuttle speeds are unavailable. Automatic scientific accuracy is not claimed.

## Remaining production work

Supabase registration/login/password recovery, Supabase Storage and RLS, versioned model adapters and datasets, role-specific coach UI, production authentication rate limits, live inference and recovery, automatic shot recognition/manual correction, model-based scoring, historical comparisons, and storage quotas remain outstanding. Django account creation, login, logout and frontend/API integration are implemented. Local Django files are access-controlled through the API and should never be exposed as public media URLs. Use private Supabase buckets and short-lived signed access when implementing storage.

Do not deploy with DEBUG enabled. Configure TLS, reverse-proxy upload limits, secure secrets, production ASGI hosting, private storage, and task resource limits before deployment.

## Tests

```sh
npm test
```

Tests cover physical units, invalid flight-time inputs, movement with irregular timestamps, API error handling, multipart requests, CSRF rotation and pagination. Run isolated backend integration tests with `.\.venv\Scripts\python.exe manage.py test analysis --settings=config.test_settings`. These exercise registration, login/logout, CSRF enforcement, upload, calibration, report access, deletion, and player/coach isolation using a temporary test database. They do not validate model accuracy or Supabase connectivity.


Calibrated movement: session calibration maps four ordered court corners (near left, near right, far right, far left) to court metres. The pose pipeline projects visible foot midpoints, uses decoded frame timestamps, samples one-person frames and rejects gaps, off-court positions and implausible jumps. Short-window aggregation and a noise threshold reduce drift but do not establish measurement accuracy. Results are estimates; occlusion, jumping, lens distortion and person changes can invalidate them. Validate against known distances before relying on measurements. A dedicated shuttle detector, 3D geometry or measurement sensor is still required for shuttle speed. Changing court/calibration clears previous results and permits reprocessing.

The public landing page opens before the workspace, with responsive layout, animated court illustration, reveal transitions and reduced-motion support. Sign-in remains required for account and recording endpoints.


## Analysis reliability and efficiency update

New analyses use version 2.1. Court coverage integrates elapsed time across valid in-court segments rather than counting frames; missing, airborne, off-court and implausible segments receive no dwell time. Heatmap cells store seconds and the UI shows usable tracking duration. Existing recordings can be reanalysed with **Check video**; saved historical results are not silently rewritten.

Angle summaries retain extrema and add median and 5th/95th percentiles. The heuristic practice score uses these percentiles to reduce single-frame outlier influence and gives no default angle points when joints are unobserved. It is not a validated skill rating. Jump height requires measured profile height; jump interval masking still uses a body-scale assumption when height is absent and is not ground-truth contact detection.

Live court transforms are cached by calibration coordinates and court type, without caching recordings or pose responses. Jump baseline windows use timestamp lookup rather than full-video scans for every sample. Frontend requests enforce deadlines through response-body downloads, combine caller cancellation with timeout, and reject pagination cycles. Background refreshes share in-flight requests and avoid reloading reminders on every analysis poll. MediaPipe resources close explicitly at process exit.

These changes pass automated regression tests and synthetic checks. Real tracking accuracy, identity stability, jump measurements, and court calibration still require comparison with labelled real footage and independent measurements.


## Repeatability and tracking update (2.2)

Unchanged recording content, calibration, court type, player selection, measured profile height, model weights, runtime versions and analysis source reuse the saved per-session result. SHA-256 fingerprints invalidate reuse when these inputs change. This guarantees repeatability for reused inputs; it does not establish ground-truth accuracy. Historical results without fingerprints are analysed once with the current code.

Offline pose analysis now runs one continuous temporal tracker at up to 640-pixel input width, with higher visibility thresholds. Live requests pass the prior hip center to reduce player switching without sharing tracking state across users. Stick interpolation is linear between observed landmarks and trails break at gaps or large position jumps. Uncertain landmarks are hidden.

Speed uses robust median pairwise velocity slopes over continuous 0.8–1.0 second windows, with residual and gap rejection. Top speed is the fastest supported sustained estimate, not an instantaneous peak. Missing support yields no speed rather than a capped or invented number. Saved overlay speeds and top-speed summaries use the same masked ground samples and velocity estimator. Preview speed follows the same robust-window approach. Distances remain foot-position estimates and can still be affected by stride, perspective, camera movement and calibration error.

Synthetic tests cover known constant velocity, stationary jitter, gaps, jump masks and exact saved-result reuse. Real-video error bounds have not been established. Confirm the selected player and four court corners; compare against measured distances and timings before relying on physical measurements.
