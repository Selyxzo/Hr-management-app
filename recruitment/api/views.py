
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db import transaction
from django.utils import timezone

import logging
import uuid

logger = logging.getLogger(__name__)

from django.core.files.base import ContentFile

from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    ApplicationActivity,
    DeletedGmailMessage,
    RecruitmentEmail,
    EmailAttachment,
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
    ApplicationPositionSerializer,
    ApplicationStatusSerializer,
    RecruitmentEmailSerializer,
    EmailAttachmentSerializer,
    ManualRecruitmentInputSerializer,
    EmailManualReviewSerializer,
    CandidateNoteSerializer,
    CandidateNoteCreateSerializer,
)


recruitment_service = RecruitmentService()


class RecruitmentPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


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
            status=request.query_params.get("status"),
            search=request.query_params.get("search"),
        )

        paginator = RecruitmentPagination()
        page = paginator.paginate_queryset(positions, request, view=self)
        serializer = JobPositionSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = JobPositionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        position = self.execute(
            recruitment_service.create_position,
            serializer.validated_data,
            request.user
        )

        return Response(
            JobPositionSerializer(position, context={"request": request}).data,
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
        return Response(JobPositionSerializer(position, context={"request": request}).data)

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

        return Response(JobPositionSerializer(position, context={"request": request}).data)

    def delete(self, request, position_id):
        position = self.get_object(position_id)
        if position.applications.exists():
            raise ValidationError({
                "position": "This position cannot be deleted because applications are linked to it."
            })
        position.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------
# CANDIDATES
# --------------------------------------------------

class CandidateListCreateView(RecruitmentBaseView):

    def get(self, request):
        candidates = recruitment_service.get_candidates(
            search=request.query_params.get("search"),
            source=request.query_params.get("source"),
        )

        paginator = RecruitmentPagination()
        page = paginator.paginate_queryset(candidates, request, view=self)
        serializer = CandidateSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = CandidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        candidate = self.execute(
            recruitment_service.create_candidate,
            serializer.validated_data
        )

        return Response(
            CandidateSerializer(candidate, context={"request": request}).data,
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

        data = CandidateSerializer(candidate, context={"request": request}).data
        data["applications"] = ApplicationListSerializer(
            candidate.applications.all(),
            many=True,
            context={"request": request},
        ).data
        data["cv_attachments"] = EmailAttachmentSerializer(
            recruitment_service.get_cv_attachments(candidate_id=candidate.pk),
            many=True,
            context={"request": request},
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

        return Response(CandidateSerializer(candidate, context={"request": request}).data)

    def delete(self, request, candidate_id):
        candidate = self.get_object(candidate_id)
        if candidate.applications.filter(
            status=Application.Status.HIRED
        ).exists():
            raise ValidationError({
                "candidate": "This candidate cannot be deleted because a hired application is linked to an employee record."
            })
        candidate.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CandidateNoteListCreateView(RecruitmentBaseView):

    def get(self, request, candidate_id):
        if not Candidate.objects.filter(pk=candidate_id).exists():
            raise Http404

        from recruitment.models import CandidateNote

        notes = CandidateNote.objects.filter(
            candidate_id=candidate_id
        ).select_related("author")

        return Response(CandidateNoteSerializer(notes, many=True, context={"request": request}).data)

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
            CandidateNoteSerializer(note, context={"request": request}).data,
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
        return Response(CandidateNoteSerializer(note, context={"request": request}).data)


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

        paginator = RecruitmentPagination()
        page = paginator.paginate_queryset(applications, request, view=self)
        serializer = ApplicationListSerializer(
            page,
            many=True,
            context={"request": request},
        )
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        application = self.execute(
            recruitment_service.create_application,
            serializer.validated_data["candidate_id"],
            serializer.validated_data.get("position_id"),
            request.user
        )

        return Response(
            ApplicationDetailSerializer(application, context={"request": request}).data,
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
            ApplicationDetailSerializer(application, context={"request": request}).data
        )

    def delete(self, request, application_id):
        application = self.get_object(application_id)
        if application.status == Application.Status.HIRED or application.hired_employee_id:
            raise ValidationError({
                "application": "Hired applications cannot be deleted because employee records remain linked."
            })
        application.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplicationStatusView(RecruitmentBaseView):

    def post(self, request, application_id):
        serializer = ApplicationStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            hire_fields = {
                "position_id",
                "position_title",
                "department",
                "employment_type",
                "hire_date",
                "salary",
            }
            hire_data = {
                key: serializer.validated_data[key]
                for key in hire_fields
                if key in serializer.validated_data
            }
            application = self.execute(
                recruitment_service.change_application_status,
                application_id,
                serializer.validated_data["status"],
                request.user,
                serializer.validated_data.get("description", ""),
                hire_data,
            )
        except Application.DoesNotExist:
            raise Http404

        return Response(
            ApplicationDetailSerializer(application, context={"request": request}).data
        )


class ApplicationPositionView(RecruitmentBaseView):
    def post(self, request, application_id):
        serializer = ApplicationPositionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = recruitment_service.assign_application_position(
                application_id,
                serializer.validated_data["position"],
                request.user,
            )
        except Application.DoesNotExist:
            raise Http404
        except DjangoValidationError as exc:
            handle_service_error(exc)
        except IntegrityError:
            raise ValidationError({"position_id": "This candidate already has an application for that position."})
        return Response(ApplicationDetailSerializer(application, context={"request": request}).data)


# --------------------------------------------------
# EMAIL INBOX
# --------------------------------------------------

class RecruitmentEmailPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


class RecruitmentEmailManualImportView(RecruitmentBaseView):
    def post(self, request):
        uploaded_file = request.FILES.get("file")
        data = {
            "subject": request.data.get("subject", ""),
            "sender": request.data.get("sender", "manual-upload@manual.invalid"),
            "recipient": request.data.get("recipient", "hr@workspace.local"),
            "body": request.data.get("body", ""),
            "classification_hint": request.data.get(
                "classification_hint",
                "UNKNOWN",
            ),
            "force_hr_review": request.data.get("force_hr_review", False),
        }
        if request.data.get("employee_id") not in (None, ""):
            data["employee_id"] = request.data["employee_id"]
        if uploaded_file:
            extension = uploaded_file.name.rsplit(".", 1)[-1].lower()
            if extension not in {"pdf", "docx", "txt"}:
                raise ValidationError({
                    "file": "Supported formats are PDF, DOCX, and TXT."
                })
        if not data["body"].strip() and not uploaded_file:
            raise ValidationError({
                "body": "Provide text content or upload a PDF, DOCX, or TXT file."
            })

        serializer = ManualRecruitmentInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        reference = f"MANUAL-{uuid.uuid4().hex}"
        email = RecruitmentEmail.objects.create(
            gmail_message_id=reference,
            gmail_thread_id=reference,
            source_provider="MANUAL",
            source_reference=reference,
            sender=values["sender"],
            recipient=values["recipient"],
            subject=values["subject"],
            body=values["body"],
            received_at=timezone.now(),
            classification=(
                values["classification_hint"]
                if values["classification_hint"] != "UNKNOWN"
                else RecruitmentEmail.Classification.UNKNOWN
            ),
            processing_status=RecruitmentEmail.ProcessingStatus.PENDING,
            raw_metadata={
                "source": "manual_upload",
                "classification_hint": values["classification_hint"],
                "submitted_by": request.user.email,
                "force_hr_review": values["force_hr_review"],
                **(
                    {"employee_id": values["employee_id"].pk}
                    if values.get("employee_id")
                    else {}
                ),
            },
        )

        if uploaded_file:
            extension = uploaded_file.name.rsplit(".", 1)[-1].lower()
            attachment_type = EmailAttachment.AttachmentType.CV
            attachment = EmailAttachment(
                email=email,
                original_filename=uploaded_file.name,
                mime_type=getattr(uploaded_file, "content_type", "") or "",
                file_size=uploaded_file.size,
                attachment_type=attachment_type,
            )
            attachment.file.save(
                uploaded_file.name,
                ContentFile(uploaded_file.read()),
                save=True,
            )

        from ai_processing.tasks import process_recruitment_email

        task = process_recruitment_email.delay(str(email.pk))
        return Response(
            {
                "detail": "Upload queued for processing.",
                "email_id": str(email.pk),
                "task_id": task.id,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class RecruitmentEmailListView(RecruitmentBaseView):

    def get(self, request):
        archived_value = request.query_params.get("archived")
        archived = None
        if archived_value == "true":
            archived = True
        elif archived_value == "false":
            archived = False
        emails = recruitment_service.get_emails(
            application_id=request.query_params.get("application"),
            candidate_id=request.query_params.get("candidate"),
            employee_id=request.query_params.get("employee"),
            processing_status=request.query_params.get("processing_status"),
            archived=archived,
            classification=request.query_params.get("classification"),
            workflow_type=request.query_params.get("workflow_type"),
            workflow_record_id=request.query_params.get("workflow_record_id"),
            search=request.query_params.get("search"),
        )

        paginator = RecruitmentEmailPagination()
        page = paginator.paginate_queryset(emails, request, view=self)
        serializer = RecruitmentEmailSerializer(
            page,
            many=True,
            context={"request": request},
        )
        response = paginator.get_paginated_response(serializer.data)
        count_queryset = RecruitmentEmail.objects.all()
        if archived is not None:
            count_queryset = count_queryset.filter(is_archived=archived)
        response.data["counts"] = {
            "ALL": count_queryset.count(),
            "NEEDS_REVIEW": count_queryset.filter(
                processing_status=RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW
            ).count(),
            "FAILED": count_queryset.filter(
                processing_status=RecruitmentEmail.ProcessingStatus.FAILED
            ).count(),
            "PROCESSED": count_queryset.filter(
                processing_status=RecruitmentEmail.ProcessingStatus.PROCESSED
            ).count(),
            "ARCHIVED": RecruitmentEmail.objects.filter(is_archived=True).count(),
        }
        return response


class RecruitmentEmailDetailView(RecruitmentBaseView):
    def get(self, request, email_id):
        try:
            email = RecruitmentEmail.objects.prefetch_related("attachments").get(pk=email_id)
        except RecruitmentEmail.DoesNotExist:
            raise Http404
        return Response(RecruitmentEmailSerializer(email, context={"request": request}).data)


class RecruitmentEmailActionView(RecruitmentBaseView):
    action = None

    def post(self, request, email_id):
        try:
            email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
        except RecruitmentEmail.DoesNotExist:
            raise Http404

        if self.action == "archive":
            email.is_archived = True
            email.archived_at = timezone.now()
            email.archived_by = request.user
            email.save(update_fields=["is_archived", "archived_at", "archived_by"])
        elif self.action == "restore":
            email.is_archived = False
            email.archived_at = None
            email.archived_by = None
            email.save(update_fields=["is_archived", "archived_at", "archived_by"])
        elif self.action == "delete":
            if not email.is_archived:
                raise ValidationError({
                    "is_archived": "Archive the email before permanent deletion."
                })
            if email.candidate_id or email.application_id or email.workflow_record_id:
                raise ValidationError({
                    "email": "Emails linked to candidates or workflow records cannot be permanently deleted."
                })
            DeletedGmailMessage.objects.update_or_create(
                gmail_message_id=email.gmail_message_id,
                defaults={"deleted_by": request.user},
            )
            email.delete()
            return Response({"detail": "Email permanently deleted."}, status=status.HTTP_200_OK)

        return Response(
            RecruitmentEmailSerializer(email, context={"request": request}).data
        )


class RecruitmentEmailBulkActionView(RecruitmentBaseView):
    action = None

    def post(self, request):
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids:
            raise ValidationError({"ids": "Provide at least one email ID."})
        if len(ids) > 100:
            raise ValidationError({"ids": "A maximum of 100 emails can be processed at once."})

        emails = RecruitmentEmail.objects.select_for_update().filter(pk__in=ids)
        found = list(emails)
        if len(found) != len(set(str(value) for value in ids)):
            raise ValidationError({"ids": "One or more email IDs could not be found."})

        if self.action == "archive":
            now = timezone.now()
            for email in found:
                email.is_archived = True
                email.archived_at = now
                email.archived_by = request.user
            RecruitmentEmail.objects.bulk_update(
                found,
                ["is_archived", "archived_at", "archived_by"],
            )
        elif self.action == "restore":
            for email in found:
                email.is_archived = False
                email.archived_at = None
                email.archived_by = None
            RecruitmentEmail.objects.bulk_update(
                found,
                ["is_archived", "archived_at", "archived_by"],
            )
        elif self.action == "delete":
            blocked = [
                str(email.pk)
                for email in found
                if not email.is_archived
                or email.candidate_id
                or email.application_id
                or email.workflow_record_id
            ]
            if blocked:
                raise ValidationError({
                    "ids": "Only archived emails with no linked workflow can be permanently deleted."
                })
            DeletedGmailMessage.objects.bulk_create(
                [
                    DeletedGmailMessage(
                        gmail_message_id=email.gmail_message_id,
                        deleted_by=request.user,
                    )
                    for email in found
                ],
                ignore_conflicts=True,
            )
            emails.delete()

        return Response({
            "detail": f"{len(found)} email(s) processed.",
            "count": len(found),
        })


class RecruitmentEmailProcessView(RecruitmentBaseView):
    def post(self, request, email_id):
        try:
            email = RecruitmentEmail.objects.get(pk=email_id)
        except RecruitmentEmail.DoesNotExist:
            raise Http404

        if email.processing_status in {
            RecruitmentEmail.ProcessingStatus.PROCESSED,
            RecruitmentEmail.ProcessingStatus.PROCESSING,
        }:
            raise ValidationError({
                "processing_status": "This email cannot be queued in its current state."
            })

        from ai_processing.tasks import process_recruitment_email

        task = process_recruitment_email.delay(str(email.pk))
        return Response(
            {"detail": "Email processing queued.", "task_id": task.id},
            status=status.HTTP_202_ACCEPTED,
        )


class RecruitmentEmailManualReviewView(RecruitmentBaseView):
    def post(self, request, email_id):
        try:
            return self._handle_review(request, email_id)
        except Exception:
            logger.exception("Manual email review failed")
            raise


    def _handle_review(self, request, email_id):
        serializer = EmailManualReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        with transaction.atomic():
            try:
                email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
            except RecruitmentEmail.DoesNotExist:
                raise Http404
            if email.processing_status not in {
                RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW,
                RecruitmentEmail.ProcessingStatus.FAILED,
            }:
                raise ValidationError({
                    "processing_status": "Manual review is only available for messages that need review or failed processing."
                })

            if values["action"] == "APPLICATION":
                position_id = values.get("position_id")
                position = JobPosition.objects.filter(
                    pk=position_id, status=JobPosition.Status.OPEN
                ).first() if position_id else None
                if position_id and not position:
                    raise ValidationError({"position_id": "Select an open position, or leave this blank."})
                candidate_email = values["candidate_email"].strip().lower()
                candidate, created_candidate = Candidate.objects.get_or_create(
                    email=candidate_email,
                    defaults={
                        "first_name": values.get("first_name", "").strip(),
                        "last_name": values.get("last_name", "").strip(),
                        "phone": values.get("phone", "").strip(),
                        "source": Candidate.Source.EMAIL,
                        "ai_summary": email.ai_summary,
                    },
                )
                if not created_candidate:
                    changed = []
                    for field in ("first_name", "last_name", "phone"):
                        supplied = values.get(field, "").strip()
                        if supplied and not getattr(candidate, field):
                            setattr(candidate, field, supplied)
                            changed.append(field)
                    if changed:
                        candidate.save(update_fields=changed + ["updated_at"])
                application, created = Application.objects.get_or_create(
                    candidate=candidate,
                    position=position,
                    defaults={
                        "status": Application.Status.NEW,
                        "ai_summary": email.ai_summary,
                    },
                )
                if created:
                    ApplicationActivity.objects.create(
                        application=application,
                        actor=request.user,
                        action="APPLICATION_CREATED",
                        description="Application created during manual email review.",
                        new_status=Application.Status.NEW,
                    )
                email.candidate = candidate
                email.application = application
                email.classification = RecruitmentEmail.Classification.APPLICATION
                email.workflow_type = ""
                email.workflow_record_id = ""
            elif values["action"] == "LEAVE_REQUEST":
                from leave_management.services import LeaveService

                try:
                    leave_request = LeaveService().create_request_for_employee(
                        values["employee"],
                        {
                            "leave_type": values["leave_type"],
                            "start_date": values["start_date"],
                            "end_date": values["end_date"],
                            "reason": values.get("reason", ""),
                        },
                    )
                except DjangoValidationError as exc:
                    handle_service_error(exc)
                email.classification = RecruitmentEmail.Classification.LEAVE_REQUEST
                email.workflow_type = "LEAVE_REQUEST"
                email.workflow_record_id = str(leave_request.pk)
            elif values["action"] == "OFFBOARDING":
                from offboarding.services import OffboardingService

                try:
                    process = OffboardingService().create_process(
                        values["employee"],
                        values["notification_date"],
                        values["last_working_day"],
                        values.get("reason", ""),
                        created_by=request.user,
                    )
                except DjangoValidationError as exc:
                    handle_service_error(exc)
                email.classification = RecruitmentEmail.Classification.OFFBOARDING
                email.workflow_type = "OFFBOARDING"
                email.workflow_record_id = str(process.pk)
            else:
                email.classification = RecruitmentEmail.Classification.OTHER
                email.workflow_type = ""
                email.workflow_record_id = ""

            email.processing_status = RecruitmentEmail.ProcessingStatus.PROCESSED
            email.save()

        return Response(RecruitmentEmailSerializer(email, context={"request": request}).data)