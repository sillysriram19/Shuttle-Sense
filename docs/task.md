# Project Tasks & Roadmap — Shuttle Sense

## Delivery Pipeline
```mermaid
flowchart LR
  P1["Phase 1: Separate Frontend & Backend"] --> P2["Phase 2: 4-Worker Speed & Court Vision"]
  P2 --> P3["Phase 3: Doubles Lock, Jump (ft) & Hit Power"]
  P3 --> P4["Phase 4: Security, Legal, Contrast & A11y"]
  P4 --> P5["Phase 5: Production Pre-Launch Hardening"]
```

## Completed Milestones
- [x] **Codebase Split & Packaging:** Organized `backend/` and `frontend/`, updated `FRONTEND_DIR` path resolution, and built clean `Shuttle-Sense-frontend.zip`, `Shuttle-Sense-backend.zip`, and `Shuttle-Sense-total-code.zip` archives.
- [x] **Inference Speed & Polling:** Added 4-worker parallel processing (`480 px`, `10–16 FPS`), `pose_landmarker_full` for clips `<= 120 s`, `phaseCorrelate` moving-court tracking, and `1200 ms` active-job polling.
- [x] **Court Auto-Calibration:** Added `0.25 px` sub-pixel homography alignment, `skew_penalty`, half-court left/right sideline separation, and net-tape overshoot rejection.
- [x] **Player Tracking & Metrics:** Fixed doubles slot dropout, added torso-ratio ground projection fallback, hardened `0.45–2.1×` single-player lock against passersby, switched jumps to `ft`, enabled Practice Score when pose `>= 60%` and ground `>= 20%`, and added deterministic core-metric isolation tests.
- [x] **Shuttle & Stroke Summary:** Built `ShuttleTracker` and `detect_shuttle_strokes` (`Total hits`, `Avg power`, `Peak power`), keeping video playback clean (sticks + court lines + speed only).
- [x] **Security, Legal & Accessibility:** Added production `HSTS`/`COOP`/`Referrer-Policy`, `SecurityChecksTest`, `privacy.html`, `terms.html`, `cookies.html`, symmetric cookie banner (`consent.js`), minimal profile (no phone/DOB/address), 13+ registration consent, `LICENSES.md`, WCAG AA contrast, and keyboard shortcuts.

## Optional Pre-Launch Tasks (Before Public Hosting)
- [ ] Add DRF / reverse-proxy rate limiting on `/api/auth/login/`, `/api/auth/register/`, and vision endpoints (`detect-court`, `detect-pose`, `process`).
- [ ] Escape leading `=`, `+`, `-`, `@`, `\t`, `\r` characters in `report_csv` to prevent CSV formula injection.
- [ ] Add a strict `Content-Security-Policy` header at Django middleware or reverse proxy.
- [ ] Provision production `.env` (`DJANGO_DEBUG=false`, rotated `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, PostgreSQL, Redis/Celery).
