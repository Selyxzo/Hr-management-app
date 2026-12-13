from django.urls import path

from leave_management.api.views import (
    LeaveApprovalHistoryView,
    LeaveApprovalDetailView,
    LeaveApprovalListView,
    LeaveApprovalSettingsView,
    LeaveBalanceDetailView,
    LeaveBalanceListCreateView,
    LeaveRequestActionView,
    LeaveRequestDetailView,
    LeaveRequestListCreateView,
    LeaveRequestOnBehalfCreateView,
    LeaveTypeDetailView,
    LeaveTypeListCreateView,
)

urlpatterns = [
    path("approvals/", LeaveApprovalListView.as_view()),
    path("settings/approval/", LeaveApprovalSettingsView.as_view()),
    path("approvals/<uuid:approval_id>/", LeaveApprovalDetailView.as_view()),
    path("types/", LeaveTypeListCreateView.as_view()),
    path("types/<uuid:leave_type_id>/", LeaveTypeDetailView.as_view()),
    path("requests/", LeaveRequestListCreateView.as_view()),
    path("requests/on-behalf/", LeaveRequestOnBehalfCreateView.as_view()),
    path("requests/<uuid:request_id>/", LeaveRequestDetailView.as_view()),
    path(
        "requests/<uuid:request_id>/approve/",
        LeaveRequestActionView.as_view(action="approve"),
    ),
    path(
        "requests/<uuid:request_id>/reject/",
        LeaveRequestActionView.as_view(action="reject"),
    ),
    path(
        "requests/<uuid:request_id>/cancel/",
        LeaveRequestActionView.as_view(action="cancel"),
    ),
    path(
        "requests/<uuid:request_id>/archive/",
        LeaveRequestActionView.as_view(action="archive"),
    ),
    path(
        "requests/<uuid:request_id>/restore/",
        LeaveRequestActionView.as_view(action="restore"),
    ),
    path(
        "requests/<uuid:request_id>/approvals/",
        LeaveApprovalHistoryView.as_view(),
    ),
    path("balances/", LeaveBalanceListCreateView.as_view()),
    path("balances/<uuid:balance_id>/", LeaveBalanceDetailView.as_view()),
]
