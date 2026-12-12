from django.contrib import admin

from employees.models import Employee


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):

    list_display = (
        "employee_number",
        "first_name",
        "last_name",
        "email",
        "department",
        "position",
        "employment_type",
        "status",
    )

    list_filter = (
        "status",
        "department",
        "employment_type",
    )

    search_fields = (
        "employee_number",
        "first_name",
        "last_name",
        "email",
    )

    readonly_fields = (
        "employee_number",
        "created_at",
        "updated_at",
    )

    ordering = (
        "last_name",
        "first_name",
    )