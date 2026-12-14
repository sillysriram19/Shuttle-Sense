import uuid
from datetime import date
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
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

def validate_birth_date(value):
    if value > date.today():
        raise ValidationError('Date of birth cannot be in the future.')

class PlayerProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='player_profile')
    phone = models.CharField(max_length=30, blank=True, validators=[RegexValidator(r'^\+?[0-9 () .-]{5,30}$', 'Enter a valid phone number.')])
    date_of_birth = models.DateField(null=True, blank=True, validators=[validate_birth_date])
    bio = models.TextField(max_length=1000, blank=True)
    address_line1 = models.CharField(max_length=200, blank=True)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, blank=True)
    dominant_hand = models.CharField(max_length=12, blank=True, choices=[('right', 'Right-handed'), ('left', 'Left-handed'), ('both', 'Ambidextrous')])
    skill_level = models.CharField(max_length=16, blank=True, choices=[('beginner', 'Beginner'), ('intermediate', 'Intermediate'), ('advanced', 'Advanced'), ('competitive', 'Competitive')])
    preferred_format = models.CharField(max_length=10, blank=True, choices=[('singles', 'Singles'), ('doubles', 'Doubles'), ('mixed', 'Mixed doubles'), ('all', 'All formats')])
    club = models.CharField(max_length=150, blank=True)
    years_playing = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(100)])
    height_cm = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, validators=[MinValueValidator(30), MaxValueValidator(300)])
    weight_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, validators=[MinValueValidator(10), MaxValueValidator(400)])


class DailyGoal(models.Model):
    """Player daily fitness and practice reminder (steps, running, court time, etc.)."""

    CATEGORY_CHOICES = [
        ('steps', 'Steps count'),
        ('running', 'Running'),
        ('court_time', 'Court practice'),
        ('jumping', 'Jump / agility'),
        ('custom', 'Custom'),
    ]
    DEFAULT_UNITS = {
        'steps': 'steps',
        'running': 'km',
        'court_time': 'min',
        'jumping': 'reps',
        'custom': 'units',
    }

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='daily_goals')
    date = models.DateField(default=date.today)
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES, default='steps')
    title = models.CharField(max_length=100)
    note = models.CharField(max_length=120, blank=True)
    unit = models.CharField(max_length=20, blank=True)
    target_value = models.FloatField(default=1, validators=[MinValueValidator(0.01)])
    current_value = models.FloatField(default=0, validators=[MinValueValidator(0)])
    reminder_time = models.TimeField(default='08:00')
    is_active = models.BooleanField(default=True)
    last_reminded_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['reminder_time', '-created_at']
