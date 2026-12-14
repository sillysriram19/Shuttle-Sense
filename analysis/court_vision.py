"""Computer-vision court line detection, multi-line verification, and sub-pixel calibration."""
import math
from .calibration import validate_corners


# Official BWF badminton court dimensions in metres (origin = near-left corner).
COURT_LENGTH_M = 13.40
SINGLES_WIDTH_M = 5.18
DOUBLES_WIDTH_M = 6.10
NET_Y_M = 6.70
SHORT_SERVICE_OFFSET_M = 1.98
DOUBLES_LONG_SERVICE_INSET_M = 0.76
SINGLES_SIDE_INSET_M = 0.46


def official_court_segments(court='doubles'):
    """Return official BWF court line segments as (x1, y1, x2, y2, weight) in metres."""
    w = SINGLES_WIDTH_M if court == 'singles' else DOUBLES_WIDTH_M
    near_short = NET_Y_M - SHORT_SERVICE_OFFSET_M
    far_short = NET_Y_M + SHORT_SERVICE_OFFSET_M
    near_long = DOUBLES_LONG_SERVICE_INSET_M
    far_long = COURT_LENGTH_M - DOUBLES_LONG_SERVICE_INSET_M
    segments = [
        (0.0, 0.0, w, 0.0, 1.5),
        (w, 0.0, w, COURT_LENGTH_M, 1.5),
        (w, COURT_LENGTH_M, 0.0, COURT_LENGTH_M, 1.5),
        (0.0, COURT_LENGTH_M, 0.0, 0.0, 1.5),
        (0.0, near_short, w, near_short, 1.4),
        (0.0, far_short, w, far_short, 1.4),
        (w / 2.0, 0.0, w / 2.0, near_short, 1.2),
        (w / 2.0, far_short, w / 2.0, COURT_LENGTH_M, 1.2),
        (0.0, near_long, w, near_long, 1.0),
        (0.0, far_long, w, far_long, 1.0),
    ]
    if court != 'singles':
        segments.append((SINGLES_SIDE_INSET_M, 0.0, SINGLES_SIDE_INSET_M, COURT_LENGTH_M, 1.1))
        segments.append((w - SINGLES_SIDE_INSET_M, 0.0, w - SINGLES_SIDE_INSET_M, COURT_LENGTH_M, 1.1))
    return segments


def _extract_white_line_map(bgr_image):
    """Isolate bright painted court lines across green, blue, red, and wood floors."""
    import cv2
    import numpy as np

    hls = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HLS)
    l_chan = hls[:, :, 1]
    s_chan = hls[:, :, 2]

    # Dual-scale morphological white top-hat catches both near thick lines and far thin lines.
    top_small = cv2.morphologyEx(l_chan, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11)))
    top_large = cv2.morphologyEx(l_chan, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (23, 23)))
    combined = np.maximum(top_small, (top_large * 0.85).astype(np.uint8))

    # Slightly favor lower saturation (white/off-white paint) over bright colored jerseys.
    low_sat_weight = np.clip(1.15 - (s_chan.astype(np.float32) / 255.0) * 0.45, 0.70, 1.15)
    response = np.clip(combined.astype(np.float32) * low_sat_weight, 0, 255).astype(np.uint8)
    blurred = cv2.GaussianBlur(response, (3, 3), 0)
    hi = max(22.0, float(np.percentile(blurred, 93.5)))
    edges = cv2.Canny(blurred, hi * 0.42, hi)
    return response, edges


def _fit_merged_lines(segments, horiz=True, tol_pos=15.0, tol_angle=6.5):
    """Cluster collinear Hough segments and fit weighted infinite lines (vx, vy, x0, y0)."""
    import cv2
    import numpy as np

    groups = []
    for x1, y1, x2, y2, length, angle in segments:
        mid_x, mid_y = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        matched = None
        for g in groups:
            if abs(angle - g['angle']) <= tol_angle:
                ref_x, ref_y = g['ref']
                dist = abs(mid_y - ref_y) if horiz else abs(mid_x - ref_x)
                if dist <= tol_pos:
                    matched = g
                    break
        if matched is None:
            groups.append({'pts': [(x1, y1), (x2, y2)], 'len': length, 'angle': angle, 'ref': (mid_x, mid_y)})
        else:
            matched['pts'].extend([(x1, y1), (x2, y2)])
            w_old = matched['len']
            matched['len'] = w_old + length
            matched['angle'] = (matched['angle'] * w_old + angle * length) / matched['len']
            matched['ref'] = (
                (matched['ref'][0] * w_old + mid_x * length) / matched['len'],
                (matched['ref'][1] * w_old + mid_y * length) / matched['len'],
            )
    fitted = []
    for g in groups:
        arr = np.asarray(g['pts'], dtype=np.float32)
        vx, vy, x0, y0 = cv2.fitLine(arr, cv2.DIST_L2, 0, 0.01, 0.01).reshape(-1)
        fitted.append({'vx': float(vx), 'vy': float(vy), 'x0': float(x0), 'y0': float(y0), 'len': g['len'], 'ref': g['ref']})
    fitted.sort(key=lambda item: item['len'], reverse=True)
    return fitted


def _intersect_lines(l1, l2):
    det = l1['vx'] * l2['vy'] - l1['vy'] * l2['vx']
    if abs(det) < 1e-6:
        return None
    dx = l2['x0'] - l1['x0']
    dy = l2['y0'] - l1['y0']
    t = (dx * l2['vy'] - dy * l2['vx']) / det
    return [l1['x0'] + t * l1['vx'], l1['y0'] + t * l1['vy']]


_SAMPLE_CACHE = {}


def _court_sample_arrays(court):
    import numpy as np

    if court in _SAMPLE_CACHE:
        return _SAMPLE_CACHE[court]
    pts, nxt, weights = [], [], []
    for x1, y1, x2, y2, weight in official_court_segments(court):
        ts = np.linspace(0.06, 0.94, 14)
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy) or 1.0
        # Slight normal step in metres isn't constant in pixels, so sample two endpoints along segment for pixel normal
        for t in ts:
            pts.append([x1 + dx * float(t), y1 + dy * float(t)])
            nxt.append([x1 + dx * min(1.0, float(t) + 0.05 / seg_len), y1 + dy * min(1.0, float(t) + 0.05 / seg_len)])
            weights.append(weight)
    res = (
        np.asarray(pts, dtype=np.float32).reshape(-1, 1, 2),
        np.asarray(nxt, dtype=np.float32).reshape(-1, 1, 2),
        np.asarray(weights, dtype=np.float32),
        float(sum(weights)),
    )
    _SAMPLE_CACHE[court] = res
    return res


def _evaluate_court_homography(line_map, corners, court):
    """Vectorized scoring of a 4-corner quad against all official court lines."""
    import cv2
    import numpy as np

    w = SINGLES_WIDTH_M if court == 'singles' else DOUBLES_WIDTH_M
    dst = np.asarray(corners, dtype=np.float32)
    src = np.float32([[0.0, 0.0], [w, 0.0], [w, COURT_LENGTH_M], [0.0, COURT_LENGTH_M]])
    H = cv2.getPerspectiveTransform(src, dst)
    h_img, w_img = line_map.shape

    src_pts, nxt_pts, weights, _ = _court_sample_arrays(court)
    proj = cv2.perspectiveTransform(src_pts, H).reshape(-1, 2)
    proj_nxt = cv2.perspectiveTransform(nxt_pts, H).reshape(-1, 2)

    px = proj[:, 0]
    py = proj[:, 1]
    in_bounds = (px >= 4) & (px < w_img - 4) & (py >= 4) & (py < h_img - 4)
    if not np.any(in_bounds):
        return 0.0, 2.5

    px_b = px[in_bounds]
    py_b = py[in_bounds]
    w_b = weights[in_bounds]
    dv = proj_nxt[in_bounds] - proj[in_bounds]
    norms = np.hypot(dv[:, 0], dv[:, 1])
    norms = np.where(norms > 1e-6, norms, 1.0)
    nx = -dv[:, 1] / norms
    ny = dv[:, 0] / norms

    offsets = np.array([-2.0, -1.0, 0.0, 1.0, 2.0], dtype=np.float32)
    sx = np.clip(np.rint(px_b[:, None] + nx[:, None] * offsets[None, :]).astype(np.int32), 0, w_img - 1)
    sy = np.clip(np.rint(py_b[:, None] + ny[:, None] * offsets[None, :]).astype(np.int32), 0, h_img - 1)
    vals = line_map[sy, sx].astype(np.float32)
    best_idx = np.argmax(vals, axis=1)
    best_v = vals[np.arange(len(best_idx)), best_idx]
    best_d = np.abs(offsets[best_idx])

    avg_line_strength = float(np.sum(best_v * w_b) / max(1.0, float(np.sum(w_b))))
    strong = best_v > 24.0
    mean_err = float(np.mean(best_d[strong])) if np.any(strong) else 2.5
    return avg_line_strength, mean_err


def _refine_quad_by_line_alignment(line_map, corners, court, max_shift=8.0):
    """Coordinate-descent refinement of each corner within ±max_shift px to maximize court-line alignment."""
    best_pts = [list(p) for p in corners]
    best_strength, best_err = _evaluate_court_homography(line_map, best_pts, court)
    best_obj = best_strength - best_err * 6.0

    for step in (4.0, 2.0, 1.0, 0.5):
        if step > max_shift:
            continue
        improved = True
        iters = 0
        while improved and iters < 3:
            improved = False
            iters += 1
            for idx in range(4):
                orig_x, orig_y = best_pts[idx]
                for dx in (-step, 0.0, step):
                    for dy in (-step, 0.0, step):
                        if dx == 0.0 and dy == 0.0:
                            continue
                        cand = [list(p) for p in best_pts]
                        cand[idx] = [orig_x + dx, orig_y + dy]
                        try:
                            validate_corners(cand)
                        except ValueError:
                            continue
                        strength, err = _evaluate_court_homography(line_map, cand, court)
                        obj = strength - err * 6.0
                        if obj > best_obj + 0.15:
                            best_obj = obj
                            best_strength, best_err = strength, err
                            best_pts = cand
                            improved = True
    return best_pts, best_strength, best_err


def _extrapolate_near_baseline(far_l, mid_l, near_short_l, left_l, right_l, y_far_w, y_mid_w, y_short_w, rw, rh):
    """Solve 1D projective map from 3 horizontal court lines to extrapolate y_world=0 along sidelines."""
    cx = rw / 2.0
    l_center = {'vx': 0.0, 'vy': 1.0, 'x0': cx, 'y0': 0.0}
    pf = _intersect_lines(far_l, l_center)
    pm = _intersect_lines(mid_l, l_center)
    ps = _intersect_lines(near_short_l, l_center)
    if not all([pf, pm, ps]):
        return None
    pairs = [(y_far_w, pf[1]), (y_mid_w, pm[1]), (y_short_w, ps[1])]
    if not (pf[1] < pm[1] < ps[1]):
        return None
    # Solve (a*yw + b) / (c*yw + 1) = yp -> [yw, 1, -yw*yp] . [a, b, c] = yp
    import numpy as np
    A = np.array([[yw, 1.0, -yw * yp] for yw, yp in pairs], dtype=np.float64)
    B = np.array([yp for _, yp in pairs], dtype=np.float64)
    if abs(float(np.linalg.det(A))) < 1e-8:
        return None
    a, b, c = np.linalg.solve(A, B)
    y_near = float(b)  # y_world = 0 -> b / 1
    if not (ps[1] + rh * 0.05 < y_near <= rh * 2.2):
        return None
    # Intersect horizontal line at y_near with left_l and right_l
    near_h = {'vx': 1.0, 'vy': 0.0, 'x0': 0.0, 'y0': y_near}
    p0 = _intersect_lines(near_h, left_l)
    p1 = _intersect_lines(near_h, right_l)
    p2 = _intersect_lines(far_l, right_l)
    p3 = _intersect_lines(far_l, left_l)
    if not all([p0, p1, p2, p3]):
        return None
    return [p0, p1, p2, p3]


def _score_candidate_quad(line_map, pts, court, rw, rh, line_support, ang_diff=0.0):
    if ang_diff > 20.0:
        return None
    if any(x < -rw * 1.2 or x > rw * 2.2 or y < -rh * 0.2 or y > rh * 2.2 for x, y in pts):
        return None
    try:
        validate_corners(pts)
    except ValueError:
        return None
    near_w = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    far_w = math.hypot(pts[2][0] - pts[3][0], pts[2][1] - pts[3][1])
    if near_w <= far_w * 1.04 or far_w < rw * 0.16 or far_w < near_w * 0.14:
        return None
    area = abs(sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))) / 2.0
    if area < rw * rh * 0.08:
        return None
    center_x = sum(p[0] for p in pts) / 4.0
    center_penalty = abs(center_x - rw / 2.0) / rw
    inner_strength, err_px = _evaluate_court_homography(line_map, pts, court)
    score = inner_strength * 6.0 + line_support * 0.12 + min(1.5, area / (rw * rh)) * 90.0 - center_penalty * 200.0 - err_px * 140.0 - ang_diff * 12.0
    return score, err_px


def detect_court_corners(image_bytes, court='doubles'):
    """Detect the 4 outer court corners [near-left, near-right, far-right, far-left] from a frame."""
    import cv2
    import numpy as np

    if not image_bytes:
        return {'available': False, 'reason': 'No video frame provided.'}
    buf = np.frombuffer(image_bytes, dtype=np.uint8)
    frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        return {'available': False, 'reason': 'Could not decode video frame.'}

    orig_h, orig_w = frame.shape[:2]
    scale = max(1.0, orig_w / 960.0)
    rw = max(1, int(round(orig_w / scale)))
    rh = max(1, int(round(orig_h / scale)))
    small = cv2.resize(frame, (rw, rh), interpolation=cv2.INTER_AREA) if scale > 1.0 else frame

    line_map, edges = _extract_white_line_map(small)
    raw = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=32, minLineLength=max(22, int(rw * 0.05)), maxLineGap=28)
    if raw is None or len(raw) < 4:
        return {'available': False, 'reason': 'Not enough clear court lines found in this frame.'}

    horiz_segs, left_segs, right_segs = [], [], []
    for x1, y1, x2, y2 in raw.reshape(-1, 4):
        dx, dy = float(x2 - x1), float(y2 - y1)
        length = math.hypot(dx, dy)
        if length < 1:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        if ang > 90:
            ang -= 180
        elif ang < -90:
            ang += 180
        if abs(ang) <= 16.0:
            if (y1 + y2) / 2.0 > rh * 0.14:
                if x1 > x2:
                    x1, y1, x2, y2 = x2, y2, x1, y1
                horiz_segs.append((float(x1), float(y1), float(x2), float(y2), length, ang))
        elif 22.0 <= abs(ang) <= 87.0:
            xb, yb, xt, yt = (x1, y1, x2, y2) if y1 >= y2 else (x2, y2, x1, y1)
            slope_x = xt - xb
            if slope_x > 2.0 and xb <= rw * 0.64:
                left_segs.append((xb, yb, xt, yt, length, abs(ang)))
            elif slope_x < -2.0 and xb >= rw * 0.36:
                right_segs.append((xb, yb, xt, yt, length, abs(ang)))

    horiz_lines = [l for l in _fit_merged_lines(horiz_segs, horiz=True) if l['len'] >= rw * 0.12][:8]
    left_lines = [l for l in _fit_merged_lines(left_segs, horiz=False) if l['len'] >= rh * 0.10][:4]
    right_lines = [l for l in _fit_merged_lines(right_segs, horiz=False) if l['len'] >= rh * 0.10][:4]

    if len(horiz_lines) < 2 or not left_lines or not right_lines:
        return {'available': False, 'reason': 'Could not find all court lines in this frame. Try another frame or click the corners.'}

    horiz_by_y = sorted(horiz_lines, key=lambda l: l['ref'][1])
    best_score, best_quad, best_err = -1e9, None, 3.0

    for left_l in left_lines:
        ang_l = abs(math.degrees(math.atan2(left_l['vy'], left_l['vx'])))
        if ang_l > 90:
            ang_l = 180 - ang_l
        for right_l in right_lines:
            ang_r = abs(math.degrees(math.atan2(right_l['vy'], right_l['vx'])))
            if ang_r > 90:
                ang_r = 180 - ang_r
            ang_diff = abs(ang_l - ang_r)
            if ang_diff > 20.0:
                continue
            # Mode A: Both far baseline (13.4m) and near baseline (0m) are visible in frame
            for i_far in range(len(horiz_by_y)):
                far_l = horiz_by_y[i_far]
                if far_l['ref'][1] > rh * 0.72:
                    continue
                for i_near in range(i_far + 1, len(horiz_by_y)):
                    near_l = horiz_by_y[i_near]
                    if near_l['ref'][1] < rh * 0.45 or near_l['ref'][1] - far_l['ref'][1] < rh * 0.12:
                        continue
                    p0 = _intersect_lines(near_l, left_l)
                    p1 = _intersect_lines(near_l, right_l)
                    p2 = _intersect_lines(far_l, right_l)
                    p3 = _intersect_lines(far_l, left_l)
                    if all([p0, p1, p2, p3]):
                        pts = [[max(0.0, min(rw - 1.0, x)), max(0.0, min(rh - 1.0, y))] if (-12 <= x <= rw + 12 and -12 <= y <= rh + 12) else [x, y] for x, y in (p0, p1, p2, p3)]
                        if all(0 <= x < rw and 0 <= y < rh for x, y in pts):
                            scored = _score_candidate_quad(line_map, pts, court, rw, rh, near_l['len'] + far_l['len'] + left_l['len'] + right_l['len'], ang_diff)
                            if scored and scored[0] > best_score:
                                best_score, best_err = scored
                                best_quad = pts

                # Mode B: Near baseline is below bottom of frame; extrapolate from (far_base=13.4, far_short=8.68, near_short=4.72)
                for i_mid in range(i_far + 1, len(horiz_by_y)):
                    mid_l = horiz_by_y[i_mid]
                    if mid_l['ref'][1] - far_l['ref'][1] < rh * 0.04:
                        continue
                    for i_short in range(i_mid + 1, len(horiz_by_y)):
                        short_l = horiz_by_y[i_short]
                        if short_l['ref'][1] - mid_l['ref'][1] < rh * 0.04:
                            continue
                        pts_ext = _extrapolate_near_baseline(far_l, mid_l, short_l, left_l, right_l, 13.40, 8.68, 4.72, rw, rh)
                        if pts_ext:
                            scored = _score_candidate_quad(line_map, pts_ext, court, rw, rh, far_l['len'] + mid_l['len'] + short_l['len'] + left_l['len'] + right_l['len'], ang_diff)
                            if scored and scored[0] > best_score:
                                best_score, best_err = scored
                                best_quad = pts_ext

    if best_quad is None:
        return {'available': False, 'reason': 'Could not match court lines automatically. Click the 4 corners manually.'}

    # Multi-line coordinate-descent refinement on the white-line map before scaling up.
    refined_small, line_strength, small_err = _refine_quad_by_line_alignment(line_map, best_quad, court)
    scaled = [[x * scale, y * scale] for x, y in refined_small]

    orig_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    orig_tophat = cv2.morphologyEx(orig_gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (21, 21)))
    final_pts = []
    # Only run cornerSubPix on corners that actually lie inside the image frame
    in_bounds_idx = [i for i, (ox, oy) in enumerate(scaled) if 8 <= ox <= orig_w - 8 and 8 <= oy <= orig_h - 8]
    subpix_map = {}
    if in_bounds_idx:
        corners_np = np.asarray([scaled[i] for i in in_bounds_idx], dtype=np.float32).reshape(-1, 1, 2)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.05)
        subpix = cv2.cornerSubPix(orig_tophat, corners_np, (7, 7), (-1, -1), criteria).reshape(-1, 2)
        for idx, (rx, ry) in zip(in_bounds_idx, subpix.tolist()):
            subpix_map[idx] = (rx, ry)
    for i, (ox, oy) in enumerate(scaled):
        if i in subpix_map and math.hypot(subpix_map[i][0] - ox, subpix_map[i][1] - oy) <= 5.0 * scale:
            final_pts.append([round(subpix_map[i][0], 1), round(subpix_map[i][1], 1)])
        else:
            final_pts.append([round(ox, 1), round(oy, 1)])
    try:
        validate_corners(final_pts)
    except ValueError:
        return {'available': False, 'reason': 'Detected corners failed geometry validation. Click corners manually.'}

    confidence = int(max(35, min(99, round(50 + min(35.0, line_strength * 0.25) + max(0.0, 14.0 - small_err * 6.0)))))
    return {
        'available': True,
        'points': final_pts,
        'method': 'multiline_homography_subpix',
        'line_error_px': round(small_err * scale, 2),
        'confidence': confidence,
        'score': round(best_score, 2),
    }


def detect_court_corners_multiframe(frames_bytes, court='doubles'):
    """Run court detection across up to 3 video frames and pick the highest-confidence quad."""
    candidates = []
    last_reason = 'Could not detect court corners.'
    for idx, raw in enumerate(frames_bytes[:3]):
        res = detect_court_corners(raw, court=court)
        if res.get('available'):
            candidates.append((res.get('score', 0.0), res.get('confidence', 0), idx, res))
        elif res.get('reason'):
            last_reason = res['reason']
    if not candidates:
        return {'available': False, 'reason': last_reason}
    candidates.sort(key=lambda item: (-item[3].get('line_error_px', 99.0), item[1], item[0]), reverse=True)
    best = dict(candidates[0][3])
    best['frame_used'] = candidates[0][2]
    best['frames_checked'] = min(len(frames_bytes), 3)
    best.pop('score', None)
    return best


def refine_court_corners(image_bytes, points, court='doubles'):
    """Refine 4 user-placed corners to sub-pixel alignment against all visible painted court lines."""
    import cv2
    import numpy as np

    if not image_bytes:
        return {'available': False, 'reason': 'No video frame provided.'}
    pts = validate_corners(points)
    buf = np.frombuffer(image_bytes, dtype=np.uint8)
    frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        return {'available': False, 'reason': 'Could not decode video frame.'}

    orig_h, orig_w = frame.shape[:2]
    scale = max(1.0, orig_w / 960.0)
    rw = max(1, int(round(orig_w / scale)))
    rh = max(1, int(round(orig_h / scale)))
    small = cv2.resize(frame, (rw, rh), interpolation=cv2.INTER_AREA) if scale > 1.0 else frame
    line_map, _ = _extract_white_line_map(small)

    small_pts = [[x / scale, y / scale] for x, y in pts]
    refined_small, line_strength, small_err = _refine_quad_by_line_alignment(line_map, small_pts, court, max_shift=14.0)

    # If the user's rough corners had weak court-line alignment (e.g. near baseline is off-screen),
    # compare against full auto-detection and prefer the global court fit when substantially stronger.
    if small_err > 1.4 or line_strength < 35.0:
        auto = detect_court_corners(image_bytes, court=court)
        if auto.get('available') and auto.get('confidence', 0) >= 60:
            auto_small = [[x / scale, y / scale] for x, y in auto['points']]
            auto_strength, auto_err = _evaluate_court_homography(line_map, auto_small, court)
            if auto_strength > line_strength * 1.15 and auto_err <= small_err + 0.3:
                return {
                    'available': True,
                    'points': auto['points'],
                    'line_error_px': auto['line_error_px'],
                    'confidence': auto['confidence'],
                }

    scaled = [[x * scale, y * scale] for x, y in refined_small]

    orig_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    orig_tophat = cv2.morphologyEx(orig_gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (21, 21)))
    in_bounds_idx = [i for i, (ox, oy) in enumerate(scaled) if 8 <= ox <= orig_w - 8 and 8 <= oy <= orig_h - 8]
    subpix_map = {}
    if in_bounds_idx:
        corners_np = np.asarray([scaled[i] for i in in_bounds_idx], dtype=np.float32).reshape(-1, 1, 2)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.05)
        subpix = cv2.cornerSubPix(orig_tophat, corners_np, (7, 7), (-1, -1), criteria).reshape(-1, 2)
        for idx, (rx, ry) in zip(in_bounds_idx, subpix.tolist()):
            subpix_map[idx] = (rx, ry)
    final_pts = []
    for i, (ox, oy) in enumerate(scaled):
        if i in subpix_map and math.hypot(subpix_map[i][0] - ox, subpix_map[i][1] - oy) <= 5.0 * scale:
            final_pts.append([round(subpix_map[i][0], 1), round(subpix_map[i][1], 1)])
        else:
            final_pts.append([round(ox, 1), round(oy, 1)])
    validate_corners(final_pts)
    confidence = int(max(35, min(99, round(50 + min(35.0, line_strength * 0.25) + max(0.0, 14.0 - small_err * 6.0)))))
    return {
        'available': True,
        'points': final_pts,
        'line_error_px': round(small_err * scale, 2),
        'confidence': confidence,
    }
