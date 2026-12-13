import secrets

from django.conf import settings
from django.core import signing
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.core.cache import cache
from django.http import HttpResponseRedirect

from accounts.api.permissions import IsHRManager
from accounts.models import User
from integrations.models import GmailConnection, OutlookConnection
from integrations.services import GmailService
from integrations.services.outlook_service import OutlookService

import logging
import json
from urllib.parse import urlencode
import requests
logger = logging.getLogger(__name__)


gmail_service = GmailService()
outlook_service = OutlookService()


def build_oauth_flow(state=None):
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.GMAIL_CLIENT_ID,
                "client_secret": settings.GMAIL_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.GMAIL_REDIRECT_URI],
            }
        },
        scopes=GmailService.SCOPES,
        state=state,
        autogenerate_code_verifier=True,
    )

    flow.redirect_uri = settings.GMAIL_REDIRECT_URI
    return flow


class GmailBaseView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]


class GmailConnectView(GmailBaseView):
    def get(self, request):
        if not settings.GMAIL_CLIENT_ID or not settings.GMAIL_CLIENT_SECRET:
            return Response(
                {"detail": "Gmail OAuth credentials are not configured."},
                status=503,
            )

        nonce = secrets.token_urlsafe(24)

        state = signing.dumps(
            {
                "user_id": request.user.pk,
                "nonce": nonce,
            },
            salt="gmail-oauth",
        )

        flow = build_oauth_flow(state)

        authorization_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent select_account",
        )

        cache.set(
            f"gmail_oauth_verifier:{nonce}",
            flow.code_verifier,
            timeout=600,
        )

        return Response({"authorization_url": authorization_url})



class GmailCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        dashboard_url = settings.FRONTEND_DASHBOARD_URL
        # Handle Google OAuth cancellation or denial.
        error = request.query_params.get("error")

        if error:
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=gmail&status=error"
            )

        # Validate required OAuth parameters.
        state = request.query_params.get("state")

        if not state:
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=gmail&status=error"
            )

        try:
            state_data = signing.loads(
                state,
                salt="gmail-oauth",
                max_age=600,
            )
        except (signing.BadSignature, signing.SignatureExpired, ValueError):
            return HttpResponseRedirect(
                f"{settings.FRONTEND_DASHBOARD_URL}?provider=gmail&status=error"
            )

        # Verify that the initiating user is still authorized.
        user = User.objects.filter(
            pk=state_data.get("user_id"),
            role=User.Role.HR_MANAGER,
            is_active=True,
        ).first()

        if not user:
            return Response(
                {"detail": "The initiating HR manager is no longer authorized."},
                status=403,
            )

        # Retrieve the PKCE verifier generated during authorization.
        nonce = state_data.get("nonce")

        if not nonce:
            return Response(
                {"detail": "Invalid OAuth session."},
                status=400,
            )

        cache_key = f"gmail_oauth_verifier:{nonce}"
        code_verifier = cache.get(cache_key)

        if not code_verifier:
            return Response(
                {"detail": "OAuth session expired. Please reconnect Gmail."},
                status=400,
            )

        # Exchange the authorization code for Google credentials.
        try:
            flow = build_oauth_flow(state)
            flow.code_verifier = code_verifier

            flow.fetch_token(
                authorization_response=request.build_absolute_uri()
            )

            credentials = flow.credentials

            if not credentials.valid:
                raise ValueError("Google returned invalid credentials.")

            # Retrieve the connected Gmail account.
            gmail = build(
                "gmail",
                "v1",
                credentials=credentials,
                cache_discovery=False,
            )

            profile = gmail.users().getProfile(userId="me").execute()
            email = profile.get("emailAddress")

            if not email:
                raise ValueError("Google did not return a Gmail address.")

            # Persist encrypted credentials.
            gmail_service.save_connection(email, credentials)

            # Consume the verifier after successful authorization.
            cache.delete(cache_key)

            return HttpResponseRedirect(
                f"{settings.FRONTEND_DASHBOARD_URL}?provider=gmail&status=connected"
            )

        except Exception:
            logger.exception("Gmail OAuth callback failed.")

            return HttpResponseRedirect(
                f"{settings.FRONTEND_DASHBOARD_URL}?provider=gmail&status=error"
            )



class GmailStatusView(GmailBaseView):
    def get(self, request):
        connection = GmailConnection.objects.first()
        return Response(
            {
                "connected": connection is not None,
                "email": connection.email if connection else None,
                "last_synced_at": (
                    connection.last_synced_at if connection else None
                ),
                "_links": {
                    "self": {"href": "/api/integrations/gmail/status/", "method": "GET", "type": "application/json"},
                    **({
                        "sync": {"href": "/api/integrations/gmail/sync/", "method": "POST", "type": "application/json"},
                        "disconnect": {"href": "/api/integrations/gmail/disconnect/", "method": "POST", "type": "application/json"},
                    } if connection else {
                        "connect": {"href": "/api/integrations/gmail/connect/", "method": "GET", "type": "application/json"},
                    }),
                },
            }
        )


class GmailSyncView(GmailBaseView):
    def post(self, request):
        if not GmailConnection.objects.exists():
            return Response(
                {"detail": "Connect Gmail before synchronizing."},
                status=400,
            )

        from integrations.tasks import synchronize_gmail

        task = synchronize_gmail.delay()
        return Response(
            {
                "detail": "Gmail synchronization started.",
                "task_id": task.id,
            },
            status=202,
        )


class GmailDisconnectView(GmailBaseView):
    def post(self, request):
        deleted, _ = GmailConnection.objects.all().delete()
        return Response(
            {
                "detail": "Gmail disconnected. Imported recruitment emails were kept.",
                "disconnected": deleted > 0,
            }
        )


class OutlookBaseView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]


def outlook_configured():
    return bool(
        settings.MICROSOFT_CLIENT_ID
        and settings.MICROSOFT_CLIENT_SECRET
    )


class OutlookConnectView(OutlookBaseView):
    def get(self, request):
        if not outlook_configured():
            return Response(
                {"detail": "Microsoft OAuth credentials are not configured."},
                status=503,
            )
        nonce = secrets.token_urlsafe(24)
        state = signing.dumps(
            {"user_id": request.user.pk, "nonce": nonce},
            salt="outlook-oauth",
        )
        query = urlencode({
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "response_type": "code",
            "redirect_uri": settings.MICROSOFT_REDIRECT_URI,
            "response_mode": "query",
            "scope": "openid profile email offline_access Mail.Read User.Read",
            "state": state,
            "prompt": "consent",
        })
        authorization_url = (
            f"https://login.microsoftonline.com/"
            f"{settings.MICROSOFT_TENANT_ID}/oauth2/v2.0/authorize?{query}"
        )
        cache.set(f"outlook_oauth_nonce:{nonce}", True, timeout=600)
        return Response({"authorization_url": authorization_url})


class OutlookCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        dashboard_url = settings.FRONTEND_DASHBOARD_URL
        error = request.query_params.get("error")
        if error:
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=error"
            )
        state = request.query_params.get("state")
        code = request.query_params.get("code")
        if not state or not code:
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=error"
            )
        try:
            state_data = signing.loads(state, salt="outlook-oauth", max_age=600)
        except (signing.BadSignature, signing.SignatureExpired, ValueError):
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=error"
            )
        nonce = state_data.get("nonce")
        if not cache.get(f"outlook_oauth_nonce:{nonce}"):
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=error"
            )
        user = User.objects.filter(
            pk=state_data.get("user_id"),
            role=User.Role.HR_MANAGER,
            is_active=True,
        ).first()
        if not user:
            return Response({"detail": "The initiating HR manager is no longer authorized."}, status=403)

        if not outlook_configured():
            return Response({"detail": "Microsoft OAuth credentials are not configured."}, status=503)
        try:
            token_response = requests.post(
                f"https://login.microsoftonline.com/"
                f"{settings.MICROSOFT_TENANT_ID}/oauth2/v2.0/token",
                data={
                    "client_id": settings.MICROSOFT_CLIENT_ID,
                    "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.MICROSOFT_REDIRECT_URI,
                    "scope": "openid profile email offline_access Mail.Read User.Read",
                },
                timeout=20,
            )
            token_response.raise_for_status()
            result = token_response.json()
            if "access_token" not in result:
                raise ValueError(result.get("error_description") or "Microsoft OAuth failed.")
            import requests
            profile = requests.get(
                "https://graph.microsoft.com/v1.0/me",
                headers={"Authorization": f"Bearer {result['access_token']}"},
                timeout=20,
            )
            profile.raise_for_status()
            email = profile.json().get("mail") or profile.json().get("userPrincipalName")
            if not email:
                raise ValueError("Microsoft did not return an email address.")
            outlook_service.save_connection(email, result)
            cache.delete(f"outlook_oauth_nonce:{nonce}")
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=connected"
            )
        except Exception:
            logger.exception("Outlook OAuth callback failed.")
            return HttpResponseRedirect(
                f"{dashboard_url}?provider=outlook&status=error"
            )


class OutlookStatusView(OutlookBaseView):
    def get(self, request):
        connection = OutlookConnection.objects.first()
        return Response({
            "connected": connection is not None,
            "email": connection.email if connection else None,
            "last_synced_at": connection.last_synced_at if connection else None,
            "_links": {
                "self": {"href": "/api/integrations/outlook/status/", "method": "GET", "type": "application/json"},
                **({
                    "sync": {"href": "/api/integrations/outlook/sync/", "method": "POST", "type": "application/json"},
                    "disconnect": {"href": "/api/integrations/outlook/disconnect/", "method": "POST", "type": "application/json"},
                } if connection else {
                    "connect": {"href": "/api/integrations/outlook/connect/", "method": "GET", "type": "application/json"},
                }),
            },
        })


class OutlookSyncView(OutlookBaseView):
    def post(self, request):
        if not OutlookConnection.objects.exists():
            return Response({"detail": "Connect Outlook before synchronizing."}, status=400)
        from integrations.tasks import synchronize_outlook
        task = synchronize_outlook.delay()
        return Response({"detail": "Outlook synchronization started.", "task_id": task.id}, status=202)


class OutlookDisconnectView(OutlookBaseView):
    def post(self, request):
        deleted, _ = OutlookConnection.objects.all().delete()
        return Response({
            "detail": "Outlook disconnected. Imported recruitment emails were kept.",
            "disconnected": deleted > 0,
        })
