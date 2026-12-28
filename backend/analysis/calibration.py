import math


def validate_corners(points):
    if not isinstance(points, list) or len(points) != 4:
        raise ValueError('Four ordered coordinate pairs required.')
    if any(not isinstance(p, (list, tuple)) or len(p) != 2 or any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v < -10000 or v > 20000 for v in p) for p in points):
        raise ValueError('Coordinates must be finite numbers.')
    crosses = []
    for i in range(4):
        a, b, c = points[i], points[(i + 1) % 4], points[(i + 2) % 4]
        crosses.append((b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0]))
    area = abs(sum(points[i][0]*points[(i+1)%4][1] - points[(i+1)%4][0]*points[i][1] for i in range(4))) / 2
    if area < 100 or not (all(c > 0 for c in crosses) or all(c < 0 for c in crosses)):
        raise ValueError('Corners must form a convex court without crossing edges.')
    return points


def detect_court_corners(image_bytes, court='doubles'):
    from .court_vision import detect_court_corners as _detect
    return _detect(image_bytes, court=court)


def detect_court_corners_multiframe(frames_bytes, court='doubles'):
    from .court_vision import detect_court_corners_multiframe as _detect_multi
    return _detect_multi(frames_bytes, court=court)


def refine_court_corners(image_bytes, points, court='doubles'):
    from .court_vision import refine_court_corners as _refine
    return _refine(image_bytes, points, court=court)


def adjust_court_for_motion(frame_bgr, prev_points=None, court='doubles', prev_gray=None):
    from .court_vision import adjust_court_for_motion as _adjust
    return _adjust(frame_bgr, prev_points=prev_points, court=court, prev_gray=prev_gray)
