"""Court-plane movement estimates for fixed-camera, single-player footage."""
import math

def summarize_movement(samples):
    distance, tracked_seconds, peak, accepted, rejected = 0., 0., 0., 0, 0
    anchor = None
    for timestamp, x, y in samples:
        if not all(math.isfinite(v) for v in (timestamp, x, y)):
            rejected += 1
            anchor = None
            continue
        if anchor is None:
            anchor = (timestamp, x, y)
            continue
        dt = timestamp-anchor[0]
        if dt <= 0 or dt > .6:
            anchor = (timestamp,x,y)
            rejected += 1
            continue
        # Aggregate over a short window rather than differentiating noisy frames.
        if dt < .4:
            continue
        delta = math.hypot(x-anchor[1], y-anchor[2])
        speed = delta/dt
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
        anchor = (timestamp,x,y)
    if not accepted:
        return {'available':False, 'reason':'Insufficient continuous, visible ground-position samples.'}
    return {'available':True, 'distance_m':round(distance,2), 'average_speed_mps':round(distance/tracked_seconds,2), 'peak_speed_mps':round(peak,2), 'average_speed_kmh':round(distance/tracked_seconds*3.6,2), 'tracked_seconds':round(tracked_seconds,2), 'accepted_intervals':accepted, 'rejected_intervals':rejected, 'reliability':'Estimated, not accuracy-validated', 'method':'Court homography; midpoint of visible feet; 0.4 second windows; 10 cm noise threshold; gaps and speeds above 12 m/s rejected.'}
