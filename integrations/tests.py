from datetime import datetime, timezone
from unittest.mock import patch

from django.test import TestCase

from integrations.models import GmailConnection, OutlookConnection
from integrations.tasks import (
    outlook_sync_filter,
    synchronize_gmail,
    synchronize_outlook,
)


class GmailSynchronizationTests(TestCase):
    def setUp(self):
        self.connection = GmailConnection.objects.create(
            email="hr@example.com",
            encrypted_credentials="encrypted",
        )

    @patch("integrations.tasks.gmail_service.get_client")
    @patch("integrations.tasks.gmail_service.list_messages")
    def test_initial_sync_is_limited_to_last_30_days(
        self,
        list_messages,
        get_client,
    ):
        list_messages.return_value = {"messages": []}

        result = synchronize_gmail.apply().get()

        self.assertEqual(result, {"imported": 0})
        list_messages.assert_called_once_with(
            query="in:inbox newer_than:30d",
            page_token=None,
        )
        get_client.assert_called_once_with()

    @patch("integrations.tasks.gmail_service.get_client")
    @patch("integrations.tasks.gmail_service.list_messages")
    def test_later_sync_starts_from_last_successful_sync_with_overlap(
        self,
        list_messages,
        get_client,
    ):
        self.connection.last_synced_at = datetime(
            2026, 12, 13, 10, 0, tzinfo=timezone.utc
        )
        self.connection.save(update_fields=["last_synced_at"])
        list_messages.return_value = {"messages": []}

        result = synchronize_gmail.apply().get()

        self.assertEqual(result, {"imported": 0})
        list_messages.assert_called_once_with(
            query="in:inbox after:2026/12/12",
            page_token=None,
        )
        get_client.assert_called_once_with()


class OutlookSynchronizationTests(TestCase):
    def setUp(self):
        self.connection = OutlookConnection.objects.create(
            email="hr@example.com",
            encrypted_credentials="encrypted",
        )

    def test_initial_sync_filter_starts_30_days_ago(self):
        now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

        self.assertEqual(
            outlook_sync_filter(None, now=now),
            "receivedDateTime ge 2026-11-13T12:00:00Z",
        )

    def test_later_sync_filter_uses_last_successful_sync_with_overlap(self):
        last_synced_at = datetime(
            2026, 12, 13, 10, 0, tzinfo=timezone.utc
        )

        self.assertEqual(
            outlook_sync_filter(last_synced_at),
            "receivedDateTime ge 2026-12-12T10:00:00Z",
        )

    def test_outlook_sync_applies_date_filter_to_inbox_request(self):
        expected_filter = "receivedDateTime ge 2026-11-13T12:00:00Z"
        with (
            patch(
                "integrations.tasks.outlook_sync_filter",
                return_value=expected_filter,
            ) as sync_filter,
            patch("integrations.tasks.outlook_service.get_access_token", return_value="token"),
            patch("integrations.tasks.requests.get") as request,
        ):
            request.return_value.json.return_value = {"value": []}

            result = synchronize_outlook.apply().get()

        self.assertEqual(result, {"imported": 0})
        sync_filter.assert_called_once_with(None)
        request.assert_called_once()
        self.assertEqual(
            request.call_args.kwargs["params"]["$filter"],
            expected_filter,
        )
