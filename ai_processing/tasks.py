from datetime import date
from email.utils import parseaddr

from celery import shared_task
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import transaction

from ai_processing.services import AIService, CVService
from employees.models import Employee
from leave_management.models import LeaveType
from leave_management.services import LeaveService
from offboarding.models import OffboardingProcess
from offboarding.services import OffboardingService
from recruitment.models import (
    Application,
    ApplicationActivity,
    Candidate,
    JobPosition,
    RecruitmentEmail,
)


MIN_AUTO_PROCESSING_CONFIDENCE = 0.65
leave_service = LeaveService()
offboarding_service = OffboardingService()


def _clean_text(value, field, max_length):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError({field: "AI returned an invalid value."})
    value = value.strip()
    if len(value) > max_length:
        raise ValidationError({field: "AI returned a value that is too long."})
    return value


def _clean_list(value, field):
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValidationError({field: "AI must return a list of text values."})
    return [item.strip()[:500] for item in value[:100] if item.strip()]


def _employee_from_sender(sender):
    address = parseaddr(sender or "")[1].strip().lower()
    if not address:
        return None
    try:
        validate_email(address)
    except ValidationError:
        return None
    employee = Employee.objects.select_related("user").filter(email__iexact=address).first()
    if not employee and "@" in address:
        employee = Employee.objects.select_related("user").filter(user__email__iexact=address).first()
    return employee


def _parse_iso_date(value, field, default=None):
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        raise ValidationError({field: "AI returned an invalid date."})
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({field: "AI dates must use YYYY-MM-DD."})


def _set_needs_review(email, classification, result, confidence):
    email.classification = classification
    email.ai_summary = _clean_text(result.get("summary", ""), "summary", 10000)
    email.ai_confidence = confidence
    email.processing_status = RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW
    email.save(update_fields=["classification", "ai_summary", "ai_confidence", "processing_status"])
    return {"status": "needs_review"}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def process_recruitment_email(self, email_id):
    with transaction.atomic():
        try:
            email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
        except RecruitmentEmail.DoesNotExist:
            raise
        if email.processing_status == RecruitmentEmail.ProcessingStatus.PROCESSED:
            return {"status": "already_processed"}
        if email.processing_status == RecruitmentEmail.ProcessingStatus.PROCESSING:
            return {"status": "already_processing"}
        email.processing_status = RecruitmentEmail.ProcessingStatus.PROCESSING
        email.save(update_fields=["processing_status"])

    try:
        cv_service = CVService()
        attachment_texts = []
        for attachment in email.attachments.all():
            extracted_text = cv_service.extract_text(attachment)
            attachment.extracted_text = extracted_text
            attachment.save(update_fields=["extracted_text"])
            if extracted_text:
                attachment_texts.append(f"FILE: {attachment.original_filename}\n{extracted_text}")

        positions = list(JobPosition.objects.filter(status=JobPosition.Status.OPEN).values(
            "id", "title", "department", "description", "requirements"
        ))
        leave_types = list(LeaveType.objects.filter(is_active=True).values("id", "name"))
        result = AIService().analyze_hr_email(
            email_body=email.body,
            attachments_text="\n\n".join(attachment_texts),
            positions=positions,
            leave_types=leave_types,
        )
        classification = result.get("classification")
        if classification not in RecruitmentEmail.Classification.values:
            raise ValidationError("AI returned an invalid classification.")
        confidence = result.get("confidence")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            confidence = None

        with transaction.atomic():
            email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
            email.classification = classification
            email.ai_summary = _clean_text(result.get("summary", ""), "summary", 10000)
            email.ai_confidence = confidence
            if confidence is None or confidence < MIN_AUTO_PROCESSING_CONFIDENCE:
                return _set_needs_review(email, classification, result, confidence)

            if classification == RecruitmentEmail.Classification.LEAVE_REQUEST:
                employee = _employee_from_sender(email.sender)
                payload = result.get("leave") or {}
                if not employee or not isinstance(payload, dict):
                    return _set_needs_review(email, classification, result, confidence)
                employee_email = _clean_text(result.get("employee_email", ""), "employee_email", 254)
                if employee_email and employee_email.casefold() != employee.email.casefold():
                    return _set_needs_review(email, classification, result, confidence)
                leave_name = _clean_text(payload.get("leave_type", ""), "leave_type", 100)
                leave_type = LeaveType.objects.filter(name__iexact=leave_name, is_active=True).first()
                start_date = _parse_iso_date(payload.get("start_date"), "start_date")
                end_date = _parse_iso_date(payload.get("end_date"), "end_date")
                if not leave_type or not start_date or not end_date or start_date > end_date:
                    return _set_needs_review(email, classification, result, confidence)
                reason = _clean_text(payload.get("reason", ""), "reason", 5000)
                try:
                    leave_request = leave_service.create_request_for_employee(employee, {
                        "leave_type": leave_type,
                        "start_date": start_date,
                        "end_date": end_date,
                        "reason": reason,
                    })
                except ValidationError:
                    return _set_needs_review(email, classification, result, confidence)
                email.workflow_type = "LEAVE_REQUEST"
                email.workflow_record_id = str(leave_request.pk)

            elif classification == RecruitmentEmail.Classification.OFFBOARDING:
                employee = _employee_from_sender(email.sender)
                payload = result.get("offboarding") or {}
                if not employee or not isinstance(payload, dict):
                    return _set_needs_review(email, classification, result, confidence)
                employee_email = _clean_text(result.get("employee_email", ""), "employee_email", 254)
                if employee_email and employee_email.casefold() != employee.email.casefold():
                    return _set_needs_review(email, classification, result, confidence)
                notification_date = _parse_iso_date(payload.get("notification_date"), "notification_date", email.received_at.date())
                last_working_day = _parse_iso_date(payload.get("last_working_day"), "last_working_day")
                if not last_working_day or notification_date > last_working_day:
                    return _set_needs_review(email, classification, result, confidence)
                reason = _clean_text(payload.get("reason", ""), "reason", 5000)
                try:
                    process = offboarding_service.create_process(
                        employee, notification_date, last_working_day, reason, created_by=None
                    )
                except ValidationError:
                    return _set_needs_review(email, classification, result, confidence)
                email.workflow_type = "OFFBOARDING"
                email.workflow_record_id = str(process.pk)

            elif classification == RecruitmentEmail.Classification.APPLICATION:
                candidate_data = result.get("candidate") or {}
                if not isinstance(candidate_data, dict):
                    return _set_needs_review(email, classification, result, confidence)
                candidate_email = _clean_text(candidate_data.get("email", ""), "candidate.email", 254).lower()
                try:
                    validate_email(candidate_email)
                except ValidationError:
                    return _set_needs_review(email, classification, result, confidence)
                position_title = _clean_text(result.get("position_title", ""), "position_title", 150)
                position = JobPosition.objects.filter(status=JobPosition.Status.OPEN, title__iexact=position_title).first()
                match_score = result.get("match_score")
                if match_score is not None and (
                    isinstance(match_score, bool) or not isinstance(match_score, int) or not 0 <= match_score <= 100
                ):
                    return _set_needs_review(email, classification, result, confidence)
                if position is None:
                    match_score = None
                skills = _clean_list(result.get("skills"), "skills")
                experience = _clean_list(result.get("experience"), "experience")
                education = _clean_list(result.get("education"), "education")
                languages = _clean_list(result.get("languages"), "languages")
                candidate_defaults = {
                    "first_name": _clean_text(candidate_data.get("first_name", ""), "candidate.first_name", 100),
                    "last_name": _clean_text(candidate_data.get("last_name", ""), "candidate.last_name", 100),
                    "phone": _clean_text(candidate_data.get("phone", ""), "candidate.phone", 30),
                    "location": _clean_text(candidate_data.get("location", ""), "candidate.location", 150),
                    "linkedin_url": _clean_text(candidate_data.get("linkedin_url", ""), "candidate.linkedin_url", 200),
                    "source": Candidate.Source.EMAIL,
                    "extracted_data": {"skills": skills, "experience": experience, "education": education, "languages": languages},
                    "ai_summary": email.ai_summary,
                }
                if not candidate_defaults["first_name"] and not candidate_defaults["last_name"]:
                    return _set_needs_review(email, classification, result, confidence)
                if candidate_defaults["linkedin_url"]:
                    try:
                        URLValidator()(candidate_defaults["linkedin_url"])
                    except ValidationError:
                        return _set_needs_review(email, classification, result, confidence)
                candidate, _ = Candidate.objects.get_or_create(email=candidate_email, defaults=candidate_defaults)
                application, _ = Application.objects.get_or_create(
                    candidate=candidate, position=position,
                    defaults={
                        "status": Application.Status.NEW,
                        "ai_summary": email.ai_summary,
                        "ai_match_score": match_score,
                        "ai_analysis": {
                            "skills": skills, "experience": experience, "education": education,
                            "languages": languages,
                            "match_explanation": (
                                _clean_text(result.get("match_explanation", ""), "match_explanation", 5000)
                                if position else ""
                            ),
                        },
                    },
                )
                email.candidate = candidate
                email.application = application
                if not application.activities.exists():
                    ApplicationActivity.objects.create(
                        application=application,
                        action="APPLICATION_CREATED",
                        description="Application created from an incoming email.",
                    )
            else:
                return _set_needs_review(email, classification, result, confidence)

            email.processing_status = RecruitmentEmail.ProcessingStatus.PROCESSED
            email.save()
        return {"status": "processed", "workflow_type": email.workflow_type}
    except ValidationError:
        RecruitmentEmail.objects.filter(pk=email_id).update(
            processing_status=RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW
        )
        return {"status": "needs_review"}
    except Exception:
        RecruitmentEmail.objects.filter(pk=email_id).update(
            processing_status=RecruitmentEmail.ProcessingStatus.FAILED
        )
        raise
