"""Backend pose estimates without court calibration."""
import atexit
from bisect import bisect_left, bisect_right
from functools import lru_cache
import concurrent.futures
import math
import os
import threading
from pathlib import Path
from django.conf import settings

def model_path():
    return Path(settings.BASE_DIR) / 'models' / 'pose_landmarker_lite.task'

def available():
    import importlib.util
    return model_path().is_file() and importlib.util.find_spec('mediapipe') is not None

def angle(a, b, c):
    u = [a.x-b.x, a.y-b.y, a.z-b.z]
    v = [c.x-b.x, c.y-b.y, c.z-b.z]
    if not all(math.isfinite(x) for x in u+v):
        return None
    norm = math.sqrt(sum(x*x for x in u)*sum(x*x for x in v))
    return math.degrees(math.acos(max(-1, min(1, sum(x*y for x,y in zip(u,v))/norm)))) if norm > 1e-9 else None


def summarize_angles(values):
    """Retain extrema for inspection and percentiles for noise-resistant scoring."""
    from statistics import median
    result = {}
    for key, observations in values.items():
        clean = sorted(v for v in observations if math.isfinite(v) and 0 <= v <= 180)
        if not clean:
            continue
        def percentile(q):
            index = (len(clean)-1)*q
            lo, hi = math.floor(index), math.ceil(index)
            return clean[lo]+(clean[hi]-clean[lo])*(index-lo)
        result[key] = {
            'mean_degrees': round(sum(clean)/len(clean), 1),
            'median_degrees': round(median(clean), 1),
            'min_degrees': round(clean[0], 1), 'max_degrees': round(clean[-1], 1),
            'p05_degrees': round(percentile(.05), 1), 'p95_degrees': round(percentile(.95), 1),
            'samples': len(clean),
        }
    return result


def compute_session_score(results):
    """Compute an estimated 0-100 session score from pose clarity, joint range, and movement."""
    if not isinstance(results, dict) or not results.get('pose_frames'):
        return None
    pct = float(results.get('pose_detection_percent') or 0)
    clarity_pts = max(0.0, min(35.0, (pct / 100.0) * 35.0))

    angles = results.get('joint_angles') or {}
    knee_mins = [angles[k].get('p05_degrees', angles[k]['min_degrees']) for k in ('left_knee', 'right_knee') if k in angles and 'min_degrees' in angles[k]]
    if knee_mins:
        best_knee = min(knee_mins)
        knee_pts = max(5.0, min(25.0, (165.0 - best_knee) / (165.0 - 95.0) * 20.0 + 5.0))
    else:
        knee_pts = 0.0

    elbow_ranges = [
        angles[k].get('p95_degrees', angles[k]['max_degrees']) - angles[k].get('p05_degrees', angles[k]['min_degrees'])
        for k in ('left_elbow', 'right_elbow')
        if k in angles and 'min_degrees' in angles[k] and 'max_degrees' in angles[k]
    ]
    if elbow_ranges:
        best_range = max(elbow_ranges)
        elbow_pts = max(3.0, min(15.0, (best_range / 95.0) * 15.0))
    else:
        elbow_pts = 0.0

    movement = results.get('movement') or {}
    if movement.get('available'):
        avg_speed = float(movement.get('average_speed_mps') or 0)
        dist = float(movement.get('distance_m') or 0)
        move_pts = min(15.0, (avg_speed / 2.2) * 15.0) + min(10.0, (dist / 150.0) * 10.0)
        total = clarity_pts + knee_pts + elbow_pts + move_pts
    else:
        total = (clarity_pts + knee_pts + elbow_pts) / 75.0 * 100.0
    return int(max(1, min(100, round(total))))


def _jump_events(vertical_samples, player_height_cm=None):
    """Detect jump intervals and peak vertical heights from hip lift above local standing baseline."""
    if len(vertical_samples) < 4:
        return [], []
    vertical_samples = sorted(s for s in vertical_samples if all(math.isfinite(v) for v in s))
    times = [s[0] for s in vertical_samples]
    previous_ts = None
    height_m = float(player_height_cm) / 100.0 if player_height_cm else 1.70
    peaks_m = []
    intervals = []
    in_jump = False
    current_peak = 0.0
    jump_start = 0.0
    for ts, hip_y, foot_y, span_y in vertical_samples:
        if previous_ts is not None and ts-previous_ts > .6:
            in_jump, current_peak = False, 0.
        previous_ts = ts
        window = vertical_samples[bisect_left(times, ts-1.5):bisect_right(times, ts+1.5)]
        if len(window) < 3:
            continue
        hips = sorted(s[1] for s in window)
        feet = sorted(s[2] for s in window)
        spans = sorted(s[3] for s in window if s[3] > 0.05)
        if not spans:
            continue
        # 80th percentile approximates standing level in the local court-depth window.
        standing_hip = hips[min(len(hips) - 1, int(len(hips) * 0.8))]
        standing_foot = feet[min(len(feet) - 1, int(len(feet) * 0.8))]
        local_span = spans[len(spans) // 2]
        meters_per_y = (height_m * 0.78) / local_span
        hip_lift_m = (standing_hip - hip_y) * meters_per_y
        foot_lift_m = (standing_foot - foot_y) * meters_per_y
        if 0.12 <= hip_lift_m <= 1.15 and foot_lift_m >= 0.08:
            if not in_jump:
                in_jump = True
                jump_start = ts
                current_peak = hip_lift_m
            else:
                current_peak = max(current_peak, hip_lift_m)
        elif in_jump:
            if 0.12 <= (ts - jump_start) <= 1.0:
                peaks_m.append(current_peak)
                intervals.append((jump_start, ts))
            in_jump = False
            current_peak = 0.0
    if in_jump and 0.12 <= (vertical_samples[-1][0] - jump_start) <= 1.0:
        peaks_m.append(current_peak)
        intervals.append((jump_start, vertical_samples[-1][0]))
    return peaks_m, intervals


def estimate_jumps(vertical_samples, player_height_cm=None):
    """Estimate peak jump height from hip lift relative to local standing baseline and body scale."""
    if len(vertical_samples) < 4:
        return {'available': False, 'reason': 'Not enough full-body frames to detect jumps.'}
    if not player_height_cm or not math.isfinite(float(player_height_cm)) or not 80 <= float(player_height_cm) <= 250:
        return {'available': False, 'reason': 'Add your measured height (80-250 cm) to your profile for a scaled jump estimate.'}
    source = 'profile height'
    peaks_m, _ = _jump_events(vertical_samples, player_height_cm=player_height_cm)
    if not peaks_m:
        return {'available': False, 'jumps_detected': 0, 'reason': 'No clear jump detected in this video.'}
    peak_m = max(peaks_m)
    return {
        'available': True,
        'peak_jump_in': round(peak_m * 39.3700787, 1),
        'peak_jump_cm': round(peak_m * 100.0, 1),
        'jumps_detected': len(peaks_m),
        'height_source': source,
        'note': 'Estimated from body rise above standing height; camera angle and crouching can affect accuracy.',
    }


def _pose_bounds(landmarks):
    visible = [lm for lm in landmarks if lm.visibility >= .5 and math.isfinite(lm.x) and math.isfinite(lm.y)]
    if not visible:
        return .5, .5, 0.
    xs = [lm.x for lm in visible]
    ys = [lm.y for lm in visible]
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    if all(landmarks[i].visibility >= .5 for i in (23, 24)):
        cx = (landmarks[23].x+landmarks[24].x)/2
        cy = (landmarks[23].y+landmarks[24].y)/2
    area = max(0.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))
    return cx, cy, area


def _project_foot(landmarks, metadata, transform, court):
    import cv2
    import numpy as np
    if transform is None:
        return None
    left_ok = all(landmarks[i].visibility >= .55 for i in (27, 29, 31))
    right_ok = all(landmarks[i].visibility >= .55 for i in (28, 30, 32))
    if left_ok and right_ok:
        x = (landmarks[29].x + landmarks[30].x + landmarks[31].x + landmarks[32].x) / 4 * metadata['width']
        y = (landmarks[29].y + landmarks[30].y + landmarks[31].y + landmarks[32].y) / 4 * metadata['height']
    elif left_ok and landmarks[29].visibility >= .65 and landmarks[31].visibility >= .65:
        x = (landmarks[29].x + landmarks[31].x) / 2 * metadata['width']
        y = (landmarks[29].y + landmarks[31].y) / 2 * metadata['height']
    elif right_ok and landmarks[30].visibility >= .65 and landmarks[32].visibility >= .65:
        x = (landmarks[30].x + landmarks[32].x) / 2 * metadata['width']
        y = (landmarks[30].y + landmarks[32].y) / 2 * metadata['height']
    elif landmarks[27].visibility >= .4 and landmarks[28].visibility >= .4:
        x = (landmarks[27].x + landmarks[28].x) / 2 * metadata['width']
        y = (landmarks[27].y + landmarks[28].y) / 2 * metadata['height']
    else:
        return None
    point = cv2.perspectiveTransform(np.float32([[[x, y]]]), transform)[0, 0]
    width = 5.18 if court == 'singles' else 6.10
    in_court = -1.5 <= point[0] <= width + 1.5 and -2.5 <= point[1] <= 15.5
    return in_court, float(point[0]), float(point[1])


def _select_primary_pose(result, metadata, transform, court, prev_center):
    poses = getattr(result, 'pose_landmarks', None) or []
    if not poses:
        return None, prev_center
    if len(poses) == 1:
        cx, cy, _ = _pose_bounds(poses[0])
        return 0, (cx, cy)
    best_idx, best_center, best_score = 0, prev_center, None
    for idx, landmarks in enumerate(poses):
        cx, cy, area = _pose_bounds(landmarks)
        projected = _project_foot(landmarks, metadata, transform, court)
        off_court = 0 if (projected is None or projected[0]) else 1
        dist = math.hypot(cx - prev_center[0], cy - prev_center[1]) if prev_center is not None else 0.0
        score = (off_court, round(dist, 3), -area)
        if best_score is None or score < best_score:
            best_score = score
            best_idx = idx
            best_center = (cx, cy)
    return best_idx, best_center

class _SeekFallback(Exception):
    pass


def _analyze_chunk(path, start_idx, end_idx, step, metadata, transform, court, joints, total, cancel_event, on_step, verify_seek=False):
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision

    capture = cv2.VideoCapture(str(path))
    try:
        if start_idx > 0:
            capture.set(cv2.CAP_PROP_POS_FRAMES, start_idx)
            if verify_seek:
                actual = int(round(capture.get(cv2.CAP_PROP_POS_FRAMES)))
                if abs(actual - start_idx) > 1:
                    raise _SeekFallback()
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path())),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=2,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        samples, detected, multi_person = 0, 0, 0
        previous_timestamp = -1
        last_ts_ms = -1
        prev_center = None
        ground_samples = []
        vertical_samples = []
        track_samples = []
        values = {key: [] for key in joints}
        with vision.PoseLandmarker.create_from_options(options) as model:
            index = start_idx
            while index < end_idx:
                if cancel_event.is_set():
                    return None
                if not capture.grab():
                    break
                if index % step == 0:
                    if not on_step(step):
                        cancel_event.set()
                        return None
                    ok, frame = capture.retrieve()
                    if not ok:
                        break
                    timestamp = float(capture.get(cv2.CAP_PROP_POS_MSEC))
                    if not math.isfinite(timestamp) or timestamp <= previous_timestamp:
                        raise ValueError('Video timestamps are not monotonic. Convert to a constant-frame-rate video.')
                    previous_timestamp = timestamp
                    if frame.shape[1] > 640:
                        scale = 640 / frame.shape[1]
                        frame = cv2.resize(frame, (640, max(1, round(frame.shape[0] * scale))), interpolation=cv2.INTER_LINEAR)
                    ts_ms = max(last_ts_ms + 1, round(timestamp))
                    last_ts_ms = ts_ms
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    result = model.detect_for_video(image, ts_ms)
                    samples += 1
                    if len(result.pose_landmarks) >= 1:
                        if len(result.pose_landmarks) > 1:
                            multi_person += 1
                        idx, prev_center = _select_primary_pose(result, metadata, transform, court, prev_center)
                        detected += 1
                        landmarks = result.pose_landmarks[idx]
                        world = result.pose_world_landmarks[idx]
                        projected = None
                        if transform is not None:
                            projected = _project_foot(landmarks, metadata, transform, court)
                            if projected is not None:
                                in_court, px, py = projected
                                if in_court:
                                    ground_samples.append((timestamp / 1000, px, py))
                                else:
                                    ground_samples.append((timestamp / 1000, float('nan'), float('nan')))
                            if projected is None:
                                ground_samples.append((timestamp / 1000, float('nan'), float('nan')))
                        if all(landmarks[i].visibility >= .65 for i in [11, 12, 23, 24, 31, 32]):
                            shoulder_y = (landmarks[11].y + landmarks[12].y) / 2
                            hip_y = (landmarks[23].y + landmarks[24].y) / 2
                            foot_y = (landmarks[31].y + landmarks[32].y) / 2
                            span_y = foot_y - shoulder_y
                            if span_y > 0.05:
                                vertical_samples.append((timestamp / 1000, hip_y, foot_y, span_y))
                        k_vals = []
                        e_vals = []
                        for key, ids in joints.items():
                            if all(landmarks[i].visibility >= .6 for i in ids):
                                value = angle(*(world[i] for i in ids))
                                if value is not None:
                                    values[key].append(value)
                                    if 'knee' in key:
                                        k_vals.append(value)
                                    else:
                                        e_vals.append(value)
                        track_samples.append({
                            't': round(timestamp / 1000.0, 3),
                            'kp': {
                                str(i): [round(float(landmarks[i].x), 4), round(float(landmarks[i].y), 4), round(float(landmarks[i].visibility), 2)]
                                for i in _STICK_LANDMARK_IDS
                            },
                            'knee': round(min(k_vals), 1) if k_vals else None,
                            'elbow': round(min(e_vals), 1) if e_vals else None,
                            'foot_m': [round(float(projected[1]), 2), round(float(projected[2]), 2)] if (transform is not None and projected is not None and projected[0]) else None,
                        })
                    else:
                        prev_center = None
                        ground_samples.append((timestamp / 1000, float('nan'), float('nan')))
                index += 1
        return samples, detected, multi_person, ground_samples, vertical_samples, values, track_samples
    finally:
        capture.release()


_live_pose_lock = threading.Lock()
_live_pose_model = None
def _close_live_pose_model():
    global _live_pose_model
    with _live_pose_lock:
        model, _live_pose_model = _live_pose_model, None
        if model is not None:
            model.close()


atexit.register(_close_live_pose_model)

_STICK_LANDMARK_IDS = (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32)


def _get_live_pose_model():
    global _live_pose_model
    if _live_pose_model is None:
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path())),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=2,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        _live_pose_model = vision.PoseLandmarker.create_from_options(options)
    return _live_pose_model


@lru_cache(maxsize=64)
def _cached_court_transform(points, court):
    from .physics import court_homography
    return court_homography(points, court)


def detect_live_pose(frame_bytes, points=None, court='doubles', previous_center=None):
    """Detect primary player stick keypoints, knee/arm angles, and court foot position from one frame."""
    if previous_center is not None and (not isinstance(previous_center, (list, tuple)) or len(previous_center)!=2 or not all(isinstance(v, (int,float)) and not isinstance(v,bool) and math.isfinite(v) and 0<=v<=1 for v in previous_center)):
        raise ValueError('Previous player center must be two normalized coordinates.')
    if not available():
        return {'available': False, 'detected': False, 'reason': 'Live pose tracking is unavailable.'}
    import cv2
    import mediapipe as mp
    import numpy as np

    arr = np.frombuffer(frame_bytes, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        raise ValueError('Could not decode camera frame.')

    orig_h, orig_w = frame.shape[:2]
    metadata = {'width': orig_w, 'height': orig_h}
    transform = None
    if points is not None:
        try:
            from .calibration import validate_corners
            from .physics import court_homography
            validated = validate_corners(points)
            transform = _cached_court_transform(tuple(tuple(p) for p in validated), court)
        except ValueError:
            transform = None

    if orig_w > 640:
        scale = 640 / orig_w
        resized = cv2.resize(frame, (640, max(1, round(orig_h * scale))), interpolation=cv2.INTER_LINEAR)
    else:
        resized = frame

    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    with _live_pose_lock:
        result = _get_live_pose_model().detect(image)

    if not getattr(result, 'pose_landmarks', None):
        return {'available': True, 'detected': False}

    idx, center = _select_primary_pose(result, metadata, transform, court, previous_center)
    if previous_center is not None and math.hypot(center[0]-previous_center[0], center[1]-previous_center[1]) > .2:
        return {'available': True, 'detected': False, 'reason': 'Player continuity lost; reacquiring.'}
    landmarks = result.pose_landmarks[idx]
    world = result.pose_world_landmarks[idx]

    keypoints = {
        str(i): [round(float(landmarks[i].x), 4), round(float(landmarks[i].y), 4), round(float(landmarks[i].visibility), 2)]
        for i in _STICK_LANDMARK_IDS
    }
    joints = {'left_knee': (23, 25, 27), 'right_knee': (24, 26, 28), 'left_elbow': (11, 13, 15), 'right_elbow': (12, 14, 16)}
    angles = {}
    for key, ids in joints.items():
        if all(landmarks[i].visibility >= 0.55 for i in ids):
            val = angle(*(world[i] for i in ids))
            if val is not None:
                angles[key] = round(val, 1)

    projected = _project_foot(landmarks, metadata, transform, court) if transform is not None else None
    foot_m = [round(projected[1], 2), round(projected[2], 2)] if projected and projected[0] else None

    return {
        'available': True,
        'detected': True,
        'keypoints': keypoints,
        'angles': angles,
        'foot_m': foot_m,
    }


def analyze_video(path, progress=lambda value: True, calibration=None, court="doubles", player_height_cm=None):
    import cv2
    capture = cv2.VideoCapture(str(path))
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError('Video has no reliable frame rate.')
        if total <= 0 or total/fps > 1800:
            raise ValueError('Use a decodable video no longer than 30 minutes.')
        metadata = dict(fps=fps, frame_count=total, duration_seconds=round(total/fps, 2), width=int(capture.get(3)), height=int(capture.get(4)))
    finally:
        capture.release()

    transform = None
    if calibration:
        from .calibration import validate_corners
        from .physics import court_homography
        points = validate_corners(calibration.get('points'))
        w_f, h_f = metadata['width'], metadata['height']
        if any(x < -5 * w_f or x > 6 * w_f or y < -5 * h_f or y > 6.5 * h_f for x, y in points):
            raise ValueError('Calibration corners are too far outside this video frame.')
        transform = court_homography(points, court)

    target_fps = 16 if total / fps <= 45 else 10
    step = max(1, math.ceil(fps / target_fps))
    joints = {'left_knee': (23, 25, 27), 'right_knee': (24, 26, 28), 'left_elbow': (11, 13, 15), 'right_elbow': (12, 14, 16)}

    # Preserve one temporal model/player history across the entire recording.
    workers = 1
    if total < 180 or workers <= 1:
        ranges = [(0, total)]
    else:
        chunk = max(step, ((total // workers) // step) * step)
        ranges = []
        pos = 0
        for w in range(workers):
            end = total if w == workers - 1 else min(total, pos + chunk)
            if pos < end:
                ranges.append((pos, end))
            pos = end

    progress_lock = threading.Lock()
    state = {'done': 0, 'pct': -1}
    cancel_event = threading.Event()

    def on_step(delta):
        with progress_lock:
            state['done'] = min(total, state['done'] + delta)
            pct = min(95, 5 + int(state['done'] / total * 90))
            if pct > state['pct']:
                state['pct'] = pct
                return bool(progress(pct))
        return True

    chunks = None
    if len(ranges) > 1:
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(ranges)) as pool:
                futures = [
                    pool.submit(_analyze_chunk, path, start, end, step, metadata, transform, court, joints, total, cancel_event, on_step, True)
                    for start, end in ranges
                ]
                chunks = [f.result() for f in futures]
        except _SeekFallback:
            chunks = None
            cancel_event.clear()
            state['done'], state['pct'] = 0, -1

    if chunks is None:
        chunks = [_analyze_chunk(path, 0, total, step, metadata, transform, court, joints, total, cancel_event, on_step, False)]

    if cancel_event.is_set() or any(c is None for c in chunks):
        return None, None

    samples = sum(c[0] for c in chunks)
    detected = sum(c[1] for c in chunks)
    multi_person = sum(c[2] for c in chunks)
    ground_samples = []
    vertical_samples = []
    track_samples = []
    values = {key: [] for key in joints}
    for _, _, _, chunk_ground, chunk_vertical, chunk_values, chunk_track in chunks:
        for item in chunk_ground:
            if not ground_samples or item[0] > ground_samples[-1][0]:
                ground_samples.append(item)
        for item in chunk_vertical:
            if not vertical_samples or item[0] > vertical_samples[-1][0]:
                vertical_samples.append(item)
        for item in chunk_track:
            if not track_samples or item['t'] > track_samples[-1]['t']:
                track_samples.append(item)
        for key, vals in chunk_values.items():
            values[key].extend(vals)

    # Reject single-frame pose glitches and apply zero-lag 5-tap binomial smoothing on track & foot coords
    n_trk = len(track_samples)
    if n_trk >= 5:
        raw_kps = [item['kp'] for item in track_samples]
        raw_feet = [item.get('foot_m') for item in track_samples]
        weights = (1.0, 4.0, 6.0, 4.0, 1.0)
        for idx_s in range(2, n_trk - 2):
            if track_samples[idx_s + 2]['t'] - track_samples[idx_s - 2]['t'] > 0.85:
                continue
            kp_c = raw_kps[idx_s]
            smoothed_kp = {}
            for k, cv_val in kp_c.items():
                if cv_val[2] < 0.5:
                    smoothed_kp[k] = cv_val
                    continue
                sx = sy = wsum = 0.0
                for off, wt in zip((-2, -1, 0, 1, 2), weights):
                    nb = raw_kps[idx_s + off].get(k)
                    if nb and nb[2] >= 0.5 and math.hypot(nb[0] - cv_val[0], nb[1] - cv_val[1]) <= 0.18:
                        sx += nb[0] * wt
                        sy += nb[1] * wt
                        wsum += wt
                if wsum > 0:
                    smoothed_kp[k] = [round(sx / wsum, 4), round(sy / wsum, 4), cv_val[2]]
                else:
                    smoothed_kp[k] = cv_val
            track_samples[idx_s]['kp'] = smoothed_kp

            fc = raw_feet[idx_s]
            if fc:
                fx = fy = fw = 0.0
                for off, wt in zip((-2, -1, 0, 1, 2), weights):
                    fn = raw_feet[idx_s + off]
                    if fn and math.hypot(fn[0] - fc[0], fn[1] - fc[1]) <= 1.2:
                        fx += fn[0] * wt
                        fy += fn[1] * wt
                        fw += wt
                if fw > 0:
                    track_samples[idx_s]['foot_m'] = [round(fx / fw, 3), round(fy / fw, 3)]

    if not samples:
        raise ValueError('Video could not be decoded.')
    summary = summarize_angles(values)
    from .movement import summarize_movement
    _, jump_intervals = _jump_events(vertical_samples, player_height_cm=player_height_cm)
    movement = summarize_movement(ground_samples, court=court, airborne_intervals=jump_intervals, duration_seconds=metadata.get('duration_seconds')) if transform is not None else {'available': False, 'reason': 'Calibrate the four court corners to estimate distance and speed.'}
    from .movement import speed_series
    by_time = dict(speed_series(ground_samples, court, jump_intervals))
    for item in track_samples:
        # t is stored to millisecond precision, while decoded timestamps may be fractional.
        item['speed_kmh'] = None
    rounded_speeds = {round(t, 3): v for t, v in by_time.items()}
    for item in track_samples:
        velocity = rounded_speeds.get(item['t'])
        item['speed_kmh'] = round(velocity*3.6, 1) if velocity is not None else None
    jump = estimate_jumps(vertical_samples, player_height_cm=player_height_cm)
    payload = {'movement': movement, 'jump': jump, 'shuttle_speed': {'available': False, 'reason': 'Requires a dedicated shuttle detector and calibrated multi-camera or sensor measurements for reliable 3D speed.'}, 'source': 'backend', 'model': 'Shuttle Sense Pose Analysis', 'validated': False, 'calibration_required': False, 'sampled_frames': samples, 'pose_frames': detected, 'multi_person_frames': multi_person, 'pose_detection_percent': round(detected / samples * 100, 1), 'joint_angles': summary, 'track': track_samples, 'limitations': 'Fixed camera recommended. When multiple people are detected, the primary player is tracked. Court distance, speed, and jump height are estimates affected by foot visibility, camera distortion, and calibration. No shuttle-speed measurements.', 'message': 'Pose analysis complete.' if detected else 'No person detected. Use a clear, well-lit full-body video.'}
    payload['analysis_version'] = '2.2'
    payload['score_method'] = 'Heuristic practice summary; not a validated skill rating.'
    payload['overall_score'] = compute_session_score(payload)
    return metadata, payload


_STICK_BONES_CV = (
    ('27', '25'), ('25', '23'),
    ('28', '26'), ('26', '24'),
    ('23', '24'), ('11', '12'),
    ('23', '11'), ('24', '12'),
    ('11', '13'), ('13', '15'),
    ('12', '14'), ('14', '16'),
)
_STICK_JOINTS_CV = ('0', '11', '12', '13', '14', '15', '16', '23', '24', '25', '26', '27', '28')


def tracked_video_path(source_path):
    p = Path(source_path)
    return p.with_name(f'{p.stem}.tracked.mp4')


def _interpolate_track_sample(track, idx, t_sec):
    """Bounded linear keypoint interpolation between neighboring tracked samples near t_sec."""
    if not track:
        return idx, None
    while idx + 1 < len(track) and track[idx + 1]['t'] <= t_sec:
        idx += 1
    cur = track[idx]
    if abs(cur['t'] - t_sec) > 0.15 and (idx + 1 >= len(track) or abs(track[idx + 1]['t'] - t_sec) > 0.15):
        return idx, None
    nxt = track[idx + 1] if idx + 1 < len(track) else None
    if nxt is not None and 0.0 < (nxt['t'] - cur['t']) <= 0.35 and cur['t'] <= t_sec <= nxt['t']:
        alpha = (t_sec - cur['t']) / (nxt['t'] - cur['t'])
        prev_s = track[idx - 1] if idx > 0 and (cur['t'] - track[idx - 1]['t']) <= 0.35 else cur
        next2_s = track[idx + 2] if idx + 2 < len(track) and (track[idx + 2]['t'] - nxt['t']) <= 0.35 else nxt
        kp = {}
        pkp, ckp, nkp, n2kp = prev_s.get('kp') or {}, cur.get('kp') or {}, nxt.get('kp') or {}, next2_s.get('kp') or {}
        for k, cv in ckp.items():
            nv = nkp.get(k)
            if nv is not None and cv[2] >= 0.5 and nv[2] >= 0.5:
                pv = pkp.get(k)
                n2v = n2kp.get(k)
                p0x = pv[0] if (pv is not None and pv[2] >= 0.5) else cv[0]
                p0y = pv[1] if (pv is not None and pv[2] >= 0.5) else cv[1]
                p3x = n2v[0] if (n2v is not None and n2v[2] >= 0.5) else nv[0]
                p3y = n2v[1] if (n2v is not None and n2v[2] >= 0.5) else nv[1]
                ix = cv[0] + (nv[0]-cv[0])*alpha
                iy = cv[1] + (nv[1]-cv[1])*alpha
                kp[k] = [ix, iy, min(cv[2], nv[2])]
            else:
                kp[k] = cv
        knee = cur.get('knee')
        if knee is not None and nxt.get('knee') is not None:
            knee = knee + (nxt['knee'] - knee) * alpha
        elif nxt.get('knee') is not None and alpha >= 0.5:
            knee = nxt.get('knee')
        spd = cur.get('speed_kmh')
        if spd is not None and nxt.get('speed_kmh') is not None:
            spd = spd + (nxt['speed_kmh'] - spd) * alpha
        elif nxt.get('speed_kmh') is not None and alpha >= 0.5:
            spd = nxt.get('speed_kmh')
        elbow = cur.get('elbow')
        if elbow is not None and nxt.get('elbow') is not None:
            elbow += (nxt['elbow']-elbow)*alpha
        return idx, {'kp': kp, 'knee': knee, 'elbow': elbow, 'speed_kmh': spd}
    return idx, cur


def _build_court_lines_for_video(calibration, court, sx, sy):
    if not calibration or not isinstance(calibration.get('points'), list) or len(calibration['points']) != 4:
        return None, None
    import cv2
    import numpy as np
    pts = [[float(x) * sx, float(y) * sy] for x, y in calibration['points']]
    w = 5.18 if court == 'singles' else 6.10
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, 13.4], [0, 13.4]]), np.float32(pts))
    segs = [
        (0, 0, w, 0, False), (w, 0, w, 13.4, False), (w, 13.4, 0, 13.4, False), (0, 13.4, 0, 0, False),
        (0, 4.72, w, 4.72, False), (0, 8.68, w, 8.68, False),
        (0, 0.76, w, 0.76, False), (0, 12.64, w, 12.64, False),
        (w / 2, 0, w / 2, 4.72, False), (w / 2, 8.68, w / 2, 13.4, False),
        (0, 6.70, w, 6.70, True),
    ]
    if court != 'singles':
        segs.extend([(0.46, 0, 0.46, 13.4, False), (w - 0.46, 0, w - 0.46, 13.4, False)])
    rendered = []
    for x1, y1, x2, y2, is_net in segs:
        proj = cv2.perspectiveTransform(np.float32([[[x1, y1]], [[x2, y2]]]), H).reshape(-1, 2)
        rendered.append(((int(round(proj[0][0])), int(round(proj[0][1]))), (int(round(proj[1][0])), int(round(proj[1][1]))), is_net))
    return [(int(round(p[0])), int(round(p[1]))) for p in pts], rendered


def render_tracked_video(source_path, out_path, track, calibration=None, court='doubles', progress=None):
    """Render a playable MP4 video with stick skeleton, trail, knee/speed tag, and court lines."""
    import cv2

    cap = cv2.VideoCapture(str(source_path))
    if not cap.isOpened():
        raise ValueError('Could not open video file.')
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
        if not math.isfinite(fps) or fps <= 1.0 or fps > 120.0:
            fps = 30.0
        total_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if orig_w <= 0 or orig_h <= 0:
            raise ValueError('Video dimensions unavailable.')
        target_w = min(orig_w, 720)
        target_h = max(2, round(orig_h * (target_w / orig_w)))
        target_w -= target_w % 2
        target_h -= target_h % 2
        sx, sy = target_w / orig_w, target_h / orig_h

        corners, court_segs = _build_court_lines_for_video(calibration, court, sx, sy)
        out_path = Path(out_path)
        tmp_path = out_path.with_name(f'{out_path.stem}.tmp{out_path.suffix}')
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (target_w, target_h))
        if not writer.isOpened():
            raise ValueError('Video writer could not initialize.')

        sorted_track = sorted(track or [], key=lambda item: item.get('t', 0.0))
        track_idx = 0
        trail = []
        frame_idx = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame.shape[1] != target_w or frame.shape[0] != target_h:
                    frame = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
                t_sec = float(cap.get(cv2.CAP_PROP_POS_MSEC)) / 1000.0
                if not math.isfinite(t_sec) or (t_sec == 0.0 and frame_idx > 0):
                    t_sec = frame_idx / fps

                if court_segs:
                    for p1, p2, is_net in court_segs:
                        cv2.line(frame, p1, p2, (255, 232, 102), 2 if is_net else 1, cv2.LINE_AA)
                    for cp in corners:
                        if -20 <= cp[0] <= target_w + 20 and -20 <= cp[1] <= target_h + 20:
                            cv2.circle(frame, cp, 5, (140, 242, 211), -1, cv2.LINE_AA)
                            cv2.circle(frame, cp, 5, (30, 37, 13), 1, cv2.LINE_AA)

                track_idx, sample = _interpolate_track_sample(sorted_track, track_idx, t_sec)
                if sample and sample.get('kp'):
                    kp = sample['kp']
                    def pt(jid):
                        v = kp.get(jid)
                        return (int(round(v[0] * target_w)), int(round(v[1] * target_h))) if (v and v[2] >= 0.5) else None

                    l_ank, r_ank = pt('27'), pt('28')
                    if l_ank and r_ank:
                        foot_mid = ((l_ank[0] + r_ank[0]) // 2, (l_ank[1] + r_ank[1]) // 2)
                        if trail and (t_sec-trail[-1][0]>.35 or math.hypot(foot_mid[0]-trail[-1][1][0],foot_mid[1]-trail[-1][1][1])>target_w*.15):
                            trail=[]
                        trail.append((t_sec, foot_mid))
                    else:
                        trail=[]
                    trail = [(ts, xy) for ts, xy in trail if t_sec - ts <= 1.8]
                    for i in range(1, len(trail)):
                        cv2.line(frame, trail[i - 1][1], trail[i][1], (140, 242, 211), 3, cv2.LINE_AA)

                    for a_id, b_id in _STICK_BONES_CV:
                        a, b = pt(a_id), pt(b_id)
                        if a and b:
                            cv2.line(frame, a, b, (30, 37, 13), 5, cv2.LINE_AA)
                            cv2.line(frame, a, b, (140, 242, 211), 2, cv2.LINE_AA)

                    head, l_sh, r_sh = pt('0'), pt('11'), pt('12')
                    if head and l_sh and r_sh:
                        neck = ((l_sh[0] + r_sh[0]) // 2, (l_sh[1] + r_sh[1]) // 2)
                        cv2.line(frame, neck, head, (140, 242, 211), 2, cv2.LINE_AA)

                    for jid in _STICK_JOINTS_CV:
                        jp = pt(jid)
                        if jp:
                            if jid == '0':
                                cv2.circle(frame, jp, 7, (140, 242, 211), -1, cv2.LINE_AA)
                                cv2.circle(frame, jp, 7, (30, 37, 13), 1, cv2.LINE_AA)
                            else:
                                cv2.circle(frame, jp, 3, (255, 232, 102), -1, cv2.LINE_AA)

                    if head and sample.get('speed_kmh') is not None:
                        tag = f"{sample['speed_kmh']:.1f} km/h"
                        tx = max(8, min(target_w - 130, head[0] + 12))
                        ty = max(36, head[1] - 10)
                        cv2.rectangle(frame, (tx, ty - 18), (min(target_w - 6, tx + len(tag) * 7 + 14), ty + 4), (30, 37, 13), -1)
                        cv2.putText(frame, tag, (tx + 6, ty - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (140, 242, 211), 1, cv2.LINE_AA)

                    for label, value, joint in [('Knee', sample.get('knee'), pt('25') or pt('26')), ('Elbow', sample.get('elbow'), pt('13') or pt('14'))]:
                        if value is not None and math.isfinite(value) and joint:
                            text = f'{label} {value:.0f} deg'
                            x, y = max(4,min(target_w-125,joint[0]+10)), max(20,min(target_h-10,joint[1]))
                            cv2.rectangle(frame,(x,y-17),(x+120,y+5),(30,37,13),-1)
                            cv2.putText(frame,text,(x+4,y),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,232,102),1,cv2.LINE_AA)
                else:
                    trail=[]

                cv2.rectangle(frame, (10, 10), (212, 34), (30, 37, 13), -1)
                cv2.putText(frame, 'STICK + TRAIL | ANGLES', (16, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 232, 102), 1, cv2.LINE_AA)
                writer.write(frame)
                frame_idx += 1
                if progress and (frame_idx % 20 == 0 or frame_idx == total_frames):
                    progress(min(99, max(1, int(frame_idx * 100 / total_frames))))
        finally:
            writer.release()
        tmp_path.replace(out_path)
    finally:
        cap.release()
