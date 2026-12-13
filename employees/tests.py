from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.core.exceptions import ValidationError
from redis.exceptions import TimeoutError as RedisTimeoutError
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import Employee
from employees.services.employee_service import EmployeeService
from recruitment.models import Application, Candidate


class EmployeeReactivationTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            first_name="Alex",
            last_name="Taylor",
            email="alex@example.com",
            department="People",
            position="Coordinator",
            status=Employee.Status.INACTIVE,
        )
        self.service = EmployeeService()
        self.hr = User.objects.create_user(
            email="hr-reactivation@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.hr)

    def test_inactive_employee_can_be_reactivated(self):
        self.employee.termination_date = self.employee.hire_date
        self.employee.save(update_fields=["termination_date"])

        updated = self.service.change_status(
            self.employee,
            Employee.Status.ACTIVE,
        )

        self.assertEqual(updated.status, Employee.Status.ACTIVE)
        self.assertIsNone(updated.termination_date)

    def test_terminated_employee_cannot_be_reactivated(self):
        self.employee.status = Employee.Status.TERMINATED
        self.employee.termination_date = self.employee.hire_date
        self.employee.save(update_fields=["status", "termination_date"])

        with self.assertRaises(ValidationError):
            self.service.change_status(self.employee, Employee.Status.ACTIVE)

    def test_reactivation_api_succeeds_for_inactive_employee(self):
        response = self.client.post(
            f"/api/employees/{self.employee.pk}/status/",
            {"status": Employee.Status.ACTIVE},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], Employee.Status.ACTIVE)

    def test_department_filter_is_partial_and_combines_with_status(self):
        response = self.client.get(
            "/api/employees/",
            {"department": "peo", "status": Employee.Status.INACTIVE},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.employee.pk)

    def test_redis_timeout_does_not_fail_reactivation(self):
        channel_layer = SimpleNamespace(
            group_send=AsyncMock(side_effect=RedisTimeoutError("Redis timed out")),
        )
        with (
            patch("common.live_updates.get_channel_layer", return_value=channel_layer),
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                f"/api/employees/{self.employee.pk}/status/",
                {"status": Employee.Status.ACTIVE},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], Employee.Status.ACTIVE)


class EmployeeCVUploadTests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            first_name="Jordan",
            last_name="Lee",
            email="jordan.lee@example.com",
            department="People",
            position="Coordinator",
        )
        self.hr = User.objects.create_user(
            email="hr-cv@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.employee_user = User.objects.create_user(
            email="employee-cv@example.com",
            password="test-password",
            role=User.Role.EMPLOYEE,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.hr)

    def test_hr_uploads_cv_and_sees_it_on_employee_profile(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    f"/api/employees/{self.employee.pk}/cv-attachments/",
                    {
                        "file": SimpleUploadedFile(
                            "jordan-lee-cv.pdf",
                            b"cv contents",
                            content_type="application/pdf",
                        )
                    },
                    format="multipart",
                )

                self.assertEqual(response.status_code, 201, response.data)
                self.assertEqual(response.data["attachment_type"], "CV")
                self.assertEqual(response.data["original_filename"], "jordan-lee-cv.pdf")

                profile = self.client.get(f"/api/employees/{self.employee.pk}/")
                self.assertEqual(profile.status_code, 200)
                self.assertEqual(
                    [
                        item["original_filename"]
                        for item in profile.data["cv_attachments"]
                    ],
                    ["jordan-lee-cv.pdf"],
                )
                cv = self.employee.cv_files.get()
                self.assertTrue(Path(media_root, cv.file.name).is_file())
                self.assertEqual(cv.uploaded_by, self.hr)

    def test_employee_profile_includes_skills_from_hired_candidate(self):
        candidate = Candidate.objects.create(
            first_name=self.employee.first_name,
            last_name=self.employee.last_name,
            email=self.employee.email,
            extracted_data={"skills": ["Payroll", "HR systems"]},
        )
        Application.objects.create(
            candidate=candidate,
            hired_employee=self.employee,
            status=Application.Status.HIRED,
        )

        response = self.client.get(f"/api/employees/{self.employee.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["skills"], ["Payroll", "HR systems"])

    def test_non_hr_cannot_upload_employee_cv(self):
        self.client.force_authenticate(self.employee_user)

        response = self.client.post(
            f"/api/employees/{self.employee.pk}/cv-attachments/",
            {
                "file": SimpleUploadedFile(
                    "jordan-lee-cv.pdf",
                    b"cv contents",
                    content_type="application/pdf",
                )
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.employee.cv_files.exists())

    def test_upload_rejects_unsupported_file_types(self):
        response = self.client.post(
            f"/api/employees/{self.employee.pk}/cv-attachments/",
            {
                "file": SimpleUploadedFile(
                    "jordan-lee-cv.exe",
                    b"not a CV",
                    content_type="application/octet-stream",
                )
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.employee.cv_files.exists())

    def test_deleting_employee_removes_uploaded_cv_file(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.post(
                    f"/api/employees/{self.employee.pk}/cv-attachments/",
                    {
                        "file": SimpleUploadedFile(
                            "jordan-lee-cv.pdf",
                            b"cv contents",
                            content_type="application/pdf",
                        )
                    },
                    format="multipart",
                )
                cv = self.employee.cv_files.get()
                cv_path = Path(media_root, cv.file.name)
                self.assertTrue(cv_path.is_file())

                self.employee.status = Employee.Status.INACTIVE
                self.employee.save(update_fields=["status"])
                response = self.client.delete(f"/api/employees/{self.employee.pk}/")

                self.assertEqual(response.status_code, 204)
                self.assertFalse(cv_path.exists())


class EmployeeUpdateAPITests(TestCase):
    def setUp(self):
        self.employee = Employee.objects.create(
            first_name="Jordan",
            last_name="Lee",
            email="jordan.update@example.com",
            department="People",
            position="Coordinator",
        )
        hr = User.objects.create_user(
            email="hr-update@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(hr)

    def test_hr_can_save_employee_details_with_nullable_manager(self):
        response = self.client.patch(
            f"/api/employees/{self.employee.pk}/",
            {
                "department": "People Operations",
                "position": "Senior Coordinator",
                "phone": "",
                "employment_type": Employee.EmploymentType.FULL_TIME,
                "salary": None,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["department"], "People Operations")
        self.assertEqual(response.data["position"], "Senior Coordinator")
