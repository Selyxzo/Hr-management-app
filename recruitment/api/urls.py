from django.urls import path

from recruitment.api.views import (
    JobPositionListCreateView,
    JobPositionDetailView,
    CandidateListCreateView,
    CandidateDetailView,
    CandidateNoteListCreateView,
    CandidateNoteDetailView,
    ApplicationListCreateView,
    ApplicationDetailView,
    ApplicationStatusView,
    ApplicationPositionView,
    RecruitmentEmailListView,
    RecruitmentEmailDetailView,
    RecruitmentEmailProcessView,
    RecruitmentEmailManualReviewView,
)


urlpatterns = [
    # Positions
    path("positions/", JobPositionListCreateView.as_view()),
    path("positions/<int:position_id>/", JobPositionDetailView.as_view()),

    # Candidates
    path("candidates/", CandidateListCreateView.as_view()),
    path("candidates/<uuid:candidate_id>/", CandidateDetailView.as_view()),
    path(
        "candidates/<uuid:candidate_id>/notes/",
        CandidateNoteListCreateView.as_view()
    ),
    path(
        "candidates/<uuid:candidate_id>/notes/<int:note_id>/",
        CandidateNoteDetailView.as_view(),
    ),

    # Applications
    path("applications/", ApplicationListCreateView.as_view()),
    path(
        "applications/<uuid:application_id>/",
        ApplicationDetailView.as_view()
    ),
    path(
        "applications/<uuid:application_id>/status/",
        ApplicationStatusView.as_view()
    ),
    path(
        "applications/<uuid:application_id>/position/",
        ApplicationPositionView.as_view()
    ),

    # Inbox
    path("emails/", RecruitmentEmailListView.as_view()),
    path("emails/<uuid:email_id>/", RecruitmentEmailDetailView.as_view()),
    path("emails/<uuid:email_id>/process/", RecruitmentEmailProcessView.as_view()),
    path("emails/<uuid:email_id>/review/", RecruitmentEmailManualReviewView.as_view()),
]
