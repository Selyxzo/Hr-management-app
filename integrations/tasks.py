import base64
import requests
from datetime import datetime, timedelta, timezone as dt_timezone
from email.utils import parseaddr

from celery import shared_task
from django.core.files.base import ContentFile
from django.db import transaction

from integrations.models import GmailConnection
from integrations.services import GmailService
from integrations.services.outlook_service import OutlookService
from recruitment.models import (
    DeletedGmailMessage,
    RecruitmentEmail,
    EmailAttachment,
)

gmail_service = GmailService()
outlook_service = OutlookService()

MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {"pdf", "docx", "txt"}
INITIAL_SYNC_DAYS = 30
SYNC_OVERLAP_DAYS = 1


def gmail_sync_query(last_synced_at: datetime | None) -> str:
    if last_synced_at is None:
        return f"in:inbox newer_than:{INITIAL_SYNC_DAYS}d"

    start_date = (
        last_synced_at - timedelta(days=SYNC_OVERLAP_DAYS)
    ).strftime("%Y/%m/%d")
    return f"in:inbox after:{start_date}"


def outlook_sync_filter(
    last_synced_at: datetime | None,
    now: datetime | None = None,
) -> str:
    if last_synced_at is None:
        start_at = (now or datetime.now(dt_timezone.utc)) - timedelta(
            days=INITIAL_SYNC_DAYS
        )
    else:
        start_at = last_synced_at - timedelta(days=SYNC_OVERLAP_DAYS)

    start_at = start_at.astimezone(dt_timezone.utc)
    return (
        "receivedDateTime ge "
        f"{start_at.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    )


def decode_body(data):
    if not data:
        return ""
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(
        "utf-8", errors="replace"
    )


def extract_message_content(payload):
    plain_text = []
    html_text = []
    attachments = []

    def walk(part):
        mime_type = part.get("mimeType", "")
        filename = part.get("filename", "")
        body = part.get("body", {})

        if filename and body.get("attachmentId"):
            attachments.append(
                {
                    "filename": filename,
                    "mime_type": mime_type,
                    "attachment_id": body["attachmentId"],
                }
            )
            return

        data = body.get("data")
        if data:
            content = decode_body(data)
            if mime_type == "text/plain":
                plain_text.append(content)
            elif mime_type == "text/html":
                html_text.append(content)

        for child in part.get("parts", []):
            walk(child)

    walk(payload)
    return "\n".join(plain_text or html_text), attachments


def get_headers(payload):
    return {
        item["name"].lower(): item["value"]
        for item in payload.get("headers", [])
    }


def get_attachment_type(filename):
    extension = filename.lower().rsplit(".", 1)[-1]
    if extension in {"pdf", "doc", "docx", "rtf"}:
        return EmailAttachment.AttachmentType.CV
    return EmailAttachment.AttachmentType.OTHER


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def synchronize_gmail(self):
    connection = GmailConnection.objects.first()
    if not connection:
        return {"imported": 0, "skipped": "gmail_not_connected"}
    client = gmail_service.get_client()

    page_token = None
    imported = 0

    while True:
        response = gmail_service.list_messages(
            query=gmail_sync_query(connection.last_synced_at),
            page_token=page_token,
        )

        for item in response.get("messages", []):
            if RecruitmentEmail.objects.filter(gmail_message_id=item["id"]).exists():
                continue
            if DeletedGmailMessage.objects.filter(gmail_message_id=item["id"]).exists():
                continue

            message = client.users().messages().get(
                userId="me",
                id=item["id"],
                format="full",
            ).execute()

            payload = message.get("payload", {})
            headers = get_headers(payload)
            body, attachments = extract_message_content(payload)
            sender = parseaddr(headers.get("from", ""))[1] or "unknown@example.com"
            recipient = parseaddr(headers.get("to", ""))[1] or "unknown@example.com"

            internal_date = message.get("internalDate")
            received_at = (
                datetime.fromtimestamp(int(internal_date) / 1000, tz=dt_timezone.utc)
                if internal_date
                else datetime.now(dt_timezone.utc)
            )

            with transaction.atomic():
                email = RecruitmentEmail.objects.create(
                    gmail_message_id=item["id"],
                    gmail_thread_id=message["threadId"],
                    source_provider="GMAIL",
                    source_reference=item["id"],
                    sender=sender,
                    recipient=recipient,
                    subject=headers.get("subject", ""),
                    body=body,
                    received_at=received_at,
                    raw_metadata={
                        "gmail_thread_id": message["threadId"],
                        "headers": headers,
                    },
                    direction=RecruitmentEmail.Direction.INBOUND,
                )

                for attachment_data in attachments:
                    filename = attachment_data["filename"]
                    extension = filename.lower().rsplit(".", 1)[-1]
                    if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
                        continue

                    attachment = client.users().messages().attachments().get(
                        userId="me",
                        messageId=item["id"],
                        id=attachment_data["attachment_id"],
                    ).execute()
                    content = base64.urlsafe_b64decode(
                        attachment["data"] + "=" * (-len(attachment["data"]) % 4)
                    )
                    if len(content) > MAX_ATTACHMENT_SIZE:
                        continue

                    email_attachment = EmailAttachment(
                        email=email,
                        original_filename=filename,
                        mime_type=attachment_data["mime_type"],
                        file_size=len(content),
                        attachment_type=get_attachment_type(filename),
                    )
                    email_attachment.file.save(
                        filename,
                        ContentFile(content),
                        save=True,
                    )

                from ai_processing.tasks import process_recruitment_email

                transaction.on_commit(
                    lambda email_id=str(email.id): process_recruitment_email.delay(email_id)
                )

            imported += 1

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    connection.last_synced_at = datetime.now(dt_timezone.utc)
    connection.save(update_fields=["last_synced_at", "updated_at"])
    return {"imported": imported}


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def synchronize_outlook(self):
    connection = outlook_service.get_connection()
    if not connection:
        return {"imported": 0, "skipped": "outlook_not_connected"}

    access_token = outlook_service.get_access_token()
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "$top": 50,
        "$orderby": "receivedDateTime desc",
        "$filter": outlook_sync_filter(connection.last_synced_at),
        "$select": "id,subject,from,toRecipients,receivedDateTime,body,bodyPreview,hasAttachments",
    }
    url = "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages"
    imported = 0

    while url:
        response = requests.get(url, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()

        for item in payload.get("value", []):
            external_id = item["id"]
            if RecruitmentEmail.objects.filter(
                gmail_message_id=f"OUTLOOK-{external_id}"
            ).exists():
                continue
            if DeletedGmailMessage.objects.filter(
                gmail_message_id=f"OUTLOOK-{external_id}"
            ).exists():
                continue

            sender = (
                item.get("from", {})
                .get("emailAddress", {})
                .get("address", "")
            ) or "unknown@example.com"
            recipients = item.get("toRecipients", []) or []
            recipient = (
                recipients[0].get("emailAddress", {}).get("address", "")
                if recipients
                else ""
            ) or "unknown@example.com"
            body_data = item.get("body", {}) or {}
            body = body_data.get("content", "") or item.get("bodyPreview", "")
            if body_data.get("contentType", "").lower() == "html":
                body = body_data.get("content", "") or item.get("bodyPreview", "")

            received_at = item.get("receivedDateTime")
            if received_at:
                received_at = datetime.fromisoformat(
                    received_at.replace("Z", "+00:00")
                )
            else:
                received_at = datetime.now(dt_timezone.utc)

            with transaction.atomic():
                email = RecruitmentEmail.objects.create(
                    gmail_message_id=f"OUTLOOK-{external_id}",
                    gmail_thread_id=f"OUTLOOK-{external_id}",
                    source_provider="OUTLOOK",
                    source_reference=external_id,
                    sender=sender,
                    recipient=recipient,
                    subject=item.get("subject", ""),
                    body=body,
                    received_at=received_at,
                    raw_metadata={
                        "source": "outlook",
                        "outlook_message_id": external_id,
                    },
                    direction=RecruitmentEmail.Direction.INBOUND,
                )

                if item.get("hasAttachments"):
                    attachment_response = requests.get(
                        f"https://graph.microsoft.com/v1.0/me/messages/{external_id}/attachments",
                        headers=headers,
                        params={"$select": "id,name,contentType,size,contentBytes"},
                        timeout=30,
                    )
                    attachment_response.raise_for_status()
                    for attachment in attachment_response.json().get("value", []):
                        filename = attachment.get("name", "attachment")
                        extension = filename.lower().rsplit(".", 1)[-1]
                        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
                            continue
                        content = base64.b64decode(
                            attachment.get("contentBytes", "") or ""
                        )
                        if len(content) > MAX_ATTACHMENT_SIZE:
                            continue
                        email_attachment = EmailAttachment(
                            email=email,
                            original_filename=filename,
                            mime_type=attachment.get("contentType", ""),
                            file_size=len(content),
                            attachment_type=get_attachment_type(filename),
                        )
                        email_attachment.file.save(
                            filename,
                            ContentFile(content),
                            save=True,
                        )

                from ai_processing.tasks import process_recruitment_email

                transaction.on_commit(
                    lambda email_id=str(email.id): process_recruitment_email.delay(email_id)
                )

            imported += 1

        url = payload.get("@odata.nextLink")
        params = None

    connection.last_synced_at = datetime.now(dt_timezone.utc)
    connection.save(update_fields=["last_synced_at", "updated_at"])
    return {"imported": imported}
