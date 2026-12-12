import secrets

from django.conf import settings
from django.core import signing
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.core.cache import cache

from accounts.api.permissions import IsHRManager
from accounts.models import User
from integrations.models import GmailConnection
from integrations.services import GmailService

import logging
logger = logging.getLogger(__name__)


gmail_service = GmailService()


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
        # Handle Google OAuth cancellation or denial.
        error = request.query_params.get("error")

        if error:
            return Response(
                {"detail": f"Google authorization failed: {error}"},
                status=400,
            )

        # Validate required OAuth parameters.
        state = request.query_params.get("state")

        if not state:
            return Response(
                {"detail": "OAuth state is required."},
                status=400,
            )

        try:
            state_data = signing.loads(
                state,
                salt="gmail-oauth",
                max_age=600,
            )
        except (signing.BadSignature, signing.SignatureExpired, ValueError):
            return Response(
                {"detail": "Invalid or expired OAuth state."},
                status=400,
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

            return Response(
                {
                    "detail": "Gmail connected successfully.",
                    "email": email,
                },
                status=200,
            )

        except Exception:
            logger.exception("Gmail OAuth callback failed.")

            return Response(
                {"detail": "Google OAuth authorization failed."},
                status=400,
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
