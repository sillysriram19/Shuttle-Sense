import csv
import io
from datetime import date
from django.db.models import Q
from django.http import HttpResponse, FileResponse
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Session, CoachAssignment, Feedback, DailyGoal
from .serializers import SessionSerializer


def _build_insights(completed_sessions):
    if not completed_sessions:
        return [], 'Personalized insights require completed session analysis.'
    pose_rates = [
        float(s.results['pose_detection_percent'])
        for s in completed_sessions
        if isinstance(s.results, dict) and isinstance(s.results.get('pose_detection_percent'), (int, float))
    ]
    movements = [
        s.results['movement']
        for s in completed_sessions
        if isinstance(s.results, dict) and isinstance(s.results.get('movement'), dict) and s.results['movement'].get('available')
    ]
    insights = []
    if pose_rates:
        avg_pose = round(sum(pose_rates) / len(pose_rates), 1)
        insights.append({
            'title': 'Pose detection coverage',
            'detail': f'Average {avg_pose}% pose detection across {len(pose_rates)} analyzed session(s).',
            'tag': 'POSE QUALITY',
        })
    if movements:
        total_dist = round(sum(m.get('distance_m', 0) for m in movements), 1)
        avg_speed = round(sum(m.get('average_speed_mps', 0) for m in movements) / len(movements), 2)
        insights.append({
            'title': 'Calibrated court movement',
            'detail': f'{total_dist} m total estimated distance; {avg_speed} m/s average speed across {len(movements)} calibrated session(s).',
            'tag': 'MOVEMENT ESTIMATE',
        })
    if not insights:
        insights.append({
            'title': 'Sessions analyzed',
            'detail': f'{len(completed_sessions)} completed session(s) recorded. Add court calibration for movement estimates.',
            'tag': 'BACKEND SUMMARY',
        })
    return insights, 'Summary generated from your completed backend sessions (estimates only).'


class SessionViewSet(viewsets.ModelViewSet):
    serializer_class = SessionSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    @action(detail=False, methods=['get'])
    def dashboard(self, request):
        from .inference import available
        ready = available()
        sessions = self.get_queryset()
        completed_qs = sessions.filter(status='completed')
        insights, insights_message = _build_insights(list(completed_qs[:25]))
        user_goals = DailyGoal.objects.filter(owner=request.user)
        today = date.today()
        reminder_defaults = {
            'steps': ('Daily 8,000 steps', 'Target: 8,000 steps'),
            'running': ('Morning run', '5 km run'),
            'court_time': ('Court footwork', '45 min practice'),
            'jumping': ('Jump rope / agility', '200 reps'),
            'custom': ('Custom reminder', ''),
        }
        reminder_categories = [
            {
                'value': value,
                'label': label,
                'default_title': reminder_defaults.get(value, (label, ''))[0],
                'default_note': reminder_defaults.get(value, (label, ''))[1],
            }
            for value, label in DailyGoal.CATEGORY_CHOICES
        ]
        court_labels = {'doubles': 'Doubles · 6.10 × 13.40 m', 'singles': 'Singles · 5.18 × 13.40 m'}
        court_types = [{'value': value, 'label': court_labels.get(value, label)} for value, label in Session._meta.get_field('court').choices]
        session_statuses = [value for value, _ in Session.STATUS]
        return Response({
            'source': 'backend',
            'recordings': sessions.count(),
            'completed': completed_qs.count(),
            'active': sessions.filter(status__in=['queued', 'processing']).count(),
            'measurements_available': completed_qs.filter(results__validated=True).exists(),
            'movement_estimates_available': completed_qs.filter(results__movement__available=True).exists(),
            'insights': insights,
            'daily_goals': {'active': user_goals.filter(is_active=True).count(), 'reminded_today': user_goals.filter(last_reminded_date=today).count()},
            'reminder_categories': reminder_categories,
            'court_types': court_types,
            'session_statuses': session_statuses,
            'analysis_available': ready,
            'analysis_message': 'Video checking is ready. Upload a clear video of one player.' if ready else 'Video checking is unavailable right now.',
            'insights_message': insights_message,
            'live_message': 'Turn on your camera for live court lines, stick tracking, and recording.',
        })

    def partial_update(self, request, *args, **kwargs):
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response({'detail': 'Owner access required.'}, status=403)
        if session.status in ['queued', 'processing']:
            return Response({'detail': 'Cancel analysis before changing calibration.'}, status=409)
        if set(request.data) - {'calibration', 'name', 'court', 'player_id'}:
            return Response({'detail': 'Only session details and calibration can be updated.'}, status=400)
        response = super().partial_update(request, *args, **kwargs)
        if response.status_code == 200 and set(request.data) & {'calibration', 'court', 'player_id'}:
            try:
                from .inference import tracked_video_path
                tp = tracked_video_path(session.recording.path)
                if tp.is_file():
                    tp.unlink()
            except Exception:
                pass
            Session.objects.filter(pk=session.pk).update(status='uploaded', results={}, progress=0)
            session.refresh_from_db()
            return Response(self.get_serializer(session).data)
        return response

    def get_queryset(self):
        user = self.request.user
        sessions = Session.objects.all().order_by('-created_at')
        if user.is_staff:
            return sessions
        assigned = CoachAssignment.objects.filter(coach=user).values_list('player_id', flat=True)
        return sessions.filter(Q(owner=user) | Q(owner_id__in=assigned))

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def destroy(self, request, *args, **kwargs):
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response({'detail': 'Only the owner can delete recordings.'}, status=403)
        try:
            from .inference import tracked_video_path
            tp = tracked_video_path(session.recording.path)
            if tp.is_file():
                tp.unlink()
        except Exception:
            pass
        session.recording.delete(save=False)
        session.delete()
        return Response(status=204)

    @action(detail=False, methods=['post'], url_path='detect-court')
    def detect_court(self, request):
        files = request.FILES.getlist('frames') or ([request.FILES['frame']] if 'frame' in request.FILES else [])
        if not files:
            return Response({'detail': 'Provide a video frame image.'}, status=400)
        files = files[:3]
        if any(f.size > 10 * 1024 * 1024 for f in files):
            return Response({'detail': 'Each frame image must be 10 MB or smaller.'}, status=400)
        court = request.data.get('court', 'doubles')
        if court not in ('singles', 'doubles'):
            court = 'doubles'
        from .calibration import detect_court_corners_multiframe
        return Response(detect_court_corners_multiframe([f.read() for f in files], court=court))

    @action(detail=False, methods=['post'], url_path='refine-court')
    def refine_court(self, request):
        import json
        frame_file = request.FILES.get('frame')
        if not frame_file:
            return Response({'detail': 'Provide a video frame image.'}, status=400)
        if frame_file.size > 10 * 1024 * 1024:
            return Response({'detail': 'Frame image must be 10 MB or smaller.'}, status=400)
        raw_points = request.data.get('points')
        try:
            points = json.loads(raw_points) if isinstance(raw_points, str) else raw_points
        except (ValueError, TypeError):
            return Response({'detail': 'Invalid calibration points.'}, status=400)
        court = request.data.get('court', 'doubles')
        if court not in ('singles', 'doubles'):
            court = 'doubles'
        from .calibration import refine_court_corners
        try:
            return Response(refine_court_corners(frame_file.read(), points, court=court))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)

    @action(detail=False, methods=['post'], url_path='detect-pose')
    def detect_pose(self, request):
        import json
        frame_file = request.FILES.get('frame')
        if not frame_file:
            return Response({'detail': 'Provide a camera frame image.'}, status=400)
        if frame_file.size > 10 * 1024 * 1024:
            return Response({'detail': 'Frame image must be 10 MB or smaller.'}, status=400)
        points = None
        raw_points = request.data.get('points')
        if raw_points:
            try:
                points = json.loads(raw_points) if isinstance(raw_points, str) else raw_points
            except (ValueError, TypeError):
                return Response({'detail': 'Invalid calibration points.'}, status=400)
        court = request.data.get('court', 'doubles')
        if court not in ('singles', 'doubles'):
            court = 'doubles'
        target = None
        raw_target = request.data.get('target')
        if raw_target:
            try:
                target = json.loads(raw_target) if isinstance(raw_target, str) else raw_target
            except (ValueError, TypeError):
                return Response({'detail': 'Invalid target selection.'}, status=400)
        auto_court = str(request.data.get('auto_court', '')).lower() in ('1', 'true', 'yes')
        from .inference import detect_live_pose
        try:
            return Response(detect_live_pose(frame_file.read(), points=points, court=court, target=target, auto_court=auto_court))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)

    @action(detail=True, methods=['post'])
    def process(self, request, pk=None):
        from .tasks import analyze_session
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response({'detail': 'Owner access required.'}, status=403)
        from .inference import available
        if not available():
            return Response({'detail': 'Pose model runtime or weights are missing.'}, status=503)
        if not Session.objects.filter(pk=pk, status__in=['uploaded', 'failed', 'cancelled', 'completed']).update(status='queued', error='', progress=0):
            return Response({'detail': 'Session is already active.'}, status=409)
        try:
            from django.conf import settings
            if getattr(settings, 'ANALYSIS_LOCAL_THREAD', False):
                from threading import Thread
                from django.db import close_old_connections
                def run():
                    close_old_connections()
                    try:
                        analyze_session(str(session.id))
                    finally:
                        close_old_connections()
                Thread(target=run, daemon=True).start()
            else:
                task = analyze_session.delay(str(session.id))
                Session.objects.filter(pk=pk).update(task_id=task.id)
        except Exception:
            Session.objects.filter(pk=pk, status='queued').update(status='failed', error='Processing queue unavailable. Retry later.')
            return Response({'detail': 'Processing queue unavailable.'}, status=503)
        return Response({'status': 'queued'}, status=202)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response(status=403)
        changed = Session.objects.filter(pk=pk, status__in=['queued', 'processing']).update(status='cancelled')
        return Response({'status': 'cancelled' if changed else session.status})

    @action(detail=True, methods=['post'])
    def feedback(self, request, pk=None):
        session = self.get_object()
        text = request.data.get('text', '')
        if not isinstance(text, str) or not text.strip() or len(text) > 5000:
            return Response({'detail': 'Feedback must be 1–5000 characters.'}, status=400)
        Feedback.objects.create(session=session, author=request.user, text=text.strip())
        return Response({'detail': 'Feedback saved.'}, status=201)

    @action(detail=True, methods=['get'])
    def recording(self, request, pk=None):
        session = self.get_object()
        return FileResponse(session.recording.open('rb'), as_attachment=False)

    @action(detail=True, methods=['post'], url_path='prepare-tracked-video')
    def prepare_tracked_video(self, request, pk=None):
        from pathlib import Path
        from threading import Thread
        from django.db import close_old_connections
        from .inference import analyze_video, available, render_tracked_video, tracked_video_path
        from .models import PlayerProfile

        session = self.get_object()
        source = Path(session.recording.path)
        if not source.is_file():
            return Response({'detail': 'Recording file not found.'}, status=404)
        out_path = tracked_video_path(source)
        if out_path.is_file():
            return Response({'ready': True})
        if not isinstance((session.results or {}).get('track'), list) and not available():
            return Response({'detail': 'Pose model runtime or weights are missing.'}, status=503)

        lock_path = out_path.with_name(f'{out_path.stem}.building')
        prog_path = out_path.with_name(f'{out_path.stem}.progress')
        if not lock_path.exists():
            lock_path.write_text('1', encoding='utf-8')
            prog_path.write_text('5', encoding='utf-8')
            sid = str(session.pk)
            def set_prog(val):
                try:
                    prog_path.write_text(str(max(1, min(99, int(val)))), encoding='utf-8')
                except Exception:
                    pass
                return True
            def build():
                close_old_connections()
                try:
                    s = Session.objects.get(pk=sid)
                    results = dict(s.results or {})
                    track = results.get('track')
                    if not isinstance(track, list):
                        profile = PlayerProfile.objects.filter(user=s.owner).first()
                        height_cm = float(profile.height_cm) if profile and profile.height_cm else None
                        metadata, results = analyze_video(
                            str(source),
                            progress=lambda v: set_prog(int(v * 0.5)),
                            calibration=s.calibration,
                            court=s.court,
                            player_height_cm=height_cm,
                        )
                        if results is not None:
                            Session.objects.filter(pk=sid).update(
                                metadata=metadata, results=results, status='completed', progress=100, error=''
                            )
                            track = results.get('track') or []
                    if track is not None:
                        render_tracked_video(
                            str(source),
                            str(out_path),
                            track,
                            calibration=s.calibration,
                            court=s.court,
                            progress=lambda v: set_prog(50 + int(v * 0.49)) if not isinstance((s.results or {}).get('track'), list) else set_prog(v),
                        )
                finally:
                    lock_path.unlink(missing_ok=True)
                    prog_path.unlink(missing_ok=True)
                    close_old_connections()
            Thread(target=build, daemon=True).start()
        return Response({'ready': False, 'building': True, 'progress': 5}, status=202)

    @action(detail=True, methods=['get'], url_path='tracked-video')
    def tracked_video(self, request, pk=None):
        from pathlib import Path
        from .inference import analyze_video, available, render_tracked_video, tracked_video_path
        from .models import PlayerProfile

        session = self.get_object()
        source = Path(session.recording.path)
        if not source.is_file():
            return Response({'detail': 'Recording file not found.'}, status=404)
        out_path = tracked_video_path(source)
        if request.query_params.get('status') == '1':
            prog_path = out_path.with_name(f'{out_path.stem}.progress')
            pct = 100 if out_path.is_file() else 0
            if not out_path.is_file() and prog_path.is_file():
                try:
                    pct = int(prog_path.read_text(encoding='utf-8').strip() or '0')
                except Exception:
                    pct = 0
            return Response({'ready': out_path.is_file(), 'progress': pct})
        if not out_path.is_file():
            results = dict(session.results or {})
            track = results.get('track')
            if not isinstance(track, list):
                if not available():
                    return Response({'detail': 'Pose model runtime or weights are missing.'}, status=503)
                profile = PlayerProfile.objects.filter(user=session.owner).first()
                height_cm = float(profile.height_cm) if profile and profile.height_cm else None
                metadata, results = analyze_video(
                    str(source),
                    calibration=session.calibration,
                    court=session.court,
                    player_height_cm=height_cm,
                )
                if results is None:
                    return Response({'detail': 'Could not track this video.'}, status=422)
                Session.objects.filter(pk=session.pk).update(
                    metadata=metadata,
                    results=results,
                    status='completed',
                    progress=100,
                    error='',
                )
                track = results.get('track') or []
            render_tracked_video(
                str(source),
                str(out_path),
                track,
                calibration=session.calibration,
                court=session.court,
            )
        safe_name = ''.join(ch if ch.isalnum() or ch in '-_' else '-' for ch in session.name).strip('-') or 'session'
        return FileResponse(
            out_path.open('rb'),
            as_attachment=True,
            filename=f'{safe_name}-stick-trail.mp4',
            content_type='video/mp4',
        )

    @action(detail=True, methods=['get'], url_path='report-csv')
    def report_csv(self, request, pk=None):
        session = self.get_object()
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="session.csv"'
        writer = csv.writer(response)
        writer.writerow(['Session ID', 'Name', 'Status'])
        writer.writerow([str(session.id), session.name, session.status])
        if session.results and session.results.get('pose_detection_percent') is not None:
            writer.writerow(['Player visibility percent', session.results.get('pose_detection_percent')])
            metrics = SessionSerializer(session).get_display_metrics(session)
            if metrics['score'] is not None:
                writer.writerow(['Practice score', metrics['score']])
            elif metrics['score_reason']:
                writer.writerow(['Practice assessment', metrics['score_reason']])
            writer.writerow(['Joint', 'Mean degrees', 'Min degrees', 'Max degrees', 'Samples'])
            for key, value in session.results.get('joint_angles', {}).items():
                writer.writerow([key, value['mean_degrees'], value['min_degrees'], value['max_degrees'], value['samples']])
            movement = session.results.get('movement', {})
            if movement.get('available'):
                for key in ['distance_m', 'average_speed_mps', 'peak_speed_mps', 'tracked_seconds']:
                    writer.writerow([key, movement[key]])
            jump = session.results.get('jump', {})
            if jump.get('available'):
                writer.writerow(['peak_jump_in', jump.get('peak_jump_in')])
                writer.writerow(['jumps_detected', jump.get('jumps_detected')])
        return response

    @action(detail=True, methods=['get'], url_path='report-pdf')
    def report_pdf(self, request, pk=None):
        from reportlab.pdfgen import canvas
        session = self.get_object()
        output = io.BytesIO()
        report = canvas.Canvas(output)
        report.setTitle('Shuttle Sense session report')
        report.drawString(50, 790, 'Shuttle Sense — Session Report')
        report.drawString(50, 760, f'Session: {session.name} ({session.id})')
        report.drawString(50, 735, f'Status: {session.status}')
        results = session.results or {}
        if results.get('pose_detection_percent') is None and not results.get('model'):
            report.drawString(50, 705, 'No video analysis results yet.')
        else:
            y = 705
            metrics = SessionSerializer(session).get_display_metrics(session)
            score = metrics['score']
            if score is not None:
                report.drawString(50, y, f'Estimated score: {score} / 100')
                y -= 25
            elif metrics['score_reason']:
                report.drawString(50, y, 'Practice score unavailable due to limited tracking.')
                y -= 25
            if results.get('pose_detection_percent') is not None:
                report.drawString(50, y, f"Player visibility: {results.get('pose_detection_percent')}%")
                y -= 25
            joint_labels = {'left_knee': 'Left knee bend', 'right_knee': 'Right knee bend', 'left_elbow': 'Left arm bend', 'right_elbow': 'Right arm bend'}
            for key, value in results.get('joint_angles', {}).items():
                label = joint_labels.get(key, key.replace('_', ' '))
                report.drawString(50, y, f"{label}: ~{value['mean_degrees']} deg (deepest {value['min_degrees']} - straightest {value['max_degrees']})")
                y -= 22
            movement = results.get('movement', {})
            if movement.get('available'):
                avg_kmh = movement.get('average_speed_kmh', round(movement['average_speed_mps'] * 3.6, 1))
                report.drawString(50, y - 5, f"Distance ran: {movement['distance_m']} m | Normal speed: {avg_kmh} km/h ({movement['average_speed_mps']} m/s)")
                y -= 22
            jump = results.get('jump', {})
            if jump.get('available'):
                report.drawString(50, y - 5, f"Highest jump (estimate): {jump.get('peak_jump_in')} in ({jump.get('jumps_detected')} jump(s))")
                y -= 22
            report.drawString(50, y - 10, 'Note: Numbers above are video estimates.')
        report.save()
        output.seek(0)
        return FileResponse(output, as_attachment=True, filename='session-report.pdf')
