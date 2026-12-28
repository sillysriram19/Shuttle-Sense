# Engineering, Accuracy & Scope Rules — Shuttle Sense

## Change & Verification Gate
```mermaid
flowchart LR
  Req["New Feature or Bug Fix"] --> Scope["Edit ONLY Essential Files"]
  Scope --> Isolate["Keep Core Metrics & Old Features Untouched"]
  Isolate --> Test["Run 39 Django + 11 Node Tests + JS Syntax"]
  Test --> Ship["Refresh Zip Archives & Restart Server"]
```

## Mandatory Rules
1. **Strict Minimal-Change Scope**
   - When adding a feature or fixing a bug, edit or create **only** the files strictly required for that change.
   - Never alter unrelated features, UI layouts, working endpoints, or existing comments/docstrings.
2. **Core Metric Determinism & Isolation**
   - Core pose detection (`480 px`), movement (`summarize_movement`), jump (`estimate_jumps`), and Practice Score (`compute_session_score`) must never change when peripheral features are added (`test_core_metrics_are_deterministic_and_isolated_from_shuttle_features`).
   - Unprocessed videos must never display fabricated sample scores, distances, or angles.
3. **Honest & Grounded Reporting**
   - Never invent uncalibrated physical measurements (e.g., 3D shuttle `km/h` without multi-camera/sensor geometry); report relative stroke power (`0–100`) instead.
   - Always surface `tracked_percent` alongside movement totals when ground tracking covers part of a clip.
4. **Strict Single-Player Lock Invariant**
   - In `target.mode == 'single'`, enforce position + `0.45–2.1×` torso-area matching (`_select_locked_pose`) and run sequential chunk processing (`workers=1`).
   - If a passerby crosses in front of the locked player, clear the frame detection rather than switching identities.
5. **Privacy, Zero Dark Patterns & Hygiene**
   - Do not collect unnecessary PII (no required phone, email, DOB, or street address).
   - Keep consent controls symmetric (equal button prominence on cookie banner; live-recording upload checkbox unchecked by default; explicit 13+ consent on registration).
   - Never allow users to pick or escalate roles (`player`, `coach`, `administrator`).
   - Never include `.env`, `deploy/production.env`, `db.sqlite3`, `media/`, `.venv/`, or `*.tmp` inside zip archives.
