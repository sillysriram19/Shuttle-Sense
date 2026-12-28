# Project Memory & Operational Runbook — Shuttle Sense

## Local Server Routing
```mermaid
flowchart LR
  User["Browser (http://127.0.0.1:5173)"] --> Node["node server.mjs"]
  Node -->|Static Assets| FE["frontend/ (index.html, privacy.html, terms.html, cookies.html)"]
  Node -->|/api/* Proxy| DJ["Django :8000 (backend/manage.py)"]
  DJ --> DB[("backend/db.sqlite3 + backend/media/")]
```

## 1. Run Commands
- **Start Backend (`:8000`):**
  ```powershell
  cd d:\Shuttle-Sense-main\backend
  ..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --settings=config.local_settings --noreload
  ```
- **Start Frontend (`:5173`):**
  ```powershell
  cd d:\Shuttle-Sense-main
  node server.mjs
  ```

## 2. Verification Commands
- **Django Tests (`39` tests):**
  ```powershell
  .\.venv\Scripts\python.exe backend\manage.py test analysis --settings=config.test_settings
  ```
- **Node Tests (`11` tests) & JS Syntax:**
  ```powershell
  node --test tests\api.test.mjs
  Get-ChildItem frontend\*.js, server.mjs | ForEach-Object { node --check $_.FullName }
  ```

## 3. Packaging & Exclusion Rules
- Clean archives (`Shuttle-Sense-frontend.zip`, `Shuttle-Sense-backend.zip`, `Shuttle-Sense-total-code.zip`) must **never** include `.env`, `deploy/production.env`, `db.sqlite3`, `media/`, `.venv/`, `staticfiles/`, `node_modules/`, `__pycache__/`, `*.pyc`, or `*.tmp`.

## 4. User Preferences & Non-Negotiable Rules
- **Display Units:** Jump height in **feet (`ft`)**; stick badges show **speed (`km/h`) only**; hits card shows **Total hits · Avg power · Peak power** only.
- **Video Overlay:** Keep sticks, court lines, and player speed on video; no blue shuttlecock dot/trail or hit-popup ring.
- **Doubles vs Singles:** Doubles supports 2 players + **Pick 1 player** strict lock; Singles hides the target picker.
- **Strict Scope:** Edit only essential files for new features/fixes; never alter unrelated working features or core calculations.
