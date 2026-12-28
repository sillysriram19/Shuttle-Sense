import math
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import serializers
from .physics import jump_height, kinetic_energy

class CalculationInput(serializers.Serializer):
    flight_seconds = serializers.FloatField(min_value=0.001, max_value=2)
    mass_g = serializers.FloatField(min_value=0.001, max_value=100)
    speed_mps = serializers.FloatField(min_value=0, max_value=1000)

    def validate(self, attrs):
        if not all(math.isfinite(value) for value in attrs.values()):
            raise serializers.ValidationError('Measurements must be finite numbers.')
        return attrs

@api_view(['POST'])
def calculate(request):
    data = CalculationInput(data=request.data)
    data.is_valid(raise_exception=True)
    values = data.validated_data
    jump = jump_height(values['flight_seconds'])
    return Response({'source': 'backend', 'jump_height_cm': jump['height_m'] * 100, 'jump_height_in': jump['height_m'] * 39.3700787, 'energy_j': kinetic_energy(values['mass_g']/1000, values['speed_mps']), 'assumption': jump['assumption'], 'reliability': 'Estimate from manually entered inputs; not a measurement from video.'})
