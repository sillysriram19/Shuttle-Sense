import math

def jump_height(flight_seconds, timing_uncertainty=0.0):
    if not math.isfinite(flight_seconds) or not 0 < flight_seconds <= 2 or not math.isfinite(timing_uncertainty) or timing_uncertainty < 0:
        raise ValueError('Invalid airborne duration or timing uncertainty.')
    return {'height_m': 9.81 * flight_seconds ** 2 / 8, 'uncertainty_m': 9.81 * flight_seconds * timing_uncertainty / 4, 'assumption': 'Equal centre-of-mass height at takeoff and landing'}

def kinetic_energy(mass_kg, speed_mps):
    if not all(map(math.isfinite, [mass_kg, speed_mps])) or mass_kg <= 0 or speed_mps < 0:
        raise ValueError('Invalid mass or speed.')
    return 0.5 * mass_kg * speed_mps ** 2

def court_homography(points, court='doubles'):
    import cv2
    import numpy as np
    corners = np.asarray(points, dtype=np.float32)
    if corners.shape != (4, 2) or not np.isfinite(corners).all():
        raise ValueError('Four finite coordinate pairs required.')
    contour = corners.reshape(-1, 1, 2)
    if not cv2.isContourConvex(contour) or abs(cv2.contourArea(contour)) < 100:
        raise ValueError('Corners must form a non-degenerate convex court.')
    if court not in ['singles', 'doubles']:
        raise ValueError('Unknown court type.')
    width = 5.18 if court == 'singles' else 6.10
    matrix = cv2.getPerspectiveTransform(corners, np.float32([[0, 0], [width, 0], [width, 13.4], [0, 13.4]]))
    if not np.isfinite(matrix).all() or abs(float(np.linalg.det(matrix))) < 1e-12:
        raise ValueError('Degenerate court perspective transform.')
    return matrix

def movement_metrics(samples):
    """Ground-plane metre coordinates only; timestamps in seconds."""
    import numpy as np
    if len(samples) < 2:
        raise ValueError('At least two measurements required.')
    values = np.asarray(samples, dtype=float)
    if values.ndim != 2 or values.shape[1] != 3 or not np.isfinite(values).all():
        raise ValueError('Expected finite [timestamp, x, y] samples.')
    dt = np.diff(values[:, 0])
    if (dt <= 0).any():
        raise ValueError('Timestamps must strictly increase.')
    distance = np.linalg.norm(np.diff(values[:, 1:], axis=0), axis=1)
    speeds = distance / dt
    return {'distance_m': float(distance.sum()), 'average_speed_mps': float(distance.sum() / dt.sum()), 'peak_speed_mps': float(speeds.max()), 'speeds_mps': speeds.tolist()}
