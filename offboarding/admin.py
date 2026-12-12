from django.contrib import admin

from offboarding.models import OffboardingProcess, OffboardingTask


class OffboardingTaskInline(admin.TabularInline):
    model = OffboardingTask
    extra = 0
    readonly_fields = ("completed_by", "completed_at", "created_at")


@admin.register(OffboardingProcess)
class OffboardingProcessAdmin(admin.ModelAdmin):
    list_display = ("employee", "last_working_day", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("employee__first_name", "employee__last_name", "employee__email")
    inlines = (OffboardingTaskInline,)


@admin.register(OffboardingTask)
class OffboardingTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "process", "status", "completed_at")
    list_filter = ("status",)
