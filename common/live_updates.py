import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from redis.exceptions import RedisError


MODEL_SECTIONS = {}
logger = logging.getLogger(__name__)


def publish(section, action, instance=None):
    payload = {
        "type": "live.update",
        "section": section,
        "action": action,
        "object_id": str(getattr(instance, "pk", "")) if instance else None,
    }

    def send():
        channel_layer = get_channel_layer()
        if channel_layer:
            try:
                async_to_sync(channel_layer.group_send)("hr-live-updates", payload)
            except RedisError:
                logger.exception(
                    "Could not publish %s live update for %s.",
                    action,
                    section,
                )

    transaction.on_commit(send)


def register():
    from accounts.models import User
    from employees.models import Employee
    from leave_management.models import (
        LeaveApproval,
        LeaveApprovalSettings,
        LeaveBalance,
        LeaveRequest,
        LeaveType,
    )
    from offboarding.models import OffboardingProcess, OffboardingTask
    from recruitment.models import (
        Application,
        Candidate,
        JobPosition,
        RecruitmentEmail,
    )

    model_sections = {
        User: "accounts",
        Employee: "employees",
        JobPosition: "recruitment",
        Candidate: "recruitment",
        Application: "recruitment",
        RecruitmentEmail: "inbox",
        LeaveType: "leave",
        LeaveRequest: "leave",
        LeaveBalance: "leave",
        LeaveApprovalSettings: "settings",
        LeaveApproval: "leave",
        OffboardingProcess: "offboarding",
        OffboardingTask: "offboarding",
    }

    for model, section in model_sections.items():
        if model in MODEL_SECTIONS:
            continue
        MODEL_SECTIONS[model] = section

        def on_save(sender, instance, created, **kwargs):
            publish(MODEL_SECTIONS[sender], "created" if created else "updated", instance)

        def on_delete(sender, instance, **kwargs):
            publish(MODEL_SECTIONS[sender], "deleted", instance)

        post_save.connect(on_save, sender=model, weak=False, dispatch_uid=f"live-save-{model._meta.label}")
        post_delete.connect(on_delete, sender=model, weak=False, dispatch_uid=f"live-delete-{model._meta.label}")
