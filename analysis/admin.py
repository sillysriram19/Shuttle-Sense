from django.contrib import admin
from .models import Session, CoachAssignment, Feedback, DailyGoal

admin.site.register(Session)
admin.site.register(CoachAssignment)
admin.site.register(Feedback)
admin.site.register(DailyGoal)
