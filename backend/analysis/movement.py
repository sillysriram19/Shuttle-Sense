"""Court-plane movement estimates, spike filtering, and zone coverage for calibrated footage."""
import math


def _filter_airborne_and_spikes(samples, airborne_intervals=None):
    """Mask airborne jump intervals, reject 1-2 frame outliers via local median, and smooth."""
    filtered = list(samples)
    if airborne_intervals:
        masked = []
        for t, x, y in filtered:
            if any(start - 0.12 <= t <= end + 0.12 for start, end in airborne_intervals):
                masked.append((t, float('nan'), float('nan')))
            else:
                masked.append((t, x, y))
        filtered = masked

    # Dominant-half guard: when 88%+ of valid frames stay on one half of the court,
    # reject brief (<2s) opponent-switch glitches that cross past the net.
    valid_y = [pt[2] for pt in filtered if math.isfinite(pt[2])]
    if len(valid_y) >= 20:
        near_ratio = sum(1 for y in valid_y if y <= 6.70) / len(valid_y)
        far_ratio = sum(1 for y in valid_y if y >= 6.70) / len(valid_y)
        if near_ratio >= 0.88 or far_ratio >= 0.88:
            near_dom = near_ratio >= 0.88
            half_checked = []
            run_cross = []
            for item in filtered:
                t, x, y = item
                crossed = math.isfinite(y) and ((y > 6.85) if near_dom else (y < 6.55))
                if crossed:
                    run_cross.append(item)
                else:
                    if run_cross:
                        if len(run_cross) >= 15 and (run_cross[-1][0] - run_cross[0][0]) >= 2.0:
                            half_checked.extend(run_cross)
                        else:
                            half_checked.extend((ct, float('nan'), float('nan')) for ct, _, _ in run_cross)
                        run_cross = []
                    half_checked.append(item)
            if run_cross:
                if len(run_cross) >= 15 and (run_cross[-1][0] - run_cross[0][0]) >= 2.0:
                    half_checked.extend(run_cross)
                else:
                    half_checked.extend((ct, float('nan'), float('nan')) for ct, _, _ in run_cross)
            filtered = half_checked

    if len(filtered) < 8:
        return filtered

    # 5-point sliding median guard: removes 1-2 frame opponent swaps & teleport glitches (>0.85 m off local median).
    median_clean = []
    n_f = len(filtered)
    for i, (t, x, y) in enumerate(filtered):
        if not all(math.isfinite(v) for v in (t, x, y)):
            median_clean.append((t, x, y))
            continue
        win = [
            (filtered[j][1], filtered[j][2])
            for j in range(max(0, i - 2), min(n_f, i + 3))
            if all(math.isfinite(v) for v in filtered[j]) and abs(filtered[j][0] - t) <= 0.65
        ]
        if len(win) >= 3:
            xs = sorted(p[0] for p in win)
            ys = sorted(p[1] for p in win)
            mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
            if math.hypot(x - mx, y - my) > 0.85:
                median_clean.append((t, float('nan'), float('nan')))
                continue
        median_clean.append((t, x, y))

    # Hampel single-frame spike check: reject remaining isolated glitches that jump > 0.70 m and snap back.
    despiked = [median_clean[0]]
    for i in range(1, n_f - 1):
        t, x, y = median_clean[i]
        pt, px, py = median_clean[i - 1]
        nt, nx, ny = median_clean[i + 1]
        if all(math.isfinite(v) for v in (t, x, y, pt, px, py, nt, nx, ny)):
            span_dt = nt - pt
            if 0 < span_dt <= 0.8:
                neighbor_gap = math.hypot(nx - px, ny - py)
                d_prev = math.hypot(x - px, y - py)
                d_next = math.hypot(nx - x, ny - y)
                if neighbor_gap <= 0.55 and d_prev > 0.70 and d_next > 0.70:
                    despiked.append((t, float('nan'), float('nan')))
                    continue
        despiked.append((t, x, y))
    despiked.append(median_clean[-1])

    # Exponential smoothing across continuous runs to damp residual landmark jitter.
    smoothed = []
    sx, sy, prev_t = None, None, None
    alpha = 0.55
    for t, x, y in despiked:
        if not all(math.isfinite(v) for v in (t, x, y)):
            sx, sy, prev_t = None, None, None
            smoothed.append((t, x, y))
            continue
        if sx is None or prev_t is None or (t - prev_t) > 0.35:
            sx, sy = x, y
        else:
            sx = alpha * x + (1.0 - alpha) * sx
            sy = alpha * y + (1.0 - alpha) * sy
        prev_t = t
        smoothed.append((t, sx, sy))
    return smoothed


def _compute_court_zones(samples, court):
    """Summarize real tracked court-zone distribution and 6x12 heatmap density."""
    if court not in ('singles', 'doubles'):
        return None, None
    width = 5.18 if court == 'singles' else 6.10
    length = 13.40
    cols, rows = 6, 12
    grid = [[0 for _ in range(cols)] for _ in range(rows)]
    front = mid = back = left = center = right = total = 0

    for t, x, y in samples:
        if not all(math.isfinite(v) for v in (t, x, y)):
            continue
        if not (-1.5 <= x <= width + 1.5 and -2.5 <= y <= length + 2.1):
            continue
        cx = max(0.0, min(width - 1e-6, x))
        cy = max(0.0, min(length - 1e-6, y))
        col = min(cols - 1, int(cx / width * cols))
        row = min(rows - 1, int(cy / length * rows))
        grid[row][col] += 1
        total += 1

        d_net = abs(cy - 6.70)
        if d_net <= 2.30:
            front += 1
        elif d_net <= 4.50:
            mid += 1
        else:
            back += 1

        if cx < width * 0.33:
            left += 1
        elif cx <= width * 0.67:
            center += 1
        else:
            right += 1

    if total < 3:
        return None, None
    if total >= 60:
        for r_i in range(rows):
            for c_i in range(cols):
                if 0 < grid[r_i][c_i] < 3:
                    grid[r_i][c_i] = 0
    zones = {
        'front_pct': round(front / total * 100.0, 1),
        'mid_pct': round(mid / total * 100.0, 1),
        'back_pct': round(back / total * 100.0, 1),
        'left_pct': round(left / total * 100.0, 1),
        'center_pct': round(center / total * 100.0, 1),
        'right_pct': round(right / total * 100.0, 1),
        'samples': total,
    }
    return zones, grid


def summarize_movement(samples, court=None, airborne_intervals=None, *, speed_windows=None, max_sample_gap=.6):
    cleaned = _filter_airborne_and_spikes(samples, airborne_intervals=airborne_intervals)
    distance, tracked_seconds, accepted, rejected = 0., 0., 0, 0
    interval_speeds = []
    sustained_speeds = []
    previous_speed = None
    previous_timestamp = None
    anchor = None
    for timestamp, x, y in cleaned:
        if not all(math.isfinite(v) for v in (timestamp, x, y)):
            rejected += 1
            anchor = None
            previous_speed = None
            previous_timestamp = None
            continue
        if previous_timestamp is not None and not 0 < timestamp - previous_timestamp <= max_sample_gap:
            anchor = None
            previous_speed = None
            rejected += 1
        previous_timestamp = timestamp
        if anchor is None:
            anchor = (timestamp, x, y)
            continue
        dt = timestamp - anchor[0]
        if dt <= 0 or dt > .6:
            anchor = (timestamp, x, y)
            rejected += 1
            previous_speed = None
            continue
        # Aggregate over a short window rather than differentiating noisy frames.
        if dt < .4 - 1e-9:
            continue
        delta = math.hypot(x - anchor[1], y - anchor[2])
        speed = delta / dt
        # Physically plausible badminton court burst <= 9.5 m/s (~34.2 km/h).
        if speed > 9.5:
            rejected += 1
            anchor = None
            previous_speed = None
            continue
        if delta < .14:
            delta, speed = 0., 0.
        distance += delta
        tracked_seconds += dt
        interval_speeds.append(speed)
        if speed_windows is not None:
            speed_windows.append((anchor[0], timestamp, speed * 3.6))
        if previous_speed is not None:
            sustained_speeds.append(min(previous_speed, speed))
        previous_speed = speed
        accepted += 1
        anchor = (timestamp, x, y)
    if not accepted:
        return {'available': False, 'reason': 'Insufficient continuous, visible ground-position samples.'}
    # Verify peak speed across consecutive windows and report active 95th-percentile sprint speed cleanly.
    sorted_speeds = sorted(interval_speeds)
    p95_speed = sorted_speeds[min(len(sorted_speeds) - 1, int(len(sorted_speeds) * 0.95))]
    peak = max(sustained_speeds, default=None)
    payload = {
        'available': True,
        'distance_m': round(distance, 2),
        'average_speed_mps': round(distance / tracked_seconds, 2),
        'peak_speed_mps': round(peak, 2) if peak is not None else None,
        'p95_speed_mps': round(p95_speed, 2),
        'average_speed_kmh': round(distance / tracked_seconds * 3.6, 2),
        'p95_speed_kmh': round(p95_speed * 3.6, 1),
        'tracked_seconds': round(tracked_seconds, 2),
        'accepted_intervals': accepted,
        'rejected_intervals': rejected,
        'reliability': 'Estimated, not accuracy-validated',
        'method': 'Multi-line court homography; heel-toe ground contact; jump-parallax masked; Hampel spike filter; 0.4s windows.',
    }
    zones, heatmap = _compute_court_zones(cleaned, court)
    if zones is not None:
        payload['zones'] = zones
        payload['heatmap'] = heatmap
        payload['court'] = court
    return payload
