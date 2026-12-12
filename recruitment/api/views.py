
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    RecruitmentEmail,
    CandidateNote,
)

from recruitment.services.recruitment_service import RecruitmentService
from recruitment.api.permissions import IsHRManager

from recruitment.api.serializers import (
    JobPositionSerializer,
    CandidateSerializer,
    ApplicationListSerializer,
    ApplicationDetailSerializer,
    ApplicationCreateSerializer,
    ApplicationStatusSerializer,
    RecruitmentEmailSerializer,
    CandidateNoteSerializer,
    CandidateNoteCreateSerializer,
)


recruitment_service = RecruitmentService()


def handle_service_error(error):
    if isinstance(error, DjangoValidationError):
        if hasattr(error, "message_dict"):
            raise ValidationError(error.message_dict)
        raise ValidationError(error.messages)

    raise error


class RecruitmentBaseView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def execute(self, callback, *args, **kwargs):
        try:
            return callback(*args, **kwargs)
        except DjangoValidationError as error:
            handle_service_error(error)


# --------------------------------------------------
# JOB POSITIONS
# --------------------------------------------------

class JobPositionListCreateView(RecruitmentBaseView):

    def get(self, request):
        positions = recruitment_service.get_positions(
            status=request.query_params.get("status")
        )

        serializer = JobPositionSerializer(positions, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = JobPositionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        position = self.execute(
            recruitment_service.create_position,
            serializer.validated_data,
            request.user
        )

        return Response(
            JobPositionSerializer(position).data,
            status=status.HTTP_201_CREATED
        )


class JobPositionDetailView(RecruitmentBaseView):

    def get_object(self, position_id):
        try:
            return recruitment_service.get_position(position_id)
        except JobPosition.DoesNotExist:
            raise Http404

    def get(self, request, position_id):
        position = self.get_object(position_id)
        return Response(JobPositionSerializer(position).data)

    def patch(self, request, position_id):
        position = self.get_object(position_id)

        serializer = JobPositionSerializer(
            position,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)

        position = self.execute(
            recruitment_service.update_position,
            position_id,
            serializer.validated_data
        )

        return Response(JobPositionSerializer(position).data)


# --------------------------------------------------
# CANDIDATES
# --------------------------------------------------

class CandidateListCreateView(RecruitmentBaseView):

    def get(self, request):
        candidates = recruitment_service.get_candidates(
            search=request.query_params.get("search")
        )

        serializer = CandidateSerializer(candidates, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = CandidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        candidate = self.execute(
            recruitment_service.create_candidate,
            serializer.validated_data
        )

        return Response(
            CandidateSerializer(candidate).data,
            status=status.HTTP_201_CREATED
        )


class CandidateDetailView(RecruitmentBaseView):

    def get_object(self, candidate_id):
        try:
            return recruitment_service.get_candidate(candidate_id)
        except Candidate.DoesNotExist:
            raise Http404

    def get(self, request, candidate_id):
        candidate = self.get_object(candidate_id)

        data = CandidateSerializer(candidate).data
        data["applications"] = ApplicationListSerializer(
            candidate.applications.all(),
            many=True
        ).data
        data["emails"] = RecruitmentEmailSerializer(
            candidate.emails.all(),
            many=True
        ).data
        data["notes"] = CandidateNoteSerializer(
            candidate.notes.all(),
            many=True
        ).data

        return Response(data)

    def patch(self, request, candidate_id):
        candidate = self.get_object(candidate_id)

        serializer = CandidateSerializer(
            candidate,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)

        candidate = self.execute(
            recruitment_service.update_candidate,
            candidate_id,
            serializer.validated_data
        )

        return Response(CandidateSerializer(candidate).data)


class CandidateNoteListCreateView(RecruitmentBaseView):

    def get(self, request, candidate_id):
        if not Candidate.objects.filter(pk=candidate_id).exists():
            raise Http404

        from recruitment.models import CandidateNote

        notes = CandidateNote.objects.filter(
            candidate_id=candidate_id
        ).select_related("author")

        return Response(CandidateNoteSerializer(notes, many=True).data)

    def post(self, request, candidate_id):
        serializer = CandidateNoteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        note = self.execute(
            recruitment_service.add_candidate_note,
            candidate_id,
            request.user,
            serializer.validated_data["content"]
        )

        return Response(
            CandidateNoteSerializer(note).data,
            status=status.HTTP_201_CREATED
        )


class CandidateNoteDetailView(RecruitmentBaseView):
    def get(self, request, candidate_id, note_id):
        try:
            note = CandidateNote.objects.select_related("candidate", "author").get(
                pk=note_id, candidate_id=candidate_id
            )
        except CandidateNote.DoesNotExist:
            raise Http404
        return Response(CandidateNoteSerializer(note).data)


# --------------------------------------------------
# APPLICATIONS
# --------------------------------------------------

class ApplicationListCreateView(RecruitmentBaseView):

    def get(self, request):
        applications = recruitment_service.get_applications(
            position_id=request.query_params.get("position"),
            status=request.query_params.get("status"),
            search=request.query_params.get("search")
        )

        serializer = ApplicationListSerializer(
            applications,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        application = self.execute(
            recruitment_service.create_application,
            serializer.validated_data["candidate_id"],
            serializer.validated_data["position_id"],
            request.user
        )

        return Response(
            ApplicationDetailSerializer(application).data,
            status=status.HTTP_201_CREATED
        )


class ApplicationDetailView(RecruitmentBaseView):

    def get_object(self, application_id):
        try:
            return recruitment_service.get_by_id(application_id)
        except Application.DoesNotExist:
            raise Http404

    def get(self, request, application_id):
        application = self.get_object(application_id)

        return Response(
            ApplicationDetailSerializer(application).data
        )


class ApplicationStatusView(RecruitmentBaseView):

    def post(self, request, application_id):
        serializer = ApplicationStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            application = self.execute(
                recruitment_service.change_application_status,
                application_id,
                serializer.validated_data["status"],
                request.user,
                serializer.validated_data.get("description", "")
            )
        except Application.DoesNotExist:
            raise Http404

        return Response(
            ApplicationDetailSerializer(application).data
        )


# --------------------------------------------------
# EMAIL INBOX
# --------------------------------------------------

class RecruitmentEmailListView(RecruitmentBaseView):

    def get(self, request):
        emails = recruitment_service.get_emails(
            application_id=request.query_params.get("application"),
            processing_status=request.query_params.get("processing_status")
        )

        serializer = RecruitmentEmailSerializer(emails, many=True)
        return Response(serializer.data)


class RecruitmentEmailDetailView(RecruitmentBaseView):
    def get(self, request, email_id):
        try:
            email = RecruitmentEmail.objects.prefetch_related("attachments").get(pk=email_id)
        except RecruitmentEmail.DoesNotExist:
            raise Http404
        return Response(RecruitmentEmailSerializer(email).data)
