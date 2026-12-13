import json
import logging
from urllib.parse import parse_qs, urlparse

from django.http import JsonResponse
from django.core.exceptions import ObjectDoesNotExist
from django.utils.http import urlencode
from rest_framework import serializers


RESOURCE_PATHS = {
    "User": "/api/accounts/users/{id}/",
    "Employee": "/api/employees/{id}/",
    "JobPosition": "/api/recruitment/positions/{id}/",
    "Candidate": "/api/recruitment/candidates/{id}/",
    "CandidateNote": "/api/recruitment/candidates/{candidate_id}/notes/{id}/",
    "Application": "/api/recruitment/applications/{id}/",
    "RecruitmentEmail": "/api/recruitment/emails/{id}/",
    "LeaveType": "/api/leave/types/{id}/",
    "LeaveRequest": "/api/leave/requests/{id}/",
    "LeaveBalance": "/api/leave/balances/{id}/",
    "LeaveApproval": "/api/leave/approvals/{id}/",
    "OffboardingProcess": "/api/offboarding/processes/{id}/",
    "OffboardingTask": "/api/offboarding/tasks/{id}/",
}

RESOURCE_COLLECTIONS = {
    "/api/accounts/users/": ("User", "/api/accounts/users/{id}/"),
    "/api/employees/": ("Employee", "/api/employees/{id}/"),
    "/api/recruitment/positions/": ("JobPosition", "/api/recruitment/positions/{id}/"),
    "/api/recruitment/candidates/": ("Candidate", "/api/recruitment/candidates/{id}/"),
    "/api/recruitment/applications/": ("Application", "/api/recruitment/applications/{id}/"),
    "/api/recruitment/emails/": ("RecruitmentEmail", "/api/recruitment/emails/{id}/"),
    "/api/leave/types/": ("LeaveType", "/api/leave/types/{id}/"),
    "/api/leave/requests/": ("LeaveRequest", "/api/leave/requests/{id}/"),
    "/api/leave/balances/": ("LeaveBalance", "/api/leave/balances/{id}/"),
    "/api/leave/approvals/": ("LeaveApproval", "/api/leave/approvals/{id}/"),
    "/api/offboarding/processes/": ("OffboardingProcess", "/api/offboarding/processes/{id}/"),
    "/api/offboarding/tasks/": ("OffboardingTask", "/api/offboarding/tasks/{id}/"),
}


def link(href, method="GET", media_type="application/json", **extra):
    return {"href": href, "method": method, "type": media_type, **extra}


def linked_employee_id(user):
    try:
        return user.employee.pk
    except (AttributeError, ObjectDoesNotExist):
        return None


def can_review_leave(user, role, employee_id):
    if role == "HR_MANAGER":
        return True
    manager_id = linked_employee_id(user)
    if role != "MANAGER" or not manager_id or manager_id == employee_id:
        return False
    from employees.models import Employee
    return Employee.objects.filter(pk=employee_id, manager_id=manager_id).exists()


class StrictInputMixin:
    """Reject misspelled and server-managed input instead of silently ignoring it."""

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            supplied = set(data.keys())
            unknown = supplied - set(self.fields.keys())
            readonly = {key for key in supplied.intersection(self.fields) if self.fields[key].read_only}
            rejected = unknown | readonly
            if rejected:
                raise serializers.ValidationError({
                    key: "Unknown or read-only field." for key in sorted(rejected)
                })
        return super().to_internal_value(data)


class HypermediaModelSerializer(StrictInputMixin, serializers.ModelSerializer):
    """Model serializer that emits a canonical self link and safe next actions."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        template = RESOURCE_PATHS.get(instance.__class__.__name__)
        if not request or not template or not getattr(instance, "pk", None):
            return data
        if instance.__class__.__name__ == "CandidateNote":
            href = template.format(candidate_id=instance.candidate_id, id=instance.pk)
        else:
            href = template.format(id=instance.pk)
        links = {"self": link(href)}
        model_name = instance.__class__.__name__
        actions = {
            "User": [("collection", "/api/accounts/users/", "GET")],
            "Employee": [("collection", "/api/employees/", "GET")],
            "JobPosition": [("collection", "/api/recruitment/positions/", "GET")],
            "Candidate": [("collection", "/api/recruitment/candidates/", "GET")],
            "Application": [("collection", "/api/recruitment/applications/", "GET")],
            "RecruitmentEmail": [("collection", "/api/recruitment/emails/", "GET")],
            "LeaveType": [("collection", "/api/leave/types/", "GET")],
            "LeaveRequest": [("collection", "/api/leave/requests/", "GET")],
            "LeaveBalance": [("collection", "/api/leave/balances/", "GET")],
            "OffboardingProcess": [("collection", "/api/offboarding/processes/", "GET")],
            "OffboardingTask": [("collection", "/api/offboarding/processes/", "GET")],
        }
        for rel, path, method in actions.get(model_name, []):
            links[rel] = link(path, method)
        if model_name == "LeaveRequest":
            status = getattr(instance, "status", "")
            role = getattr(getattr(request, "user", None), "role", "")
            if status == "PENDING":
                if role == "HR_MANAGER" and not instance.approvals.exists():
                    links["edit"] = link(href, "PATCH")
                if can_review_leave(request.user, role, instance.employee_id):
                    links["approve"] = link(href + "approve/", "POST")
                    links["reject"] = link(href + "reject/", "POST")
                if getattr(instance.employee, "user_id", None) == getattr(request.user, "pk", None):
                    links["cancel"] = link(href + "cancel/", "POST")
            elif status == "APPROVED" and role == "HR_MANAGER":
                links["cancel"] = link(href + "cancel/", "POST")
            if (
                role == "HR_MANAGER"
                and status in {"APPROVED", "REJECTED", "CANCELLED"}
            ):
                if instance.is_archived:
                    links["restore"] = link(href + "restore/", "POST")
                else:
                    links["archive"] = link(href + "archive/", "POST")
            links["approval-history"] = link(href + "approvals/")
        elif model_name == "Application" and getattr(instance, "status", "") not in {"HIRED", "REJECTED"}:
            links["change-status"] = link(href + "status/", "POST")
            links["assign-position"] = link(href + "position/", "POST")
            links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=instance.candidate_id))
            if instance.position_id:
                links["position"] = link(RESOURCE_PATHS["JobPosition"].format(id=instance.position_id))
        elif model_name == "Employee":
            links["change-status"] = link(href + "status/", "POST")
            if getattr(request.user, "role", "") == "HR_MANAGER":
                links["edit"] = link(href, "PATCH")
        elif model_name == "OffboardingProcess" and getattr(instance, "status", "") == "IN_PROGRESS":
            links["complete"] = link(href + "complete/", "POST")
            links["cancel"] = link(href + "cancel/", "POST")
            if not instance.tasks.filter(status="COMPLETED").exists():
                links["edit"] = link(href, "PATCH")
            links["employee"] = link(RESOURCE_PATHS["Employee"].format(id=instance.employee_id))
            links["tasks"] = link(href + "tasks/")
        elif model_name == "OffboardingTask":
            task_status = getattr(instance, "status", "")
            if task_status == "PENDING":
                links["complete"] = link(f"/api/offboarding/tasks/{instance.pk}/complete/", "POST")
            elif (
                task_status == "COMPLETED"
                and instance.process.status == "IN_PROGRESS"
            ):
                links["reopen"] = link(f"/api/offboarding/tasks/{instance.pk}/reopen/", "POST")
            links["process"] = link(RESOURCE_PATHS["OffboardingProcess"].format(id=instance.process_id))
        elif model_name == "User":
            links["self-profile"] = link("/api/accounts/me/")
            if instance.is_active:
                links["deactivate"] = link(href + "deactivate/", "POST")
            else:
                links["activate"] = link(href + "activate/", "POST")
        elif model_name == "JobPosition":
            if getattr(request.user, "role", "") == "HR_MANAGER":
                links["edit"] = link(href, "PATCH")
        elif model_name == "Candidate":
            if getattr(request.user, "role", "") == "HR_MANAGER":
                links["edit"] = link(href, "PATCH")
                links["notes"] = link(href + "notes/")
        elif model_name == "Application":
            links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=instance.candidate_id))
            if instance.position_id:
                links["position"] = link(RESOURCE_PATHS["JobPosition"].format(id=instance.position_id))
        elif model_name == "RecruitmentEmail":
            if getattr(instance, "is_archived", False):
                links["restore"] = link(href + "restore/", "POST")
                links["delete"] = link(href + "delete/", "POST")
            else:
                links["archive"] = link(href + "archive/", "POST")
            if getattr(instance, "processing_status", "") in {
                "PENDING", "NEEDS_REVIEW", "FAILED"
            }:
                links["retry-processing"] = link(href + "process/", "POST")
            if getattr(instance, "processing_status", "") in {"NEEDS_REVIEW", "FAILED"}:
                links["manual-review"] = link(href + "review/", "POST")
            if instance.candidate_id:
                links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=instance.candidate_id))
            if instance.application_id:
                links["application"] = link(RESOURCE_PATHS["Application"].format(id=instance.application_id))
            if instance.workflow_type == "LEAVE_REQUEST" and instance.workflow_record_id:
                links["leave-request"] = link(RESOURCE_PATHS["LeaveRequest"].format(id=instance.workflow_record_id))
            if instance.workflow_type == "OFFBOARDING" and instance.workflow_record_id:
                links["offboarding-process"] = link(RESOURCE_PATHS["OffboardingProcess"].format(id=instance.workflow_record_id))
        elif model_name == "LeaveType":
            if getattr(request.user, "role", "") == "HR_MANAGER":
                links["edit"] = link(href, "PATCH")
        elif model_name == "LeaveBalance":
            if getattr(request.user, "role", "") == "HR_MANAGER":
                links["edit"] = link(href, "PATCH")
        elif model_name == "OffboardingProcess":
            links["employee"] = link(RESOURCE_PATHS["Employee"].format(id=instance.employee_id))
            links["tasks"] = link(href + "tasks/")
        data["_links"] = links
        return data


class StrictSerializer(StrictInputMixin, serializers.Serializer):
    pass


def request_links(request):
    path = request.path
    links = {"self": link(path + ("?" + request.META["QUERY_STRING"] if request.META.get("QUERY_STRING") else ""))}
    collection, _resource = resource_collection(path)
    if collection and collection != path:
        links["up"] = link(collection)
    collection_actions = {
        "/api/accounts/users/": ("create", "POST"),
        "/api/employees/": ("create", "POST"),
        "/api/recruitment/positions/": ("create", "POST"),
        "/api/recruitment/candidates/": ("create", "POST"),
        "/api/recruitment/applications/": ("create", "POST"),
        "/api/leave/types/": ("create", "POST"),
        "/api/leave/requests/": ("create", "POST"),
        "/api/leave/balances/": ("create", "POST"),
        "/api/offboarding/processes/": ("create", "POST"),
        "/api/integrations/gmail/connect/": ("connect", "GET"),
        "/api/integrations/gmail/sync/": ("sync", "POST"),
    }
    action = collection_actions.get(path)
    role = getattr(getattr(request, "user", None), "role", "")
    if action and (
        (action[0] == "create" and path != "/api/leave/requests/" and role != "HR_MANAGER")
        or (action[0] in {"connect", "sync"} and role != "HR_MANAGER")
    ):
        action = None
    if action:
        links[action[0]] = link(path, action[1])
    if path == "/api/accounts/token/":
        links["refresh-token"] = link("/api/accounts/token/refresh/", "POST")
    if path in {"/api/accounts/token/", "/api/accounts/token/refresh/"}:
        links["current-user"] = link("/api/accounts/me/")
    if path == "/api/accounts/me/":
        links["update-profile"] = link(path, "PATCH")
    if path == "/api/integrations/gmail/status/" and role == "HR_MANAGER":
        links["connect"] = link("/api/integrations/gmail/connect/")
        links["sync"] = link("/api/integrations/gmail/sync/", "POST")
    return links


def resource_collection(path):
    if path.startswith("/api/leave/requests/") and path.endswith("/approvals/"):
        return path, ("LeaveApproval", RESOURCE_PATHS["LeaveApproval"])
    candidate_prefix = "/api/recruitment/candidates/"
    if path.startswith(candidate_prefix):
        parts = path[len(candidate_prefix):].strip("/").split("/")
        if len(parts) == 2 and parts[1] == "notes":
            return f"{candidate_prefix}{parts[0]}/notes/", ("CandidateNote", RESOURCE_PATHS["CandidateNote"], parts[0])
        if len(parts) == 3 and parts[1] == "notes":
            return f"{candidate_prefix}{parts[0]}/notes/", ("CandidateNote", RESOURCE_PATHS["CandidateNote"], parts[0])
    offboarding_prefix = "/api/offboarding/processes/"
    if path.startswith(offboarding_prefix) and path.endswith("/tasks/"):
        return path, ("OffboardingTask", RESOURCE_COLLECTIONS["/api/offboarding/tasks/"][1])
    for collection, resource in RESOURCE_COLLECTIONS.items():
        if path == collection:
            return collection, resource
        if not path.startswith(collection):
            continue
        remainder = path[len(collection):].strip("/").split("/")
        if remainder and all(part in {"status", "approve", "reject", "cancel", "archive", "restore", "complete", "activate", "deactivate", "notes", "approvals", "tasks"} for part in remainder[1:]):
            return collection, resource
    return None, None


def add_item_links(item, request, collection, resource):
    if not isinstance(item, dict) or not item.get("id"):
        return item
    if resource[0] == "CandidateNote":
        candidate_id = resource[2] or item.get("candidate")
        href = resource[1].format(id=item["id"], candidate_id=candidate_id)
    else:
        href = resource[1].format(id=item["id"])
    links = dict(item.get("_links", {}))
    links.setdefault("self", link(href))
    links.setdefault("collection", link(collection))
    model = resource[0]
    role = getattr(getattr(request, "user", None), "role", "")
    if model in {"JobPosition", "Candidate", "LeaveType", "LeaveBalance", "Employee"} and role == "HR_MANAGER":
        links.setdefault("edit", link(href, "PATCH"))
    if model == "Employee" and role == "HR_MANAGER":
        links["change-status"] = link(href + "status/", "POST")
    if model == "Candidate":
        links["notes"] = link(href + "notes/")
        if role == "HR_MANAGER":
            links["edit"] = link(href, "PATCH")
        note_resource = ("CandidateNote", RESOURCE_PATHS["CandidateNote"], str(item["id"]))
        app_resource = RESOURCE_COLLECTIONS["/api/recruitment/applications/"]
        if isinstance(item.get("applications"), list):
            item["applications"] = [add_item_links(row, request, "/api/recruitment/applications/", app_resource) for row in item["applications"]]
        if isinstance(item.get("notes"), list):
            item["notes"] = [add_item_links(row, request, href + "notes/", note_resource) for row in item["notes"]]
        email_resource = RESOURCE_COLLECTIONS["/api/recruitment/emails/"]
        if isinstance(item.get("emails"), list):
            item["emails"] = [add_item_links(row, request, "/api/recruitment/emails/", email_resource) for row in item["emails"]]
    if model == "CandidateNote" and item.get("candidate"):
        links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=item["candidate"]))
    if model == "Application":
        if item.get("candidate"):
            links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=item["candidate"]))
        if item.get("position"):
            links["position"] = link(RESOURCE_PATHS["JobPosition"].format(id=item["position"]))
        if item.get("status") not in {"HIRED", "REJECTED"}:
            links["change-status"] = link(href + "status/", "POST")
        email_resource = RESOURCE_COLLECTIONS["/api/recruitment/emails/"]
        if isinstance(item.get("emails"), list):
            item["emails"] = [add_item_links(row, request, "/api/recruitment/emails/", email_resource) for row in item["emails"]]
    if model == "RecruitmentEmail":
        if item.get("candidate"):
            links["candidate"] = link(RESOURCE_PATHS["Candidate"].format(id=item["candidate"]))
        if item.get("application"):
            links["application"] = link(RESOURCE_PATHS["Application"].format(id=item["application"]))
        if item.get("workflow_type") == "LEAVE_REQUEST" and item.get("workflow_record_id"):
            links["leave-request"] = link(RESOURCE_PATHS["LeaveRequest"].format(id=item["workflow_record_id"]))
        if item.get("workflow_type") == "OFFBOARDING" and item.get("workflow_record_id"):
            links["offboarding-process"] = link(RESOURCE_PATHS["OffboardingProcess"].format(id=item["workflow_record_id"]))
    if model == "LeaveRequest":
        if item.get("leave_type"):
            links["leave-type"] = link(RESOURCE_PATHS["LeaveType"].format(id=item["leave_type"]))
        if item.get("employee_id"):
            links["employee"] = link(RESOURCE_PATHS["Employee"].format(id=item["employee_id"]))
        state = item.get("status")
        if state == "PENDING":
            if can_review_leave(request.user, role, item.get("employee_id")):
                links["approve"] = link(href + "approve/", "POST")
                links["reject"] = link(href + "reject/", "POST")
            if item.get("employee_id") == linked_employee_id(request.user):
                links["cancel"] = link(href + "cancel/", "POST")
        elif state == "APPROVED" and role == "HR_MANAGER":
            links["cancel"] = link(href + "cancel/", "POST")
        if role == "HR_MANAGER" and state in {"APPROVED", "REJECTED", "CANCELLED"}:
            if item.get("is_archived"):
                links["restore"] = link(href + "restore/", "POST")
            else:
                links["archive"] = link(href + "archive/", "POST")
        links["approval-history"] = link(href + "approvals/")
    if model == "OffboardingProcess" and item.get("status") == "IN_PROGRESS":
        links["complete"] = link(href + "complete/", "POST")
        links["cancel"] = link(href + "cancel/", "POST")
        links["tasks"] = link(href + "tasks/")
    if model == "OffboardingProcess" and isinstance(item.get("tasks"), list):
        task_resource = RESOURCE_COLLECTIONS["/api/offboarding/tasks/"]
        item["tasks"] = [add_item_links(row, request, "/api/offboarding/tasks/", task_resource) for row in item["tasks"]]
    if model == "OffboardingTask":
        if item.get("process"):
            links["process"] = link(RESOURCE_PATHS["OffboardingProcess"].format(id=item["process"]))
        if item.get("status") == "PENDING":
            links["complete"] = link(href + "complete/", "POST")
    if model == "LeaveApproval":
        links["leave-request"] = link(RESOURCE_PATHS["LeaveRequest"].format(id=item.get("leave_request")))
    if model == "LeaveBalance":
        if item.get("employee"):
            links["employee"] = link(RESOURCE_PATHS["Employee"].format(id=item["employee"]))
        if item.get("leave_type"):
            links["leave-type"] = link(RESOURCE_PATHS["LeaveType"].format(id=item["leave_type"]))
    if model == "User":
        links["self-profile"] = link("/api/accounts/me/")
        if role == "HR_MANAGER":
            links["edit"] = link(href, "PATCH")
            action = "deactivate" if item.get("is_active") else "activate"
            links[action] = link(href + action + "/", "POST")
    item["_links"] = links
    return item


class HypermediaMiddleware:
    """Add API-level navigation and normalize uncaught/non-DRF API errors."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            response = self.get_response(request)
        except Exception:
            if not request.path.startswith("/api/"):
                raise
            logging.getLogger("django.request").exception("Unhandled API exception")
            response = problem_response(request, 500, "An unexpected server error occurred.")
        return self.process_response(request, response)

    def process_response(self, request, response):
        if not request.path.startswith("/api/"):
            return response
        if response.status_code >= 400:
            if response.get("Content-Type", "").startswith("application/problem+json"):
                return response
            detail = f"The server returned HTTP {response.status_code}."
            try:
                content = getattr(response, "data", None)
                if content is None and getattr(response, "content", b""):
                    content = json.loads(response.content.decode("utf-8"))
                if isinstance(content, dict):
                    detail = content.get("detail") or content.get("error") or detail
            except (ValueError, UnicodeDecodeError):
                pass
            return problem_response(request, response.status_code, detail)

        if response.get("Content-Type", "").startswith("application/problem+json"):
            return response
        data = getattr(response, "data", None)
        if isinstance(data, list):
            collection, resource = resource_collection(request.path)
            if collection:
                data = [add_item_links(item, request, collection, resource) for item in data]
            data = {"items": data, "_links": request_links(request)}
            response.data = data
        elif isinstance(data, dict):
            data.setdefault("_links", request_links(request))
            if isinstance(data.get("results"), list):
                collection, resource = resource_collection(request.path)
                if collection:
                    data["results"] = [add_item_links(item, request, collection, resource) for item in data["results"]]
                query = request.GET.copy()
                if data.get("next"):
                    query["page"] = int(parse_qs(urlparse(data["next"]).query).get("page", [1])[0])
                    data["_links"]["next"] = link(request.path + "?" + urlencode(query))
                if data.get("previous"):
                    query["page"] = max(1, int(parse_qs(urlparse(data["previous"]).query).get("page", [1])[0]))
                    data["_links"]["previous"] = link(request.path + "?" + urlencode(query))
            else:
                collection, resource = resource_collection(request.path)
                if collection and request.path != collection:
                    add_item_links(data, request, collection, resource)
            response.data = data
        return response

    def process_exception(self, request, exception):
        if request.path.startswith("/api/"):
            return problem_response(request, 500, "An unexpected server error occurred.")
        return None


def problem_response(request, status_code, detail, errors=None):
    titles = {
        400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found",
        405: "Method Not Allowed", 406: "Not Acceptable", 409: "Conflict",
        415: "Unsupported Media Type", 422: "Unprocessable Content", 429: "Too Many Requests",
    }
    title = titles.get(status_code, "Internal Server Error" if status_code >= 500 else "Request Failed")
    data = {
        "type": "https://hr-management.local/problems/" + ("validation-error" if errors else f"http-{status_code}"),
        "title": "Validation failed" if errors else title,
        "status": status_code,
        "detail": str(detail),
        "instance": request.path,
    }
    if errors:
        data["errors"] = errors
    return JsonResponse(data, status=status_code, content_type="application/problem+json")


def flatten_validation_errors(detail, pointer="#"):
    errors = []
    if isinstance(detail, dict):
        for key, value in detail.items():
            token = str(key).replace("~", "~0").replace("/", "~1")
            child = pointer if key == "non_field_errors" else f"{pointer}/{token}"
            errors.extend(flatten_validation_errors(value, child))
    elif isinstance(detail, (list, tuple)):
        if all(not isinstance(item, (dict, list, tuple)) for item in detail):
            for item in detail:
                errors.append({"detail": str(item), "pointer": pointer})
        else:
            for index, value in enumerate(detail):
                errors.extend(flatten_validation_errors(value, f"{pointer}/{index}"))
    else:
        errors.append({"detail": str(detail), "pointer": pointer})
    return errors
