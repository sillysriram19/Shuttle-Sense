# Design, Theme & Accessibility — Shuttle Sense

## 1. Color System & WCAG AA Contrast (`frontend/styles.css`, `frontend/theme.css`)
```mermaid
flowchart LR
  Toggle["theme.js ([data-theme])"] --> Light["Light: #fff8e9 bg · #fffdf6 surface · #34202d ink · #674b5b muted · #9b3250 accent"]
  Toggle --> Dark["Dark: #241821 bg · #32222e surface · #fff8e9 ink · #d7b9c6 muted · #ff9a9e accent"]
  Light --> RatioL["Verified 5.88:1 to 14.28:1 (WCAG AA/AAA)"]
  Dark --> RatioD["Verified 6.24:1 to 16.17:1 (WCAG AA/AAA)"]
```

| Token | Light Mode | Dark Mode | Purpose |
|---|---|---|---|
| `--bg` | `#fff8e9` | `#241821` | Page & workspace background |
| `--surface` | `#fffdf6` | `#32222e` | Cards, dialogs, header, sidebar |
| `--soft` | `#f9e6e1` | `#452b3b` | Highlight panels, badges, active nav |
| `--ink` | `#34202d` | `#fff8e9` | Primary headings and body text |
| `--muted` | `#674b5b` | `#d7b9c6` | Secondary labels, eyebrows, captions |
| `--accent-ink` | `#9b3250` | `#ff9a9e` | Active icons, scores, focus rings |
| `--rally-pink` | `#fe6d73` | `#fe6d73` | Primary CTA buttons (`#321522` ink = `6.04:1`) |

## 2. Typography & Assets (`LICENSES.md`)
- **UI Fonts:** `DM Sans` (body/controls) and `Manrope` (headings), licensed under **SIL Open Font License 1.1 (OFL-1.1)** via Google Fonts, with `Arial` / `Georgia` fallbacks.
- **Visual Assets:** Original Shuttle Sense icons (`frontend/icons/*`) and inline `<svg>` court diagrams; zero external stock photos or third-party ad/analytics scripts.

## 3. Keyboard Navigation & Screen Reader Support
- **Skip Link (`.skip-link`):** First focusable element on the page; jumps focus to `#home` (landing), `#entry-form input` (signed out), or `#content` (workspace).
- **Focus Indicators:** `3px solid var(--accent-ink)` `:focus-visible` outlines on buttons, links, `<input>`, `<select>`, `<summary>`, and calibration `[tabindex="0"]` canvases.
- **Navigation Shortcuts (`app.js`):**
  - Sidebar menu: `ArrowUp`, `ArrowDown`, `Home`, `End`
  - Direct workspace tabs: `Alt+1` (Home), `Alt+2` (My videos), `Alt+3` (Reminders), `Alt+4` (Live), `Alt+5` (Downloads)
  - Calibration canvas: `Arrow` keys to nudge corners, `Enter` to confirm
- **Media Labels:** Every `<svg>`, `<canvas>`, and `<video>` includes descriptive `role="img"` and `aria-label` attributes.

## 4. Simple UX & Ethical UI Conventions
- Plain-language labels (*Home*, *My videos*, *Reminders*, *Live*, *Downloads*, *Mark court*, *Check video*).
- Stick overlays on video show **speed (`km/h`) only** (with clean bones, joint arcs, and foot trails).
- Jump height displays in **feet (`ft`)**; hit stats display **Total hits · Avg power · Peak power** only.
- Symmetric cookie banner (`Essential only` and `Accept preferences` with equal `.outline` weight), unchecked live-save opt-in, and accessible legal footers on all views.
