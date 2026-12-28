import math


class ShuttleTracker:
    """Detect and track a fast-moving shuttlecock using frame-to-frame motion, brightness/color, and trajectory continuity."""

    def __init__(self):
        self.prev_gray = None
        self.prev_t = None
        self.last_pos = None  # (nx, ny)
        self.velocity = (0.0, 0.0)
        self.missed = 0

    def reset(self):
        self.prev_gray = None
        self.prev_t = None
        self.last_pos = None
        self.velocity = (0.0, 0.0)
        self.missed = 0

    def update(self, bgr_frame, t_sec=0.0, player_boxes=None):
        """Return normalized [x, y, confidence] for the tracked shuttlecock, or None."""
        import cv2
        import numpy as np

        if bgr_frame is None or bgr_frame.size == 0:
            return None
        h_orig, w_orig = bgr_frame.shape[:2]
        scale = min(1.0, 480.0 / max(1, w_orig))
        rw = max(1, int(round(w_orig * scale)))
        rh = max(1, int(round(h_orig * scale)))
        small = cv2.resize(bgr_frame, (rw, rh), interpolation=cv2.INTER_AREA) if scale < 1.0 else bgr_frame
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        if self.prev_gray is None or self.prev_gray.shape != gray.shape:
            self.prev_gray = gray
            self.prev_v = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[:, :, 2]
            self.prev_t = t_sec
            return None

        dt = max(1e-3, abs(float(t_sec) - float(self.prev_t or 0.0)))
        if dt > 0.65:
            self.prev_gray = gray
            self.prev_v = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[:, :, 2]
            self.prev_t = t_sec
            self.last_pos = None
            self.velocity = (0.0, 0.0)
            self.missed = 0
            return None

        diff = cv2.absdiff(gray, self.prev_gray)
        prev_v_ch = getattr(self, 'prev_v', self.prev_gray)
        self.prev_gray = gray
        self.prev_t = t_sec

        # Shuttlecocks are tiny, high-contrast bright white or neon yellow-green objects in real motion.
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        v_ch = hsv[:, :, 2]
        self.prev_v = v_ch
        bright_white = cv2.inRange(hsv, (0, 0, 205), (180, 72, 255))
        neon_shuttle = cv2.inRange(hsv, (20, 75, 150), (56, 255, 255))
        shuttle_color = cv2.bitwise_or(bright_white, neon_shuttle)
        motion_u8 = ((diff >= 24).astype(np.uint8)) * 255
        mask_u8 = cv2.bitwise_and(motion_u8, shuttle_color)
        mask_u8 = cv2.dilate(mask_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)

        # Suppress static/non-shuttle regions inside detected player torsos.
        if player_boxes:
            for x0, y0, x1, y1 in player_boxes:
                ix0 = max(0, int(round(x0 * rw)))
                iy0 = max(0, int(round(y0 * rh)))
                ix1 = min(rw, int(round(x1 * rw)))
                iy1 = min(rh, int(round(y1 * rh)))
                if ix1 > ix0 and iy1 > iy0:
                    mask_u8[iy0:iy1, ix0:ix1] = 0

        num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(mask_u8, connectivity=8)
        if num_labels <= 1:
            self._on_miss()
            return None

        min_area = 4
        max_area = max(62, int(round(rw * rh * 0.00048)))
        pred_x = pred_y = None
        if self.last_pos is not None and self.missed <= 3:
            pred_x = self.last_pos[0] + self.velocity[0] * dt
            pred_y = self.last_pos[1] + self.velocity[1] * dt

        best = None
        best_score = -1e9
        for lbl in range(1, num_labels):
            x, y, bw, bh, area = stats[lbl]
            if area < min_area or area > max_area:
                continue
            aspect = max(bw, bh) / max(1, min(bw, bh))
            solidity = float(area) / max(1, bw * bh)
            if aspect > 3.2 or solidity < 0.40:
                continue
            cx_px, cy_px = centroids[lbl]
            nx = float(cx_px) / rw
            ny = float(cy_px) / rh
            # Ignore ceiling/roof glare (top 10%) and side-court posts/edge noise.
            if ny < 0.10 or ny > 0.90 or nx < 0.08 or nx > 0.92:
                continue

            roi_v = float(np.mean(v_ch[y:y + bh, x:x + bw]))
            prev_roi_v = float(np.mean(prev_v_ch[y:y + bh, x:x + bw]))
            # Reject stationary bright net tapes/posts that merely jitter by 1px.
            if roi_v - prev_roi_v < 24.0:
                continue
            # Center-surround check: real shuttlecock pops against its local background ring.
            sx0, sy0 = max(0, x - 5), max(0, y - 5)
            sx1, sy1 = min(rw, x + bw + 5), min(rh, y + bh + 5)
            ring_v = float(np.median(v_ch[sy0:sy1, sx0:sx1]))
            contrast = roi_v - ring_v
            if contrast < 20.0:
                continue

            roi_d = float(np.mean(diff[y:y + bh, x:x + bw]))
            score = roi_v * 0.30 + roi_d * 0.55 + contrast * 0.65 - abs(area - 16) * 0.35

            if pred_x is not None:
                dist = math.hypot(nx - pred_x, ny - pred_y)
                max_jump = min(0.45, 0.16 + self.missed * 0.08 + dt * 1.4)
                if dist > max_jump:
                    continue
                score += max(0.0, (0.28 - dist) * 260.0)
            elif self.last_pos is not None:
                dist = math.hypot(nx - self.last_pos[0], ny - self.last_pos[1])
                if dist > 0.42:
                    continue
                score += max(0.0, (0.35 - dist) * 120.0)

            if score > best_score:
                best_score = score
                best = (nx, ny, roi_v, roi_d)

        if best is None:
            self._on_miss()
            return None

        nx, ny, roi_v, roi_d = best
        if self.last_pos is not None and dt > 0:
            vx = (nx - self.last_pos[0]) / dt
            vy = (ny - self.last_pos[1]) / dt
            self.velocity = (
                max(-2.5, min(2.5, self.velocity[0] * 0.35 + vx * 0.65)),
                max(-2.5, min(2.5, self.velocity[1] * 0.35 + vy * 0.65)),
            )
        self.last_pos = (nx, ny)
        self.missed = 0
        conf = round(min(0.99, max(0.35, (roi_v / 255.0) * 0.55 + (roi_d / 90.0) * 0.45)), 2)
        return [round(nx, 4), round(ny, 4), conf]

    def _on_miss(self):
        self.missed += 1
        if self.missed > 4:
            self.last_pos = None
            self.velocity = (0.0, 0.0)


def _hand_points(entry):
    """Collect visible wrist/hand normalized points from primary or multi-player keypoints."""
    pts = []
    sources = entry.get('players') or [entry]
    for src in sources:
        kp = (src or {}).get('kp') or {}
        for jid in ('15', '16', '19', '20'):
            v = kp.get(jid)
            if v and len(v) >= 3 and v[2] >= 0.15:
                pts.append((float(v[0]), float(v[1])))
    return pts


def _torso_scale(entry):
    """Estimate apparent torso height in normalized coordinates for perspective power normalization."""
    sources = entry.get('players') or [entry]
    best_h = 0.0
    for src in sources:
        kp = (src or {}).get('kp') or {}
        l_sh, r_sh, l_hp, r_hp = kp.get('11'), kp.get('12'), kp.get('23'), kp.get('24')
        if l_sh and r_sh and l_hp and r_hp and min(l_sh[2], r_sh[2], l_hp[2], r_hp[2]) >= 0.15:
            sh_y = (l_sh[1] + r_sh[1]) * 0.5
            hp_y = (l_hp[1] + r_hp[1]) * 0.5
            best_h = max(best_h, abs(hp_y - sh_y))
    return max(0.08, min(0.38, best_h)) if best_h > 0.04 else 0.18


def detect_shuttle_strokes(track_samples):
    """Detect racket-to-shuttle contact moments and estimate perspective-normalized stroke power (0-100)."""
    if not track_samples or len(track_samples) < 3:
        return {'available': False, 'reason': 'Not enough tracked frames to detect strokes.'}

    events = []
    last_hit_t = -999.0
    n = len(track_samples)
    for i in range(1, n - 1):
        prev_s = track_samples[i - 1]
        cur_s = track_samples[i]
        nxt_s = track_samples[i + 1]
        sh0, sh1, sh2 = prev_s.get('shuttle'), cur_s.get('shuttle'), nxt_s.get('shuttle')
        if not (sh0 and sh1 and sh2) or sh1[2] < 0.50:
            continue
        dt_in = cur_s['t'] - prev_s['t']
        dt_out = nxt_s['t'] - cur_s['t']
        if dt_in <= 0.01 or dt_out <= 0.01 or dt_in > 0.35 or dt_out > 0.35:
            continue
        if cur_s['t'] - last_hit_t < 0.55:
            continue

        vx_in, vy_in = (sh1[0] - sh0[0]) / dt_in, (sh1[1] - sh0[1]) / dt_in
        vx_out, vy_out = (sh2[0] - sh1[0]) / dt_out, (sh2[1] - sh1[1]) / dt_out
        spd_in = math.hypot(vx_in, vy_in)
        spd_out = math.hypot(vx_out, vy_out)
        if spd_out < 0.28:
            continue

        # A real racket impact either deflects/reverses flight (>= ~60 deg) or launches a near-stationary serve/drop.
        cos_ang = ((vx_in * vx_out) + (vy_in * vy_out)) / max(1e-6, spd_in * spd_out)
        direction_change = spd_in >= 0.10 and cos_ang <= 0.45
        serve_or_drop_launch = spd_in < 0.12 and spd_out >= 0.38
        if not (direction_change or serve_or_drop_launch):
            continue

        h_prev = _hand_points(prev_s)
        h_cur = _hand_points(cur_s)
        h_nxt = _hand_points(nxt_s)
        if not h_cur:
            continue
        d_cur = min(math.hypot(sh1[0] - hx, sh1[1] - hy) for hx, hy in h_cur)
        d_prev = min((math.hypot(sh0[0] - hx, sh0[1] - hy) for hx, hy in h_prev), default=9.0)
        d_nxt = min((math.hypot(sh2[0] - hx, sh2[1] - hy) for hx, hy in h_nxt), default=9.0)
        if min(d_cur, d_prev, d_nxt) > 0.14:
            continue

        # Sub-frame contact timing refined toward the closest hand-shuttle approach.
        hit_t = float(cur_s['t'])
        if d_prev + 0.02 < d_cur and d_prev <= d_nxt:
            hit_t -= dt_in * 0.35
        elif d_nxt + 0.02 < d_cur and d_nxt < d_prev:
            hit_t += dt_out * 0.35

        # Estimate wrist swing speed around impact and normalize by player torso scale.
        wrist_spd = 0.0
        for jid in ('15', '16'):
            w0 = (prev_s.get('kp') or {}).get(jid)
            w1 = (cur_s.get('kp') or {}).get(jid)
            if w0 and w1 and w0[2] >= 0.15 and w1[2] >= 0.15:
                wrist_spd = max(wrist_spd, math.hypot(w1[0] - w0[0], w1[1] - w0[1]) / dt_in)

        persp_scale = max(0.65, min(1.65, 0.18 / _torso_scale(cur_s)))
        raw_power = min(100.0, (spd_out * 40.0 + wrist_spd * 18.0) * persp_scale)
        power = int(round(max(12.0, raw_power)))
        label = 'Strong smash/clear' if power >= 72 else ('Medium drive/lift' if power >= 40 else 'Soft net/drop')
        events.append({
            't': round(hit_t, 2),
            'power': power,
            'label': label,
            'x': round(float(sh1[0]), 4),
            'y': round(float(sh1[1]), 4),
        })
        last_hit_t = hit_t

    if not events:
        return {'available': False, 'reason': 'No clear racket-shuttle hits detected in this clip.'}

    powers = [e['power'] for e in events]
    return {
        'available': True,
        'count': len(events),
        'peak_power': max(powers),
        'avg_power': round(sum(powers) / len(powers), 1),
        'events': events[:120],
    }
