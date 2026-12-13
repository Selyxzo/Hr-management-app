
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from uuid import UUID

from employees.models import Employee
from leave_management.services.annual_leave_service import ensure_annual_leave_balance
from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    RecruitmentEmail,
    EmailAttachment,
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

    def get_positions(self, status=None, search=None):
        queryset = JobPosition.objects.select_related("created_by")

        if status:
            if status not in JobPosition.Status.values:
                raise ValidationError("Invalid position status.")
            queryset = queryset.filter(status=status)

        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(department__icontains=search)
                | Q(description__icontains=search)
            )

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

    def get_candidates(self, search=None, source=None):
        hired_candidate_ids = Application.objects.filter(
            status=Application.Status.HIRED
        ).values("candidate_id")
        queryset = Candidate.objects.exclude(pk__in=hired_candidate_ids)

        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )

        if source:
            if source not in Candidate.Source.values:
                raise ValidationError("Invalid candidate source.")
            queryset = queryset.filter(source=source)

        return queryset

    def get_candidate(self, candidate_id):
        return Candidate.objects.prefetch_related(
            "applications",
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
        hired_candidate_ids = Application.objects.filter(
            status=Application.Status.HIRED
        ).values("candidate_id")
        queryset = self.get_queryset().exclude(candidate_id__in=hired_candidate_ids)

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

        return queryset.distinct()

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
        description="",
        hire_data=None,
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

        if new_status == Application.Status.HIRED:
            hire_data = hire_data or {}
            position = application.position

            position_id = hire_data.get("position_id")
            if position_id is not None:
                position = JobPosition.objects.select_for_update().filter(
                    pk=position_id,
                    status=JobPosition.Status.OPEN,
                ).first()
                if not position:
                    raise ValidationError({
                        "position_id": "Select an open position.",
                    })

            if position is None:
                position_title = str(hire_data.get("position_title", "")).strip()
                department = str(hire_data.get("department", "")).strip()
                if not position_title or not department:
                    raise ValidationError({
                        "position": "Provide a position title and department.",
                    })

                employment_type = hire_data.get(
                    "employment_type",
                    JobPosition.EmploymentType.FULL_TIME,
                )
                position = JobPosition.objects.select_for_update().filter(
                    title__iexact=position_title,
                    department__iexact=department,
                ).first()
                if position is None:
                    salary = hire_data.get("salary")
                    position = JobPosition.objects.create(
                        title=position_title,
                        department=department,
                        description=f"Hired position for {position_title}.",
                        employment_type=employment_type,
                        salary_min=salary,
                        salary_max=salary,
                        status=JobPosition.Status.CLOSED,
                        created_by=actor,
                    )

            candidate = application.candidate
            employee = Employee.objects.select_for_update().filter(
                email__iexact=candidate.email
            ).first()
            hire_date = hire_data.get("hire_date") or timezone.localdate()
            employment_type = hire_data.get(
                "employment_type",
                position.employment_type,
            )
            salary = hire_data.get("salary")

            if employee is None:
                employee = Employee.objects.create(
                    first_name=candidate.first_name,
                    last_name=candidate.last_name,
                    email=candidate.email,
                    phone=candidate.phone,
                    department=position.department,
                    position=position.title,
                    employment_type=employment_type,
                    hire_date=hire_date,
                    salary=salary,
                    status=Employee.Status.ACTIVE,
                )
            else:
                employee.department = position.department
                employee.position = position.title
                employee.employment_type = employment_type
                employee.hire_date = hire_date
                employee.status = Employee.Status.ACTIVE
                employee.termination_date = None
                if salary is not None:
                    employee.salary = salary
                employee.save(update_fields=[
                    "department",
                    "position",
                    "employment_type",
                    "hire_date",
                    "status",
                    "termination_date",
                    "salary",
                    "updated_at",
                ])

            ensure_annual_leave_balance(employee)
            application.position = position
            application.hired_employee = employee
            position.status = JobPosition.Status.CLOSED
            position.save(update_fields=["status", "updated_at"])

        application.status = new_status
        application.save(update_fields=[
            "status",
            "position",
            "hired_employee",
            "updated_at",
        ])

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

    def get_emails(
        self,
        application_id=None,
        candidate_id=None,
        employee_id=None,
        processing_status=None,
        archived=None,
        classification=None,
        workflow_type=None,
        workflow_record_id=None,
        search=None,
    ):
        queryset = RecruitmentEmail.objects.select_related(
            "candidate", "application"
        ).prefetch_related("attachments")

        if archived is True:
            queryset = queryset.filter(is_archived=True)
        elif archived is False:
            queryset = queryset.filter(is_archived=False)

        if application_id:
            try:
                application_id = UUID(str(application_id))
            except (TypeError, ValueError, AttributeError):
                raise ValidationError({"application": "Invalid application ID."})
            queryset = queryset.filter(application_id=application_id)

        if candidate_id:
            try:
                candidate_id = UUID(str(candidate_id))
            except (TypeError, ValueError, AttributeError):
                raise ValidationError({"candidate": "Invalid candidate ID."})
            candidate_email = Candidate.objects.filter(
                pk=candidate_id
            ).values_list("email", flat=True).first()
            if candidate_email is None:
                raise ValidationError({"candidate": "Candidate not found."})
            queryset = queryset.filter(
                Q(candidate_id=candidate_id)
                | Q(application__candidate_id=candidate_id)
                | Q(sender__iexact=candidate_email)
                | Q(recipient__iexact=candidate_email)
            )

        if employee_id:
            try:
                employee_id = int(employee_id)
            except (TypeError, ValueError):
                raise ValidationError({"employee": "Invalid employee ID."})
            employee = Employee.objects.select_related("user").filter(
                pk=employee_id
            ).first()
            if employee is None:
                raise ValidationError({"employee": "Employee not found."})

            candidate_ids = Candidate.objects.filter(
                Q(email__iexact=employee.email)
                | Q(applications__hired_employee_id=employee.pk)
            ).values("pk")
            related_emails = {employee.email.casefold()}
            if employee.user and employee.user.email:
                related_emails.add(employee.user.email.casefold())
            for candidate_email in Candidate.objects.filter(
                pk__in=candidate_ids
            ).values_list("email", flat=True):
                related_emails.add(candidate_email.casefold())

            related_messages = Q(
                candidate_id__in=candidate_ids
            ) | Q(application__hired_employee_id=employee.pk) | Q(
                application__candidate_id__in=candidate_ids
            )
            for address in related_emails:
                related_messages |= Q(sender__iexact=address) | Q(
                    recipient__iexact=address
                )

            from leave_management.models import LeaveRequest
            from offboarding.models import OffboardingProcess

            leave_request_ids = [
                str(value)
                for value in LeaveRequest.objects.filter(
                    employee_id=employee.pk
                ).values_list("pk", flat=True)
            ]
            offboarding_ids = [
                str(value)
                for value in OffboardingProcess.objects.filter(
                    employee_id=employee.pk
                ).values_list("pk", flat=True)
            ]
            if leave_request_ids:
                related_messages |= Q(
                    workflow_type="LEAVE_REQUEST",
                    workflow_record_id__in=leave_request_ids,
                )
            if offboarding_ids:
                related_messages |= Q(
                    workflow_type="OFFBOARDING",
                    workflow_record_id__in=offboarding_ids,
                )
            queryset = queryset.filter(related_messages)

        if workflow_type:
            if workflow_type not in {"LEAVE_REQUEST", "OFFBOARDING"}:
                raise ValidationError({"workflow_type": "Invalid workflow type."})
            queryset = queryset.filter(workflow_type=workflow_type)

        if workflow_record_id:
            queryset = queryset.filter(
                workflow_record_id=str(workflow_record_id)
            )

        if processing_status:
            if processing_status not in RecruitmentEmail.ProcessingStatus.values:
                raise ValidationError("Invalid processing status.")
            queryset = queryset.filter(
                processing_status=processing_status
            )

        if classification:
            if classification not in RecruitmentEmail.Classification.values:
                raise ValidationError("Invalid classification.")
            queryset = queryset.filter(classification=classification)

        if search:
            queryset = queryset.filter(
                Q(sender__icontains=search)
                | Q(subject__icontains=search)
                | Q(body__icontains=search)
            )

        return queryset.distinct()

    def get_cv_attachments(self, *, candidate_id=None, employee_id=None):
        if (candidate_id is None) == (employee_id is None):
            raise ValueError("Provide exactly one candidate or employee ID.")
        related_emails = self.get_emails(
            candidate_id=candidate_id,
            employee_id=employee_id,
        )
        return EmailAttachment.objects.filter(
            email__in=related_emails,
            attachment_type=EmailAttachment.AttachmentType.CV,
        ).select_related("email").distinct()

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
