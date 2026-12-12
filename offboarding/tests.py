from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase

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
