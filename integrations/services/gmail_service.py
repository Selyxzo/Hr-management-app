import json

from cryptography.fernet import Fernet
from django.conf import settings
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from integrations.models import GmailConnection


class GmailService:
    SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

    def encrypt_credentials(self, credentials):
        if not settings.GMAIL_ENCRYPTION_KEY:
            raise ValueError("GMAIL_ENCRYPTION_KEY is not configured.")
        cipher = Fernet(settings.GMAIL_ENCRYPTION_KEY.encode())
        return cipher.encrypt(credentials.to_json().encode()).decode()

    def decrypt_credentials(self, encrypted_credentials):
        if not settings.GMAIL_ENCRYPTION_KEY:
            raise ValueError("GMAIL_ENCRYPTION_KEY is not configured.")
        cipher = Fernet(settings.GMAIL_ENCRYPTION_KEY.encode())
        return cipher.decrypt(encrypted_credentials.encode()).decode()

    def get_connection(self):
        return GmailConnection.objects.first()

    def save_connection(self, email, credentials):
        encrypted = self.encrypt_credentials(credentials)
        connection, _ = GmailConnection.objects.update_or_create(
            pk=1,
            defaults={
                "email": email,
                "encrypted_credentials": encrypted,
            },
        )
        return connection

    def get_credentials(self):
        connection = self.get_connection()
        if not connection:
            raise ValueError("Gmail is not connected.")

        credentials = Credentials.from_authorized_user_info(
            json.loads(self.decrypt_credentials(connection.encrypted_credentials)),
            self.SCOPES,
        )

        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            connection.encrypted_credentials = self.encrypt_credentials(credentials)
            connection.save(update_fields=["encrypted_credentials", "updated_at"])

        if not credentials.valid:
            raise ValueError("Gmail credentials are invalid. Reconnect Gmail.")

        return credentials

    def get_client(self):
        return build(
            "gmail",
            "v1",
            credentials=self.get_credentials(),
            cache_discovery=False,
        )

    def list_messages(self, query=None, page_token=None):
        return self.get_client().users().messages().list(
            userId="me",
            q=query or "in:inbox",
            maxResults=50,
            pageToken=page_token,
        ).execute()
