"""Backend pose estimates without court calibration."""
import math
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
    norm = math.sqrt(sum(x*x for x in u)*sum(x*x for x in v))
    return math.degrees(math.acos(max(-1, min(1, sum(x*y for x,y in zip(u,v))/norm)))) if norm > 1e-9 else None

def analyze_video(path, progress=lambda value: True, calibration=None, court="doubles"):
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    capture = cv2.VideoCapture(str(path))
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError('Video has no reliable frame rate.')
        if total <= 0 or total/fps > 1800:
            raise ValueError('Use a decodable video no longer than 30 minutes.')
        metadata = dict(fps=fps, frame_count=total, duration_seconds=round(total/fps, 2), width=int(capture.get(3)), height=int(capture.get(4)))
        transform = None
        if calibration:
            from .calibration import validate_corners
            from .physics import court_homography
            points = validate_corners(calibration.get('points'))
            if any(x >= metadata['width'] or y >= metadata['height'] for x,y in points):
                raise ValueError('Calibration corners must be inside this video frame.')
            transform = court_homography(points, court)
        ground_samples = []
        previous_timestamp = -1
        options = vision.PoseLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=str(model_path())), running_mode=vision.RunningMode.VIDEO, num_poses=2)
        step = max(1, math.ceil(fps/10))
        samples, detected = 0, 0
        joints = {'left_knee':(23,25,27), 'right_knee':(24,26,28), 'left_elbow':(11,13,15), 'right_elbow':(12,14,16)}
        values = {key: [] for key in joints}
        with vision.PoseLandmarker.create_from_options(options) as model:
            index = 0
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                if index % step == 0:
                    if not progress(min(95, 5+int(index/total*90))):
                        return None, None
                    timestamp = float(capture.get(cv2.CAP_PROP_POS_MSEC))
                    if not math.isfinite(timestamp) or timestamp <= previous_timestamp:
                        raise ValueError('Video timestamps are not monotonic. Convert to a constant-frame-rate video.')
                    previous_timestamp = timestamp
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    result = model.detect_for_video(image, round(timestamp))
                    samples += 1
                    if len(result.pose_landmarks) == 1:
                        detected += 1
                        landmarks = result.pose_landmarks[0]
                        world = result.pose_world_landmarks[0]
                        if transform is not None and all(landmarks[i].visibility >= .75 for i in [27,28,29,30,31,32]):
                            import numpy as np
                            # Foot projection approximates a floor position; airborne feet are a limitation.
                            x = (landmarks[31].x+landmarks[32].x)/2 * metadata['width']
                            y = (landmarks[31].y+landmarks[32].y)/2 * metadata['height']
                            point = cv2.perspectiveTransform(np.float32([[[x,y]]]),transform)[0,0]
                            width = 5.18 if court == 'singles' else 6.10
                            if 0 <= point[0] <= width and 0 <= point[1] <= 13.4:
                                ground_samples.append((timestamp/1000, float(point[0]), float(point[1])))
                            else:
                                ground_samples.append((timestamp/1000, float('nan'), float('nan')))
                        for key, ids in joints.items():
                            if all(landmarks[i].visibility >= .6 for i in ids):
                                value = angle(*(world[i] for i in ids))
                                if value is not None:
                                    values[key].append(value)
                index += 1
        if not samples:
            raise ValueError('Video could not be decoded.')
        summary = {key: {'mean_degrees': round(sum(v)/len(v),1), 'min_degrees':round(min(v),1), 'max_degrees':round(max(v),1), 'samples':len(v)} for key,v in values.items() if v}
        from .movement import summarize_movement
        movement = summarize_movement(ground_samples) if transform is not None else {'available':False, 'reason':'Calibrate the four court corners to estimate distance and speed.'}
        return metadata, {'movement':movement, 'shuttle_speed':{'available':False, 'reason':'Requires a dedicated shuttle detector and calibrated multi-camera or sensor measurements for reliable 3D speed.'}, 'source':'backend', 'model':'MediaPipe Pose Landmarker Lite (BlazePose)', 'validated':False, 'calibration_required':False, 'sampled_frames':samples, 'pose_frames':detected, 'pose_detection_percent':round(detected/samples*100,1), 'joint_angles':summary, 'limitations':'Fixed camera and one player required. Multiple-person frames are skipped. Court distance and speed are estimates affected by foot visibility, jumps, camera distortion and calibration. No accuracy guarantee, jump-height or shuttle-speed measurements.', 'message':'Pose analysis complete.' if detected else 'No person detected. Use a clear, well-lit full-body video.'}
    finally:
        capture.release()
