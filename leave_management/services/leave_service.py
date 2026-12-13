from datetime import date, timedelta
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from employees.models import Employee
from leave_management.services.annual_leave_service import (
    ANNUAL_LEAVE_TYPE_NAME,
    ensure_annual_leave_balance,
)
from leave_management.models import (
    LeaveApproval,
    LeaveApprovalSettings,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)
from leave_management.services.base import BaseLeaveService


class LeaveService(BaseLeaveService):
    ACTIVE_REQUEST_STATUSES = [
        LeaveRequest.Status.PENDING,
        LeaveRequest.Status.APPROVED,
    ]

    def get_requests(self, user, filters=None, include_archived=False):
        queryset = LeaveRequest.objects.select_related(
            "employee",
            "employee__user",
            "employee__manager",
            "leave_type",
            "reviewed_by",
        ).prefetch_related("approvals")
        filters = filters or {}

        if user.role == User.Role.HR_MANAGER:
            archived_value = filters.get("archived")
            if include_archived:
                pass
            elif archived_value in {"true", "false"}:
                queryset = queryset.filter(is_archived=archived_value == "true")
            elif archived_value:
                raise ValidationError({"archived": "Use true or false."})
            else:
                queryset = queryset.filter(is_archived=False)
        else:
            employee = Employee.objects.filter(user=user).first()
            if not employee:
                return queryset.none()

            visible_employee_ids = [employee.pk]
            if user.role == User.Role.MANAGER:
                visible_employee_ids.extend(
                    employee.direct_reports.values_list("pk", flat=True)
                )
            queryset = queryset.filter(employee_id__in=visible_employee_ids)
            queryset = queryset.filter(is_archived=False)

        status_value = filters.get("status")
        if status_value:
            if status_value not in LeaveRequest.Status.values:
                raise ValidationError({"status": "Invalid leave request status."})
            queryset = queryset.filter(status=status_value)

        leave_type = filters.get("leave_type")
        if leave_type:
            queryset = queryset.filter(leave_type_id=self._parse_uuid(leave_type, "leave_type"))

        employee_id = filters.get("employee")
        if employee_id:
            try:
                employee_id = int(employee_id)
            except (TypeError, ValueError):
                raise ValidationError({"employee": "Invalid employee ID."})
            queryset = queryset.filter(employee_id=employee_id)

        start_date = self._parse_filter_date(filters.get("start_date"), "start_date")
        end_date = self._parse_filter_date(filters.get("end_date"), "end_date")
        if start_date:
            queryset = queryset.filter(start_date__gte=start_date)
        if end_date:
            queryset = queryset.filter(end_date__lte=end_date)

        year = filters.get("year")
        if year:
            try:
                year = int(year)
                if not 1 <= year <= 9999:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValidationError({"year": "Invalid calendar year."})
            queryset = queryset.filter(
                start_date__year__lte=year,
                end_date__year__gte=year,
            )

        search = filters.get("search")
        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(employee__first_name__icontains=search)
                | Q(employee__last_name__icontains=search)
                | Q(employee__email__icontains=search)
                | Q(leave_type__name__icontains=search)
                | Q(reason__icontains=search)
            )

        return queryset

    @staticmethod
    def _parse_filter_date(value, field):
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            raise ValidationError({field: "Use a valid ISO date (YYYY-MM-DD)."})

    @staticmethod
    def _parse_uuid(value, field):
        try:
            return UUID(str(value))
        except (TypeError, ValueError, AttributeError):
            raise ValidationError({field: "Invalid leave type ID."})

    def get_request(self, user, request_id):
        return self.get_requests(user, include_archived=True).get(pk=request_id)

    @staticmethod
    def get_leave_types(user):
        queryset = LeaveType.objects.all()
        if user.role != User.Role.HR_MANAGER:
            queryset = queryset.filter(is_active=True)
        return queryset

    @transaction.atomic
    def create_leave_type(self, data):
        try:
            return LeaveType.objects.create(**data)
        except IntegrityError:
            raise ValidationError({"name": "A leave type with this name already exists."})

    @transaction.atomic
    def update_leave_type(self, leave_type_id, data):
        leave_type = LeaveType.objects.select_for_update().get(pk=leave_type_id)
        allowed_fields = {
            "name",
            "description",
            "is_paid",
            "requires_approval",
            "deducts_from_balance",
            "is_active",
        }
        unsupported = set(data) - allowed_fields
        if unsupported:
            raise ValidationError(
                {"fields": f"Unsupported fields: {', '.join(sorted(unsupported))}"}
            )
        for field, value in data.items():
            setattr(leave_type, field, value)
        try:
            leave_type.save()
        except IntegrityError:
            raise ValidationError({"name": "A leave type with this name already exists."})
        return leave_type

    @staticmethod
    def calculate_leave_days(start_date, end_date):
        if start_date > end_date:
            raise ValidationError(
                {"end_date": "End date cannot be before start date."}
            )
        days = (end_date - start_date).days + 1
        full_weeks, remaining_days = divmod(days, 7)
        weekdays = full_weeks * 5
        for offset in range(remaining_days):
            if (start_date + timedelta(days=full_weeks * 7 + offset)).weekday() < 5:
                weekdays += 1
        return weekdays

    def validate_request(
        self,
        employee,
        leave_type,
        start_date,
        end_date,
        exclude_request_id=None,
    ):
        if employee.status != Employee.Status.ACTIVE:
            raise ValidationError({"employee": "This employee is not active."})
        if not leave_type.is_active:
            raise ValidationError({"leave_type": "This leave type is inactive."})
        if start_date < timezone.localdate():
            raise ValidationError({"start_date": "Leave cannot start in the past."})
        total_days = self.calculate_leave_days(start_date, end_date)
        if total_days == 0:
            raise ValidationError(
                {"start_date": "The requested date range contains no weekdays."}
            )

        overlapping = LeaveRequest.objects.filter(
            employee=employee,
            status__in=self.ACTIVE_REQUEST_STATUSES,
            start_date__lte=end_date,
            end_date__gte=start_date,
        )
        if exclude_request_id:
            overlapping = overlapping.exclude(pk=exclude_request_id)
        if overlapping.exists():
            raise ValidationError(
                {"dates": "This request overlaps an existing pending or approved request."}
            )

        if leave_type.deducts_from_balance:
            if leave_type.name.casefold() == ANNUAL_LEAVE_TYPE_NAME.casefold():
                for year, _ in self._yearly_days(start_date, end_date):
                    ensure_annual_leave_balance(employee, year, leave_type)
            self._validate_balance_availability(employee, leave_type, start_date, end_date)
        return total_days

    @staticmethod
    def _yearly_days(start_date, end_date):
        current = start_date
        while current <= end_date:
            year_end = date(current.year, 12, 31)
            segment_end = min(end_date, year_end)
            days = LeaveService.calculate_leave_days(current, segment_end)
            if days:
                yield current.year, days
            if segment_end == end_date:
                break
            current = segment_end + timedelta(days=1)

    def _validate_balance_availability(self, employee, leave_type, start_date, end_date):
        for year, days in self._yearly_days(start_date, end_date):
            balance = LeaveBalance.objects.select_for_update().filter(
                employee=employee,
                leave_type=leave_type,
                year=year,
            ).first()
            if not balance:
                raise ValidationError(
                    {"balance": f"No leave balance is allocated for {year}."}
                )
            if balance.available_days < days:
                raise ValidationError(
                    {"balance": f"Insufficient leave balance for {year}."}
                )

    @transaction.atomic
    def create_request(self, user, data):
        try:
            employee = Employee.objects.select_for_update().get(user=user)
        except Employee.DoesNotExist:
            raise ValidationError(
                {"employee": "Your account is not linked to an employee record."}
            )

        return self.create_request_for_employee(employee, data)

    @transaction.atomic
    def create_request_for_employee(self, employee, data):
        employee = Employee.objects.select_for_update().get(pk=employee.pk)
        try:
            leave_type = LeaveType.objects.select_for_update().get(pk=data["leave_type"].pk)
        except (LeaveType.DoesNotExist, AttributeError):
            raise ValidationError({"leave_type": "Leave type not found."})

        start_date = data["start_date"]
        end_date = data["end_date"]
        total_days = self.validate_request(
            employee,
            leave_type,
            start_date,
            end_date,
        )
        leave_request = LeaveRequest.objects.create(
            employee=employee,
            leave_type=leave_type,
            start_date=start_date,
            end_date=end_date,
            total_days=total_days,
            reason=data.get("reason", ""),
            status=LeaveRequest.Status.PENDING,
        )
        if self.should_auto_approve(leave_type, total_days):
            leave_request = self.auto_approve_request(leave_request)
        return leave_request

    @transaction.atomic
    def update_request(self, request_id, data):
        employee, leave_request = self._lock_request_and_employee(request_id)
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError("Only pending requests can be edited.")
        if leave_request.approvals.exists():
            raise ValidationError("Requests with review history cannot be edited.")

        leave_type = data.get("leave_type", leave_request.leave_type)
        if not isinstance(leave_type, LeaveType):
            try:
                leave_type = LeaveType.objects.select_for_update().get(pk=leave_type)
            except LeaveType.DoesNotExist:
                raise ValidationError({"leave_type": "Leave type not found."})
        start_date = data.get("start_date", leave_request.start_date)
        end_date = data.get("end_date", leave_request.end_date)
        total_days = self.validate_request(
            employee,
            leave_type,
            start_date,
            end_date,
            exclude_request_id=leave_request.pk,
        )

        leave_request.leave_type = leave_type
        leave_request.start_date = start_date
        leave_request.end_date = end_date
        leave_request.total_days = total_days
        if "reason" in data:
            leave_request.reason = data["reason"]
        leave_request.save(
            update_fields=[
                "leave_type",
                "start_date",
                "end_date",
                "total_days",
                "reason",
                "updated_at",
            ]
        )
        return leave_request

    @staticmethod
    def should_auto_approve(leave_type, total_days):
        if not leave_type.requires_approval:
            return True
        settings_row = LeaveApprovalSettings.get_solo()
        if settings_row.mode == LeaveApprovalSettings.Mode.AUTOMATIC:
            return True
        if settings_row.mode == LeaveApprovalSettings.Mode.HYBRID:
            return total_days <= settings_row.hybrid_max_days
        return False

    @transaction.atomic
    def auto_approve_request(self, leave_request):
        leave_request = LeaveRequest.objects.select_for_update().select_related(
            "employee",
            "leave_type",
        ).get(pk=leave_request.pk)
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError("Only pending requests can be approved.")

        balance_deducted = False
        if leave_request.leave_type.deducts_from_balance:
            for year, days in self._yearly_days(
                leave_request.start_date,
                leave_request.end_date,
            ):
                balance = LeaveBalance.objects.select_for_update().filter(
                    employee=leave_request.employee,
                    leave_type=leave_request.leave_type,
                    year=year,
                ).first()
                if not balance or balance.available_days < days:
                    raise ValidationError(
                        {"balance": f"Insufficient leave balance for {year}."}
                    )
                balance.used_days += days
                balance.save(update_fields=["used_days", "updated_at"])
                balance_deducted = True

        leave_request.status = LeaveRequest.Status.APPROVED
        leave_request.balance_deducted = balance_deducted
        leave_request.reviewed_at = timezone.now()
        leave_request.save(
            update_fields=[
                "status",
                "balance_deducted",
                "reviewed_at",
                "updated_at",
            ]
        )
        LeaveApproval.objects.create(
            leave_request=leave_request,
            approver=None,
            source=LeaveApproval.Source.SYSTEM,
            decision=LeaveApproval.Decision.APPROVED,
            comments="Automatically approved by the configured leave policy.",
        )
        return leave_request

    def _lock_request_and_employee(self, request_id):
        try:
            initial = LeaveRequest.objects.only("employee_id").get(pk=request_id)
        except LeaveRequest.DoesNotExist:
            raise

        employee = Employee.objects.select_for_update().get(pk=initial.employee_id)
        leave_request = LeaveRequest.objects.select_for_update().select_related(
            "leave_type",
            "employee",
        ).get(pk=request_id)
        return employee, leave_request

    @staticmethod
    def _ensure_approver(user, employee):
        linked_employee = Employee.objects.filter(user=user).first()
        if linked_employee and linked_employee.pk == employee.pk:
            raise PermissionDenied("You cannot review your own leave request.")
        if user.role == User.Role.HR_MANAGER:
            return
        if user.role != User.Role.MANAGER or not linked_employee:
            raise PermissionDenied("You are not authorized to review this request.")
        if employee.manager_id != linked_employee.pk:
            raise PermissionDenied("You can only review requests from direct reports.")

    @transaction.atomic
    def approve_request(self, user, request_id, comments=""):
        employee, leave_request = self._lock_request_and_employee(request_id)
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError("Only pending requests can be approved.")
        self._ensure_approver(user, employee)

        balance_deducted = False
        if leave_request.leave_type.deducts_from_balance:
            for year, days in self._yearly_days(
                leave_request.start_date,
                leave_request.end_date,
            ):
                balance = LeaveBalance.objects.select_for_update().filter(
                    employee=employee,
                    leave_type=leave_request.leave_type,
                    year=year,
                ).first()
                if not balance or balance.available_days < days:
                    raise ValidationError(
                        {"balance": f"Insufficient leave balance for {year}."}
                    )
                balance.used_days += days
                balance.save(update_fields=["used_days", "updated_at"])
                balance_deducted = True

        leave_request.status = LeaveRequest.Status.APPROVED
        leave_request.balance_deducted = balance_deducted
        leave_request.reviewed_by = user
        leave_request.reviewed_at = timezone.now()
        leave_request.save(
            update_fields=[
                "status",
                "balance_deducted",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )
        LeaveApproval.objects.create(
            leave_request=leave_request,
            approver=user,
            decision=LeaveApproval.Decision.APPROVED,
            comments=comments,
        )
        return leave_request

    @transaction.atomic
    def reject_request(self, user, request_id, comments=""):
        employee, leave_request = self._lock_request_and_employee(request_id)
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError("Only pending requests can be rejected.")
        self._ensure_approver(user, employee)

        leave_request.status = LeaveRequest.Status.REJECTED
        leave_request.reviewed_by = user
        leave_request.reviewed_at = timezone.now()
        leave_request.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"]
        )
        LeaveApproval.objects.create(
            leave_request=leave_request,
            approver=user,
            decision=LeaveApproval.Decision.REJECTED,
            comments=comments,
        )
        return leave_request

    @transaction.atomic
    def cancel_request(self, user, request_id, comments=""):
        employee, leave_request = self._lock_request_and_employee(request_id)
        linked_employee = Employee.objects.filter(user=user).first()
        is_owner = linked_employee and linked_employee.pk == employee.pk
        is_hr = user.role == User.Role.HR_MANAGER

        if leave_request.status == LeaveRequest.Status.PENDING and is_owner:
            pass
        elif leave_request.status == LeaveRequest.Status.APPROVED and is_hr:
            if leave_request.balance_deducted:
                for year, days in self._yearly_days(
                    leave_request.start_date,
                    leave_request.end_date,
                ):
                    balance = LeaveBalance.objects.select_for_update().filter(
                        employee=employee,
                        leave_type=leave_request.leave_type,
                        year=year,
                    ).first()
                    if not balance or balance.used_days < days:
                        raise ValidationError(
                            {"balance": "Cannot restore the approved leave balance safely."}
                        )
                    balance.used_days -= days
                    balance.save(update_fields=["used_days", "updated_at"])
                leave_request.balance_deducted = False
        elif leave_request.status in {
            LeaveRequest.Status.REJECTED,
            LeaveRequest.Status.CANCELLED,
        }:
            raise ValidationError("A rejected or cancelled request cannot be cancelled.")
        else:
            raise PermissionDenied(
                "You are not authorized to cancel this request in its current state."
            )

        leave_request.status = LeaveRequest.Status.CANCELLED
        leave_request.save(
            update_fields=["status", "balance_deducted", "updated_at"]
        )
        LeaveApproval.objects.create(
            leave_request=leave_request,
            approver=user,
            decision=LeaveApproval.Decision.CANCELLED,
            comments=comments,
        )
        return leave_request

    @transaction.atomic
    def archive_request(self, user, request_id):
        if user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can archive leave requests.")
        leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)
        if leave_request.status not in {
            LeaveRequest.Status.APPROVED,
            LeaveRequest.Status.REJECTED,
            LeaveRequest.Status.CANCELLED,
        }:
            raise ValidationError("Only finalized leave requests can be archived.")
        if not leave_request.is_archived:
            leave_request.is_archived = True
            leave_request.archived_at = timezone.now()
            leave_request.archived_by = user
            leave_request.save(
                update_fields=[
                    "is_archived",
                    "archived_at",
                    "archived_by",
                    "updated_at",
                ]
            )
        return leave_request

    @transaction.atomic
    def restore_request(self, user, request_id):
        if user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can restore leave requests.")
        leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)
        if leave_request.status not in {
            LeaveRequest.Status.APPROVED,
            LeaveRequest.Status.REJECTED,
            LeaveRequest.Status.CANCELLED,
        }:
            raise ValidationError("Only finalized leave requests can be restored.")
        if leave_request.is_archived:
            leave_request.is_archived = False
            leave_request.archived_at = None
            leave_request.archived_by = None
            leave_request.save(
                update_fields=[
                    "is_archived",
                    "archived_at",
                    "archived_by",
                    "updated_at",
                ]
            )
        return leave_request

    def get_balances(self, user, filters=None):
        queryset = LeaveBalance.objects.select_related(
            "employee",
            "employee__user",
            "employee__manager",
            "leave_type",
        )
        if user.role == User.Role.HR_MANAGER:
            pass
        else:
            employee = Employee.objects.filter(user=user).first()
            if not employee:
                return queryset.none()
            employee_ids = [employee.pk]
            if user.role == User.Role.MANAGER:
                employee_ids.extend(employee.direct_reports.values_list("pk", flat=True))
            queryset = queryset.filter(employee_id__in=employee_ids)

        filters = filters or {}
        employee_id = filters.get("employee")
        if employee_id:
            try:
                employee_id = int(employee_id)
            except (TypeError, ValueError):
                raise ValidationError({"employee": "Invalid employee ID."})
            queryset = queryset.filter(employee_id=employee_id)
        year = filters.get("year")
        if year:
            try:
                year = int(year)
                if not 1 <= year <= 9999:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValidationError({"year": "Invalid calendar year."})
            queryset = queryset.filter(year=year)
        leave_type = filters.get("leave_type")
        if leave_type:
            queryset = queryset.filter(
                leave_type_id=self._parse_uuid(leave_type, "leave_type")
            )
        return queryset

    @transaction.atomic
    def create_balance(self, data):
        employee_id = data["employee"].pk
        employee = Employee.objects.select_for_update().get(pk=employee_id)
        leave_type = LeaveType.objects.select_for_update().get(pk=data["leave_type"].pk)
        if data["allocated_days"] < 0:
            raise ValidationError({"allocated_days": "Allocation cannot be negative."})
        try:
            return LeaveBalance.objects.create(
                employee=employee,
                leave_type=leave_type,
                year=data["year"],
                allocated_days=data["allocated_days"],
            )
        except IntegrityError:
            raise ValidationError(
                {"balance": "A balance already exists for this employee, type, and year."}
            )

    @transaction.atomic
    def update_balance(self, balance_id, data):
        try:
            employee_id = LeaveBalance.objects.only("employee_id").get(
                pk=balance_id
            ).employee_id
        except LeaveBalance.DoesNotExist:
            raise
        Employee.objects.select_for_update().get(pk=employee_id)
        balance = LeaveBalance.objects.select_for_update().get(pk=balance_id)
        if "allocated_days" in data:
            if data["allocated_days"] < balance.used_days:
                raise ValidationError(
                    {"allocated_days": "Allocation cannot be lower than days already used."}
                )
            balance.allocated_days = data["allocated_days"]
        balance.save(update_fields=["allocated_days", "updated_at"])
        return balance

    @staticmethod
    def get_approval_history(leave_request):
        return LeaveApproval.objects.filter(
            leave_request=leave_request
        ).select_related("approver")
