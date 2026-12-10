from celery import shared_task
from .models import Session

@shared_task(bind=True)
def analyze_session(self, session_id):
    """Inspect video safely; refuse to fabricate model-based results."""
    if not Session.objects.filter(pk=session_id, status='queued').update(status='processing', progress=5):
        return
    session = Session.objects.get(pk=session_id)
    capture = None
    try:
        import cv2
        capture = cv2.VideoCapture(session.recording.path)
        ok, frame = capture.read()
        if not ok or frame is None:
            raise ValueError('Video could not be decoded. Convert it to a supported codec.')
        metadata = {'width': int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), 'height': int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)), 'fps': capture.get(cv2.CAP_PROP_FPS), 'frame_count': int(capture.get(cv2.CAP_PROP_FRAME_COUNT))}
        Session.objects.filter(pk=session_id, status='processing').update(metadata=metadata, status='failed', progress=10, error='Video inspected. Pose, racket, shuttle and tracking models are not configured. No physical measurements generated.')
    except Exception as exc:
        Session.objects.filter(pk=session_id, status='processing').update(status='failed', error=str(exc)[:1000])
    finally:
        if capture is not None:
            capture.release()
