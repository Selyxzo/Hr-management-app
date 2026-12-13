from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import Employee
from offboarding.models import OffboardingProcess, OffboardingTask
from offboarding.services import OffboardingService


class OffboardingServiceTests(TestCase):
    def setUp(self):
        self.actor = User.objects.create_user(email="hr@example.com", password="pass", role=User.Role.HR_MANAGER)
        self.employee = Employee.objects.create(
            first_name="Jamie", last_name="Employee", email="jamie@example.com",
            department="People", position="Specialist",
        )
        self.service = OffboardingService()
        self.client = APIClient()
        self.client.force_authenticate(self.actor)
        self.notice = date.today()
        self.last_day = self.notice + timedelta(days=30)

    def create_process(self):
        return self.service.create_process(self.employee, self.notice, self.last_day, created_by=self.actor)

    def test_create_generates_checklist_and_rejects_duplicate_active_process(self):
        process = self.create_process()
        self.assertEqual(process.status, OffboardingProcess.Status.IN_PROGRESS)
        self.assertGreater(process.tasks.count(), 0)
        with self.assertRaises(ValidationError):
            self.create_process()

    def test_employee_only_becomes_inactive_after_every_task_is_complete(self):
        process = self.create_process()
        with self.assertRaises(ValidationError):
            self.service.complete_process(process.pk)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.status, Employee.Status.ACTIVE)
        for task in process.tasks.all():
            self.service.complete_task(task.pk, self.actor)
        completed = self.service.complete_process(process.pk)
        self.employee.refresh_from_db()
        self.assertEqual(completed.status, OffboardingProcess.Status.COMPLETED)
        self.assertEqual(self.employee.status, Employee.Status.INACTIVE)
        self.assertEqual(self.employee.termination_date, self.last_day)
        self.assertEqual(process.tasks.filter(status=OffboardingTask.Status.PENDING).count(), 0)

    def test_notice_date_after_last_day_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.create_process(self.employee, self.last_day, self.notice)

    def test_process_can_only_be_edited_before_a_checklist_task_is_completed(self):
        process = self.create_process()
        updated_notice = self.notice + timedelta(days=1)
        updated = self.service.update_process(
            process.pk,
            {
                "notification_date": updated_notice,
                "reason": "Updated reason",
            },
        )
        self.assertEqual(updated.notification_date, updated_notice)
        self.assertEqual(updated.reason, "Updated reason")

        task = process.tasks.first()
        self.service.complete_task(task.pk, self.actor)
        with self.assertRaises(ValidationError):
            self.service.update_process(process.pk, {"reason": "Too late"})

    def test_api_exposes_safe_edit_and_search_actions(self):
        process = self.create_process()
        response = self.client.get(
            "/api/offboarding/processes/",
            {"search": "Jamie", "status": OffboardingProcess.Status.IN_PROGRESS},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertIn("edit", response.data["results"][0]["_links"])

        response = self.client.patch(
            f"/api/offboarding/processes/{process.pk}/",
            {"reason": "Updated by HR"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reason"], "Updated by HR")

        task = process.tasks.first()
        self.service.complete_task(task.pk, self.actor)
        response = self.client.get(f"/api/offboarding/processes/{process.pk}/")
        self.assertNotIn("edit", response.data["_links"])
        response = self.client.patch(
            f"/api/offboarding/processes/{process.pk}/",
            {"reason": "Too late"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_task_completion_api_returns_updated_task_and_process_checklist(self):
        process = self.create_process()
        task = process.tasks.first()

        response = self.client.post(
            f"/api/offboarding/tasks/{task.pk}/complete/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], OffboardingTask.Status.COMPLETED)
        self.assertEqual(str(response.data["process"]), str(process.pk))
        self.assertIn("reopen", response.data["_links"])
        reopened = self.client.post(
            response.data["_links"]["reopen"]["href"],
            {},
            format="json",
        )
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.data["status"], OffboardingTask.Status.PENDING)
        self.assertIsNone(reopened.data["completed_by"])
        self.assertIsNone(reopened.data["completed_at"])

        response = self.client.get(f"/api/offboarding/processes/{process.pk}/")
        self.assertEqual(response.status_code, 200)
        updated_task = next(item for item in response.data["tasks"] if item["id"] == str(task.pk))
        self.assertEqual(updated_task["status"], OffboardingTask.Status.PENDING)

    def test_completed_process_tasks_cannot_be_reopened(self):
        process = self.create_process()
        tasks = list(process.tasks.all())
        for task in tasks:
            self.service.complete_task(task.pk, self.actor)
        self.service.complete_process(process.pk)

        response = self.client.post(
            f"/api/offboarding/tasks/{tasks[0].pk}/reopen/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
