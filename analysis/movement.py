"""Court-plane movement estimates, spike filtering, and zone coverage for calibrated footage."""
import math


def _filter_airborne_and_spikes(samples, airborne_intervals=None):
    """Mask airborne jump intervals and reject isolated single-frame pose spikes."""
    filtered = list(samples)
    if airborne_intervals:
        masked = []
        for t, x, y in filtered:
            if any(start - 0.05 <= t <= end + 0.05 for start, end in airborne_intervals):
                masked.append((t, float('nan'), float('nan')))
            else:
                masked.append((t, x, y))
        filtered = masked

    if len(filtered) < 8:
        return filtered

    # Hampel single-frame spike check: reject isolated glitches that jump > 0.9 m and snap back.
    despiked = [filtered[0]]
    for i in range(1, len(filtered) - 1):
        t, x, y = filtered[i]
        pt, px, py = filtered[i - 1]
        nt, nx, ny = filtered[i + 1]
        if all(math.isfinite(v) for v in (t, x, y, pt, px, py, nt, nx, ny)):
            span_dt = nt - pt
            if 0 < span_dt <= 0.8:
                neighbor_gap = math.hypot(nx - px, ny - py)
                d_prev = math.hypot(x - px, y - py)
                d_next = math.hypot(nx - x, ny - y)
                if neighbor_gap <= 0.55 and d_prev > 0.9 and d_next > 0.9:
                    despiked.append((t, float('nan'), float('nan')))
                    continue
        despiked.append((t, x, y))
    despiked.append(filtered[-1])

    # Light exponential smoothing across continuous runs to damp MediaPipe landmark jitter.
    smoothed = []
    sx, sy, prev_t = None, None, None
    alpha = 0.65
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


def _compute_court_zones(samples, court, duration_seconds=None):
    """Integrate dwell time along short, plausible ground-position intervals.

    Missing detections and off-court positions receive no time. Linear segments
    are split at every grid and zone boundary instead of counting frames.
    """
    if court not in ('singles', 'doubles'):
        return None, None
    width, length = (5.18 if court == 'singles' else 6.10), 13.40
    cols, rows = 6, 12
    grid = [[0.0 for _ in range(cols)] for _ in range(rows)]
    totals = dict(front=0., mid=0., back=0., left=0., center=0., right=0.)
    valid_seconds, accepted = 0., 0
    x_edges = sorted(set([width*i/cols for i in range(1, cols)] + [width/3, 2*width/3]))
    y_edges = sorted(set([length*i/rows for i in range(1, rows)] + [2.2, 4.4, 9.0, 11.2]))
    def valid(p):
        return all(math.isfinite(v) for v in p) and 0 <= p[1] <= width and 0 <= p[2] <= length
    for start, end in zip(samples, samples[1:]):
        if not valid(start) or not valid(end):
            continue
        dt = end[0] - start[0]
        if not 0 < dt <= .6 or math.hypot(end[1]-start[1], end[2]-start[2])/dt > 12:
            continue
        cuts = {0., 1.}
        for axis, edges in ((1, x_edges), (2, y_edges)):
            delta = end[axis] - start[axis]
            if abs(delta) > 1e-12:
                cuts.update((edge-start[axis])/delta for edge in edges if 0 < (edge-start[axis])/delta < 1)
        cuts = sorted(cuts)
        for lo, hi in zip(cuts, cuts[1:]):
            fraction = (lo+hi)/2
            x = start[1]+(end[1]-start[1])*fraction
            y = start[2]+(end[2]-start[2])*fraction
            seconds = dt*(hi-lo)
            col, row = min(cols-1, int(x/width*cols)), min(rows-1, int(y/length*rows))
            grid[row][col] += seconds
            d_net = abs(y-6.70)
            totals['front' if d_net <= 2.30 else 'mid' if d_net <= 4.50 else 'back'] += seconds
            totals['left' if x < width/3 else 'center' if x < 2*width/3 else 'right'] += seconds
        valid_seconds += dt
        accepted += 1
    if valid_seconds < .4 or accepted < 2:
        return None, None
    times = [p[0] for p in samples if math.isfinite(p[0])]
    observed = max(times)-min(times) if times else 0
    duration = duration_seconds if duration_seconds is not None and math.isfinite(duration_seconds) and duration_seconds > 0 else observed
    zones = {key+'_pct': round(value/valid_seconds*100, 1) for key, value in totals.items()}
    zones.update({
        'method': 'time_weighted_v2', 'heatmap_unit': 'seconds',
        'valid_seconds': round(valid_seconds, 2),
        'coverage_percent': round(min(100., valid_seconds/duration*100), 1) if duration else 0,
        'accepted_intervals': accepted,
        'samples': sum(valid(p) for p in samples),
    })
    return zones, [[round(value, 6) for value in row] for row in grid]


def estimate_velocity(samples, min_duration=.8):
    """Robust velocity over a sustained window, not the sum of jittery steps."""
    from statistics import median
    if len(samples) < 5 or samples[-1][0]-samples[0][0] < min_duration:
        return None
    if any(not all(math.isfinite(v) for v in p) for p in samples):
        return None
    if any(not 0 < b[0]-a[0] <= .35 for a, b in zip(samples, samples[1:])):
        return None
    slopes = [( (b[1]-a[1])/(b[0]-a[0]), (b[2]-a[2])/(b[0]-a[0]))
              for i, a in enumerate(samples) for b in samples[i+1:] if b[0]-a[0] >= .25]
    if not slopes:
        return None
    vx, vy = median(p[0] for p in slopes), median(p[1] for p in slopes)
    x0 = median(x-vx*t for t, x, y in samples)
    y0 = median(y-vy*t for t, x, y in samples)
    errors = sorted(math.hypot(x-(x0+vx*t), y-(y0+vy*t)) for t, x, y in samples)
    # A noisy/nonlinear trajectory cannot support a precise speed tag.
    if errors[min(len(errors)-1, int(.9*len(errors)))] > .25:
        return None
    speed = math.hypot(vx, vy)
    return None if speed > 12 else 0. if speed < .15 else speed


def speed_series(samples, court=None, airborne_intervals=None):
    width = 5.18 if court == 'singles' else 6.10
    bounded = [(t, x, y) if all(math.isfinite(v) for v in (t, x, y)) and
               (court is None or 0 <= x <= width and 0 <= y <= 13.4)
               else (t, float('nan'), float('nan')) for t, x, y in samples]
    cleaned = _filter_airborne_and_spikes(bounded, airborne_intervals)
    window, output = [], []
    for sample in cleaned:
        t, x, y = sample
        if not all(math.isfinite(v) for v in sample):
            window=[];output.append((t, None));continue
        if window and (t <= window[-1][0] or t-window[-1][0] > .35):
            window=[]
        window.append(sample)
        while window and t-window[0][0] > 1.000001:
            window.pop(0)
        output.append((t, estimate_velocity(window)))
    return output


def summarize_movement(samples, court=None, airborne_intervals=None, duration_seconds=None):
    # Never smooth off-court points back into the court or clamp them to edges.
    if court in ('singles', 'doubles'):
        width = 5.18 if court == 'singles' else 6.10
        samples = [(t, x, y) if 0 <= x <= width and 0 <= y <= 13.4 else (t, float('nan'), float('nan')) for t, x, y in samples]
    cleaned = _filter_airborne_and_spikes(samples, airborne_intervals=airborne_intervals)
    distance, tracked_seconds, peak, accepted, rejected = 0., 0., 0., 0, 0
    anchor = None
    for timestamp, x, y in cleaned:
        if not all(math.isfinite(v) for v in (timestamp, x, y)):
            rejected += 1
            anchor = None
            continue
        if anchor is None:
            anchor = (timestamp, x, y)
            continue
        dt = timestamp - anchor[0]
        if dt <= 0 or dt > .6:
            anchor = (timestamp, x, y)
            rejected += 1
            continue
        # Aggregate over a short window rather than differentiating noisy frames.
        if dt < .4:
            continue
        delta = math.hypot(x - anchor[1], y - anchor[2])
        speed = delta / dt
        if speed > 12:
            rejected += 1
            anchor = None
            continue
        if delta < .10:
            delta, speed = 0., 0.
        distance += delta
        tracked_seconds += dt
        peak = max(peak, speed)
        accepted += 1
        anchor = (timestamp, x, y)
    if not accepted:
        return {'available': False, 'reason': 'Insufficient continuous, visible ground-position samples.'}
    speeds = [v for _, v in speed_series(samples, court, airborne_intervals) if v is not None]
    payload = {
        'available': True,
        'distance_m': round(distance, 2),
        'average_speed_mps': round(distance / tracked_seconds, 2),
        'peak_speed_mps': round(max(speeds), 2) if speeds else None,
        'peak_speed_method': 'Fastest robust velocity across a continuous 0.8-1.0 second window',
        'speed_windows': len(speeds),
        'average_speed_kmh': round(distance / tracked_seconds * 3.6, 2),
        'tracked_seconds': round(tracked_seconds, 2),
        'accepted_intervals': accepted,
        'rejected_intervals': rejected,
        'reliability': 'Estimated, not accuracy-validated',
        'method': 'Court homography; visible foot projection; jump masking; spike rejection; distance over 0.4s intervals; robust sustained-window top speed.',
    }
    zones, heatmap = _compute_court_zones(cleaned, court, duration_seconds)
    if zones is not None:
        payload['zones'] = zones
        payload['heatmap'] = heatmap
        payload['court'] = court
    return payload
