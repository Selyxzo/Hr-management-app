import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from employees.models import Employee


class LeaveType(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_paid = models.BooleanField(default=True)
    requires_approval = models.BooleanField(default=True)
    deducts_from_balance = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class LeaveApprovalSettings(models.Model):
    class Mode(models.TextChoices):
        MANUAL = "MANUAL", "Manual review"
        AUTOMATIC = "AUTOMATIC", "Automatic approval"
        HYBRID = "HYBRID", "Hybrid approval"

    class ProcessingMode(models.TextChoices):
        MANUAL = "MANUAL", "Manual review"
        AUTOMATIC = "AUTOMATIC", "Automatic processing"

    singleton_key = models.CharField(max_length=20, unique=True, default="leave-approval")
    mode = models.CharField(
        max_length=10,
        choices=Mode.choices,
        default=Mode.MANUAL,
    )
    hybrid_max_days = models.PositiveSmallIntegerField(default=5)
    recruitment_mode = models.CharField(
        max_length=10,
        choices=ProcessingMode.choices,
        default=ProcessingMode.MANUAL,
    )
    recruitment_auto_min_confidence = models.FloatField(
        default=0.85,
    )
    offboarding_mode = models.CharField(
        max_length=10,
        choices=ProcessingMode.choices,
        default=ProcessingMode.MANUAL,
    )
    offboarding_auto_min_confidence = models.FloatField(
        default=0.85,
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leave_approval_setting_updates",
    )

    class Meta:
        verbose_name = "leave approval setting"
        verbose_name_plural = "leave approval settings"

    def save(self, *args, **kwargs):
        self.singleton_key = "leave-approval"
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        settings_row, _ = cls.objects.get_or_create(singleton_key="leave-approval")
        return settings_row

    def __str__(self):
        return f"Leave approvals: {self.get_mode_display()}"


class LeaveRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="leave_requests",
    )
    leave_type = models.ForeignKey(
        LeaveType,
        on_delete=models.PROTECT,
        related_name="leave_requests",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    total_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)]
    )
    balance_deducted = models.BooleanField(default=False)
    reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    is_archived = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="archived_leave_requests",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_leave_requests",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")),
                name="leave_request_date_range_valid",
            ),
            models.CheckConstraint(
                condition=Q(total_days__gt=0),
                name="leave_request_days_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["employee", "status"]),
            models.Index(fields=["start_date", "end_date"]),
        ]

    def __str__(self):
        return f"{self.employee} - {self.leave_type} ({self.status})"


class LeaveApproval(models.Model):
    class Decision(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        SYSTEM = "SYSTEM", "System"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    leave_request = models.ForeignKey(
        LeaveRequest,
        on_delete=models.PROTECT,
        related_name="approvals",
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="leave_approval_events",
    )
    source = models.CharField(
        max_length=10,
        choices=Source.choices,
        default=Source.MANUAL,
    )
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comments = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.leave_request_id} - {self.decision}"


class LeaveBalance(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="leave_balances",
    )
    leave_type = models.ForeignKey(
        LeaveType,
        on_delete=models.PROTECT,
        related_name="balances",
    )
    year = models.PositiveSmallIntegerField()
    allocated_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0)]
    )
    used_days = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0)]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "employee", "leave_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "leave_type", "year"],
                name="unique_employee_leave_type_year_balance",
            ),
            models.CheckConstraint(
                condition=Q(allocated_days__gte=0),
                name="leave_balance_allocation_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(used_days__gte=0),
                name="leave_balance_used_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(used_days__lte=F("allocated_days")),
                name="leave_balance_used_not_over_allocated",
            ),
            models.CheckConstraint(
                condition=Q(year__gte=1),
                name="leave_balance_year_positive",
            ),
        ]

    @property
    def available_days(self):
        return self.allocated_days - self.used_days

    def __str__(self):
        return f"{self.employee} - {self.leave_type} ({self.year})"
