from abc import ABC, abstractmethod

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from accounts.models import User
from employees.models import Employee


class BaseEmployeeService(ABC):

    @abstractmethod
    def get_queryset(self):
        pass

    def get_by_id(self, employee_id: int) -> Employee:
        return self.get_queryset().get(pk=employee_id)

    def get_by_number(self, employee_number: str) -> Employee:
        return self.get_queryset().get(
            employee_number=employee_number
        )

    def get_all(self):
        return self.get_queryset()

    def validate_active(self, employee: Employee):
        if employee.status != Employee.Status.ACTIVE:
            raise ValidationError(
                "This employee is not active."
            )

    def validate_manager(
        self,
        employee: Employee | None,
        manager: Employee | None
    ):
        if manager is None:
            return

        if employee and employee.pk == manager.pk:
            raise ValidationError(
                {"manager": "An employee cannot manage themselves."}
            )

        if manager.status != Employee.Status.ACTIVE:
            raise ValidationError(
                {"manager": "The selected manager is not active."}
            )

        # Prevent circular management relationships.
        current = manager

        while current is not None:
            if employee and current.pk == employee.pk:
                raise ValidationError(
                    {"manager": "Circular management relationships are not allowed."}
                )

            current = current.manager

    def validate_user(
        self,
        user: User | None,
        employee: Employee | None = None
    ):
        if user is None:
            return

        queryset = Employee.objects.filter(user=user)

        if employee:
            queryset = queryset.exclude(pk=employee.pk)

        if queryset.exists():
            raise ValidationError(
                {"user": "This account is already linked to another employee."}
            )


class EmployeeService(BaseEmployeeService):

    ALLOWED_UPDATE_FIELDS = {
        "first_name",
        "last_name",
        "email",
        "phone",
        "department",
        "position",
        "employment_type",
        "hire_date",
        "salary",
        "manager",
        "user",
    }

    def get_queryset(self):
        return Employee.objects.select_related(
            "user",
            "manager"
        ).all()

    @transaction.atomic
    def create(self, **data) -> Employee:
        manager = data.get("manager")
        user = data.get("user")

        self.validate_manager(None, manager)
        self.validate_user(user)

        if Employee.objects.filter(
            email__iexact=data["email"]
        ).exists():
            raise ValidationError({
                "email": "An employee with this email already exists."
            })

        employee = Employee.objects.create(**data)
        from leave_management.services.annual_leave_service import (
            ensure_annual_leave_balance,
        )

        ensure_annual_leave_balance(employee)
        return employee

    @transaction.atomic
    def update(self, employee: Employee, **data) -> Employee:
        employee = Employee.objects.select_for_update().get(pk=employee.pk)

        invalid_fields = set(data) - self.ALLOWED_UPDATE_FIELDS

        if invalid_fields:
            raise ValidationError({
                "fields": f"Unsupported fields: {', '.join(invalid_fields)}"
            })

        self.validate_active(employee)

        manager = data.get("manager", employee.manager)
        user = data.get("user", employee.user)

        self.validate_manager(employee, manager)
        self.validate_user(user, employee)

        if "email" in data:
            email_exists = Employee.objects.filter(
                email__iexact=data["email"]
            ).exclude(pk=employee.pk).exists()

            if email_exists:
                raise ValidationError({
                    "email": "An employee with this email already exists."
                })

        for field, value in data.items():
            setattr(employee, field, value)

        if data:
            employee.save(update_fields=list(data.keys()) + ["updated_at"])

        return employee

    @transaction.atomic
    def assign_manager(
        self,
        employee: Employee,
        manager: Employee | None
    ) -> Employee:
        employee = self.get_queryset().select_for_update().get(
            pk=employee.pk
        )

        self.validate_active(employee)
        self.validate_manager(employee, manager)

        employee.manager = manager
        employee.save(update_fields=["manager", "updated_at"])

        return employee

    @transaction.atomic
    def change_status(
        self,
        employee: Employee,
        status: str,
        termination_date=None
    ) -> Employee:
        employee = Employee.objects.select_for_update().get(
            pk=employee.pk
        )

        if status not in Employee.Status.values:
            raise ValidationError({"status": "Invalid employee status."})

        if employee.status == Employee.Status.TERMINATED:
            raise ValidationError(
                "A terminated employee cannot be reactivated."
            )

        if status == Employee.Status.TERMINATED:
            if termination_date is None:
                raise ValidationError({
                    "termination_date": "A termination date is required."
                })

            if termination_date < employee.hire_date:
                raise ValidationError({
                    "termination_date": "Termination date cannot be before the hire date."
                })

            employee.termination_date = termination_date

        elif status == Employee.Status.ACTIVE:
            employee.termination_date = None

        employee.status = status

        employee.save(update_fields=[
            "status",
            "termination_date",
            "updated_at"
        ])

        if status == Employee.Status.ACTIVE:
            from leave_management.services.annual_leave_service import (
                ensure_annual_leave_balance,
            )

            ensure_annual_leave_balance(employee)

        return employee