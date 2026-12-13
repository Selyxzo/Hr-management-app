from django.contrib import admin
from integrations.models import GmailConnection, OutlookConnection


@admin.register(GmailConnection)
class GmailConnectionAdmin(admin.ModelAdmin):
    list_display = ("email", "last_synced_at", "connected_at")
    readonly_fields = ("connected_at", "updated_at", "last_synced_at")


@admin.register(OutlookConnection)
class OutlookConnectionAdmin(admin.ModelAdmin):
    list_display = ("email", "last_synced_at", "connected_at")
    readonly_fields = ("connected_at", "updated_at", "last_synced_at")
