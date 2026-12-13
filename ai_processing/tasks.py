import re
from datetime import date, datetime
from email.utils import parseaddr

from celery import shared_task
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ai_processing.services import AIService, CVService
from employees.models import Employee
from leave_management.models import LeaveApprovalSettings, LeaveType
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


def _clean_object_list(value, field, keys):
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValidationError({field: "AI must return a list of structured entries."})

    cleaned = []
    for item in value[:100]:
        entry = {}
        for key in keys:
            text = item.get(key, "")
            if not isinstance(text, str):
                raise ValidationError({field: "AI returned an invalid structured entry."})
            entry[key] = text.strip()[:500]
        cleaned.append(entry)
    return cleaned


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


def _active_employee_from_email(address):
    matches = list(
        Employee.objects.select_related("user")
        .filter(status=Employee.Status.ACTIVE)
        .filter(Q(email__iexact=address) | Q(user__email__iexact=address))
        .distinct()[:2]
    )
    return matches[0] if len(matches) == 1 else None


def _active_employee_from_exact_name(name):
    normalized_name = " ".join(name.casefold().split())
    matches = [
        employee
        for employee in Employee.objects.filter(status=Employee.Status.ACTIVE)
        if " ".join(
            f"{employee.first_name} {employee.last_name}".casefold().split()
        ) == normalized_name
    ]
    return matches[0] if len(matches) == 1 else None


def _active_employees_mentioned_in_text(text):
    normalized_text = " ".join((text or "").casefold().split())
    if not normalized_text:
        return []

    email_pattern = re.compile(
        r"(?<![\w.+-])[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+"
    )
    mentioned_emails = set(email_pattern.findall(normalized_text))
    matches = []
    employees = Employee.objects.filter(
        status=Employee.Status.ACTIVE
    ).select_related("user")
    for employee in employees:
        employee_emails = {employee.email.casefold()}
        if employee.user_id and employee.user.email:
            employee_emails.add(employee.user.email.casefold())
        email_match = bool(employee_emails & mentioned_emails)

        full_name = " ".join(
            f"{employee.first_name} {employee.last_name}".casefold().split()
        )
        name_match = bool(full_name) and re.search(
            rf"(?<!\w){re.escape(full_name)}(?!\w)",
            normalized_text,
        )
        if email_match or name_match:
            matches.append(employee)
    return matches


def _resolve_offboarding_employee(email, payload, result, identification_text):
    employee = _employee_from_sender(email.sender)
    employee_email = _clean_text(
        payload.get("employee_email", "") or result.get("employee_email", ""),
        "employee_email",
        254,
    ).lower()
    employee_name = _clean_text(
        payload.get("employee_name", ""),
        "employee_name",
        200,
    ).strip()

    resolved = None
    if employee_email:
        try:
            validate_email(employee_email)
        except ValidationError:
            return None
        resolved = _active_employee_from_email(employee_email)

    if not resolved and employee_name:
        resolved = _active_employee_from_exact_name(employee_name)

    mentioned = _active_employees_mentioned_in_text(identification_text)
    if len(mentioned) > 1:
        return None
    if mentioned:
        if resolved and resolved.pk != mentioned[0].pk:
            return None
        resolved = resolved or mentioned[0]

    if employee and resolved and employee.pk != resolved.pk:
        return None
    return resolved or employee


def _parse_iso_date(value, field, default=None, assume_current_year=False):
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        raise ValidationError({field: "AI returned an invalid date."})
    try:
        return date.fromisoformat(value)
    except ValueError:
        if not assume_current_year:
            raise ValidationError({field: "AI dates must use YYYY-MM-DD."})

    normalized = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", value.strip(), flags=re.IGNORECASE)
    normalized = re.sub(r"\bof\b", " ", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+", " ", normalized).strip().rstrip(",")
    for date_format in ("%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y"):
        try:
            return datetime.strptime(normalized, date_format).date()
        except ValueError:
            pass

    current_year = timezone.localdate().year
    for date_format in ("%d %B", "%B %d", "%d %b", "%b %d"):
        try:
            return datetime.strptime(
                f"{normalized} {current_year}",
                f"{date_format} %Y",
            ).date()
        except ValueError:
            pass

    raise ValidationError({field: "AI could not resolve the date; verify or enter it manually."})


def _prepare_hr_review_suggestions(email, classification, result):
    suggestions = {"classification": classification}
    warnings = []
    metadata = email.raw_metadata if isinstance(email.raw_metadata, dict) else {}

    employee = None
    employee_id = metadata.get("employee_id")
    if employee_id:
        employee = Employee.objects.filter(
            pk=employee_id,
            status=Employee.Status.ACTIVE,
        ).first()
    if not employee:
        mentioned = _active_employees_mentioned_in_text(
            f"{email.subject}\n{email.body}"
        )
        if len(mentioned) == 1:
            employee = mentioned[0]
        elif len(mentioned) > 1:
            warnings.append("More than one active employee matched; select the employee manually.")
    if employee:
        suggestions["employee_id"] = employee.pk
    else:
        warnings.append("The employee could not be matched automatically; select the employee manually.")

    if classification != RecruitmentEmail.Classification.LEAVE_REQUEST:
        return suggestions, warnings

    payload = result.get("leave")
    if not isinstance(payload, dict):
        warnings.append("Leave details could not be extracted; enter them manually.")
        suggestions["leave"] = {}
        return suggestions, warnings

    normalized_leave = {}
    for field in ("start_date", "end_date"):
        raw_value = payload.get(field)
        try:
            parsed_date = _parse_iso_date(
                raw_value,
                field,
                assume_current_year=True,
            )
        except ValidationError:
            parsed_date = None
            warnings.append(f"The {field.replace('_', ' ')} could not be resolved; enter it manually.")
        if parsed_date:
            normalized_leave[field] = parsed_date.isoformat()
            if isinstance(raw_value, str) and not re.search(r"\b\d{4}\b", raw_value):
                warnings.append(
                    f"No year was stated; {field.replace('_', ' ')} uses the current year "
                    f"({parsed_date.year}). Verify it."
                )
        else:
            normalized_leave[field] = ""
            if raw_value in (None, ""):
                warnings.append(f"The {field.replace('_', ' ')} is missing; enter it manually.")

    leave_name = _clean_text(payload.get("leave_type", ""), "leave_type", 100)
    leave_type = LeaveType.objects.filter(name__iexact=leave_name, is_active=True).first()
    active_types = list(LeaveType.objects.filter(is_active=True).order_by("name"))
    if not leave_name and len(active_types) == 1:
        leave_type = active_types[0]
        warnings.append(
            f"No leave type was stated; {leave_type.name} was selected because it is the only active type. "
            "Verify it."
        )
    elif not leave_type:
        if not active_types:
            warnings.append("There are no active leave types; select or configure one before continuing.")
        elif not leave_name and len(active_types) > 1:
            warnings.append("The leave type was not stated and multiple types are active; select one manually.")
        else:
            warnings.append(f"No active leave type matches '{leave_name}'; select one manually.")

    normalized_leave["leave_type"] = leave_type.name if leave_type else leave_name
    normalized_leave["leave_type_id"] = str(leave_type.pk) if leave_type else ""
    try:
        normalized_leave["reason"] = _clean_text(payload.get("reason", ""), "reason", 5000)
    except ValidationError:
        normalized_leave["reason"] = ""
        warnings.append("The reason could not be extracted; enter it manually.")
    suggestions["leave"] = normalized_leave
    return suggestions, warnings


def _validation_error_message(error):
    messages = getattr(error, "messages", None)
    if messages:
        return "; ".join(str(message) for message in messages)[:2000]
    return str(error)[:2000]


def _set_needs_review(email, classification, result, confidence, reason=""):
    email.classification = classification
    email.ai_summary = _clean_text(result.get("summary", ""), "summary", 10000)
    email.ai_confidence = confidence
    ai_note = _clean_text(result.get("review_note", ""), "review_note", 2000)
    note_parts = []
    if reason:
        note_parts.append(f"Processing check: {reason}")
    if ai_note:
        note_parts.append(f"AI note: {ai_note}")
    if not note_parts:
        note_parts.append(
            "Automatic processing could not verify all required details. "
            "Please compare the extracted information with the original message."
        )
    email.ai_review_note = "\n\n".join(note_parts)
    email.processing_status = RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW
    email.save(update_fields=[
        "classification",
        "ai_summary",
        "ai_review_note",
        "ai_confidence",
        "processing_status",
        "raw_metadata",
    ])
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
        email.ai_review_note = ""
        email.save(update_fields=["processing_status", "ai_review_note"])

    result = {}
    confidence = None
    classification = email.classification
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
        leave_types = list(LeaveType.objects.filter(is_active=True).values("name"))
        result = AIService().analyze_hr_email(
            email_body=email.body,
            attachments_text="\n\n".join(attachment_texts),
            positions=positions,
            leave_types=leave_types,
        )
        employee_identification_text = "\n".join(
            part for part in [email.subject, email.body, *attachment_texts] if part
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

            metadata = email.raw_metadata if isinstance(email.raw_metadata, dict) else {}
            if metadata.get("force_hr_review"):
                requested_workflow = metadata.get("classification_hint")
                if requested_workflow in {
                    RecruitmentEmail.Classification.LEAVE_REQUEST,
                    RecruitmentEmail.Classification.OFFBOARDING,
                }:
                    classification = requested_workflow
                email.classification = classification
                policy = LeaveApprovalSettings.get_solo()
                if classification == RecruitmentEmail.Classification.LEAVE_REQUEST:
                    manual_review_required = policy.mode == LeaveApprovalSettings.Mode.MANUAL
                elif classification == RecruitmentEmail.Classification.OFFBOARDING:
                    manual_review_required = (
                        policy.offboarding_mode
                        == LeaveApprovalSettings.ProcessingMode.MANUAL
                    )
                else:
                    manual_review_required = True

                suggestions, suggestion_warnings = _prepare_hr_review_suggestions(
                    email,
                    classification,
                    result,
                )
                email.raw_metadata = {
                    **(email.raw_metadata if isinstance(email.raw_metadata, dict) else {}),
                    "ai_suggestions": suggestions,
                }
                if manual_review_required:
                    review_reason = (
                        "The configured processing mode requires HR confirmation before a workflow is created. "
                        "AI-extracted details are prefilled below; verify them against the original request."
                    )
                    if suggestion_warnings:
                        review_reason += " " + " ".join(suggestion_warnings)
                    review_result = {**result, "review_note": ""}
                    return _set_needs_review(
                        email,
                        classification,
                        review_result,
                        confidence,
                        review_reason,
                    )

            if classification == RecruitmentEmail.Classification.LEAVE_REQUEST:
                if confidence is None or confidence < MIN_AUTO_PROCESSING_CONFIDENCE:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The AI confidence is below the automatic-processing threshold.",
                    )
                employee = _employee_from_sender(email.sender)
                payload = result.get("leave") or {}
                if not isinstance(payload, dict):
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The AI output did not contain valid leave details.",
                    )
                if email.source_provider == "MANUAL":
                    mentioned = _active_employees_mentioned_in_text(
                        employee_identification_text
                    )
                    if len(mentioned) > 1:
                        return _set_needs_review(
                            email,
                            classification,
                            result,
                            confidence,
                            "The request text matches more than one active employee.",
                        )
                    if employee and mentioned and employee.pk != mentioned[0].pk:
                        return _set_needs_review(
                            email,
                            classification,
                            result,
                            confidence,
                            "The sender does not match the employee identified in the request text.",
                        )
                    employee = employee or (mentioned[0] if mentioned else None)
                else:
                    employee_email = _clean_text(
                        result.get("employee_email", ""), "employee_email", 254
                    )
                    if employee_email:
                        try:
                            validate_email(employee_email)
                        except ValidationError:
                            return _set_needs_review(
                                email,
                                classification,
                                result,
                                confidence,
                                "The extracted employee email is not a valid email address.",
                            )
                        if employee:
                            known_emails = {employee.email.casefold()}
                            if employee.user_id and employee.user.email:
                                known_emails.add(employee.user.email.casefold())
                            if employee_email.casefold() not in known_emails:
                                return _set_needs_review(
                                    email,
                                    classification,
                                    result,
                                    confidence,
                                    "The extracted employee email does not match the message sender.",
                                )
                if not employee:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "No active employee matched the sender or the submitted text.",
                    )
                leave_name = _clean_text(payload.get("leave_type", ""), "leave_type", 100)
                leave_type = LeaveType.objects.filter(name__iexact=leave_name, is_active=True).first()
                active_types = list(LeaveType.objects.filter(is_active=True).order_by("name"))
                if not leave_name and len(active_types) == 1:
                    leave_type = active_types[0]
                start_date = _parse_iso_date(
                    payload.get("start_date"),
                    "start_date",
                    assume_current_year=True,
                )
                end_date = _parse_iso_date(
                    payload.get("end_date"),
                    "end_date",
                    assume_current_year=True,
                )
                if not leave_type:
                    if not leave_name and len(active_types) > 1:
                        reason = "The request does not specify a leave type and multiple types are active."
                    elif not leave_name and not active_types:
                        reason = "No active leave types are configured."
                    else:
                        reason = f"No active leave type matches '{leave_name}'."
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        reason,
                    )
                if not start_date or not end_date or start_date > end_date:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The leave dates are missing or the end date is before the start date.",
                    )
                reason = _clean_text(payload.get("reason", ""), "reason", 5000)
                try:
                    leave_request = leave_service.create_request_for_employee(employee, {
                        "leave_type": leave_type,
                        "start_date": start_date,
                        "end_date": end_date,
                        "reason": reason,
                    })
                except ValidationError as exc:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        _validation_error_message(exc),
                    )
                email.workflow_type = "LEAVE_REQUEST"
                email.workflow_record_id = str(leave_request.pk)

            elif classification == RecruitmentEmail.Classification.OFFBOARDING:
                policy = LeaveApprovalSettings.get_solo()
                if policy.offboarding_mode == LeaveApprovalSettings.ProcessingMode.MANUAL:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "Offboarding mode is configured to require manual HR review.",
                    )
                if confidence is None or confidence < policy.offboarding_auto_min_confidence:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "AI confidence is below the offboarding policy threshold.",
                    )
                payload = result.get("offboarding") or {}
                if not isinstance(payload, dict):
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The AI output did not contain valid offboarding details.",
                    )
                employee = _resolve_offboarding_employee(
                    email, payload, result, employee_identification_text
                )
                if not employee:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "No unique active employee matched the offboarding request.",
                    )
                notification_date = _parse_iso_date(payload.get("notification_date"), "notification_date", email.received_at.date())
                last_working_day = _parse_iso_date(payload.get("last_working_day"), "last_working_day")
                if not last_working_day or notification_date > last_working_day:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The offboarding dates are missing or inconsistent.",
                    )
                reason = _clean_text(payload.get("reason", ""), "reason", 5000)
                try:
                    process = offboarding_service.create_process(
                        employee, notification_date, last_working_day, reason, created_by=None
                    )
                except ValidationError as exc:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        _validation_error_message(exc),
                    )
                email.workflow_type = "OFFBOARDING"
                email.workflow_record_id = str(process.pk)

            elif classification == RecruitmentEmail.Classification.APPLICATION:
                policy = LeaveApprovalSettings.get_solo()
                if policy.recruitment_mode == LeaveApprovalSettings.ProcessingMode.MANUAL:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "Recruitment mode is configured to require manual HR review.",
                    )
                if confidence is None or confidence < policy.recruitment_auto_min_confidence:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "AI confidence is below the recruitment policy threshold.",
                    )
                candidate_data = result.get("candidate") or {}
                if not isinstance(candidate_data, dict):
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The AI output did not contain valid candidate details.",
                    )
                candidate_email = _clean_text(candidate_data.get("email", ""), "candidate.email", 254).lower()
                try:
                    validate_email(candidate_email)
                except ValidationError:
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The candidate email is missing or invalid.",
                    )
                position_title = _clean_text(result.get("position_title", ""), "position_title", 150)
                position = JobPosition.objects.filter(status=JobPosition.Status.OPEN, title__iexact=position_title).first()
                match_score = result.get("match_score")
                if match_score is not None and (
                    isinstance(match_score, bool) or not isinstance(match_score, int) or not 0 <= match_score <= 100
                ):
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The candidate match score is invalid.",
                    )
                if position is None:
                    match_score = None
                skills = _clean_list(result.get("skills"), "skills")
                experience = _clean_object_list(
                    result.get("experience"),
                    "experience",
                    ("company", "position", "start_date", "end_date", "description"),
                )
                education = _clean_object_list(
                    result.get("education"),
                    "education",
                    ("institution", "degree", "field_of_study", "start_date", "end_date"),
                )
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
                    return _set_needs_review(
                        email,
                        classification,
                        result,
                        confidence,
                        "The candidate's name is missing.",
                    )
                if candidate_defaults["linkedin_url"]:
                    try:
                        URLValidator()(candidate_defaults["linkedin_url"])
                    except ValidationError:
                        return _set_needs_review(
                            email,
                            classification,
                            result,
                            confidence,
                            "The candidate profile contains an invalid LinkedIn URL.",
                        )
                candidate, _ = Candidate.objects.get_or_create(email=candidate_email, defaults=candidate_defaults)
                application, _ = Application.objects.get_or_create(
                    candidate=candidate, position=position,
                    defaults={
                        "status": Application.Status.NEW,
                        "ai_summary": email.ai_summary,
                        "ai_match_score": match_score,
                        "ai_analysis": {
                            "position_title": position_title,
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
                return _set_needs_review(
                    email,
                    classification,
                    result,
                    confidence,
                    f"No automatic workflow is configured for classification '{classification}'.",
                )

            email.processing_status = RecruitmentEmail.ProcessingStatus.PROCESSED
            email.save()
        return {"status": "processed", "workflow_type": email.workflow_type}
    except ValidationError as exc:
        reason = _validation_error_message(exc)
        result_data = result if isinstance(result, dict) else {}
        classification = result_data.get("classification", classification)
        if classification not in RecruitmentEmail.Classification.values:
            classification = email.classification
        summary = result_data.get("summary", "")
        review_note = result_data.get("review_note", "")
        safe_result = {
            "summary": summary[:10000] if isinstance(summary, str) else "",
            "review_note": review_note[:2000] if isinstance(review_note, str) else "",
        }
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            confidence = None
        with transaction.atomic():
            email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
            _set_needs_review(
                email,
                classification,
                safe_result,
                confidence,
                reason,
            )
        return {"status": "needs_review"}
    except Exception:
        with transaction.atomic():
            email = RecruitmentEmail.objects.select_for_update().get(pk=email_id)
            email.processing_status = RecruitmentEmail.ProcessingStatus.FAILED
            email.ai_review_note = (
                "Processing failed unexpectedly. Please retry or contact an administrator."
            )
            email.save(update_fields=["processing_status", "ai_review_note"])
        raise
