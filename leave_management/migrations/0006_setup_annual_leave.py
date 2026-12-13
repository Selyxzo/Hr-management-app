from django.db import migrations
from django.utils import timezone


ANNUAL_LEAVE_DAYS_PER_YEAR = 20


def setup_annual_leave(apps, schema_editor):
    Employee = apps.get_model("employees", "Employee")
    LeaveBalance = apps.get_model("leave_management", "LeaveBalance")
    LeaveType = apps.get_model("leave_management", "LeaveType")

    leave_type, _ = LeaveType.objects.get_or_create(
        name="Annual Leave",
        defaults={
            "is_paid": True,
            "requires_approval": True,
            "deducts_from_balance": True,
            "is_active": True,
        },
    )
    year = timezone.localdate().year
    for employee in Employee.objects.filter(status="ACTIVE").iterator():
        LeaveBalance.objects.get_or_create(
            employee_id=employee.pk,
            leave_type_id=leave_type.pk,
            year=year,
            defaults={"allocated_days": ANNUAL_LEAVE_DAYS_PER_YEAR},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("leave_management", "0005_leaveapprovalsettings_offboarding_auto_min_confidence_and_more"),
    ]

    operations = [
        migrations.RunPython(setup_annual_leave, migrations.RunPython.noop),
    ]
