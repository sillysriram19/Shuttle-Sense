import csv
import io
from django.db.models import Q
from django.http import HttpResponse, FileResponse
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Session, CoachAssignment, Feedback
from .serializers import SessionSerializer

class SessionViewSet(viewsets.ModelViewSet):
    serializer_class = SessionSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def partial_update(self, request, *args, **kwargs):
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response({'detail': 'Owner access required.'}, status=403)
        if session.status in ['queued', 'processing']:
            return Response({'detail': 'Cancel analysis before changing calibration.'}, status=409)
        if set(request.data) - {'calibration', 'name', 'court', 'player_id'}:
            return Response({'detail': 'Only session details and calibration can be updated.'}, status=400)
        return super().partial_update(request, *args, **kwargs)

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
        session.recording.delete(save=False)
        session.delete()
        return Response(status=204)

    @action(detail=True, methods=['post'])
    def process(self, request, pk=None):
        from .tasks import analyze_session
        session = self.get_object()
        if session.owner != request.user and not request.user.is_staff:
            return Response({'detail': 'Owner access required.'}, status=403)
        if not session.calibration:
            return Response({'detail': 'Court calibration required.'}, status=400)
        if not Session.objects.filter(pk=pk, status__in=['uploaded', 'failed', 'cancelled']).update(status='queued', error='', progress=0):
            return Response({'detail': 'Session is already active or completed.'}, status=409)
        try:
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

    @action(detail=True, methods=['get'], url_path='report-csv')
    def report_csv(self, request, pk=None):
        session = self.get_object()
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="session.csv"'
        writer = csv.writer(response)
        writer.writerow(['Session ID', 'Status', 'Reliability'])
        writer.writerow([str(session.id), session.status, 'No validated measurements' if not session.results else 'See result confidence'])
        return response

    @action(detail=True, methods=['get'], url_path='report-pdf')
    def report_pdf(self, request, pk=None):
        from reportlab.pdfgen import canvas
        session = self.get_object()
        output = io.BytesIO()
        report = canvas.Canvas(output)
        report.setTitle('ShuttleSense AI session report')
        report.drawString(50, 790, 'ShuttleSense AI — Session report')
        report.drawString(50, 760, f'Session: {session.id}')
        report.drawString(50, 735, f'Status: {session.status}')
        report.drawString(50, 710, 'No validated physical measurements available.' if not session.results else 'Review measurement confidence before interpretation.')
        report.save()
        output.seek(0)
        return FileResponse(output, as_attachment=True, filename='session-report.pdf')
