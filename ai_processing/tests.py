from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.test import TestCase
from django.utils import timezone

from employees.models import Employee
from leave_management.models import (
    LeaveApproval,
    LeaveApprovalSettings,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)
from offboarding.models import OffboardingProcess
from recruitment.models import Application, Candidate, JobPosition, RecruitmentEmail
from ai_processing.tasks import process_recruitment_email


class HRInboxProcessingTests(TestCase):
    def setUp(self):
        LeaveType.objects.filter(name="Annual Leave").delete()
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

    def mark_as_profile_assisted(self, classification):
        self.email.source_provider = "MANUAL"
        self.email.sender = "hr@example.com"
        self.email.body = (
            f"Employee: {self.employee.first_name} {self.employee.last_name}\n"
            f"Employee email: {self.employee.email}\n\n"
            "HR-provided request: Please process this request."
        )
        self.email.raw_metadata = {
            "force_hr_review": True,
            "classification_hint": classification,
            "employee_id": self.employee.pk,
        }
        self.email.save(update_fields=[
            "source_provider",
            "sender",
            "body",
            "raw_metadata",
        ])

    def test_ai_leave_type_reference_data_excludes_uuid_ids(self):
        LeaveType.objects.create(name="Annual Leave")

        with patch("ai_processing.tasks.AIService") as ai:
            ai.return_value.analyze_hr_email.return_value = {
                "classification": "OTHER",
                "confidence": 0.9,
                "summary": "General message",
            }
            result = process_recruitment_email.run(str(self.email.pk))

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(
            ai.return_value.analyze_hr_email.call_args.kwargs["leave_types"],
            [{"name": "Annual Leave"}],
        )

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

    def test_profile_assisted_ai_request_waits_for_hr_review(self):
        self.mark_as_profile_assisted("OFFBOARDING")
        notice = timezone.localdate()

        result = self.process_as({
            "classification": "OFFBOARDING",
            "confidence": 0.99,
            "employee_email": self.employee.email,
            "summary": "Offboarding request",
            "offboarding": {
                "notification_date": notice.isoformat(),
                "last_working_day": (notice + timedelta(days=30)).isoformat(),
                "reason": "Resignation",
            },
        })

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(
            self.email.processing_status,
            RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW,
        )
        self.assertIn("requires HR confirmation", self.email.ai_review_note)
        self.assertEqual(self.email.classification, RecruitmentEmail.Classification.OFFBOARDING)
        self.assertFalse(LeaveRequest.objects.exists())
        self.assertFalse(OffboardingProcess.objects.exists())

    def test_profile_assisted_leave_uses_automatic_policy(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(
            name="Annual Leave",
            deducts_from_balance=False,
        )
        self.mark_as_profile_assisted("LEAVE_REQUEST")
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)

        result = self.process_as({
            "classification": "OTHER",
            "confidence": 0.99,
            "summary": "Leave request",
            "leave": {
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": start.isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        leave_request = LeaveRequest.objects.get()
        self.assertEqual(result["status"], "processed")
        self.assertEqual(self.email.processing_status, RecruitmentEmail.ProcessingStatus.PROCESSED)
        self.assertEqual(self.email.classification, RecruitmentEmail.Classification.LEAVE_REQUEST)
        self.assertEqual(leave_request.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(self.email.workflow_record_id, str(leave_request.pk))

    def test_profile_assisted_automatic_leave_below_confidence_threshold_needs_review(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(
            name="Annual Leave",
            deducts_from_balance=False,
        )
        self.mark_as_profile_assisted("LEAVE_REQUEST")
        start = timezone.localdate() + timedelta(days=14)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.2,
            "summary": "Leave request",
            "leave": {
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": start.isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(
            self.email.processing_status,
            RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW,
        )
        self.assertIn("confidence", self.email.ai_review_note)
        self.assertFalse(LeaveRequest.objects.exists())

    def test_profile_assisted_leave_uses_hybrid_policy(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.HYBRID
        policy.hybrid_max_days = 1
        policy.save()
        leave_type = LeaveType.objects.create(
            name="Annual Leave",
            deducts_from_balance=False,
        )
        self.mark_as_profile_assisted("LEAVE_REQUEST")
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        end = start + timedelta(days=1)
        if end.weekday() >= 5:
            end += timedelta(days=2)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.99,
            "summary": "Leave request",
            "leave": {
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        leave_request = LeaveRequest.objects.get()
        self.assertEqual(result["status"], "processed")
        self.assertEqual(self.email.processing_status, RecruitmentEmail.ProcessingStatus.PROCESSED)
        self.assertEqual(leave_request.status, LeaveRequest.Status.PENDING)
        self.assertGreater(leave_request.total_days, policy.hybrid_max_days)

    def test_profile_assisted_offboarding_uses_automatic_policy(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.offboarding_mode = LeaveApprovalSettings.ProcessingMode.AUTOMATIC
        policy.save()
        self.mark_as_profile_assisted("OFFBOARDING")
        notice = timezone.localdate()

        result = self.process_as({
            "classification": "OTHER",
            "confidence": 0.99,
            "employee_email": self.employee.email,
            "summary": "Offboarding request",
            "offboarding": {
                "notification_date": notice.isoformat(),
                "last_working_day": (notice + timedelta(days=30)).isoformat(),
                "reason": "Resignation",
            },
        })

        self.email.refresh_from_db()
        process = OffboardingProcess.objects.get()
        self.assertEqual(result["status"], "processed")
        self.assertEqual(self.email.processing_status, RecruitmentEmail.ProcessingStatus.PROCESSED)
        self.assertEqual(self.email.classification, RecruitmentEmail.Classification.OFFBOARDING)
        self.assertEqual(process.employee, self.employee)
        self.assertEqual(self.email.workflow_record_id, str(process.pk))

    def test_profile_assisted_leave_prefills_inferred_year_type_and_employee(self):
        leave_type = LeaveType.objects.create(name="Annual Leave")
        today = timezone.localdate()
        self.email.raw_metadata = {
            "force_hr_review": True,
            "classification_hint": "LEAVE_REQUEST",
            "employee_id": self.employee.pk,
        }
        self.email.save(update_fields=["raw_metadata"])

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.99,
            "summary": "Leave request",
            "review_note": "The year and leave type were not stated.",
            "leave": {
                "leave_type": "",
                "start_date": today.strftime("%d %B"),
                "end_date": (today + timedelta(days=1)).strftime("%d %B"),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        suggestions = self.email.raw_metadata["ai_suggestions"]
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(suggestions["employee_id"], self.employee.pk)
        self.assertEqual(suggestions["leave"]["leave_type_id"], str(leave_type.pk))
        self.assertEqual(suggestions["leave"]["start_date"], today.isoformat())
        self.assertEqual(
            suggestions["leave"]["end_date"],
            (today + timedelta(days=1)).isoformat(),
        )
        self.assertIn("only active type", self.email.ai_review_note)
        self.assertIn("current year", self.email.ai_review_note)
        self.assertNotIn("AI note:", self.email.ai_review_note)
        self.assertFalse(LeaveRequest.objects.exists())

    def test_profile_assisted_leave_does_not_guess_between_active_types(self):
        LeaveType.objects.create(name="Annual Leave")
        LeaveType.objects.create(name="Sick Leave")
        today = timezone.localdate()
        self.email.raw_metadata = {
            "force_hr_review": True,
            "classification_hint": "LEAVE_REQUEST",
            "employee_id": self.employee.pk,
        }
        self.email.save(update_fields=["raw_metadata"])

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.99,
            "summary": "Leave request",
            "leave": {
                "leave_type": "",
                "start_date": today.isoformat(),
                "end_date": today.isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(
            self.email.raw_metadata["ai_suggestions"]["leave"]["leave_type_id"],
            "",
        )
        self.assertIn("multiple types are active", self.email.ai_review_note)
        self.assertFalse(LeaveRequest.objects.exists())

    def test_leave_infers_current_year_and_only_active_type(self):
        leave_type = LeaveType.objects.create(
            name="Annual Leave",
            deducts_from_balance=False,
        )
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        self.email.body = "Taylor Worker requests leave."
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.save(update_fields=["body", "source_provider", "sender"])

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "summary": "Leave request",
            "leave": {
                "leave_type": "",
                "start_date": start.strftime("%d %B"),
                "end_date": start.strftime("%d %B"),
                "reason": "Personal",
            },
        })

        self.assertEqual(result["status"], "processed")
        request = LeaveRequest.objects.get()
        self.assertEqual(request.leave_type, leave_type)
        self.assertEqual(request.start_date, start)
        self.assertEqual(request.end_date, start)

    def test_automatic_leave_policy_approves_request_from_matched_employee(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "employee_email": self.employee.email,
            "summary": "Leave request",
            "leave": {
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": start.isoformat(),
                "reason": "Personal",
            },
        })

        self.assertEqual(result["status"], "processed")
        request = LeaveRequest.objects.get()
        self.assertEqual(request.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(request.approvals.get().source, LeaveApproval.Source.SYSTEM)

    def test_manual_leave_detects_employee_from_database_email_in_text(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = f"Please submit annual leave for {self.employee.email}."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "employee_email": "",
            "summary": "Leave request",
            "leave": {
                "employee_name": "",
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": start.isoformat(),
                "reason": "Personal",
            },
        })

        self.assertEqual(result["status"], "processed")
        self.assertEqual(
            LeaveRequest.objects.get().status,
            LeaveRequest.Status.APPROVED,
        )

    def test_manual_leave_detects_employee_from_database_name_in_text(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = "Taylor Worker requests annual leave."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "employee_email": "",
            "summary": "Leave request",
            "leave": {
                "employee_name": "",
                "leave_type": leave_type.name,
                "start_date": start.isoformat(),
                "end_date": start.isoformat(),
                "reason": "Personal",
            },
        })

        self.assertEqual(result["status"], "processed")
        self.assertEqual(LeaveRequest.objects.get().employee, self.employee)

    def test_manual_annual_leave_auto_approves_and_deducts_balance(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        leave_type = LeaveType.objects.create(name="Annual Leave")
        balance = LeaveBalance.objects.create(
            employee=self.employee,
            leave_type=leave_type,
            year=timezone.localdate().year,
            allocated_days=20,
        )
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = "Taylor Worker requests annual leave."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        end = start + timedelta(days=3)
        while end.weekday() >= 5:
            end -= timedelta(days=1)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "summary": "Leave request",
            "leave": {
                "employee_name": "",
                "leave_type": "Annual Leave",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "reason": "Personal",
            },
        })

        balance.refresh_from_db()
        request = LeaveRequest.objects.get()
        self.assertEqual(result["status"], "processed")
        self.assertEqual(request.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(balance.available_days, 16)

    def test_review_note_explains_when_leave_type_is_not_configured(self):
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = "Taylor Worker requests annual leave."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "summary": "Leave request",
            "review_note": "The employee and requested dates are clear.",
            "leave": {
                "employee_name": "",
                "leave_type": "Annual Leave",
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=2)).isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertIn(
            "No active leave type matches 'Annual Leave'.",
            self.email.ai_review_note,
        )
        self.assertIn(
            "AI note: The employee and requested dates are clear.",
            self.email.ai_review_note,
        )
        self.assertFalse(LeaveRequest.objects.exists())

    def test_review_note_includes_leave_balance_validation_error(self):
        LeaveType.objects.create(name="Annual Leave")
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = "Taylor Worker requests annual leave."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)
        while start.weekday() >= 5:
            start += timedelta(days=1)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "summary": "Leave request",
            "review_note": "The employee and requested dates are clear.",
            "leave": {
                "employee_name": "",
                "leave_type": "Annual Leave",
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=4)).isoformat(),
                "reason": "Personal",
            },
        })

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertIn(
            f"Insufficient leave balance for {start.year}.",
            self.email.ai_review_note,
        )

    def test_manual_leave_email_requires_unique_name_match(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        LeaveType.objects.create(name="Annual Leave", deducts_from_balance=False)
        Employee.objects.create(
            first_name="Taylor",
            last_name="Worker",
            email="taylor2@example.com",
            department="Operations",
            position="Coordinator",
        )
        self.email.source_provider = "MANUAL"
        self.email.sender = "manual-upload@manual.invalid"
        self.email.body = "Taylor Worker requests annual leave."
        self.email.save(update_fields=["source_provider", "sender", "body"])
        start = timezone.localdate() + timedelta(days=14)

        result = self.process_as({
            "classification": "LEAVE_REQUEST",
            "confidence": 0.95,
            "employee_email": "",
            "summary": "Leave request",
            "leave": {
                "employee_name": "Taylor Worker",
                "leave_type": "Annual Leave",
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=2)).isoformat(),
                "reason": "Personal",
            },
        })

        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(LeaveRequest.objects.exists())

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
        policy = LeaveApprovalSettings.get_solo()
        policy.offboarding_mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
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

    def test_manual_recruitment_policy_sends_application_to_review(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.recruitment_mode = LeaveApprovalSettings.Mode.MANUAL
        policy.save()

        position = JobPosition.objects.create(
            title="Engineer",
            department="Technology",
            description="Build software",
            status=JobPosition.Status.OPEN,
        )
        result = self.process_as({
            "classification": "APPLICATION",
            "confidence": 0.99,
            "summary": "Application",
            "candidate": {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
            },
            "position_title": position.title,
            "match_score": 95,
        })

        self.assertEqual(result["status"], "needs_review")
        self.email.refresh_from_db()
        self.assertEqual(
            self.email.processing_status,
            RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW,
        )

    def test_application_accepts_structured_experience_and_education(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.recruitment_mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        position = JobPosition.objects.create(
            title="Frontend Developer",
            department="Engineering",
            description="Build frontend applications",
            status=JobPosition.Status.OPEN,
        )

        result = self.process_as({
            "classification": "APPLICATION",
            "confidence": 0.99,
            "summary": "Maria Rusu applies for Frontend Developer.",
            "candidate": {
                "first_name": "Maria",
                "last_name": "Rusu",
                "email": "maria.rusu@example.com",
                "phone": "+373 68 456 789",
                "location": "Chișinău, Moldova",
                "linkedin_url": "",
            },
            "position_title": position.title,
            "match_score": 90,
            "match_explanation": "Relevant frontend experience.",
            "skills": ["React", "TypeScript"],
            "experience": [{
                "company": "Digital Solutions SRL",
                "position": "Frontend Developer",
                "start_date": "2023",
                "end_date": "",
                "description": "Built React applications.",
            }],
            "education": [{
                "institution": "University",
                "degree": "Bachelor",
                "field_of_study": "Computer Science",
                "start_date": "2019",
                "end_date": "2023",
            }],
            "languages": [],
        })

        self.assertEqual(result["status"], "processed")
        candidate = Candidate.objects.get(email="maria.rusu@example.com")
        self.assertEqual(len(candidate.extracted_data["experience"]), 1)
        self.assertEqual(len(candidate.extracted_data["education"]), 1)
        self.assertTrue(Application.objects.filter(candidate=candidate, position=position).exists())

    def test_validation_review_persists_ai_classification_and_publishes_live_update(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.recruitment_mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.save()
        position = JobPosition.objects.create(
            title="Frontend Developer",
            department="Engineering",
            description="Build frontend applications",
            status=JobPosition.Status.OPEN,
        )
        response = {
            "classification": "APPLICATION",
            "confidence": 0.99,
            "summary": "Maria Rusu applies for Frontend Developer.",
            "review_note": "",
            "candidate": {
                "first_name": "Maria",
                "last_name": "Rusu",
                "email": "maria.rusu@example.com",
            },
            "position_title": position.title,
            "match_score": 90,
            "skills": [],
            "experience": ["invalid structured item"],
            "education": [],
            "languages": [],
        }
        channel_layer = SimpleNamespace(group_send=AsyncMock())
        with (
            patch("ai_processing.tasks.AIService") as ai,
            patch("common.live_updates.get_channel_layer", return_value=channel_layer),
            self.captureOnCommitCallbacks(execute=True),
        ):
            ai.return_value.analyze_hr_email.return_value = response
            result = process_recruitment_email.run(str(self.email.pk))

        self.email.refresh_from_db()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(self.email.classification, "APPLICATION")
        self.assertEqual(self.email.ai_summary, response["summary"])
        self.assertIn("structured entries", self.email.ai_review_note)
        self.assertTrue(
            any(
                call.args[1]["section"] == "inbox"
                for call in channel_layer.group_send.call_args_list
            )
        )

    def test_hr_sender_email_auto_offboards_employee_found_in_database(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.offboarding_mode = LeaveApprovalSettings.Mode.AUTOMATIC
        policy.offboarding_auto_min_confidence = 0.85
        policy.save()

        self.email.sender = "hr-team@example.com"
        self.email.body = (
            "Please initiate offboarding for Taylor Worker. "
            "The final working day is in 30 days."
        )
        self.email.save(update_fields=["sender", "body"])

        notice = timezone.localdate()
        result = self.process_as({
            "classification": "OFFBOARDING",
            "confidence": 0.95,
            "employee_email": "",
            "summary": "Resignation",
            "offboarding": {
                "employee_name": "",
                "employee_email": "",
                "notification_date": notice.isoformat(),
                "last_working_day": (notice + timedelta(days=30)).isoformat(),
                "reason": "Resignation",
            },
        })

        self.assertEqual(result["status"], "processed")
        process = OffboardingProcess.objects.get(employee=self.employee)
        self.email.refresh_from_db()
        self.assertEqual(self.email.workflow_record_id, str(process.pk))

    def test_manual_offboarding_policy_sends_resignation_to_review(self):
        policy = LeaveApprovalSettings.get_solo()
        policy.offboarding_mode = LeaveApprovalSettings.Mode.MANUAL
        policy.save()

        notice = timezone.localdate()
        result = self.process_as({
            "classification": "OFFBOARDING",
            "confidence": 0.99,
            "employee_email": self.employee.email,
            "summary": "Resignation",
            "offboarding": {
                "notification_date": notice.isoformat(),
                "last_working_day": (notice + timedelta(days=30)).isoformat(),
                "reason": "Resignation",
            },
        })

        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(OffboardingProcess.objects.exists())
