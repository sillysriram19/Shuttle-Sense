from celery import shared_task
from .models import Session

@shared_task(bind=True)
def analyze_session(self, session_id):
    if not Session.objects.filter(pk=session_id, status='queued').update(status='processing', progress=5):
        return
    session = Session.objects.get(pk=session_id)
    try:
        from pathlib import Path
        from threading import Thread
        from .inference import analyze_video, render_tracked_video, tracked_video_path
        from .models import PlayerProfile
        def progress(value):
            return bool(Session.objects.filter(pk=session_id, status='processing').update(progress=value))
        profile = PlayerProfile.objects.filter(user=session.owner).first()
        height_cm = float(profile.height_cm) if profile and profile.height_cm else None
        from .reproducibility import analysis_fingerprint
        fingerprint = analysis_fingerprint(session, height_cm)
        if fingerprint and session.results and session.metadata.get('analysis_input_hash') == fingerprint:
            Session.objects.filter(pk=session_id, status='processing').update(status='completed', progress=100, error='')
            return
        metadata, results = analyze_video(session.recording.path, progress, calibration=session.calibration, court=session.court, player_height_cm=height_cm)
        if results is not None:
            if fingerprint:
                metadata['analysis_input_hash'] = fingerprint
            Session.objects.filter(pk=session_id, status='processing').update(metadata=metadata, results=results, status='completed', progress=100, error='')
            if results.get('track') and Path(session.recording.path).is_file():
                src_path = session.recording.path
                out_path = tracked_video_path(src_path)
                # Derived video must correspond to these newly computed tracks.
                out_path.unlink(missing_ok=True)
                lock_path = out_path.with_name(f'{out_path.stem}.building')
                prog_path = out_path.with_name(f'{out_path.stem}.progress')
                if not out_path.is_file() and not lock_path.exists():
                    try:
                        lock_path.write_text('1', encoding='utf-8')
                        prog_path.write_text('1', encoding='utf-8')
                        track_data = results['track']
                        cal_data = session.calibration
                        court_val = session.court
                        def warm_render():
                            try:
                                render_tracked_video(
                                    src_path, str(out_path), track_data, calibration=cal_data, court=court_val,
                                    progress=lambda v: prog_path.write_text(str(v), encoding='utf-8'),
                                )
                            except Exception:
                                pass
                            finally:
                                lock_path.unlink(missing_ok=True)
                                prog_path.unlink(missing_ok=True)
                        Thread(target=warm_render, daemon=True).start()
                    except Exception:
                        lock_path.unlink(missing_ok=True)
                        prog_path.unlink(missing_ok=True)
    except Exception as exc:
        Session.objects.filter(pk=session_id, status='processing').update(status='failed', error=str(exc)[:1000])
