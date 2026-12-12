from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework.views import exception_handler
from rest_framework.exceptions import ValidationError

from common.api import flatten_validation_errors, problem_response


def rfc9457_exception_handler(exc, context):
    request = context.get("request")
    if isinstance(exc, IntegrityError):
        return problem_response(request, 409, "The request conflicts with existing data.")
    if isinstance(exc, DjangoValidationError):
        payload = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
        return problem_response(
            request,
            400,
            "One or more validation errors occurred.",
            flatten_validation_errors(payload),
        )
    response = exception_handler(exc, context)
    if response is None:
        return None
    payload = response.data
    detail_value = payload.get("detail", "The request could not be processed.") if isinstance(payload, dict) else "The request could not be processed."
    detail = "One or more validation errors occurred." if isinstance(exc, ValidationError) else str(detail_value)
    errors = flatten_validation_errors(response.data) if isinstance(exc, ValidationError) else None
    problem = problem_response(request, response.status_code, detail, errors)
    for key, value in response.items():
        if key.lower() not in {"content-type", "content-length"}:
            problem[key] = value
    return problem
