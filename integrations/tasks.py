import base64
from datetime import datetime, timezone as dt_timezone
from email.utils import parseaddr

from celery import shared_task
from django.core.files.base import ContentFile
from django.db import transaction

from integrations.models import GmailConnection
from integrations.services import GmailService
from recruitment.models import RecruitmentEmail, EmailAttachment

gmail_service = GmailService()

MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {"pdf", "docx", "txt"}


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
            query="in:inbox",
            page_token=page_token,
        )

        for item in response.get("messages", []):
            if RecruitmentEmail.objects.filter(gmail_message_id=item["id"]).exists():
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
