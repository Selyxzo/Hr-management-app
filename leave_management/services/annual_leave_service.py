from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

from employees.models import Employee
from leave_management.models import LeaveBalance, LeaveType


ANNUAL_LEAVE_TYPE_NAME = "Annual Leave"
ANNUAL_LEAVE_DAYS_PER_YEAR = 20


def _prorated_annual_days(employee, year):
    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)
    first_eligible_day = max(employee.hire_date, year_start)
    if first_eligible_day > year_end:
        return 0

    eligible_days = (year_end - first_eligible_day).days + 1
    days_in_year = (year_end - year_start).days + 1
    prorated_days = (
        Decimal(ANNUAL_LEAVE_DAYS_PER_YEAR)
        * Decimal(eligible_days)
        / Decimal(days_in_year)
    )
    return int(prorated_days.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ensure_annual_leave_balance(employee, year=None, leave_type=None):
    if employee.status != Employee.Status.ACTIVE:
        return None, False

    year = year or timezone.localdate().year
    if employee.hire_date > timezone.localdate():
        return None, False

    leave_type = leave_type or LeaveType.objects.filter(
        name__iexact=ANNUAL_LEAVE_TYPE_NAME,
        is_active=True,
    ).first()
    if not leave_type or not leave_type.is_active:
        return None, False

    return LeaveBalance.objects.get_or_create(
        employee=employee,
        leave_type=leave_type,
        year=year,
        defaults={"allocated_days": _prorated_annual_days(employee, year)},
    )


def allocate_current_year_annual_leave_balances():
    year = timezone.localdate().year
    created_count = 0
    employees = Employee.objects.filter(status=Employee.Status.ACTIVE).iterator()
    for employee in employees:
        _, created = ensure_annual_leave_balance(employee, year=year)
        created_count += int(created)
    return {"year": year, "created": created_count}
