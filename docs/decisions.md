# Architecture Decision Records (ADRs) — Shuttle Sense

## Processing Mode Decision Tree
```mermaid
flowchart TD
  Start["analyze_video()"] --> Lock{"Single-Player Locked?"}
  Lock -->|Yes| Seq["1 Sequential Worker (Exact Lock Continuity)"]
  Lock -->|No| Par["4 Parallel Workers (480px, 10-16 FPS)"]
  Seq --> Dur{"Clip <= 120s?"}
  Par --> Dur
  Dur -->|Yes| Full["pose_landmarker_full"]
  Dur -->|No| Lite["pose_landmarker_lite"]
```

## Decision Log
- **ADR-001 — Separate `frontend/` and `backend/` Directories:**
  - *Context:* Needed independent local execution and separate frontend/backend zip distribution.
  - *Decision:* Moved Django, MediaPipe models, SQLite/media, and deploy files into `backend/`, updating `FRONTEND_DIR` in `config/settings.py` while keeping `server.mjs` at root.
- **ADR-002 — `480 px` Inference Width + 4 Parallel Workers:**
  - *Context:* `320 px` dropped mid/back-court doubles player detection to `~44%`; 1-worker sequential processing took ~90s.
  - *Decision:* Use `480 px` width (`10–16 FPS`) across 4 parallel workers (and 1 worker only when `target.mode == 'single'`), achieving `98.7%` pose detection in `~34 s` on a `5:15` match.
- **ADR-003 — `phaseCorrelate` + `0.25 px` Sub-Pixel Court Alignment:**
  - *Context:* Per-frame morphology search was slow and net tapes / adjacent courts caused false corner snaps.
  - *Decision:* Combine `0.25 px` TopHat homography refinement + `skew_penalty` + half-court sideline bounds with fast `phaseCorrelate` top-band shift tracking.
- **ADR-004 — Clean Video Overlay (No Blue Shuttle Trail on Video):**
  - *Context:* Single-camera motion/glare near nets or distant jerseys caused distracting shuttle dots on video playback.
  - *Decision:* Keep shuttle/stroke calculation (`Total hits`, `Avg power`, `Peak power`) in Results while rendering only player sticks, court lines, and speed (`km/h`) on video.
- **ADR-005 — Minimal Profile Data & Symmetric Consent:**
  - *Context:* Required phone, DOB, and address fields created friction and unnecessary PII storage; asymmetric consent buttons are a dark pattern.
  - *Decision:* Remove forced personal fields, require `13+ / guardian` confirmation on registration, and give cookie consent buttons equal visual weight.
