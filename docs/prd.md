# Product Requirements Document (PRD) — Shuttle Sense

## 1. Product Vision & Scope
**Shuttle Sense** is a camera-based badminton performance studio built for **singles** and **doubles** players and coaches. Using standard smartphone or tripod video (recorded or live webcam), it extracts body pose, joint bends, court movement, jump height, and racket–shuttle hit power without wearable sensors or cloud AI APIs.

## 2. End-to-End User Flow
```mermaid
flowchart LR
  A["Landing Page (index.html)"] --> B["Sign In / Register (13+ Consent)"]
  B --> C["Workspace (Home / My Videos / Live / Reminders / Downloads)"]
  C --> D["Upload Video or Live Camera"]
  D --> E["4-Corner Court Calibration"]
  E --> F["Check Video (4-Worker Pose + Court + Hits)"]
  F --> G["Results + Tracked MP4 / CSV / PDF Exports"]
```

## 3. Target Personas & Capabilities
| Persona | Primary Needs | Key Features Used |
|---|---|---|
| **Singles Player** | Track footwork speed, knee/arm bends, jump height, and court coverage | Upload/Live, `Auto-detect` court, Stick + speed overlay, Results & heatmap |
| **Doubles Player** | Track both teammates or isolate one player without switching | Dual-player stick overlay, **Pick 1 player** lock, `Reanalyze video` |
| **Coach / Analyst** | Review player sessions, leave timestamped notes, export reports | Notes, CSV/PDF reports, Tracked MP4 download |

## 4. Functional Requirements
1. **Account & Minimal Profile (`auth_views.py`, `profile.js`)**
   - Username + strong password (min 10 chars, number + symbol) + explicit 13+ / parent-guardian consent on registration.
   - Zero forced personal data wall: phone, email, DOB, and street address are neither required nor collected.
   - Optional display name, dominant hand, skill level, and height (`ft`, used solely to scale jump-height estimates).
2. **4-Corner Court Calibration (`court_vision.py`, `calibration.py`)**
   - Point-wise 4 corners (`bottom-left`, `bottom-right`, `top-right`, `top-left`) in `singles` (`5.18 m × 13.40 m`) or `doubles` (`6.10 m × 13.40 m`).
   - Controls: **Auto-detect**, **Snap to lines**, **Use last**, **Undo**, **Reset**, drag & arrow-key nudge, and **Auto-follow court** for panning/tilting cameras.
3. **Stick Overlay & Target Locking (`app.js`, `inference.py`)**
   - Stick modes: **Full** (stick + smooth foot trail + joint angle arcs + speed `km/h`), **Simple** (clean stick + speed `km/h`), **Off**.
   - **Doubles:** Tracks both court players (`id=1`, `id=2`), or locks onto one chosen player with **Pick 1 player** (refuses to switch if a passerby walks in front).
   - **Singles:** Target-picker button is hidden automatically.
   - Video playback shows only player sticks, court lines, and speed (`km/h`)—no distracting shuttle overlay on video.
4. **Results & Exports (`views.py`, `movement.py`, `shuttle.py`)**
   - **Practice Score (`0–100`):** Shown when `pose_detection_percent >= 60%` and (if court marked) `tracked_percent >= 20%`.
   - **Movement:** Distance (`m` & court lengths), average speed (`km/h`), sustained peak & 95th-percentile speed (`km/h`), `6×12` court heatmap, and Near-net / Middle / Back + Left / Mid / Right percentages.
   - **Jump Height:** Jump count and peak jump height displayed in **feet (`ft`)**.
   - **Bat–Shuttle Hits:** **Total hits**, **Avg power (`0–100`)**, and **Peak power (`0–100`)**.
   - **Exports:** Tracked MP4 (`-stick-trail.mp4`), CSV summary (`report-csv`), and PDF report (`report-pdf`).
5. **Legal & Compliance**
   - [privacy.html](file:///d:/Shuttle-Sense-main/frontend/privacy.html), [terms.html](file:///d:/Shuttle-Sense-main/frontend/terms.html), [cookies.html](file:///d:/Shuttle-Sense-main/frontend/cookies.html), symmetric cookie banner ([consent.js](file:///d:/Shuttle-Sense-main/frontend/consent.js)), and font/icon licenses ([LICENSES.md](file:///d:/Shuttle-Sense-main/LICENSES.md)).
