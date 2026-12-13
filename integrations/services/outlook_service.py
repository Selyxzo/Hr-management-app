import json
import time

import requests

from cryptography.fernet import Fernet
from django.conf import settings

from integrations.models import OutlookConnection


class OutlookService:
    SCOPES = ["Mail.Read", "User.Read", "offline_access"]

    def encrypt_token(self, token):
        if not settings.GMAIL_ENCRYPTION_KEY:
            raise ValueError("GMAIL_ENCRYPTION_KEY is not configured.")
        cipher = Fernet(settings.GMAIL_ENCRYPTION_KEY.encode())
        return cipher.encrypt(json.dumps(token).encode()).decode()

    def decrypt_token(self, encrypted_token):
        cipher = Fernet(settings.GMAIL_ENCRYPTION_KEY.encode())
        return json.loads(cipher.decrypt(encrypted_token.encode()).decode())

    def save_connection(self, email, token):
        token = dict(token)
        token["expires_at"] = time.time() + int(token.get("expires_in", 3600))
        return OutlookConnection.objects.update_or_create(
            pk=1,
            defaults={
                "email": email,
                "encrypted_credentials": self.encrypt_token(token),
            },
        )[0]

    def get_connection(self):
        return OutlookConnection.objects.first()

    def get_access_token(self):
        connection = self.get_connection()
        if not connection:
            raise ValueError("Outlook is not connected.")
        token = self.decrypt_token(connection.encrypted_credentials)
        if token.get("access_token") and token.get("expires_at", 0) > time.time() + 60:
            return token["access_token"]
        refresh_token = token.get("refresh_token")
        if not refresh_token:
            raise ValueError("Outlook credentials are invalid.")
        response = requests.post(
            f"https://login.microsoftonline.com/"
            f"{settings.MICROSOFT_TENANT_ID}/oauth2/v2.0/token",
            data={
                "client_id": settings.MICROSOFT_CLIENT_ID,
                "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "scope": "openid profile email offline_access Mail.Read User.Read",
            },
            timeout=20,
        )
        response.raise_for_status()
        refreshed = response.json()
        refreshed["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
        if not refreshed.get("refresh_token"):
            refreshed["refresh_token"] = refresh_token
        connection.encrypted_credentials = self.encrypt_token(refreshed)
        connection.save(update_fields=["encrypted_credentials", "updated_at"])
        if refreshed.get("access_token"):
            return refreshed["access_token"]
        raise ValueError("Outlook credentials are invalid.")
