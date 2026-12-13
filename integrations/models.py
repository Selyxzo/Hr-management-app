from django.db import models


class GmailConnection(models.Model):
    email = models.EmailField()
    encrypted_credentials = models.TextField()
    last_synced_at = models.DateTimeField(null=True, blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Gmail connection"
        verbose_name_plural = "Gmail connections"

    def __str__(self):
        return self.email


class OutlookConnection(models.Model):
    email = models.EmailField()
    encrypted_credentials = models.TextField()
    last_synced_at = models.DateTimeField(null=True, blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Outlook connection"
        verbose_name_plural = "Outlook connections"

    def __str__(self):
        return self.email
