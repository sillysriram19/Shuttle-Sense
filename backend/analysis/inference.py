"""Backend pose estimates without court calibration."""
import concurrent.futures
import math
import os
import threading
from bisect import bisect_left, bisect_right
from pathlib import Path
from django.conf import settings

def model_path(prefer_full=True):
    models_dir = Path(settings.BASE_DIR) / 'models'
    if prefer_full:
        full_model = models_dir / 'pose_landmarker_full.task'
        if full_model.is_file():
            return full_model
    return models_dir / 'pose_landmarker_lite.task'

def available():
    import importlib.util
    return model_path(prefer_full=False).is_file() and importlib.util.find_spec('mediapipe') is not None

def angle(a, b, c):
    u = [a.x-b.x, a.y-b.y, a.z-b.z]
    v = [c.x-b.x, c.y-b.y, c.z-b.z]
    norm = math.sqrt(sum(x*x for x in u)*sum(x*x for x in v))
    return math.degrees(math.acos(max(-1, min(1, sum(x*y for x,y in zip(u,v))/norm)))) if norm > 1e-9 else None


def practice_score_reason(results):
    if (results.get('pose_detection_percent') or 0) < 60:
        return 'Too few frames show the tracked player to assess the session.'
    movement = results.get('movement') or {}
    if movement.get('available') and (movement.get('tracked_percent') or 0) < 20:
        return 'Ground tracking covered too little of the video. An overall practice score would be misleading.'
    return ''


def compute_session_score(results):
    """Compute an estimated 0-100 session score from pose clarity, joint range, and movement."""
    if not isinstance(results, dict) or not results.get('pose_frames'):
        return None
    pct = float(results.get('pose_detection_percent') or 0)
    clarity_pts = max(0.0, min(35.0, (pct / 100.0) * 35.0))

    angles = results.get('joint_angles') or {}
    knee_mins = [angles[k]['min_degrees'] for k in ('left_knee', 'right_knee') if k in angles and 'min_degrees' in angles[k]]
    if knee_mins:
        best_knee = min(knee_mins)
        knee_pts = max(5.0, min(25.0, (165.0 - best_knee) / (165.0 - 95.0) * 20.0 + 5.0))
    else:
        knee_pts = 0.0

    elbow_ranges = [
        angles[k]['max_degrees'] - angles[k]['min_degrees']
        for k in ('left_elbow', 'right_elbow')
        if k in angles and 'min_degrees' in angles[k] and 'max_degrees' in angles[k]
    ]
    if elbow_ranges:
        best_range = max(elbow_ranges)
        elbow_pts = max(3.0, min(15.0, (best_range / 95.0) * 15.0))
    else:
        elbow_pts = 0.0

    movement = results.get('movement') or {}
    move_pts = 0.0
    if movement.get('available'):
        avg_speed = max(0.0, float(movement.get('average_speed_mps') or 0))
        dist = max(0.0, float(movement.get('distance_m') or 0))
        tracked_percent = movement.get('tracked_percent')
        coverage = 1.0 if tracked_percent is None else max(0.0, min(1.0, tracked_percent / 100.0))
        move_pts = coverage * (
            min(15.0, avg_speed / 2.2 * 15.0) + min(10.0, dist / 150.0 * 10.0)
        )
    return round(clarity_pts + knee_pts + elbow_pts + move_pts)


def _jump_events(vertical_samples, player_height_cm=None):
    """Detect true jump pulses (takeoff, airborne peak, and landing) while ignoring walking forward/back and lunges."""
    if len(vertical_samples) < 6:
        return [], []
    vertical_samples = sorted(sample for sample in vertical_samples if all(map(math.isfinite, sample)))
    times = [sample[0] for sample in vertical_samples]
    height_m = float(player_height_cm) / 100.0 if player_height_cm else 1.70
    lift_flags = []
    for sample in vertical_samples:
        ts, hip_y, foot_y = sample[0], sample[1], sample[2]
        has_torso = len(sample) >= 5
        torso_y = sample[3] if has_torso else 0.0
        span_y = sample[4] if has_torso else sample[3]
        pre = vertical_samples[bisect_left(times, ts - .85):bisect_right(times, ts - .18)]
        post = vertical_samples[bisect_left(times, ts + .18):bisect_right(times, ts + .85)]
        if len(pre) < 2 or len(post) < 2:
            lift_flags.append((ts, 0.0, False))
            continue
        pre_hips = sorted(s[1] for s in pre)
        post_hips = sorted(s[1] for s in post)
        pre_feet = sorted(s[2] for s in pre)
        post_feet = sorted(s[2] for s in post)
        # Use median standing reference to avoid crouch/landing-squat inflation.
        pre_hip = pre_hips[len(pre_hips) // 2]
        post_hip = post_hips[len(post_hips) // 2]
        pre_foot = pre_feet[len(pre_feet) // 2]
        post_foot = post_feet[len(post_feet) // 2]
        if has_torso:
            pre_torsos = sorted(s[3] for s in pre if s[3] > 0.04)
            post_torsos = sorted(s[3] for s in post if s[3] > 0.04)
            if not pre_torsos or not post_torsos:
                lift_flags.append((ts, 0.0, False))
                continue
            base_torso = (pre_torsos[len(pre_torsos) // 2] + post_torsos[len(post_torsos) // 2]) / 2.0
            if torso_y < base_torso * 0.65:
                lift_flags.append((ts, 0.0, False))
                continue
            meters_per_y = (height_m * 0.30) / base_torso
        else:
            pre_spans = sorted(s[3] for s in pre if s[3] > 0.05)
            post_spans = sorted(s[3] for s in post if s[3] > 0.05)
            if not pre_spans or not post_spans:
                lift_flags.append((ts, 0.0, False))
                continue
            base_span = (pre_spans[len(pre_spans) // 2] + post_spans[len(post_spans) // 2]) / 2.0
            if span_y < base_span * 0.72:
                lift_flags.append((ts, 0.0, False))
                continue
            meters_per_y = (height_m * 0.78) / base_span
        hip_lift_m = min(pre_hip - hip_y, post_hip - hip_y) * meters_per_y
        foot_lift_m = min(pre_foot - foot_y, post_foot - foot_y) * meters_per_y
        is_up = 0.16 <= hip_lift_m <= 1.05 and foot_lift_m >= 0.11
        lift_flags.append((ts, hip_lift_m if is_up else 0.0, is_up))

    peaks_m = []
    intervals = []
    in_jump = False
    lifts = []
    jump_start = 0.0
    previous_ts = None
    dts = [times[i] - times[i - 1] for i in range(1, len(times)) if 0.01 < times[i] - times[i - 1] <= 0.25]
    sample_dt = sorted(dts)[len(dts) // 2] if dts else 0.08
    for ts, lift_m, is_up in lift_flags:
        if previous_ts is not None and (ts <= previous_ts or ts - previous_ts > .22):
            in_jump = False
            lifts = []
        previous_ts = ts
        if is_up:
            if not in_jump:
                in_jump = True
                jump_start = ts
                lifts = []
            lifts.append(lift_m)
        elif in_jump:
            dur = ts - jump_start
            if len(lifts) >= 2 and 0.12 <= dur <= 0.90:
                # Parabolic apex interpolation + flight-time consistency check.
                raw_peak = max(lifts)
                top2_avg = sum(sorted(lifts)[-2:]) / 2.0
                peak_est = 0.65 * raw_peak + 0.35 * top2_avg
                if dur >= 0.20:
                    flight_h = 0.125 * 9.81 * ((dur + sample_dt) ** 2)
                    peak_est = min(peak_est, max(top2_avg, flight_h * 1.35))
                peaks_m.append(round(peak_est, 4))
                intervals.append((jump_start, ts))
            in_jump = False
    return peaks_m, intervals


def estimate_jumps(vertical_samples, player_height_cm=None):
    """Estimate peak jump height from hip lift relative to local standing baseline and body scale."""
    if len(vertical_samples) < 4:
        return {'available': False, 'reason': 'Not enough full-body frames to detect jumps.'}
    source = 'profile height' if player_height_cm else 'default height (66.9 in)'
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
    xs = [lm.x for lm in landmarks]
    ys = [lm.y for lm in landmarks]
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    area = max(0.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))
    return cx, cy, area


def _project_foot(landmarks, metadata, transform, court, hip_offset_state=None):
    import cv2
    import numpy as np
    if transform is None:
        return None
    w_px, h_px = metadata['width'], metadata['height']
    left_ok = all(landmarks[i].visibility >= .55 for i in (27, 29, 31))
    right_ok = all(landmarks[i].visibility >= .55 for i in (28, 30, 32))
    hips_ok = landmarks[23].visibility >= .5 and landmarks[24].visibility >= .5
    sh_ok = landmarks[11].visibility >= .45 and landmarks[12].visibility >= .45
    hip_x = (landmarks[23].x + landmarks[24].x) / 2 * w_px if hips_ok else None
    hip_y = (landmarks[23].y + landmarks[24].y) / 2 * h_px if hips_ok else None
    torso_px = max(18.0, abs(hip_y - ((landmarks[11].y + landmarks[12].y) / 2 * h_px))) if (hips_ok and sh_ok) else None

    ly = (landmarks[29].y + landmarks[31].y) / 2 if left_ok else landmarks[27].y
    ry = (landmarks[30].y + landmarks[32].y) / 2 if right_ok else landmarks[28].y
    left_in_frame = left_ok and max(landmarks[27].y, landmarks[29].y, landmarks[31].y) <= 0.96
    right_in_frame = right_ok and max(landmarks[28].y, landmarks[30].y, landmarks[32].y) <= 0.96

    if left_in_frame and right_in_frame:
        if abs(ly - ry) > 0.045:
            # Planted lower foot touches the floor; averaging a lifted trailing foot creates 3D parallax over the net.
            ids = (29, 31) if ly >= ry else (30, 32)
            x = (landmarks[ids[0]].x + landmarks[ids[1]].x) / 2 * w_px
            y = (landmarks[ids[0]].y + landmarks[ids[1]].y) / 2 * h_px
        else:
            x = (landmarks[29].x + landmarks[30].x + landmarks[31].x + landmarks[32].x) / 4 * w_px
            y = (landmarks[29].y + landmarks[30].y + landmarks[31].y + landmarks[32].y) / 4 * h_px
            if hip_offset_state is not None and hips_ok:
                dx, dy = x - hip_x, y - hip_y
                if torso_px is not None:
                    rx, ry_r = dx / torso_px, dy / torso_px
                    hip_offset_state['rx'] = rx if hip_offset_state.get('rx') is None else (hip_offset_state['rx'] * 0.7 + rx * 0.3)
                    hip_offset_state['ry'] = ry_r if hip_offset_state.get('ry') is None else (hip_offset_state['ry'] * 0.7 + ry_r * 0.3)
                hip_offset_state['dx'] = dx if hip_offset_state.get('dx') is None else (hip_offset_state['dx'] * 0.65 + dx * 0.35)
                hip_offset_state['dy'] = dy if hip_offset_state.get('dy') is None else (hip_offset_state['dy'] * 0.65 + dy * 0.35)
    elif hip_offset_state is not None and hips_ok and (hip_offset_state.get('rx') is not None or hip_offset_state.get('dx') is not None):
        # Perspective-scaled pelvis projection avoids off-screen ankle clipping and 1-foot lateral jumps.
        if torso_px is not None and hip_offset_state.get('rx') is not None:
            x = hip_x + hip_offset_state['rx'] * torso_px
            y = hip_y + hip_offset_state['ry'] * torso_px
        else:
            x = hip_x + hip_offset_state['dx']
            y = hip_y + hip_offset_state['dy']
        both_ank_in = landmarks[27].visibility >= .45 and landmarks[28].visibility >= .45 and max(landmarks[27].y, landmarks[28].y) <= 0.96
        if both_ank_in and abs(landmarks[27].y - landmarks[28].y) <= 0.05:
            ank_x = (landmarks[27].x + landmarks[28].x) / 2 * w_px
            ank_y = (landmarks[27].y + landmarks[28].y) / 2 * h_px
            x = x * 0.6 + ank_x * 0.4
            y = y * 0.5 + ank_y * 0.5
        elif left_in_frame and (not right_in_frame or ly >= ry):
            y = y * 0.65 + (ly * h_px) * 0.35
        elif right_in_frame:
            y = y * 0.65 + (ry * h_px) * 0.35
    elif landmarks[27].visibility >= .45 and landmarks[28].visibility >= .45 and (left_ok or right_ok):
        if abs(landmarks[27].y - landmarks[28].y) > 0.06:
            pick = 27 if landmarks[27].y >= landmarks[28].y else 28
            x, y = landmarks[pick].x * w_px, landmarks[pick].y * h_px
        else:
            x = (landmarks[27].x + landmarks[28].x) / 2 * w_px
            y = (landmarks[27].y + landmarks[28].y) / 2 * h_px
    elif left_ok and landmarks[29].visibility >= .65 and landmarks[31].visibility >= .65:
        x = (landmarks[29].x + landmarks[31].x) / 2 * w_px
        y = (landmarks[29].y + landmarks[31].y) / 2 * h_px
    elif right_ok and landmarks[30].visibility >= .65 and landmarks[32].visibility >= .65:
        x = (landmarks[30].x + landmarks[32].x) / 2 * w_px
        y = (landmarks[30].y + landmarks[32].y) / 2 * h_px
    elif landmarks[27].visibility >= .4 and landmarks[28].visibility >= .4:
        x = (landmarks[27].x + landmarks[28].x) / 2 * w_px
        y = (landmarks[27].y + landmarks[28].y) / 2 * h_px
    elif hips_ok and torso_px is not None:
        # Fallback when ankles are cropped below the bottom edge of the camera frame.
        x = hip_x
        y = hip_y + torso_px * 1.95
    else:
        return None
    point = cv2.perspectiveTransform(np.float32([[[x, y]]]), transform)[0, 0]
    width = 5.18 if court == 'singles' else 6.10
    in_court = -1.5 <= point[0] <= width + 1.5 and -2.5 <= point[1] <= 15.5
    return in_court, float(point[0]), float(point[1])


def _pose_torso_center(landmarks):
    pts = [landmarks[i] for i in (11, 12, 23, 24) if landmarks[i].visibility >= 0.35]
    xs = [lm.x for lm in landmarks]
    ys = [lm.y for lm in landmarks]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    area = max(0.0, (max_x - min_x) * (max_y - min_y))
    if len(pts) >= 2:
        cx = sum(p.x for p in pts) / len(pts)
        cy = sum(p.y for p in pts) / len(pts)
    else:
        cx = (min_x + max_x) / 2
        cy = (min_y + max_y) / 2
    return cx, cy, area, (min_x, min_y, max_x, max_y)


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


def _select_locked_pose(poses, lock_state):
    """Strictly follow one chosen person without ever switching onto another person."""
    if not poses or not lock_state:
        return None
    tx = float(lock_state['x'])
    ty = float(lock_state['y'])
    ref_area = lock_state.get('area')
    missed = int(lock_state.get('missed', 0))
    initial_pick = ref_area is None
    max_dist = 0.28 if initial_pick else min(0.22, 0.15 + min(missed, 3) * 0.02)

    best = None
    best_key = None
    for idx, landmarks in enumerate(poses):
        cx, cy, area, (x0, y0, x1, y1) = _pose_torso_center(landmarks)
        dist = math.hypot(cx - tx, cy - ty)
        pad = 0.045 if initial_pick else 0.02
        inside_box = (x0 - pad <= tx <= x1 + pad) and (y0 - pad <= ty <= y1 + pad)
        if dist > max_dist and not (initial_pick and inside_box and dist <= 0.36):
            continue
        if not initial_pick and ref_area and ref_area > 0.004 and area > 0.004:
            ratio = area / ref_area
            if ratio < 0.45 or ratio > 2.1:
                continue
        key = (0 if inside_box else 1, round(dist, 4), -area)
        if best_key is None or key < best_key:
            best_key = key
            best = (idx, cx, cy, area)

    if best is None:
        lock_state['missed'] = missed + 1
        return None

    idx, cx, cy, area = best
    if initial_pick:
        lock_state['x'] = cx
        lock_state['y'] = ty if missed < 0 else cy
    else:
        lock_state['x'] = cx
        lock_state['y'] = cy
    lock_state['area'] = area if ref_area is None else (ref_area * 0.7 + area * 0.3)
    lock_state['missed'] = 0
    return idx, (cx, cy)


def _select_doubles_poses(poses, metadata, transform, court, prev_slots):
    """Pick up to two primary on-court doubles players with stable IDs (1 and 2)."""
    if not poses:
        return [], prev_slots
    candidates = []
    for idx, landmarks in enumerate(poses):
        cx, cy, area, _ = _pose_torso_center(landmarks)
        projected = _project_foot(landmarks, metadata, transform, court) if transform is not None else None
        off_court = 0 if (projected is None or projected[0]) else 1
        candidates.append((idx, cx, cy, area, off_court))
    candidates.sort(key=lambda c: (c[4], -c[3]))
    pool = candidates[:3]

    s1, s2 = prev_slots[0], prev_slots[1]
    if s1 is None and s2 is None:
        chosen = []
        new_slots = [None, None]
        for slot_i, cand in enumerate(pool[:2]):
            chosen.append((slot_i + 1, cand[0], (cand[1], cand[2])))
            new_slots[slot_i] = (cand[1], cand[2])
        return chosen, new_slots

    top = pool[:2]
    if len(top) == 1:
        c = top[0]
        d1 = math.hypot(c[1] - s1[0], c[2] - s1[1]) if s1 is not None else 9.0
        d2 = math.hypot(c[1] - s2[0], c[2] - s2[1]) if s2 is not None else 9.0
        slot_idx = 0 if d1 <= d2 else 1
        new_slots = [s1, s2]
        if min(d1, d2) <= 0.48 or (s1 is not None and s2 is not None):
            new_slots[slot_idx] = (c[1], c[2])
            return [(slot_idx + 1, c[0], (c[1], c[2]))], new_slots
        fallback_slot = 0 if s1 is None else 1
        new_slots[fallback_slot] = (c[1], c[2])
        return [(fallback_slot + 1, c[0], (c[1], c[2]))], new_slots

    c0, c1 = top[0], top[1]
    def cost(pair_a, pair_b):
        tot = 0.0
        if s1 is not None:
            tot += math.hypot(pair_a[1] - s1[0], pair_a[2] - s1[1])
        if s2 is not None:
            tot += math.hypot(pair_b[1] - s2[0], pair_b[2] - s2[1])
        return tot

    if cost(c0, c1) <= cost(c1, c0):
        a, b = c0, c1
    else:
        a, b = c1, c0
    return [
        (1, a[0], (a[1], a[2])),
        (2, b[0], (b[1], b[2])),
    ], [(a[1], a[2]), (b[1], b[2])]


def _extract_pose_payload(landmarks, world, metadata, transform, court, joints, hip_offset_state=None):
    projected = _project_foot(landmarks, metadata, transform, court, hip_offset_state=hip_offset_state) if transform is not None else None
    foot_m = [float(projected[1]), float(projected[2])] if (projected is not None and projected[0]) else None
    k_vals = []
    e_vals = []
    angles = {}
    for key, ids in joints.items():
        if all(landmarks[i].visibility >= 0.55 for i in ids):
            value = angle(*(world[i] for i in ids))
            if value is not None:
                angles[key] = round(value, 1)
                if 'knee' in key:
                    k_vals.append(value)
                elif 'elbow' in key:
                    e_vals.append(value)
    kp = {
        str(i): [round(float(landmarks[i].x), 4), round(float(landmarks[i].y), 4), round(float(landmarks[i].visibility), 2)]
        for i in _STICK_LANDMARK_IDS
    }
    cx, cy, _, _ = _pose_torso_center(landmarks)
    return {
        'kp': kp,
        'angles': angles,
        'knee': round(min(k_vals), 1) if k_vals else None,
        'elbow': round(min(e_vals), 1) if e_vals else None,
        'foot_m': foot_m,
        'projected': projected,
        'center': [round(cx, 4), round(cy, 4)],
    }

class _SeekFallback(Exception):
    pass


def _analyze_chunk(path, start_idx, end_idx, step, metadata, transform, court, joints, total, cancel_event, on_step, verify_seek=False, target=None, init_points=None, track_moving_court=False, anchor_top=None, prefer_full=True):
    import cv2
    import numpy as np
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision

    is_locked = isinstance(target, dict) and target.get('mode') == 'single' and 'x' in target and 'y' in target
    is_doubles_multi = (court == 'doubles' and not is_locked)
    lock_state = {'x': float(target['x']), 'y': float(target['y']), 'area': None, 'missed': 0} if is_locked else None
    from .shuttle import ShuttleTracker
    shuttle_tracker = ShuttleTracker()

    cur_points = [list(p) for p in init_points] if init_points else None
    cur_transform = transform
    prev_court_gray = None
    anchor_points = [list(p) for p in init_points] if init_points else None
    anchor_gray = None
    anchor_top_f = np.float32(anchor_top) if anchor_top is not None else None
    anchor_hann = cv2.createHanningWindow((anchor_top.shape[1], anchor_top.shape[0]), cv2.CV_32F) if anchor_top is not None else None
    if track_moving_court:
        from .calibration import adjust_court_for_motion
        from .physics import court_homography

    capture = cv2.VideoCapture(str(path))
    try:
        if start_idx > 0:
            capture.set(cv2.CAP_PROP_POS_FRAMES, start_idx)
            if verify_seek:
                actual = int(round(capture.get(cv2.CAP_PROP_POS_FRAMES)))
                if abs(actual - start_idx) > 1:
                    raise _SeekFallback()
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path(prefer_full=prefer_full))),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=4 if (is_doubles_multi or is_locked) else 2,
            min_pose_detection_confidence=0.20,
            min_pose_presence_confidence=0.20,
            min_tracking_confidence=0.20,
        )
        samples, detected, multi_person = 0, 0, 0
        previous_timestamp = -1
        last_ts_ms = -1
        prev_center = None
        prev_area = None
        prev_slots = [None, None]
        hip_states = {1: {'dx': None, 'dy': None}, 2: {'dx': None, 'dy': None}}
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
                    orig_w_f = frame.shape[1]
                    if orig_w_f > 480:
                        scale_f = 480 / orig_w_f
                        frame = cv2.resize(frame, (480, max(1, round(frame.shape[0] * scale_f))), interpolation=cv2.INTER_LINEAR)
                    if track_moving_court and (samples % 5 == 0 or cur_points is None):
                        if anchor_top_f is not None and anchor_points is not None:
                            gray_f = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                            strip = gray_f[:anchor_top_f.shape[0], :anchor_top_f.shape[1]]
                            if strip.shape == anchor_top_f.shape:
                                (dx, dy), resp = cv2.phaseCorrelate(anchor_top_f, np.float32(strip), anchor_hann)
                                if resp >= 0.16 and math.hypot(dx, dy) <= frame.shape[1] * 0.35:
                                    inv_sc = orig_w_f / frame.shape[1]
                                    cur_points = [[round(p[0] + dx * inv_sc, 1), round(p[1] + dy * inv_sc, 1)] for p in anchor_points]
                                    try:
                                        cur_transform = court_homography(cur_points, court)
                                    except ValueError:
                                        pass
                        else:
                            ref_pts = anchor_points if anchor_points is not None else cur_points
                            ref_g = anchor_gray if anchor_gray is not None else prev_court_gray
                            adj, new_g = adjust_court_for_motion(frame, prev_points=ref_pts, court=court, prev_gray=ref_g)
                            prev_court_gray = new_g
                            if anchor_gray is None and adj.get('available') and adj.get('points'):
                                anchor_points = adj['points']
                                anchor_gray = new_g
                            if adj.get('available') and adj.get('points'):
                                next_pts = adj['points']
                                inv_sc = orig_w_f / frame.shape[1]
                                scaled_back = [[round(px * inv_sc, 1), round(py * inv_sc, 1)] for px, py in next_pts] if orig_w_f > frame.shape[1] else next_pts
                                if cur_points is None or any(abs(scaled_back[i][0] - cur_points[i][0]) > 0.2 or abs(scaled_back[i][1] - cur_points[i][1]) > 0.2 for i in range(4)):
                                    cur_points = scaled_back
                                    try:
                                        cur_transform = court_homography(cur_points, court)
                                    except ValueError:
                                        pass
                    ts_ms = max(last_ts_ms + 1, round(timestamp))
                    last_ts_ms = ts_ms
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    result = model.detect_for_video(image, ts_ms)
                    samples += 1
                    poses = getattr(result, 'pose_landmarks', None) or []
                    if poses:
                        if len(poses) > 1:
                            multi_person += 1
                        selected = []
                        if is_locked:
                            picked = _select_locked_pose(poses, lock_state)
                            if picked is not None:
                                selected = [(1, picked[0])]
                        elif is_doubles_multi:
                            picked_list, prev_slots = _select_doubles_poses(poses, metadata, cur_transform, court, prev_slots)
                            selected = [(slot_id, idx) for slot_id, idx, _ in picked_list]
                        else:
                            idx, cand_center = _select_primary_pose(result, metadata, cur_transform, court, prev_center)
                            if idx is not None:
                                _, _, cand_area, _ = _pose_torso_center(poses[idx])
                                if prev_center is not None and prev_area and prev_area > 0.008:
                                    jump = math.hypot(cand_center[0] - prev_center[0], cand_center[1] - prev_center[1])
                                    if cand_area < prev_area * 0.34 and jump > 0.28:
                                        idx = None
                                if idx is not None:
                                    prev_center = cand_center
                                    prev_area = cand_area if prev_area is None else (prev_area * 0.8 + cand_area * 0.2)
                                    selected = [(1, idx)]

                        if selected:
                            players_out = []
                            primary_payload = None
                            primary_landmarks = None
                            for slot_id, idx in selected:
                                lm = result.pose_landmarks[idx]
                                wlm = result.pose_world_landmarks[idx]
                                pl = _extract_pose_payload(
                                    lm, wlm, metadata, cur_transform, court, joints,
                                    hip_offset_state=hip_states.setdefault(slot_id, {'dx': None, 'dy': None}),
                                )
                                players_out.append({
                                    'id': slot_id,
                                    'kp': pl['kp'],
                                    'knee': pl['knee'],
                                    'elbow': pl['elbow'],
                                    'foot_m': pl['foot_m'],
                                })
                                if slot_id == 1:
                                    primary_payload = pl
                                    primary_landmarks = lm

                            if players_out:
                                detected += 1
                            if cur_transform is not None and primary_payload is not None and primary_payload['projected'] is not None:
                                in_court, px, py = primary_payload['projected']
                                if in_court:
                                    ground_samples.append((timestamp / 1000, px, py))
                                else:
                                    ground_samples.append((timestamp / 1000, float('nan'), float('nan')))
                            if primary_landmarks is not None and all(primary_landmarks[i].visibility >= .65 for i in [11, 12, 23, 24, 31, 32]):
                                shoulder_y = (primary_landmarks[11].y + primary_landmarks[12].y) / 2
                                hip_y = (primary_landmarks[23].y + primary_landmarks[24].y) / 2
                                low_foot_y = max(primary_landmarks[31].y, primary_landmarks[32].y)
                                torso_y = hip_y - shoulder_y
                                span_y = low_foot_y - shoulder_y
                                if torso_y > 0.04 and span_y > 0.05:
                                    vertical_samples.append((timestamp / 1000, hip_y, low_foot_y, torso_y, span_y))
                            if primary_payload is not None:
                                for key, val in primary_payload['angles'].items():
                                    values[key].append(val)

                            player_boxes = []
                            for pl_lm in poses:
                                _, _, _, box = _pose_torso_center(pl_lm)
                                player_boxes.append(box)
                            shuttle_pt = shuttle_tracker.update(frame, t_sec=timestamp / 1000.0, player_boxes=player_boxes)

                            entry = {
                                't': round(timestamp / 1000.0, 3),
                                'kp': primary_payload['kp'] if primary_payload else {},
                                'knee': primary_payload['knee'] if primary_payload else None,
                                'elbow': primary_payload['elbow'] if primary_payload else None,
                                'foot_m': primary_payload['foot_m'] if primary_payload else None,
                            }
                            if shuttle_pt is not None:
                                entry['shuttle'] = shuttle_pt
                            if is_doubles_multi:
                                entry['players'] = players_out
                            if track_moving_court and cur_points:
                                entry['court_pts'] = [[round(float(px), 1), round(float(py), 1)] for px, py in cur_points]
                            track_samples.append(entry)
                index += 1
        return samples, detected, multi_person, ground_samples, vertical_samples, values, track_samples
    finally:
        capture.release()


_live_pose_lock = threading.Lock()
_live_pose_model = None
_live_court_state = {'gray': None, 'ts': 0.0}
_live_shuttle_tracker = None
_STICK_LANDMARK_IDS = (0, *range(11, 33))
BODY_ANGLE_JOINTS = {
    'left_shoulder': (23, 11, 13), 'right_shoulder': (24, 12, 14),
    'left_elbow': (11, 13, 15), 'right_elbow': (12, 14, 16),
    'left_wrist': (13, 15, 19), 'right_wrist': (14, 16, 20),
    'left_hip': (11, 23, 25), 'right_hip': (12, 24, 26),
    'left_knee': (23, 25, 27), 'right_knee': (24, 26, 28),
    'left_ankle': (25, 27, 31), 'right_ankle': (26, 28, 32),
}


def _get_live_pose_model():
    global _live_pose_model
    if _live_pose_model is None:
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path(prefer_full=True))),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=4,
            min_pose_detection_confidence=0.24,
            min_pose_presence_confidence=0.24,
            min_tracking_confidence=0.24,
        )
        _live_pose_model = vision.PoseLandmarker.create_from_options(options)
    return _live_pose_model


def detect_live_pose(frame_bytes, points=None, court='doubles', target=None, auto_court=False):
    """Detect player stick keypoints (or both doubles players), angles, foot position, and optional moving court adjustment."""
    if not available():
        return {'available': False, 'detected': False, 'reason': 'Live pose tracking is unavailable.'}
    import time
    import cv2
    import mediapipe as mp
    import numpy as np

    arr = np.frombuffer(frame_bytes, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        raise ValueError('Could not decode camera frame.')

    orig_h, orig_w = frame.shape[:2]
    metadata = {'width': orig_w, 'height': orig_h}
    court_info = {}
    if auto_court:
        from .calibration import adjust_court_for_motion
        now_m = time.monotonic()
        tiny_top = cv2.resize(cv2.cvtColor(frame[:max(8, orig_h // 4), :], cv2.COLOR_BGR2GRAY), (64, 18), interpolation=cv2.INTER_AREA)
        with _live_pose_lock:
            same_session = (now_m - _live_court_state['ts'] <= 1.2)
            prev_tiny = _live_court_state.get('tiny') if same_session else None
            prev_g = _live_court_state['gray'] if same_session else None
            skip_stationary = (
                points is not None
                and prev_tiny is not None
                and prev_tiny.shape == tiny_top.shape
                and float(np.mean(cv2.absdiff(tiny_top, prev_tiny))) < 4.5
            )
        if not skip_stationary:
            adj, new_g = adjust_court_for_motion(frame, prev_points=points, court=court, prev_gray=prev_g)
            with _live_pose_lock:
                _live_court_state['gray'] = new_g
                _live_court_state['tiny'] = tiny_top
                _live_court_state['ts'] = now_m
            if adj.get('available') and adj.get('points'):
                points = adj['points']
                court_info = {
                    'court_points': points,
                    'court_adjusted': bool(adj.get('changed')),
                    'court_confidence': adj.get('confidence'),
                }
        else:
            with _live_pose_lock:
                _live_court_state['ts'] = now_m

    transform = None
    if points is not None:
        try:
            from .calibration import validate_corners
            from .physics import court_homography
            validated = validate_corners(points)
            transform = court_homography(validated, court)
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

    poses = getattr(result, 'pose_landmarks', None) or []
    is_locked = isinstance(target, dict) and target.get('mode') == 'single' and 'x' in target and 'y' in target
    if not poses:
        return {'available': True, 'detected': False, 'locked': is_locked, 'players': [], **court_info}

    joints = BODY_ANGLE_JOINTS
    selected = []
    if is_locked:
        lock_state = {
            'x': float(target['x']),
            'y': float(target['y']),
            'area': float(target['area']) if target.get('area') is not None else None,
            'missed': int(target.get('missed', 0)),
        }
        picked = _select_locked_pose(poses, lock_state)
        if picked is None:
            return {'available': True, 'detected': False, 'locked': True, 'players': [], **court_info}
        selected = [(1, picked[0])]
    elif court == 'doubles':
        prev_slots = [
            tuple(target['slots'][0]) if (isinstance(target, dict) and isinstance(target.get('slots'), list) and len(target['slots']) >= 1 and target['slots'][0]) else None,
            tuple(target['slots'][1]) if (isinstance(target, dict) and isinstance(target.get('slots'), list) and len(target['slots']) >= 2 and target['slots'][1]) else None,
        ]
        picked_list, _ = _select_doubles_poses(poses, metadata, transform, court, prev_slots)
        selected = [(slot_id, idx) for slot_id, idx, _ in picked_list]
    else:
        idx, _ = _select_primary_pose(result, metadata, transform, court, None)
        if idx is not None:
            selected = [(1, idx)]

    global _live_shuttle_tracker
    if _live_shuttle_tracker is None:
        from .shuttle import ShuttleTracker
        _live_shuttle_tracker = ShuttleTracker()
    player_boxes = []
    for pl_lm in poses:
        _, _, _, box = _pose_torso_center(pl_lm)
        player_boxes.append(box)
    shuttle_pt = _live_shuttle_tracker.update(bgr, t_sec=time.monotonic(), player_boxes=player_boxes)

    if not selected:
        return {'available': True, 'detected': False, 'locked': is_locked, 'players': [], 'shuttle': shuttle_pt, **court_info}

    players = []
    for slot_id, idx in selected:
        pl = _extract_pose_payload(result.pose_landmarks[idx], result.pose_world_landmarks[idx], metadata, transform, court, joints)
        players.append({
            'id': slot_id,
            'keypoints': pl['kp'],
            'angles': pl['angles'],
            'foot_m': pl['foot_m'],
            'center': pl['center'],
            'area': round(float(lock_state['area']), 5) if (is_locked and lock_state.get('area') is not None) else None,
        })

    primary = players[0]
    return {
        'available': True,
        'detected': True,
        'locked': is_locked,
        'keypoints': primary['keypoints'],
        'angles': primary['angles'],
        'foot_m': primary['foot_m'],
        'players': players,
        'shuttle': shuttle_pt,
        **court_info,
    }


def _auto_detect_calibration_from_video(path, total, court):
    """Sample frames from video to auto-calibrate court corners when no calibration was supplied."""
    import cv2
    from .calibration import detect_court_corners_multiframe

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return None
    frames_bytes = []
    try:
        for ratio in (0.10, 0.42, 0.72):
            pos = max(0, min(total - 1, int(total * ratio)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0:
                ok_e, buf = cv2.imencode('.jpg', frame)
                if ok_e:
                    frames_bytes.append(buf.tobytes())
    finally:
        cap.release()
    if not frames_bytes:
        return None
    det = detect_court_corners_multiframe(frames_bytes, court=court)
    if det.get('available') and (det.get('confidence') or 0) >= 55 and (det.get('line_error_px') or 99.0) <= 3.0:
        return {'points': det['points'], 'validated': False, 'confidence': det.get('confidence'), 'line_error_px': det.get('line_error_px')}
    return None


def _repair_track_swaps_and_outliers(track_samples):
    """Fix left/right limb cross-swaps (>~70px reversal) and isolated single-frame keypoint jumps."""
    n = len(track_samples)
    if n < 2:
        return
    swap_pairs = (('27', '28'), ('25', '26'), ('23', '24'), ('15', '16'), ('13', '14'), ('11', '12'))
    for i in range(1, n):
        dt = track_samples[i]['t'] - track_samples[i - 1]['t']
        if dt <= 0 or dt > 0.35:
            continue
        prev_kp = track_samples[i - 1]['kp']
        cur_kp = track_samples[i]['kp']
        for l_id, r_id in swap_pairs:
            lp, rp = prev_kp.get(l_id), prev_kp.get(r_id)
            lc, rc = cur_kp.get(l_id), cur_kp.get(r_id)
            if not (lp and rp and lc and rc):
                continue
            if min(lp[2], rp[2], lc[2], rc[2]) < 0.15:
                continue
            d_ll = math.hypot(lc[0] - lp[0], lc[1] - lp[1])
            d_rr = math.hypot(rc[0] - rp[0], rc[1] - rp[1])
            d_lr = math.hypot(lc[0] - rp[0], lc[1] - rp[1])
            d_rl = math.hypot(rc[0] - lp[0], rc[1] - lp[1])
            if (d_lr + d_rl + 0.045) < (d_ll + d_rr) and max(d_ll, d_rr) > 0.055:
                cur_kp[l_id], cur_kp[r_id] = rc, lc

    if n < 3:
        return
    for i in range(1, n - 1):
        dt1 = track_samples[i]['t'] - track_samples[i - 1]['t']
        dt2 = track_samples[i + 1]['t'] - track_samples[i]['t']
        if dt1 <= 0 or dt2 <= 0 or (dt1 + dt2) > 0.6:
            continue
        pk, ck, nk = track_samples[i - 1]['kp'], track_samples[i]['kp'], track_samples[i + 1]['kp']
        alpha = dt1 / (dt1 + dt2)
        for k in list(ck.keys()):
            pv, cv_val, nv = pk.get(k), ck.get(k), nk.get(k)
            if pv and cv_val and nv and min(pv[2], cv_val[2], nv[2]) >= 0.12:
                d_pn = math.hypot(nv[0] - pv[0], nv[1] - pv[1])
                d_pc = math.hypot(cv_val[0] - pv[0], cv_val[1] - pv[1])
                d_cn = math.hypot(nv[0] - cv_val[0], nv[1] - cv_val[1])
                if d_pn <= 0.075 and d_pc > 0.12 and d_cn > 0.12:
                    ck[k] = [
                        round(pv[0] + (nv[0] - pv[0]) * alpha, 4),
                        round(pv[1] + (nv[1] - pv[1]) * alpha, 4),
                        round(min(pv[2], nv[2]), 2),
                    ]


def _smooth_track_stream(items):
    """Repair limb swaps, motion-adaptive smooth keypoints & ground feet, and compute zero-lag speed."""
    n_trk = len(items)
    if not n_trk:
        return
    _repair_track_swaps_and_outliers(items)
    if n_trk >= 5:
        raw_kps = [item['kp'] for item in items]
        raw_feet = [item.get('foot_m') for item in items]
        weights_steady = (1.0, 4.0, 6.0, 4.0, 1.0)
        weights_fast = (0.0, 1.0, 3.0, 1.0, 0.0)
        for idx_s in range(2, n_trk - 2):
            if items[idx_s + 2]['t'] - items[idx_s - 2]['t'] > 0.85:
                continue
            kp_c = raw_kps[idx_s]
            kp_p, kp_n = raw_kps[idx_s - 1], raw_kps[idx_s + 1]
            smoothed_kp = {}
            for k, cv_val in kp_c.items():
                if cv_val[2] < 0.12:
                    smoothed_kp[k] = cv_val
                    continue
                pv_nb, nv_nb = kp_p.get(k), kp_n.get(k)
                fast_thresh = 0.018 if k in ('13', '14', '15', '16', '19', '20') else 0.032
                fast = (
                    pv_nb and nv_nb and pv_nb[2] >= 0.15 and nv_nb[2] >= 0.15
                    and math.hypot(nv_nb[0] - pv_nb[0], nv_nb[1] - pv_nb[1]) > fast_thresh
                )
                wts = weights_fast if fast else weights_steady
                sx = sy = wsum = 0.0
                for off, wt in zip((-2, -1, 0, 1, 2), wts):
                    if wt <= 0.0:
                        continue
                    nb = raw_kps[idx_s + off].get(k)
                    if nb and nb[2] >= 0.12 and math.hypot(nb[0] - cv_val[0], nb[1] - cv_val[1]) <= 0.18:
                        sx += nb[0] * wt
                        sy += nb[1] * wt
                        wsum += wt
                if wsum > 0:
                    smoothed_kp[k] = [round(sx / wsum, 4), round(sy / wsum, 4), cv_val[2]]
                else:
                    smoothed_kp[k] = cv_val
            items[idx_s]['kp'] = smoothed_kp

            fc = raw_feet[idx_s]
            if fc:
                fx = fy = fw = 0.0
                for off, wt in zip((-2, -1, 0, 1, 2), weights_steady):
                    fn = raw_feet[idx_s + off]
                    if fn and math.hypot(fn[0] - fc[0], fn[1] - fc[1]) <= 1.2:
                        fx += fn[0] * wt
                        fy += fn[1] * wt
                        fw += wt
                if fw > 0:
                    items[idx_s]['foot_m'] = [round(fx / fw, 3), round(fy / fw, 3)]


def _apply_speed_windows(track, windows):
    """Attach the measured court speed for each accepted time window."""
    index = 0
    for item in track:
        timestamp = item['t']
        while index < len(windows) and timestamp > windows[index][1]:
            index += 1
        if index < len(windows) and windows[index][0] <= timestamp:
            item['speed_kmh'] = round(windows[index][2], 1)
        else:
            item.pop('speed_kmh', None)


def _video_has_camera_motion(path, total):
    """Detect camera panning/tilting via FFT phase correlation on upper static background strips."""
    import cv2
    import numpy as np

    if total < 20:
        return False
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return False
    top_strips = []
    try:
        for frac in (0.08, 0.32, 0.56, 0.80):
            idx = max(0, min(total - 1, int(total * frac)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            scale = max(1.0, frame.shape[1] / 480.0)
            rw = max(1, int(round(frame.shape[1] / scale)))
            rh = max(1, int(round(frame.shape[0] / scale)))
            small = cv2.resize(frame, (rw, rh), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            top_strips.append(gray[:max(32, int(rh * 0.28)), :])
    finally:
        cap.release()
    if len(top_strips) < 2:
        return False
    base_f = np.float32(top_strips[0])
    hann = cv2.createHanningWindow((base_f.shape[1], base_f.shape[0]), cv2.CV_32F)
    for strip in top_strips[1:]:
        (dx, dy), resp = cv2.phaseCorrelate(base_f, np.float32(strip), hann)
        shift = math.hypot(dx, dy)
        if resp >= 0.20 and shift >= 4.0:
            return True
        if resp < 0.08:
            return True
    return False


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

    target = calibration.get('target') if isinstance(calibration, dict) else None
    is_locked = isinstance(target, dict) and target.get('mode') == 'single' and 'x' in target and 'y' in target
    is_doubles_multi = (court == 'doubles' and not is_locked)

    auto_calibration = None
    if not (calibration and isinstance(calibration, dict) and calibration.get('points')):
        try:
            auto_calibration = _auto_detect_calibration_from_video(path, total, court)
            if auto_calibration:
                calibration = {**auto_calibration, **({'target': target} if target else {})}
        except Exception:
            auto_calibration = None

    points = None
    transform = None
    if calibration and calibration.get('points'):
        from .calibration import validate_corners
        from .physics import court_homography
        points = validate_corners(calibration.get('points'))
        w_f, h_f = metadata['width'], metadata['height']
        if any(x < -5 * w_f or x > 6 * w_f or y < -5 * h_f or y > 6.5 * h_f for x, y in points):
            raise ValueError('Calibration corners are too far outside this video frame.')
        transform = court_homography(points, court)

    moving_camera = False
    try:
        moving_camera = _video_has_camera_motion(path, total)
    except Exception:
        moving_camera = False

    anchor_top = None
    if moving_camera and points is not None:
        cap0 = cv2.VideoCapture(str(path))
        try:
            ok0, fr0 = cap0.read()
            if ok0 and fr0 is not None:
                sc0 = min(1.0, 480.0 / fr0.shape[1]) if fr0.shape[1] > 480 else 1.0
                rw0, rh0 = max(1, round(fr0.shape[1] * sc0)), max(1, round(fr0.shape[0] * sc0))
                sm0 = cv2.resize(fr0, (rw0, rh0), interpolation=cv2.INTER_AREA) if sc0 < 1.0 else fr0
                anchor_top = cv2.cvtColor(sm0, cv2.COLOR_BGR2GRAY)[:max(24, int(rh0 * 0.28)), :]
        finally:
            cap0.release()

    dur_s = total / fps
    target_fps = 16 if dur_s <= 60 else (12 if dur_s <= 180 else 10)
    prefer_full = (dur_s <= 120)
    step = max(1, math.ceil(fps / target_fps))
    joints = BODY_ANGLE_JOINTS


    progress(8)
    progress_lock = threading.Lock()
    state = {'done': 0, 'pct': 7}
    cancel_event = threading.Event()

    def on_step(delta):
        with progress_lock:
            state['done'] = min(total, state['done'] + delta)
            pct = min(95, 8 + int(state['done'] / total * 87))
            if pct > state['pct']:
                state['pct'] = pct
                return bool(progress(pct))
        return True

    workers = 1 if (is_locked or total < 240) else min(4, max(1, os.cpu_count() or 2))
    if workers == 1:
        chunk = _analyze_chunk(
            path, 0, total, step, metadata, transform, court, joints, total,
            cancel_event, on_step, False, target, points, moving_camera, anchor_top, prefer_full,
        )
        if cancel_event.is_set() or chunk is None:
            return None, None
        samples, detected, multi_person, ground_samples, vertical_samples, values, track_samples = chunk
    else:
        boundaries = [round(i * total / workers) for i in range(workers + 1)]
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(
                        _analyze_chunk, path, boundaries[w], boundaries[w + 1], step,
                        metadata, transform, court, joints, total, cancel_event, on_step,
                        True, target, points, moving_camera, anchor_top, prefer_full,
                    )
                    for w in range(workers)
                ]
                chunks = [f.result() for f in futures]
        except _SeekFallback:
            chunk = _analyze_chunk(
                path, 0, total, step, metadata, transform, court, joints, total,
                cancel_event, on_step, False, target, points, moving_camera, anchor_top, prefer_full,
            )
            chunks = [chunk] if chunk is not None else []
        if cancel_event.is_set() or not chunks or any(c is None for c in chunks):
            return None, None
        samples = sum(c[0] for c in chunks)
        detected = sum(c[1] for c in chunks)
        multi_person = sum(c[2] for c in chunks)
        ground_samples = [g for c in chunks for g in c[3]]
        vertical_samples = [v for c in chunks for v in c[4]]
        values = {key: [val for c in chunks for val in c[5][key]] for key in joints}
        track_samples = [t for c in chunks for t in c[6]]

    _smooth_track_stream(track_samples)
    if track_samples:
        ground_samples = [
            (item['t'], item['foot_m'][0], item['foot_m'][1]) if item.get('foot_m') else (item['t'], float('nan'), float('nan'))
            for item in track_samples
        ]
    from .movement import summarize_movement
    _, jump_intervals = _jump_events(vertical_samples, player_height_cm=player_height_cm)
    speed_windows = []
    max_sample_gap = min(.6, 1.8 * step / fps)
    if is_doubles_multi and track_samples:
        by_player = {1: [], 2: []}
        for frame_entry in track_samples:
            t_val = frame_entry['t']
            for pl in frame_entry.get('players') or []:
                pl['t'] = t_val
                by_player.setdefault(pl['id'], []).append(pl)
        for pid_items in by_player.values():
            _smooth_track_stream(pid_items)
            player_windows = []
            player_ground = [(p['t'], *(p.get('foot_m') or (float('nan'), float('nan')))) for p in pid_items]
            if transform is not None:
                summarize_movement(player_ground, airborne_intervals=jump_intervals if pid_items is by_player[1] else None, speed_windows=player_windows, max_sample_gap=max_sample_gap)
            _apply_speed_windows(pid_items, player_windows)
            for pl in pid_items:
                pl.pop('t', None)

    if not samples:
        raise ValueError('Video could not be decoded.')
    summary = {}
    for key, angles in values.items():
        ordered = sorted(angle for angle in angles if math.isfinite(angle))
        if len(ordered) < 3:
            continue
        trim = int(len(ordered) * .05)
        summary[key] = {
            'mean_degrees': round(sum(ordered) / len(ordered), 1),
            'min_degrees': round(ordered[trim], 1),
            'max_degrees': round(ordered[-1 - trim], 1),
            'samples': len(ordered),
        }
    movement = summarize_movement(ground_samples, court=court, airborne_intervals=jump_intervals, speed_windows=speed_windows, max_sample_gap=max_sample_gap) if transform is not None else {'available': False, 'reason': 'Calibrate the four court corners to estimate distance and speed.'}
    if movement.get('available'):
        movement['tracked_percent'] = round(min(100, movement['tracked_seconds'] / dur_s * 100), 1)
    _apply_speed_windows(track_samples, speed_windows)
    jump = estimate_jumps(vertical_samples, player_height_cm=player_height_cm)
    from .shuttle import detect_shuttle_strokes
    strokes = detect_shuttle_strokes(track_samples)
    note_mode = (
        'Target lock stayed strictly on your chosen player without switching.'
        if is_locked
        else ('In doubles, both court players are tracked unless you lock one target.' if is_doubles_multi else 'When multiple people are detected, the primary player is tracked.')
    )
    payload = {'movement': movement, 'jump': jump, 'strokes': strokes, 'shuttle_speed': {'available': False, 'reason': 'Requires a dedicated shuttle detector and calibrated multi-camera or sensor measurements for reliable 3D speed.'}, 'source': 'backend', 'model': 'Shuttle Sense Pose Analysis', 'validated': False, 'calibration_required': False, 'sampled_frames': samples, 'pose_frames': detected, 'multi_person_frames': multi_person, 'pose_detection_percent': round(detected / samples * 100, 1), 'joint_angles': summary, 'track': track_samples, 'auto_calibration': auto_calibration, 'limitations': f'Fixed camera recommended. {note_mode} Court distance, speed, and jump height are estimates affected by foot visibility, camera distortion, and calibration. No shuttle-speed measurements.', 'message': 'Pose analysis complete.' if detected else 'No person detected. Use a clear, well-lit full-body video.'}
    payload['overall_score'] = compute_session_score(payload)
    return metadata, payload


_STICK_BONES_CV = (
    ('27', '25'), ('25', '23'),
    ('28', '26'), ('26', '24'),
    ('23', '24'), ('11', '12'),
    ('23', '11'), ('24', '12'),
    ('11', '13'), ('13', '15'),
    ('12', '14'), ('14', '16'),
    ('15', '17'), ('15', '19'), ('15', '21'),
    ('16', '18'), ('16', '20'), ('16', '22'),
    ('27', '29'), ('29', '31'), ('31', '27'),
    ('28', '30'), ('30', '32'), ('32', '28'),
)
_STICK_JOINTS_CV = tuple(map(str, _STICK_LANDMARK_IDS))


def tracked_video_path(source_path):
    p = Path(source_path)
    return p.with_name(f'{p.stem}.tracked.mp4')


def _catmull_rom(p0, p1, p2, p3, t):
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def _interpolate_pose_dict(prev_s, cur, nxt, next2_s, alpha):
    kp = {}
    pkp, ckp, nkp, n2kp = (prev_s or {}).get('kp') or {}, (cur or {}).get('kp') or {}, (nxt or {}).get('kp') or {}, (next2_s or {}).get('kp') or {}
    for k, cv_val in ckp.items():
        nv = nkp.get(k)
        if nv is not None and cv_val[2] >= 0.12 and nv[2] >= 0.12:
            pv = pkp.get(k)
            n2v = n2kp.get(k)
            p0x = pv[0] if (pv is not None and pv[2] >= 0.12) else cv_val[0]
            p0y = pv[1] if (pv is not None and pv[2] >= 0.12) else cv_val[1]
            p3x = n2v[0] if (n2v is not None and n2v[2] >= 0.12) else nv[0]
            p3y = n2v[1] if (n2v is not None and n2v[2] >= 0.12) else nv[1]
            ix = max(0.0, min(1.0, _catmull_rom(p0x, cv_val[0], nv[0], p3x, alpha)))
            iy = max(0.0, min(1.0, _catmull_rom(p0y, cv_val[1], nv[1], p3y, alpha)))
            kp[k] = [ix, iy, min(cv_val[2], nv[2])]
        else:
            kp[k] = cv_val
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
    out = {'kp': kp, 'knee': knee, 'speed_kmh': spd}
    if 'id' in cur:
        out['id'] = cur['id']
    return out


def _interpolate_track_sample(track, idx, t_sec):
    """Smooth Catmull-Rom keypoint interpolation between neighboring tracked samples near t_sec."""
    if not track:
        return idx, None
    while idx + 1 < len(track) and track[idx + 1]['t'] <= t_sec:
        idx += 1
    cur = track[idx]
    if abs(cur['t'] - t_sec) > 0.45 and (idx + 1 >= len(track) or abs(track[idx + 1]['t'] - t_sec) > 0.45):
        return idx, None
    nxt = track[idx + 1] if idx + 1 < len(track) else None
    if nxt is not None and 0.0 < (nxt['t'] - cur['t']) <= 0.35 and cur['t'] <= t_sec <= nxt['t']:
        alpha = (t_sec - cur['t']) / (nxt['t'] - cur['t'])
        prev_s = track[idx - 1] if idx > 0 and (cur['t'] - track[idx - 1]['t']) <= 0.35 else cur
        next2_s = track[idx + 2] if idx + 2 < len(track) and (track[idx + 2]['t'] - nxt['t']) <= 0.35 else nxt
        out = _interpolate_pose_dict(prev_s, cur, nxt, next2_s, alpha)
        c_sh = cur.get('shuttle')
        n_sh = nxt.get('shuttle')
        if c_sh and n_sh and math.hypot(n_sh[0] - c_sh[0], n_sh[1] - c_sh[1]) <= 0.25:
            out['shuttle'] = [c_sh[0] + (n_sh[0] - c_sh[0]) * alpha, c_sh[1] + (n_sh[1] - c_sh[1]) * alpha, min(c_sh[2], n_sh[2])]
        elif c_sh and alpha < 0.5:
            out['shuttle'] = c_sh
        elif n_sh and alpha >= 0.5:
            out['shuttle'] = n_sh
        if cur.get('court_pts'):
            c_pts = cur['court_pts']
            n_pts = nxt.get('court_pts')
            if n_pts and len(c_pts) == 4 and len(n_pts) == 4:
                out['court_pts'] = [[c_pts[i][0] + (n_pts[i][0] - c_pts[i][0]) * alpha, c_pts[i][1] + (n_pts[i][1] - c_pts[i][1]) * alpha] for i in range(4)]
            else:
                out['court_pts'] = c_pts
        if cur.get('players'):
            by_prev = {p['id']: p for p in (prev_s.get('players') or [])}
            by_nxt = {p['id']: p for p in (nxt.get('players') or [])}
            by_n2 = {p['id']: p for p in (next2_s.get('players') or [])}
            players_interp = []
            for pc in cur['players']:
                pid = pc['id']
                pn = by_nxt.get(pid)
                if pn:
                    players_interp.append(_interpolate_pose_dict(by_prev.get(pid, pc), pc, pn, by_n2.get(pid, pn), alpha))
                else:
                    players_interp.append(pc)
            out['players'] = players_interp
        return idx, out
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
        trails = {}
        shuttle_trail = []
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

                track_idx, sample = _interpolate_track_sample(sorted_track, track_idx, t_sec)
                frame_corners, frame_segs = corners, court_segs
                if sample and sample.get('court_pts'):
                    dyn_c, dyn_s = _build_court_lines_for_video({'points': sample['court_pts']}, court, sx, sy)
                    if dyn_s:
                        frame_corners, frame_segs = dyn_c, dyn_s
                if frame_segs:
                    for p1, p2, is_net in frame_segs:
                        cv2.line(frame, p1, p2, (255, 232, 102), 2 if is_net else 1, cv2.LINE_AA)
                    for cp in frame_corners:
                        if -20 <= cp[0] <= target_w + 20 and -20 <= cp[1] <= target_h + 20:
                            cv2.circle(frame, cp, 5, (140, 242, 211), -1, cv2.LINE_AA)
                            cv2.circle(frame, cp, 5, (30, 37, 13), 1, cv2.LINE_AA)

                players_to_draw = (sample.get('players') or [sample]) if sample else []
                for p_entry in players_to_draw:
                    kp = p_entry.get('kp') if p_entry else None
                    if not kp:
                        continue
                    pid = int(p_entry.get('id', 1))
                    primary_bgr = (140, 242, 211) if pid == 1 else (255, 232, 102)
                    joint_bgr = (255, 232, 102) if pid == 1 else (140, 242, 211)

                    def pt(jid):
                        v = kp.get(jid)
                        return (int(round(v[0] * target_w)), int(round(v[1] * target_h))) if (v and v[2] >= 0.12) else None

                    l_ank, r_ank = pt('27'), pt('28')
                    trail = trails.setdefault(pid, [])
                    if l_ank and r_ank:
                        foot_mid = ((l_ank[0] + r_ank[0]) // 2, (l_ank[1] + r_ank[1]) // 2)
                        trail.append((t_sec, foot_mid))
                    trail = [(ts, xy) for ts, xy in trail if t_sec - ts <= 1.8]
                    trails[pid] = trail
                    for i in range(1, len(trail)):
                        cv2.line(frame, trail[i - 1][1], trail[i][1], primary_bgr, 3, cv2.LINE_AA)

                    for a_id, b_id in _STICK_BONES_CV:
                        a, b = pt(a_id), pt(b_id)
                        if a and b:
                            cv2.line(frame, a, b, (30, 37, 13), 5, cv2.LINE_AA)
                            cv2.line(frame, a, b, primary_bgr, 2, cv2.LINE_AA)

                    head, l_sh, r_sh = pt('0'), pt('11'), pt('12')
                    if head and l_sh and r_sh:
                        neck = ((l_sh[0] + r_sh[0]) // 2, (l_sh[1] + r_sh[1]) // 2)
                        cv2.line(frame, neck, head, primary_bgr, 2, cv2.LINE_AA)

                    for jid in _STICK_JOINTS_CV:
                        jp = pt(jid)
                        if jp:
                            if jid == '0':
                                cv2.circle(frame, jp, 7, primary_bgr, -1, cv2.LINE_AA)
                                cv2.circle(frame, jp, 7, (30, 37, 13), 1, cv2.LINE_AA)
                            else:
                                cv2.circle(frame, jp, 3, joint_bgr, -1, cv2.LINE_AA)

                    if head and p_entry.get('speed_kmh') is not None:
                        tag = f"{p_entry['speed_kmh']:.1f} km/h"
                        tx = max(8, min(target_w - 130, head[0] + 12))
                        ty = max(36, head[1] - 10)
                        cv2.rectangle(frame, (tx, ty - 18), (min(target_w - 6, tx + len(tag) * 7 + 14), ty + 4), (30, 37, 13), -1)
                        cv2.putText(frame, tag, (tx + 6, ty - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, primary_bgr, 1, cv2.LINE_AA)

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
