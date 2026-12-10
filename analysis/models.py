import uuid
from django.conf import settings
from django.db import models

def recording_path(instance, filename):
    suffix = filename.rsplit('.', 1)[-1].lower()
    return f'recordings/{instance.owner_id}/{instance.id}/{uuid.uuid4()}.{suffix}'

class CoachAssignment(models.Model):
    coach = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assigned_players')
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assigned_coaches')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['coach', 'player'], name='unique_coach_player')]

class Session(models.Model):
    STATUS = [(x, x) for x in ['uploaded', 'queued', 'processing', 'completed', 'failed', 'cancelled']]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    recording = models.FileField(upload_to=recording_path)
    court = models.CharField(max_length=10, choices=[('singles', 'Singles'), ('doubles', 'Doubles')], default='doubles')
    player_id = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=16, choices=STATUS, default='uploaded')
    progress = models.PositiveSmallIntegerField(default=0)
    calibration = models.JSONField(default=dict, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    results = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    task_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Feedback(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='feedback')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    text = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)
