
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from uuid import UUID

from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    RecruitmentEmail,
    CandidateNote,
    ApplicationActivity,
)

from recruitment.services.base import BaseRecruitmentService


class RecruitmentService(BaseRecruitmentService):

    def get_queryset(self):
        return Application.objects.select_related(
            "candidate", "position"
        ).prefetch_related("emails", "activities")

    def get_by_id(self, object_id):
        return self.get_queryset().get(pk=object_id)

    def get_all(self):
        return self.get_queryset().all()

    # --------------------------------------------------
    # JOB POSITIONS
    # --------------------------------------------------

    def get_positions(self, status=None):
        queryset = JobPosition.objects.select_related("created_by")

        if status:
            if status not in JobPosition.Status.values:
                raise ValidationError("Invalid position status.")
            queryset = queryset.filter(status=status)

        return queryset

    def get_position(self, position_id):
        return JobPosition.objects.get(pk=position_id)

    @transaction.atomic
    def create_position(self, data, created_by):
        self.validate_salary_range(
            data.get("salary_min"),
            data.get("salary_max")
        )

        return JobPosition.objects.create(
            **data,
            created_by=created_by
        )

    @transaction.atomic
    def update_position(self, position_id, data):
        position = JobPosition.objects.select_for_update().get(
            pk=position_id
        )

        self.validate_salary_range(
            data.get("salary_min", position.salary_min),
            data.get("salary_max", position.salary_max)
        )

        allowed_fields = {
            "title",
            "department",
            "description",
            "requirements",
            "responsibilities",
            "employment_type",
            "location",
            "salary_min",
            "salary_max",
            "status",
        }

        for field, value in data.items():
            if field not in allowed_fields:
                raise ValidationError(f"Field '{field}' cannot be updated.")
            setattr(position, field, value)

        position.save()
        return position

    def validate_salary_range(self, salary_min, salary_max):
        if (
            salary_min is not None
            and salary_max is not None
            and salary_min > salary_max
        ):
            raise ValidationError(
                {"salary_max": "Maximum salary cannot be lower than minimum salary."}
            )

    # --------------------------------------------------
    # CANDIDATES
    # --------------------------------------------------

    def get_candidates(self, search=None):
        queryset = Candidate.objects.all()

        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )

        return queryset

    def get_candidate(self, candidate_id):
        return Candidate.objects.prefetch_related(
            "applications",
            "emails__attachments",
            "notes",
        ).get(pk=candidate_id)

    @transaction.atomic
    def create_candidate(self, data):
        email = data.get("email", "").strip().lower()

        if Candidate.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                {"email": "A candidate with this email already exists."}
            )

        data["email"] = email
        return Candidate.objects.create(**data)

    @transaction.atomic
    def update_candidate(self, candidate_id, data):
        candidate = Candidate.objects.select_for_update().get(
            pk=candidate_id
        )

        if "email" in data:
            email = data["email"].strip().lower()

            if Candidate.objects.filter(
                email__iexact=email
            ).exclude(pk=candidate.pk).exists():
                raise ValidationError(
                    {"email": "A candidate with this email already exists."}
                )

            data["email"] = email

        allowed_fields = {
            "first_name",
            "last_name",
            "email",
            "phone",
            "location",
            "linkedin_url",
            "source",
        }

        for field, value in data.items():
            if field not in allowed_fields:
                raise ValidationError(f"Field '{field}' cannot be updated.")
            setattr(candidate, field, value)

        candidate.save()
        return candidate

    # --------------------------------------------------
    # APPLICATIONS
    # --------------------------------------------------

    def get_applications(self, position_id=None, status=None, search=None):
        queryset = self.get_queryset()

        if position_id:
            queryset = queryset.filter(position_id=position_id)

        if status:
            if status not in Application.Status.values:
                raise ValidationError("Invalid application status.")
            queryset = queryset.filter(status=status)

        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(candidate__first_name__icontains=search)
                | Q(candidate__last_name__icontains=search)
                | Q(candidate__email__icontains=search)
                | Q(position__title__icontains=search)
            )

        return queryset

    @transaction.atomic
    def create_application(self, candidate_id, position_id, actor=None):
        candidate = Candidate.objects.get(pk=candidate_id)
        position = None
        if position_id is not None:
            position = JobPosition.objects.select_for_update().get(pk=position_id)
            if position.status != JobPosition.Status.OPEN:
                raise ValidationError(
                    {"position": "Applications are only allowed for open positions."}
                )

        application = Application.objects.create(
            candidate=candidate,
            position=position,
        )

        ApplicationActivity.objects.create(
            application=application,
            actor=actor,
            action="APPLICATION_CREATED",
            description="Application created."
        )

        return application

    @transaction.atomic
    def assign_application_position(self, application_id, position, actor):
        application = Application.objects.select_for_update().get(pk=application_id)
        if application.status in {Application.Status.HIRED, Application.Status.REJECTED}:
            raise ValidationError("A closed application cannot change position.")
        old_position = application.position
        if old_position == position:
            return application
        application.position = position
        application.save(update_fields=["position", "updated_at"])
        ApplicationActivity.objects.create(
            application=application,
            actor=actor,
            action="POSITION_ASSIGNED" if position else "POSITION_UNASSIGNED",
            description=(
                f"Position set to {position.title}." if position
                else "Application returned to the unassigned queue."
            ),
        )
        return application

    @transaction.atomic
    def change_application_status(
        self,
        application_id,
        new_status,
        actor,
        description=""
    ):
        application = Application.objects.select_for_update().get(
            pk=application_id
        )

        if new_status not in Application.Status.values:
            raise ValidationError("Invalid application status.")

        if application.status == Application.Status.HIRED:
            raise ValidationError(
                "A hired application cannot be changed."
            )

        if application.status == Application.Status.REJECTED:
            raise ValidationError(
                "A rejected application cannot be changed."
            )

        old_status = application.status

        if old_status == new_status:
            return application

        application.status = new_status
        application.save(update_fields=["status", "updated_at"])

        ApplicationActivity.objects.create(
            application=application,
            actor=actor,
            action="STATUS_CHANGED",
            description=description,
            old_status=old_status,
            new_status=new_status,
        )

        return application

    # --------------------------------------------------
    # EMAILS
    # --------------------------------------------------

    def get_emails(self, application_id=None, processing_status=None):
        queryset = RecruitmentEmail.objects.select_related(
            "candidate", "application"
        ).prefetch_related("attachments")

        if application_id:
            try:
                application_id = UUID(str(application_id))
            except (TypeError, ValueError, AttributeError):
                raise ValidationError({"application": "Invalid application ID."})
            queryset = queryset.filter(application_id=application_id)

        if processing_status:
            if processing_status not in RecruitmentEmail.ProcessingStatus.values:
                raise ValidationError("Invalid processing status.")
            queryset = queryset.filter(
                processing_status=processing_status
            )

        return queryset

    @transaction.atomic
    def record_email(self, data):
        email, created = RecruitmentEmail.objects.get_or_create(
            gmail_message_id=data["gmail_message_id"],
            defaults=data
        )

        return email, created

    # --------------------------------------------------
    # NOTES
    # --------------------------------------------------

    @transaction.atomic
    def add_candidate_note(self, candidate_id, author, content):
        candidate = Candidate.objects.get(pk=candidate_id)

        if not content.strip():
            raise ValidationError(
                {"content": "Note content cannot be empty."}
            )

        return CandidateNote.objects.create(
            candidate=candidate,
            author=author,
            content=content.strip()
        )
