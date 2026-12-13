from django.urls import path

from integrations.api.views import (
    GmailConnectView,
    GmailCallbackView,
    GmailStatusView,
    GmailSyncView,
    GmailDisconnectView,
    OutlookConnectView,
    OutlookCallbackView,
    OutlookStatusView,
    OutlookSyncView,
    OutlookDisconnectView,
)

urlpatterns = [
    path("gmail/connect/", GmailConnectView.as_view()),
    path("gmail/callback/", GmailCallbackView.as_view()),
    path("gmail/status/", GmailStatusView.as_view()),
    path("gmail/sync/", GmailSyncView.as_view()),
    path("gmail/disconnect/", GmailDisconnectView.as_view()),
    path("outlook/connect/", OutlookConnectView.as_view()),
    path("outlook/callback/", OutlookCallbackView.as_view()),
    path("outlook/status/", OutlookStatusView.as_view()),
    path("outlook/sync/", OutlookSyncView.as_view()),
    path("outlook/disconnect/", OutlookDisconnectView.as_view()),
]
