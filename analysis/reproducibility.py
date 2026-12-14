"""Private, per-session reuse keyed by content and all analysis inputs."""
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from django.conf import settings


def analysis_fingerprint(session, height_cm):
    recording = Path(session.recording.path)
    if not recording.is_file():
        return None
    digest = hashlib.sha256()
    inputs = {'court': session.court, 'calibration': session.calibration,
              'height_cm': height_cm, 'player_id': session.player_id,
              'mediapipe': version('mediapipe'), 'opencv': version('opencv-contrib-python')}
    digest.update(json.dumps(inputs, sort_keys=True, separators=(',', ':')).encode())
    root = Path(__file__).parent
    files = [recording, Path(settings.BASE_DIR)/'models/pose_landmarker_lite.task']
    files += [root/name for name in ('inference.py', 'movement.py', 'physics.py', 'calibration.py', 'reproducibility.py')]
    for file in files:
        digest.update(str(file.stat().st_size).encode()+b':')
        with file.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                digest.update(block)
    return digest.hexdigest()
