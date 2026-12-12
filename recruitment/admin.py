from django.contrib import admin

from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    RecruitmentEmail,
    EmailAttachment,
    CandidateNote,
    ApplicationActivity,
)


@admin.register(JobPosition)
class JobPositionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "department",
        "employment_type",
        "status",
        "created_at",
    )
    list_filter = ("status", "department", "employment_type")
    search_fields = ("title", "department")


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = (
        "first_name",
        "last_name",
        "email",
        "source",
        "created_at",
    )
    search_fields = ("first_name", "last_name", "email")
    list_filter = ("source",)


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "candidate",
        "position",
        "status",
        "ai_match_score",
        "applied_at",
    )
    list_filter = ("status", "position")
    search_fields = (
        "candidate__email",
        "candidate__first_name",
        "candidate__last_name",
        "position__title",
    )


@admin.register(RecruitmentEmail)
class RecruitmentEmailAdmin(admin.ModelAdmin):
    list_display = (
        "subject",
        "sender",
        "classification",
        "processing_status",
        "received_at",
    )
    list_filter = ("classification", "processing_status", "direction")
    search_fields = ("subject", "sender", "body", "gmail_thread_id")


@admin.register(EmailAttachment)
class EmailAttachmentAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "attachment_type",
        "mime_type",
        "file_size",
        "created_at",
    )
    list_filter = ("attachment_type",)


@admin.register(CandidateNote)
class CandidateNoteAdmin(admin.ModelAdmin):
    list_display = ("candidate", "author", "created_at")


@admin.register(ApplicationActivity)
class ApplicationActivityAdmin(admin.ModelAdmin):
    list_display = (
        "application",
        "action",
        "actor",
        "created_at",
    )
    list_filter = ("action",)