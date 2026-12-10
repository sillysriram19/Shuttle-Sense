from pathlib import Path
from django.conf import settings
from rest_framework import serializers
from .models import Session

class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Session
        fields = ['id', 'name', 'recording', 'court', 'player_id', 'status', 'progress', 'calibration', 'metadata', 'results', 'error', 'created_at']
        read_only_fields = ['id', 'status', 'progress', 'metadata', 'results', 'error', 'created_at']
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
