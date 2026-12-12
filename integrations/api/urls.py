from django.urls import path

from integrations.api.views import (
    GmailConnectView,
    GmailCallbackView,
    GmailStatusView,
    GmailSyncView,
    GmailDisconnectView,
)

urlpatterns = [
    path("gmail/connect/", GmailConnectView.as_view()),
    path("gmail/callback/", GmailCallbackView.as_view()),
    path("gmail/status/", GmailStatusView.as_view()),
    path("gmail/sync/", GmailSyncView.as_view()),
    path("gmail/disconnect/", GmailDisconnectView.as_view()),
]
