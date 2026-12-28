import math
from decimal import Decimal
from rest_framework import serializers
from .models import PlayerProfile


class PlayerProfileSerializer(serializers.ModelSerializer):
    height_in = serializers.FloatField(required=False, allow_null=True, min_value=12, max_value=120)
    height_ft = serializers.DecimalField(
        max_digits=4, decimal_places=2, required=False, allow_null=True,
        min_value=Decimal('1'), max_value=Decimal('10'),
    )

    class Meta:
        model = PlayerProfile
        exclude = ['id', 'user']

    def validate_height_in(self, value):
        if value is not None and not math.isfinite(value):
            raise serializers.ValidationError('Height must be a finite number.')
        return value

    def validate(self, attrs):
        if 'height_ft' in attrs:
            feet = attrs.pop('height_ft')
            if 'height_in' in attrs or 'height_cm' in attrs:
                raise serializers.ValidationError('Enter height in one unit only.')
            attrs['height_cm'] = None if feet is None else round(feet * Decimal('30.48'), 1)
        if 'height_in' in attrs:
            inches = attrs.pop('height_in')
            attrs['height_cm'] = None if inches is None else round(Decimal(str(inches)) * Decimal('2.54'), 1)
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['height_in'] = round(float(instance.height_cm) / 2.54, 1) if instance.height_cm is not None else None
        data['height_ft'] = (
            str(round(instance.height_cm / Decimal('30.48'), 2))
            if instance.height_cm is not None else None
        )
        return data
