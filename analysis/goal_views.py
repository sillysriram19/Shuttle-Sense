from rest_framework import viewsets
from .models import DailyGoal
from .serializers import DailyGoalSerializer


class DailyGoalViewSet(viewsets.ModelViewSet):
    """CRUD API for a player's daily fitness and practice goals."""

    serializer_class = DailyGoalSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        qs = DailyGoal.objects.filter(owner=self.request.user)
        goal_date = self.request.query_params.get('date')
        if goal_date:
            qs = qs.filter(date=goal_date)
        return qs

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
