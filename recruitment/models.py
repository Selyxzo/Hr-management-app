
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


class JobPosition(models.Model):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"
        ARCHIVED = "ARCHIVED", "Archived"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full Time"
        PART_TIME = "PART_TIME", "Part Time"
        CONTRACT = "CONTRACT", "Contract"
        INTERN = "INTERN", "Intern"

    title = models.CharField(max_length=150)
    department = models.CharField(max_length=100)
    description = models.TextField()
    requirements = models.JSONField(default=list, blank=True)
    responsibilities = models.JSONField(default=list, blank=True)

    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        default=EmploymentType.FULL_TIME
    )

    location = models.CharField(max_length=150, blank=True)
    salary_min = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)]
    )
    salary_max = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)]
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_job_positions"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Candidate(models.Model):

    class Source(models.TextChoices):
        EMAIL = "EMAIL", "Email"
        MANUAL = "MANUAL", "Manual"
        REFERRAL = "REFERRAL", "Referral"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=30, blank=True)

    location = models.CharField(max_length=150, blank=True)
    linkedin_url = models.URLField(blank=True)

    source = models.CharField(
        max_length=20,
        choices=Source.choices,
        default=Source.EMAIL
    )

    # Structured information extracted from the CV.
    extracted_data = models.JSONField(default=dict, blank=True)

    # General AI-generated profile summary.
    ai_summary = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.email})"


class Application(models.Model):

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        SCREENING = "SCREENING", "Screening"
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        INTERVIEW = "INTERVIEW", "Interview"
        OFFER = "OFFER", "Offer"
        HIRED = "HIRED", "Hired"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    candidate = models.ForeignKey(
        Candidate,
        on_delete=models.CASCADE,
        related_name="applications"
    )

    position = models.ForeignKey(
        JobPosition,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applications"
    )

    hired_employee = models.OneToOneField(
        "employees.Employee",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="hired_application",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW
    )

    # AI assessment is informational, never a hiring decision.
    ai_summary = models.TextField(blank=True)
    ai_match_score = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    ai_analysis = models.JSONField(default=dict, blank=True)

    applied_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "position"],
                name="unique_candidate_position_application"
            )
        ]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["position", "status"]),
        ]

    def __str__(self):
        return f"{self.candidate.email} - {self.position.title if self.position else 'Unassigned'}"


class RecruitmentEmail(models.Model):

    class Direction(models.TextChoices):
        INBOUND = "INBOUND", "Inbound"
        OUTBOUND = "OUTBOUND", "Outbound"

    class Classification(models.TextChoices):
        APPLICATION = "APPLICATION", "Application"
        FOLLOW_UP = "FOLLOW_UP", "Follow-up"
        INTERVIEW = "INTERVIEW", "Interview"
        LEAVE_REQUEST = "LEAVE_REQUEST", "Leave request"
        OFFBOARDING = "OFFBOARDING", "Offboarding"
        OTHER = "OTHER", "Other"
        UNKNOWN = "UNKNOWN", "Unknown"

    class ProcessingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PROCESSING = "PROCESSING", "Processing"
        PROCESSED = "PROCESSED", "Processed"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs Review"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    source_provider = models.CharField(
        max_length=30,
        default="GMAIL",
    )
    source_reference = models.CharField(
        max_length=255,
        blank=True,
    )

    gmail_message_id = models.CharField(max_length=255, unique=True)
    gmail_thread_id = models.CharField(max_length=255, db_index=True)

    candidate = models.ForeignKey(
        Candidate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="emails"
    )

    application = models.ForeignKey(
        Application,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="emails"
    )

    direction = models.CharField(
        max_length=10,
        choices=Direction.choices,
        default=Direction.INBOUND
    )

    sender = models.EmailField()
    recipient = models.EmailField()
    subject = models.CharField(max_length=500, blank=True)
    body = models.TextField(blank=True)
    received_at = models.DateTimeField(default=timezone.now)

    classification = models.CharField(
        max_length=20,
        choices=Classification.choices,
        default=Classification.UNKNOWN
    )

    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING
    )

    ai_summary = models.TextField(blank=True)
    ai_review_note = models.TextField(blank=True)
    ai_confidence = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(1)]
    )

    workflow_type = models.CharField(max_length=20, blank=True)
    workflow_record_id = models.CharField(max_length=64, blank=True)

    raw_metadata = models.JSONField(default=dict, blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="archived_recruitment_emails",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
        indexes = [
            models.Index(fields=["processing_status"]),
            models.Index(fields=["classification"]),
        ]

    def __str__(self):
        return self.subject or self.gmail_message_id


class DeletedGmailMessage(models.Model):
    gmail_message_id = models.CharField(max_length=255, unique=True)
    deleted_at = models.DateTimeField(auto_now_add=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deleted_gmail_messages",
    )

    class Meta:
        ordering = ["-deleted_at"]
        indexes = [models.Index(fields=["gmail_message_id"])]

    def __str__(self):
        return self.gmail_message_id


class EmailAttachment(models.Model):

    class AttachmentType(models.TextChoices):
        CV = "CV", "CV"
        COVER_LETTER = "COVER_LETTER", "Cover Letter"
        OTHER = "OTHER", "Other"

    email = models.ForeignKey(
        RecruitmentEmail,
        on_delete=models.CASCADE,
        related_name="attachments"
    )

    file = models.FileField(upload_to="recruitment/attachments/%Y/%m/")
    original_filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)

    attachment_type = models.CharField(
        max_length=20,
        choices=AttachmentType.choices,
        default=AttachmentType.OTHER
    )

    extracted_text = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_filename


class CandidateNote(models.Model):

    candidate = models.ForeignKey(
        Candidate,
        on_delete=models.CASCADE,
        related_name="notes"
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )

    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Note for {self.candidate.email}"


class ApplicationActivity(models.Model):

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="activities"
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    action = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    old_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.application_id} - {self.action}"
