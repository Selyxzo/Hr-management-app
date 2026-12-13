from django.contrib import admin

from leave_management.models import (
    LeaveApproval,
    LeaveBalance,
    LeaveApprovalSettings,
    LeaveRequest,
    LeaveType,
)


@admin.register(LeaveType)
class LeaveTypeAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_paid",
        "requires_approval",
        "deducts_from_balance",
        "is_active",
        "updated_at",
    )
    list_filter = ("is_active", "is_paid", "requires_approval")
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveApprovalSettings)
class LeaveApprovalSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "mode",
        "hybrid_max_days",
        "recruitment_mode",
        "offboarding_mode",
        "updated_by",
        "updated_at",
    )
    readonly_fields = ("singleton_key", "updated_at", "updated_by")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "leave_type",
        "start_date",
        "end_date",
        "total_days",
        "status",
        "submitted_at",
    )
    list_filter = ("status", "leave_type", "start_date")
    search_fields = (
        "employee__first_name",
        "employee__last_name",
        "employee__email",
    )
    readonly_fields = tuple(field.name for field in LeaveRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveBalance)
class LeaveBalanceAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "leave_type",
        "year",
        "allocated_days",
        "used_days",
        "available_days",
    )
    list_filter = ("year", "leave_type")
    search_fields = (
        "employee__first_name",
        "employee__last_name",
        "employee__email",
    )
    readonly_fields = tuple(field.name for field in LeaveBalance._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveApproval)
class LeaveApprovalAdmin(admin.ModelAdmin):
    list_display = (
        "leave_request",
        "approver",
        "decision",
        "created_at",
    )
    list_filter = ("decision", "created_at")
    search_fields = (
        "approver__email",
        "leave_request__employee__first_name",
        "leave_request__employee__last_name",
    )
    readonly_fields = tuple(field.name for field in LeaveApproval._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
