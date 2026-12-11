from celery import shared_task
from .models import Session

@shared_task(bind=True)
def analyze_session(self, session_id):
    if not Session.objects.filter(pk=session_id, status='queued').update(status='processing', progress=5):
        return
    session = Session.objects.get(pk=session_id)
    try:
        from .inference import analyze_video
        def progress(value):
            return bool(Session.objects.filter(pk=session_id, status='processing').update(progress=value))
        metadata, results = analyze_video(session.recording.path, progress, calibration=session.calibration, court=session.court)
        if results is not None:
            Session.objects.filter(pk=session_id, status='processing').update(metadata=metadata, results=results, status='completed', progress=100, error='')
    except Exception as exc:
        Session.objects.filter(pk=session_id, status='processing').update(status='failed', error=str(exc)[:1000])
