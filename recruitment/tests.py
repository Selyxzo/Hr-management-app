from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import Employee
from leave_management.models import LeaveBalance
from recruitment.models import Application, Candidate, JobPosition
from recruitment.services.recruitment_service import RecruitmentService


class HiredApplicationTests(TestCase):
    def setUp(self):
        self.hr = User.objects.create_user(
            email="hr@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.candidate = Candidate.objects.create(
            first_name="Ada",
            last_name="Lovelace",
            email="ada@example.com",
            source=Candidate.Source.MANUAL,
        )
        self.application = Application.objects.create(
            candidate=self.candidate,
        )
        self.service = RecruitmentService()

    def test_hr_can_create_application_from_existing_candidate(self):
        position = JobPosition.objects.create(
            title="Engineer",
            department="Technology",
            description="Build software",
            status=JobPosition.Status.OPEN,
        )
        client = APIClient()
        client.force_authenticate(self.hr)

        response = client.post(
            "/api/recruitment/applications/",
            {
                "candidate_id": str(self.candidate.pk),
                "position_id": position.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["candidate"], self.candidate.pk)
        self.assertEqual(response.data["position"], position.pk)

    def test_position_search_and_candidate_source_filters(self):
        candidate = Candidate.objects.create(
            first_name="Grace",
            last_name="Hopper",
            email="grace@example.com",
            source=Candidate.Source.REFERRAL,
        )
        JobPosition.objects.create(
            title="Platform Engineer",
            department="Technology",
            description="Build internal systems",
            status=JobPosition.Status.OPEN,
        )
        client = APIClient()
        client.force_authenticate(self.hr)

        candidate_response = client.get(
            "/api/recruitment/candidates/",
            {"source": Candidate.Source.REFERRAL},
        )
        position_response = client.get(
            "/api/recruitment/positions/",
            {"search": "platform", "status": JobPosition.Status.OPEN},
        )

        self.assertEqual(
            [row["id"] for row in candidate_response.data["results"]],
            [str(candidate.pk)],
        )
        self.assertEqual(position_response.data["count"], 1)

    def test_hr_approval_creates_employee_and_new_position(self):
        application = self.service.change_application_status(
            self.application.pk,
            Application.Status.HIRED,
            self.hr,
            "Approved by HR",
            hire_data={
                "position_title": "Senior Engineer",
                "department": "Technology",
                "employment_type": Employee.EmploymentType.FULL_TIME,
            },
        )

        employee = Employee.objects.get(email="ada@example.com")
        position = JobPosition.objects.get(title="Senior Engineer")
        self.assertEqual(employee.department, "Technology")
        self.assertEqual(employee.position, "Senior Engineer")
        self.assertEqual(application.hired_employee, employee)
        self.assertEqual(application.position, position)
        self.assertEqual(position.status, JobPosition.Status.CLOSED)
        self.assertTrue(
            LeaveBalance.objects.filter(
                employee=employee,
                leave_type__name__iexact="Annual Leave",
                year=timezone.localdate().year,
            ).exists()
        )

    def test_hiring_hides_candidate_and_all_applications_but_preserves_history(self):
        other_candidate = Candidate.objects.create(
            first_name="Grace",
            last_name="Hopper",
            email="grace@example.com",
            source=Candidate.Source.MANUAL,
        )
        other_application = Application.objects.create(candidate=other_candidate)
        other_application_for_hired_candidate = Application.objects.create(
            candidate=self.candidate,
        )

        hired = self.service.change_application_status(
            self.application.pk,
            Application.Status.HIRED,
            self.hr,
            hire_data={
                "position_title": "Engineer",
                "department": "Technology",
                "employment_type": Employee.EmploymentType.FULL_TIME,
            },
        )

        client = APIClient()
        client.force_authenticate(self.hr)
        application_response = client.get("/api/recruitment/applications/")
        candidate_response = client.get("/api/recruitment/candidates/")
        visible_application_ids = {
            item["id"] for item in application_response.data["results"]
        }
        visible_candidate_ids = {
            item["id"] for item in candidate_response.data["results"]
        }

        self.assertNotIn(str(hired.pk), visible_application_ids)
        self.assertNotIn(str(other_application_for_hired_candidate.pk), visible_application_ids)
        self.assertIn(str(other_application.pk), visible_application_ids)
        self.assertNotIn(str(self.candidate.pk), visible_candidate_ids)
        self.assertIn(str(other_candidate.pk), visible_candidate_ids)
        self.assertTrue(Application.objects.filter(pk=hired.pk).exists())
        self.assertTrue(Application.objects.filter(pk=other_application_for_hired_candidate.pk).exists())
        self.assertTrue(Candidate.objects.filter(pk=self.candidate.pk).exists())

    def test_hr_approval_reuses_existing_employee_by_email(self):
        existing = Employee.objects.create(
            first_name="Ada",
            last_name="Lovelace",
            email="ada@example.com",
            department="Old Department",
            position="Old Position",
        )

        application = self.service.change_application_status(
            self.application.pk,
            Application.Status.HIRED,
            self.hr,
            hire_data={
                "position_title": "Data Analyst",
                "department": "Analytics",
                "employment_type": Employee.EmploymentType.PART_TIME,
            },
        )

        existing.refresh_from_db()
        self.assertEqual(existing.department, "Analytics")
        self.assertEqual(existing.position, "Data Analyst")
        self.assertEqual(application.hired_employee, existing)
        self.assertEqual(Employee.objects.filter(email="ada@example.com").count(), 1)
        self.assertTrue(
            LeaveBalance.objects.filter(
                employee=existing,
                leave_type__name__iexact="Annual Leave",
                year=timezone.localdate().year,
            ).exists()
        )

    def test_non_hired_application_can_be_deleted_through_api(self):
        client = APIClient()
        client.force_authenticate(self.hr)
        response = client.delete(
            f"/api/recruitment/applications/{self.application.pk}/",
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Application.objects.filter(pk=self.application.pk).exists())
        self.assertTrue(Candidate.objects.filter(pk=self.candidate.pk).exists())

    def test_hired_application_cannot_be_deleted_through_api(self):
        client = APIClient()
        client.force_authenticate(self.hr)
        hired = self.service.change_application_status(
            self.application.pk,
            Application.Status.HIRED,
            self.hr,
            hire_data={
                "position_title": "Engineer",
                "department": "Technology",
                "employment_type": Employee.EmploymentType.FULL_TIME,
            },
        )
        response = client.delete(
            f"/api/recruitment/applications/{hired.pk}/",
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Application.objects.filter(pk=hired.pk).exists())

    def test_candidate_delete_removes_non_hired_applications(self):
        client = APIClient()
        client.force_authenticate(self.hr)
        candidate_id = self.candidate.pk

        response = client.delete(
            f"/api/recruitment/candidates/{candidate_id}/",
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Candidate.objects.filter(pk=candidate_id).exists())
        self.assertFalse(Application.objects.filter(pk=self.application.pk).exists())

    def test_candidate_with_hired_application_cannot_be_deleted(self):
        client = APIClient()
        client.force_authenticate(self.hr)
        hired = self.service.change_application_status(
            self.application.pk,
            Application.Status.HIRED,
            self.hr,
            hire_data={
                "position_title": "Engineer",
                "department": "Technology",
                "employment_type": Employee.EmploymentType.FULL_TIME,
            },
        )
        self.assertIsNotNone(hired.hired_employee_id)

        response = client.delete(
            f"/api/recruitment/candidates/{self.candidate.pk}/",
        )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(Candidate.objects.filter(pk=self.candidate.pk).exists())


class ManualRecruitmentImportTests(TestCase):
    def setUp(self):
        self.hr = User.objects.create_user(
            email="hr-upload@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.hr)

    def test_manual_text_upload_creates_provider_agnostic_email(self):
        response = self.client.post(
            "/api/recruitment/emails/import/",
            {
                "subject": "Leave request",
                "sender": "employee@example.com",
                "recipient": "hr@example.com",
                "body": "I need leave from 2027-01-10 to 2027-01-12.",
                "classification_hint": "LEAVE_REQUEST",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        from recruitment.models import RecruitmentEmail
        email = RecruitmentEmail.objects.get(pk=response.data["email_id"])
        self.assertEqual(email.source_provider, "MANUAL")
        self.assertEqual(email.subject, "Leave request")
        self.assertEqual(email.body, "I need leave from 2027-01-10 to 2027-01-12.")

    def test_manual_text_upload_uses_valid_sender_default(self):
        response = self.client.post(
            "/api/recruitment/emails/import/",
            {"body": "Please review this request."},
            format="json",
        )

        self.assertEqual(response.status_code, 202, response.data)
        from recruitment.models import RecruitmentEmail
        email = RecruitmentEmail.objects.get(pk=response.data["email_id"])
        self.assertEqual(email.sender, "manual-upload@manual.invalid")

    def test_profile_assisted_request_is_marked_for_hr_review(self):
        employee = Employee.objects.create(
            first_name="Employee",
            last_name="Person",
            email="employee.person@example.com",
            department="Operations",
            position="Coordinator",
        )
        response = self.client.post(
            "/api/recruitment/emails/import/",
            {
                "subject": "HR-assisted leave request for Employee Person",
                "sender": self.hr.email,
                "recipient": self.hr.email,
                "body": "Employee Person requests leave.",
                "classification_hint": "LEAVE_REQUEST",
                "force_hr_review": True,
                "employee_id": employee.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 202, response.data)
        from recruitment.models import RecruitmentEmail
        email = RecruitmentEmail.objects.get(pk=response.data["email_id"])
        self.assertTrue(email.raw_metadata["force_hr_review"])
        self.assertEqual(email.raw_metadata["submitted_by"], self.hr.email)
        self.assertEqual(email.raw_metadata["employee_id"], employee.pk)
        email.raw_metadata["ai_suggestions"] = {
            "employee_id": employee.pk,
            "leave": {
                "leave_type": "Annual Leave",
                "leave_type_id": "leave-type-id",
                "start_date": "2026-12-13",
                "end_date": "2026-12-14",
                "reason": "Personal",
            },
        }
        email.save(update_fields=["raw_metadata"])
        detail = self.client.get(f"/api/recruitment/emails/{email.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["ai_suggestions"], email.raw_metadata["ai_suggestions"])


class RecruitmentEmailPaginationTests(TestCase):
    def setUp(self):
        self.hr = User.objects.create_user(
            email="hr-pagination@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.hr)
        for index in range(13):
            JobPosition.objects.create(
                title=f"Position {index}",
                department="Technology",
                description="Test position",
            )
            from recruitment.models import RecruitmentEmail
            RecruitmentEmail.objects.create(
                gmail_message_id=f"pagination-{index}",
                gmail_thread_id=f"pagination-thread-{index}",
                sender=f"sender{index}@example.com",
                recipient="hr@example.com",
                subject=f"Message {index}",
                processing_status=(
                    RecruitmentEmail.ProcessingStatus.NEEDS_REVIEW
                    if index % 2
                    else RecruitmentEmail.ProcessingStatus.PROCESSED
                ),
            )

    def test_email_collection_is_paginated_with_counts(self):
        response = self.client.get("/api/recruitment/emails/", {"page": 1, "page_size": 12})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 13)
        self.assertEqual(len(response.data["results"]), 12)
        self.assertIsNotNone(response.data["next"])
        self.assertIn("counts", response.data)
        self.assertEqual(response.data["counts"]["ALL"], 13)

    def test_email_filter_is_paginated(self):
        response = self.client.get(
            "/api/recruitment/emails/",
            {"page": 1, "page_size": 12, "processing_status": "NEEDS_REVIEW"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 6)
        self.assertEqual(len(response.data["results"]), 6)

    def test_email_filter_supports_classification_and_search(self):
        from recruitment.models import RecruitmentEmail

        matching = RecruitmentEmail.objects.get(subject="Message 1")
        matching.classification = RecruitmentEmail.Classification.LEAVE_REQUEST
        matching.body = "Please review my leave request."
        matching.save(update_fields=["classification", "body"])

        response = self.client.get(
            "/api/recruitment/emails/",
            {
                "classification": RecruitmentEmail.Classification.LEAVE_REQUEST,
                "search": "leave request",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(matching.pk))

    def test_email_can_be_archived_restored_and_listed_as_archived(self):
        from recruitment.models import RecruitmentEmail
        email = RecruitmentEmail.objects.first()

        response = self.client.post(
            f"/api/recruitment/emails/{email.pk}/archive/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        email.refresh_from_db()
        self.assertTrue(email.is_archived)
        self.assertIsNotNone(email.archived_at)

        response = self.client.get(
            "/api/recruitment/emails/",
            {"page": 1, "page_size": 12, "archived": "true"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        response = self.client.post(
            f"/api/recruitment/emails/{email.pk}/restore/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        email.refresh_from_db()
        self.assertFalse(email.is_archived)

    def test_bulk_archive_updates_selected_messages_only(self):
        from recruitment.models import RecruitmentEmail
        emails = list(RecruitmentEmail.objects.order_by("received_at")[:3])
        response = self.client.post(
            "/api/recruitment/emails/bulk/archive/",
            {"ids": [str(email.pk) for email in emails]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(
            RecruitmentEmail.objects.filter(is_archived=True).count(),
            3,
        )

    def test_permanent_delete_creates_gmail_tombstone(self):
        from recruitment.models import DeletedGmailMessage, RecruitmentEmail
        email = RecruitmentEmail.objects.first()

        archive_response = self.client.post(
            f"/api/recruitment/emails/{email.pk}/archive/",
            {},
            format="json",
        )
        self.assertEqual(archive_response.status_code, 200)

        delete_response = self.client.post(
            f"/api/recruitment/emails/{email.pk}/delete/",
            {},
            format="json",
        )
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(
            RecruitmentEmail.objects.filter(pk=email.pk).exists()
        )
        self.assertTrue(
            DeletedGmailMessage.objects.filter(
                gmail_message_id=email.gmail_message_id
            ).exists()
        )


class RelatedRecruitmentEmailTests(TestCase):
    def setUp(self):
        from recruitment.models import RecruitmentEmail

        self.hr = User.objects.create_user(
            email="hr-related@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.hr)
        self.email_model = RecruitmentEmail

    def create_email(self, message_id, **kwargs):
        return self.email_model.objects.create(
            gmail_message_id=message_id,
            gmail_thread_id=f"thread-{message_id}",
            sender=kwargs.pop("sender", "sender@example.com"),
            recipient=kwargs.pop("recipient", "hr@example.com"),
            subject=kwargs.pop("subject", message_id),
            **kwargs,
        )

    def test_candidate_history_includes_linked_and_address_matched_messages(self):
        from recruitment.models import Application, Candidate, EmailAttachment

        candidate = Candidate.objects.create(
            first_name="Morgan",
            last_name="Lee",
            email="morgan@example.com",
            source=Candidate.Source.MANUAL,
        )
        application = Application.objects.create(candidate=candidate)
        linked_email = self.create_email(
            "candidate-linked",
            candidate=candidate,
            application=application,
        )
        EmailAttachment.objects.create(
            email=linked_email,
            file="recruitment/attachments/resume.pdf",
            original_filename="resume.pdf",
            attachment_type=EmailAttachment.AttachmentType.CV,
        )
        address_matched_email = self.create_email(
            "candidate-address-match",
            sender=candidate.email,
        )
        self.create_email("unrelated-message")

        response = self.client.get(
            "/api/recruitment/emails/",
            {"candidate": str(candidate.pk), "page_size": 8},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(
            {item["id"] for item in response.data["results"]},
            {str(linked_email.pk), str(address_matched_email.pk)},
        )

        application_response = self.client.get(
            "/api/recruitment/emails/",
            {"application": str(application.pk)},
        )
        self.assertEqual(application_response.data["count"], 1)

        profile_response = self.client.get(
            f"/api/recruitment/candidates/{candidate.pk}/",
        )
        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(
            [item["original_filename"] for item in profile_response.data["cv_attachments"]],
            ["resume.pdf"],
        )

    def test_employee_history_includes_workflow_messages_and_cv_attachments(self):
        from datetime import date
        from datetime import timedelta

        from leave_management.models import LeaveRequest, LeaveType
        from offboarding.models import OffboardingProcess
        from recruitment.models import EmailAttachment

        employee = Employee.objects.create(
            first_name="Taylor",
            last_name="Morgan",
            email="taylor@example.com",
            department="People",
            position="Coordinator",
        )
        leave_type = LeaveType.objects.create(name="Test Leave")
        leave_request = LeaveRequest.objects.create(
            employee=employee,
            leave_type=leave_type,
            start_date=date.today() + timedelta(days=1),
            end_date=date.today() + timedelta(days=1),
            total_days=1,
        )
        process = OffboardingProcess.objects.create(
            employee=employee,
            notification_date=date.today(),
            last_working_day=date.today() + timedelta(days=14),
        )
        leave_email = self.create_email(
            "employee-leave",
            workflow_type="LEAVE_REQUEST",
            workflow_record_id=str(leave_request.pk),
        )
        workflow_email = self.create_email(
            "employee-workflow",
            workflow_type="OFFBOARDING",
            workflow_record_id=str(process.pk),
        )
        direct_email = self.create_email(
            "employee-direct",
            sender=employee.email,
        )
        EmailAttachment.objects.create(
            email=direct_email,
            file="recruitment/attachments/employee-cv.pdf",
            original_filename="employee-cv.pdf",
            attachment_type=EmailAttachment.AttachmentType.CV,
        )
        self.create_email("unrelated-employee-message")

        history_response = self.client.get(
            "/api/recruitment/emails/",
            {"employee": employee.pk, "page_size": 8},
        )
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(history_response.data["count"], 3)

        leave_response = self.client.get(
            "/api/recruitment/emails/",
            {
                "workflow_type": "LEAVE_REQUEST",
                "workflow_record_id": str(leave_request.pk),
            },
        )
        self.assertEqual(leave_response.status_code, 200)
        self.assertEqual(leave_response.data["count"], 1)
        self.assertEqual(leave_response.data["results"][0]["id"], str(leave_email.pk))

        workflow_response = self.client.get(
            "/api/recruitment/emails/",
            {
                "workflow_type": "OFFBOARDING",
                "workflow_record_id": str(process.pk),
            },
        )
        self.assertEqual(workflow_response.status_code, 200)
        self.assertEqual(workflow_response.data["count"], 1)
        self.assertEqual(workflow_response.data["results"][0]["id"], str(workflow_email.pk))

        profile_response = self.client.get(f"/api/employees/{employee.pk}/")
        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(
            [item["original_filename"] for item in profile_response.data["cv_attachments"]],
            ["employee-cv.pdf"],
        )
