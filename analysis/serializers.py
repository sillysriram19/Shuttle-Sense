import math
from datetime import date
from pathlib import Path
from django.conf import settings
from rest_framework import serializers
from .models import Session, Feedback, DailyGoal


class FeedbackSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source='author.username', read_only=True)

    class Meta:
        model = Feedback
        fields = ['id', 'author', 'text', 'created_at']
        read_only_fields = ['id', 'author', 'created_at']


class DailyGoalSerializer(serializers.ModelSerializer):
    reminded_today = serializers.SerializerMethodField()

    def get_reminded_today(self, goal):
        return goal.last_reminded_date == date.today()

    class Meta:
        model = DailyGoal
        fields = ['id', 'category', 'title', 'note', 'reminder_time', 'is_active', 'last_reminded_date', 'reminded_today', 'created_at', 'updated_at']
        read_only_fields = ['id', 'reminded_today', 'created_at', 'updated_at']

    def validate_title(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Title is required.')
        return cleaned

    def validate_note(self, value):
        return value.strip()


class SessionSerializer(serializers.ModelSerializer):
    display_metrics = serializers.SerializerMethodField()
    feedback = FeedbackSerializer(many=True, read_only=True)

    def get_display_metrics(self, session):
        metadata = session.metadata or {}
        duration = metadata.get('duration_seconds')
        if duration is None and metadata.get('fps', 0) > 0:
            duration = metadata.get('frame_count', 0) / metadata['fps']
        results = session.results or {}
        valid = session.status == 'completed' and results.get('validated') is True
        score = None
        if session.status == 'completed':
            score = results.get('overall_score')
            if score is None and results.get('pose_frames'):
                from .inference import compute_session_score
                score = compute_session_score(results)
        jump_cm = results.get('jump_cm') if valid else (results.get('jump', {}).get('peak_jump_cm') if session.status == 'completed' else None)
        jump_in = results.get('jump', {}).get('peak_jump_in') if session.status == 'completed' else None
        reliability = 'Validated analysis' if valid else ('Estimated session score' if score is not None else 'No validated measurements available.')
        return {'duration_seconds': duration, 'score': score, 'jump_cm': jump_cm, 'jump_in': jump_in, 'reliability': reliability}

    class Meta:
        model = Session
        fields = ['id', 'name', 'recording', 'court', 'player_id', 'status', 'progress', 'calibration', 'metadata', 'results', 'error', 'created_at', 'display_metrics', 'feedback']
        read_only_fields = ['id', 'status', 'progress', 'metadata', 'results', 'error', 'created_at', 'feedback']
        extra_kwargs = {'recording': {'write_only': True}}

    def validate_recording(self, value):
        if Path(value.name).suffix.lower() not in ['.mp4', '.mov', '.avi', '.webm']:
            raise serializers.ValidationError('Unsupported video extension.')
        if value.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise serializers.ValidationError('Video exceeds upload limit.')
        return value

    def validate_player_id(self, value):
        if value < 1:
            raise serializers.ValidationError('Player ID must be positive.')
        return value

    def validate_calibration(self, value):
        if not value:
            return value
        from .calibration import validate_corners
        try:
            validate_corners(value['points'])
        except (KeyError, ValueError, TypeError):
            raise serializers.ValidationError('Provide four ordered, convex court corners as [x, y] coordinates.')
        return {'points': value['points'], 'validated': False}
