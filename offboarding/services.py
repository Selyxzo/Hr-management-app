from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from employees.models import Employee
from offboarding.models import OffboardingProcess, OffboardingTask


DEFAULT_TASKS = (
    ("Knowledge transfer", "Agree and document handover of current work."),
    ("Equipment return", "Collect company equipment and access cards."),
    ("Access removal", "Schedule removal of system and facility access."),
    ("Final payroll", "Coordinate final pay and benefits processing."),
    ("Exit interview", "Complete the exit interview if applicable."),
)


class OffboardingService:
    @transaction.atomic
    def create_process(self, employee, notification_date, last_working_day, reason="", created_by=None):
        employee = Employee.objects.select_for_update().get(pk=employee.pk)
        if employee.status != Employee.Status.ACTIVE:
            raise ValidationError({"employee": "Only active employees can be offboarded."})
        if notification_date > last_working_day:
            raise ValidationError({"last_working_day": "Last working day cannot be before the notice date."})
        active_process = OffboardingProcess.objects.filter(
            employee=employee, status=OffboardingProcess.Status.IN_PROGRESS
        ).first()
        if active_process:
            raise ValidationError({"employee": "An offboarding process is already in progress."})
        try:
            with transaction.atomic():
                process = OffboardingProcess.objects.create(
                    employee=employee,
                    notification_date=notification_date,
                    last_working_day=last_working_day,
                    reason=reason,
                    created_by=created_by,
                )
        except IntegrityError:
            raise ValidationError({"employee": "An offboarding process is already in progress."})
        OffboardingTask.objects.bulk_create([
            OffboardingTask(process=process, title=title, description=description)
            for title, description in DEFAULT_TASKS
        ])
        return process

    @transaction.atomic
    def update_process(self, process_id, data):
        process = OffboardingProcess.objects.select_for_update().get(pk=process_id)
        if process.status != OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError("Only in-progress offboarding can be edited.")
        if process.tasks.filter(status=OffboardingTask.Status.COMPLETED).exists():
            raise ValidationError(
                "Offboarding details cannot be edited after a checklist task is completed."
            )

        notification_date = data.get(
            "notification_date",
            process.notification_date,
        )
        last_working_day = data.get(
            "last_working_day",
            process.last_working_day,
        )
        if notification_date > last_working_day:
            raise ValidationError({
                "last_working_day": "Last working day cannot be before the notice date."
            })
        process.notification_date = notification_date
        process.last_working_day = last_working_day
        if "reason" in data:
            process.reason = data["reason"]
        process.save(
            update_fields=[
                "notification_date",
                "last_working_day",
                "reason",
                "updated_at",
            ]
        )
        return process

    @transaction.atomic
    def complete_task(self, task_id, actor):
        task = OffboardingTask.objects.select_for_update().select_related("process").get(pk=task_id)
        if task.process.status != OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError("Tasks can only be changed while offboarding is in progress.")
        if task.status == OffboardingTask.Status.COMPLETED:
            return task
        task.status = OffboardingTask.Status.COMPLETED
        task.completed_by = actor
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "completed_by", "completed_at"])
        return task

    @transaction.atomic
    def reopen_task(self, task_id):
        task = OffboardingTask.objects.select_for_update().select_related("process").get(pk=task_id)
        if task.process.status != OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError("Tasks can only be changed while offboarding is in progress.")
        if task.status == OffboardingTask.Status.PENDING:
            return task
        task.status = OffboardingTask.Status.PENDING
        task.completed_by = None
        task.completed_at = None
        task.save(update_fields=["status", "completed_by", "completed_at"])
        return task

    @transaction.atomic
    def complete_process(self, process_id):
        process = OffboardingProcess.objects.select_for_update().select_related("employee").get(pk=process_id)
        if process.status == OffboardingProcess.Status.COMPLETED:
            return process
        if process.status != OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError("Only an in-progress process can be completed.")
        if process.tasks.filter(status=OffboardingTask.Status.PENDING).exists():
            raise ValidationError({"tasks": "Complete every checklist task first."})
        employee = Employee.objects.select_for_update().get(pk=process.employee_id)
        employee.status = Employee.Status.INACTIVE
        employee.termination_date = process.last_working_day
        employee.save(update_fields=["status", "termination_date", "updated_at"])
        process.status = OffboardingProcess.Status.COMPLETED
        process.completed_at = timezone.now()
        process.save(update_fields=["status", "completed_at", "updated_at"])
        return process

    @transaction.atomic
    def cancel_process(self, process_id):
        process = OffboardingProcess.objects.select_for_update().get(pk=process_id)
        if process.status != OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError("Only an in-progress process can be cancelled.")
        process.status = OffboardingProcess.Status.CANCELLED
        process.save(update_fields=["status", "updated_at"])
        return process
