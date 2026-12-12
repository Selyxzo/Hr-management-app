from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from employees.models import Employee
from leave_management.models import LeaveRequest, LeaveType
from offboarding.models import OffboardingProcess
from recruitment.models import JobPosition, RecruitmentEmail
from ai_processing.tasks import process_recruitment_email


class HRInboxProcessingTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            first_name="Taylor", last_name="Worker", email="taylor@example.com",
            department="Operations", position="Coordinator",
        )
        self.email = RecruitmentEmail.objects.create(
            gmail_message_id="gmail-1", gmail_thread_id="thread-1",
            sender=self.employee.email, recipient="hr@example.com", body="Request",
        )

    def process_as(self, response):
        with patch("ai_processing.tasks.AIService") as ai:
            ai.return_value.analyze_hr_email.return_value = response
            return process_recruitment_email.run(str(self.email.pk))

    def test_leave_email_creates_pending_request_for_sender_employee(self):
        leave_type = LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        start = timezone.localdate() + timedelta(days=14)
        end = start + timedelta(days=2)
        result = self.process_as({
            "classification": "LEAVE_REQUEST", "confidence": 0.95,
            "employee_email": self.employee.email, "summary": "Leave request",
            "leave": {
                "leave_type": leave_type.name,
                "start_date": start.isoformat(), "end_date": end.isoformat(), "reason": "Personal",
            },
        })
        request = LeaveRequest.objects.get()
        self.email.refresh_from_db()
        self.assertEqual(result["status"], "processed")
        self.assertEqual(request.employee, self.employee)
        self.assertEqual(request.status, LeaveRequest.Status.PENDING)
        self.assertEqual(self.email.workflow_record_id, str(request.pk))

    def test_sender_mismatch_goes_to_review_without_creating_leave(self):
        LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        start = timezone.localdate() + timedelta(days=14)
        result = self.process_as({
            "classification": "LEAVE_REQUEST", "confidence": 0.99,
            "employee_email": "someone-else@example.com", "summary": "Leave request",
            "leave": {"leave_type": "Annual Leave", "start_date": start.isoformat(), "end_date": start.isoformat()},
        })
        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(LeaveRequest.objects.exists())
        self.assertEqual(self.email.processing_status, RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW)

    def test_offboarding_email_creates_checklist_but_does_not_inactivate_employee(self):
        notice = timezone.localdate()
        last_day = notice + timedelta(days=30)
        result = self.process_as({
            "classification": "OFFBOARDING", "confidence": 0.9,
            "employee_email": self.employee.email, "summary": "Resignation notice",
            "offboarding": {
                "notification_date": notice.isoformat(), "last_working_day": last_day.isoformat(),
                "reason": "Resignation",
            },
        })
        process = OffboardingProcess.objects.get()
        self.employee.refresh_from_db()
        self.email.refresh_from_db()
        self.assertEqual(result["status"], "processed")
        self.assertGreater(process.tasks.count(), 0)
        self.assertEqual(self.employee.status, Employee.Status.ACTIVE)
        self.assertEqual(self.email.workflow_record_id, str(process.pk))

    def test_recruitment_email_without_candidate_email_is_not_attributed_to_sender(self):
        position = JobPosition.objects.create(
            title="Engineer", department="Technology", description="Build software",
            status=JobPosition.Status.OPEN,
        )
        result = self.process_as({
            "classification": "APPLICATION", "confidence": 0.99, "summary": "CV",
            "candidate": {"first_name": "Candidate", "last_name": "One", "email": ""},
            "position_title": position.title,
        })
        self.assertEqual(result["status"], "needs_review")
        from recruitment.models import Candidate
        self.assertFalse(Candidate.objects.exists())
