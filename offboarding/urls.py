from django.urls import path

from offboarding.api import (
    OffboardingActionView,
    OffboardingDetailView,
    OffboardingListCreateView,
    OffboardingTaskActionView,
    OffboardingTaskDetailView,
    OffboardingTaskListView,
)

urlpatterns = [
    path("processes/", OffboardingListCreateView.as_view()),
    path("processes/<uuid:process_id>/", OffboardingDetailView.as_view()),
    path("processes/<uuid:process_id>/tasks/", OffboardingTaskListView.as_view()),
    path("processes/<uuid:process_id>/complete/", OffboardingActionView.as_view(action="complete")),
    path("processes/<uuid:process_id>/cancel/", OffboardingActionView.as_view(action="cancel")),
    path("tasks/<uuid:task_id>/complete/", OffboardingTaskActionView.as_view(action="complete")),
    path("tasks/<uuid:task_id>/reopen/", OffboardingTaskActionView.as_view(action="reopen")),
    path("tasks/<uuid:task_id>/", OffboardingTaskDetailView.as_view()),
]
