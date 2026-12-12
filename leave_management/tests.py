from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import Employee
from leave_management.models import (
    LeaveApproval,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)
from leave_management.services import LeaveService


class LeaveTestDataMixin:
    def setUp(self):
        self.service = LeaveService()
        self.hr_user = User.objects.create_user(
            email="hr@example.com",
            password="test-password",
            role=User.Role.HR_MANAGER,
        )
        self.manager_user = User.objects.create_user(
            email="manager@example.com",
            password="test-password",
            role=User.Role.MANAGER,
        )
        self.employee_user = User.objects.create_user(
            email="employee@example.com",
            password="test-password",
            role=User.Role.EMPLOYEE,
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="test-password",
            role=User.Role.MANAGER,
        )
        self.manager = self.make_employee(self.manager_user, "Manager")
        self.employee = self.make_employee(
            self.employee_user,
            "Employee",
            manager=self.manager,
        )
        self.other_employee = self.make_employee(self.other_user, "Other")
        self.leave_type = LeaveType.objects.create(name="Annual Leave")
        self.balance = LeaveBalance.objects.create(
            employee=self.employee,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )

    @staticmethod
    def make_employee(user, name, manager=None):
        return Employee.objects.create(
            user=user,
            first_name=name,
            last_name="Person",
            email=user.email,
            department="People",
            position="Staff",
            manager=manager,
        )

    @staticmethod
    def future_weekdays():
        start = timezone.localdate() + timedelta(days=1)
        while start.weekday() != 0:
            start += timedelta(days=1)
        return start, start + timedelta(days=4)

    def create_request(self, user=None, employee=None, leave_type=None, **dates):
        start, end = self.future_weekdays()
        start = dates.get("start_date", start)
        end = dates.get("end_date", end)
        owner = employee or self.employee
        return self.service.create_request(
            user or owner.user,
            {
                "leave_type": leave_type or self.leave_type,
                "start_date": start,
                "end_date": end,
                "reason": "Time off",
            },
        )


class LeaveServiceTests(LeaveTestDataMixin, TestCase):
    def test_create_request_calculates_inclusive_weekdays_and_ignores_client_fields(self):
        leave_request = self.create_request()
        self.assertEqual(leave_request.status, LeaveRequest.Status.PENDING)
        self.assertEqual(leave_request.total_days, 5)
        self.assertEqual(self.balance.refresh_from_db(), None)
        self.assertEqual(self.balance.used_days, 0)

    def test_date_range_must_be_valid_and_have_weekdays(self):
        start, _ = self.future_weekdays()
        with self.assertRaises(ValidationError):
            self.create_request(start_date=start + timedelta(days=1), end_date=start)
        saturday = start + timedelta(days=5)
        with self.assertRaises(ValidationError):
            self.create_request(start_date=saturday, end_date=saturday + timedelta(days=1))

    def test_inactive_employee_and_leave_type_cannot_request(self):
        self.employee.status = Employee.Status.INACTIVE
        self.employee.save(update_fields=["status"])
        with self.assertRaises(ValidationError):
            self.create_request()

    def test_past_start_date_is_rejected(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        with self.assertRaises(ValidationError):
            self.create_request(start_date=yesterday, end_date=yesterday)

        self.employee.status = Employee.Status.ACTIVE
        self.employee.save(update_fields=["status"])
        self.leave_type.is_active = False
        self.leave_type.save(update_fields=["is_active"])
        with self.assertRaises(ValidationError):
            self.create_request()

    def test_insufficient_balance_and_overlapping_active_requests_are_rejected(self):
        self.balance.allocated_days = 4
        self.balance.save(update_fields=["allocated_days"])
        with self.assertRaises(ValidationError):
            self.create_request()

        self.balance.allocated_days = 10
        self.balance.save(update_fields=["allocated_days"])
        first = self.create_request()
        with self.assertRaises(ValidationError):
            self.create_request(
                start_date=first.start_date + timedelta(days=1),
                end_date=first.end_date + timedelta(days=1),
            )

    def test_approved_request_blocks_a_later_overlap(self):
        first = self.create_request()
        self.service.approve_request(self.hr_user, first.pk)
        with self.assertRaises(ValidationError):
            self.create_request(
                start_date=first.start_date + timedelta(days=1),
                end_date=first.end_date + timedelta(days=1),
            )

    def test_rejected_request_does_not_block_a_new_request(self):
        rejected = self.create_request()
        self.service.reject_request(self.hr_user, rejected.pk, "Not approved")
        replacement = self.create_request()
        self.assertEqual(replacement.status, LeaveRequest.Status.PENDING)
        self.assertEqual(self.balance.refresh_from_db(), None)
        self.assertEqual(self.balance.used_days, 0)

    def test_hr_and_direct_manager_can_approve_once_and_deduct_balance(self):
        leave_request = self.create_request()
        approved = self.service.approve_request(self.manager_user, leave_request.pk)
        self.assertEqual(approved.status, LeaveRequest.Status.APPROVED)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 5)
        self.assertEqual(
            LeaveApproval.objects.filter(
                leave_request=leave_request,
                decision=LeaveApproval.Decision.APPROVED,
            ).count(),
            1,
        )
        with self.assertRaises(ValidationError):
            self.service.approve_request(self.hr_user, leave_request.pk)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 5)

    def test_hr_can_approve_an_unrelated_employee_request(self):
        LeaveBalance.objects.create(
            employee=self.other_employee,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )
        request = self.create_request(employee=self.other_employee)
        approved = self.service.approve_request(self.hr_user, request.pk)
        self.assertEqual(approved.status, LeaveRequest.Status.APPROVED)

    def test_unrelated_manager_and_employee_cannot_approve(self):
        request = self.create_request()
        with self.assertRaises(PermissionDenied):
            self.service.approve_request(self.other_user, request.pk)
        with self.assertRaises(PermissionDenied):
            self.service.approve_request(self.employee_user, request.pk)

    def test_rejection_does_not_deduct_balance(self):
        request = self.create_request()
        self.service.reject_request(self.hr_user, request.pk, "Declined")
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 0)
        self.assertEqual(request.approvals.get().decision, LeaveApproval.Decision.REJECTED)

    def test_non_balance_leave_does_not_require_or_deduct_a_balance(self):
        unpaid = LeaveType.objects.create(
            name="Unpaid Leave",
            is_paid=False,
            deducts_from_balance=False,
        )
        request = self.create_request(leave_type=unpaid)
        self.service.approve_request(self.hr_user, request.pk)
        self.assertFalse(
            LeaveBalance.objects.filter(
                employee=self.employee,
                leave_type=unpaid,
            ).exists()
        )

    def test_pending_requests_do_not_reserve_balance_but_approval_rechecks(self):
        self.balance.allocated_days = 5
        self.balance.save(update_fields=["allocated_days"])
        first = self.create_request()
        second = self.create_request(
            start_date=first.end_date + timedelta(days=3),
            end_date=first.end_date + timedelta(days=7),
        )
        self.service.approve_request(self.hr_user, first.pk)
        with self.assertRaises(ValidationError):
            self.service.approve_request(self.hr_user, second.pk)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 5)

    def test_pending_employee_cancellation_and_hr_approved_cancellation(self):
        pending = self.create_request()
        self.service.cancel_request(self.employee_user, pending.pk)
        with self.assertRaises(ValidationError):
            self.service.approve_request(self.hr_user, pending.pk)

        approved = self.create_request()
        approved = self.service.approve_request(self.hr_user, approved.pk)
        self.assertEqual(approved.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(self.hr_user.role, User.Role.HR_MANAGER)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 5)
        self.leave_type.deducts_from_balance = False
        self.leave_type.save(update_fields=["deducts_from_balance", "updated_at"])
        self.service.cancel_request(self.hr_user, approved.pk)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.used_days, 0)
        self.assertEqual(
            approved.approvals.filter(
                decision=LeaveApproval.Decision.CANCELLED
            ).count(),
            1,
        )
        with self.assertRaises(ValidationError):
            self.service.cancel_request(self.hr_user, approved.pk)

    def test_employee_cannot_cancel_another_employees_pending_request(self):
        LeaveBalance.objects.create(
            employee=self.other_employee,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )
        request = self.create_request(employee=self.other_employee)
        with self.assertRaises(PermissionDenied):
            self.service.cancel_request(self.employee_user, request.pk)

    def test_allocation_cannot_drop_below_used_days(self):
        request = self.create_request()
        self.service.approve_request(self.hr_user, request.pk)
        with self.assertRaises(ValidationError):
            self.service.update_balance(
                self.balance.pk,
                {"allocated_days": 4},
            )

    def test_leave_day_calculation_across_weekends(self):
        monday = date_for_weekday(0)
        self.assertEqual(
            self.service.calculate_leave_days(
                monday,
                monday + timedelta(days=13),
            ),
            10,
        )


def date_for_weekday(weekday):
    current = timezone.localdate() + timedelta(days=1)
    while current.weekday() != weekday:
        current += timedelta(days=1)
    return current


class LeaveRequestAPITests(LeaveTestDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()

    def test_client_cannot_supply_controlled_fields_or_another_employee(self):
        start, end = self.future_weekdays()
        self.client.force_authenticate(self.employee_user)
        response = self.client.post(
            "/api/leave/requests/",
            {
                "employee": self.other_employee.pk,
                "leave_type": str(self.leave_type.pk),
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "status": "APPROVED",
                "total_days": 1,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response["Content-Type"], "application/problem+json")
        problem = response.json()
        self.assertEqual(problem["status"], 400)
        self.assertEqual(problem["type"], "https://hr-management.local/problems/validation-error")
        self.assertTrue(problem["errors"])
        self.assertFalse(LeaveRequest.objects.exists())

    def test_unknown_request_fields_are_rejected_with_json_pointer_details(self):
        start, end = self.future_weekdays()
        self.client.force_authenticate(self.employee_user)
        response = self.client.post(
            "/api/leave/requests/",
            {
                "leave_type": str(self.leave_type.pk),
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "typo_field": "unexpected",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response["Content-Type"], "application/problem+json")
        self.assertIn("#/typo_field", [error["pointer"] for error in response.json()["errors"]])

    def test_collection_representation_contains_hypermedia_actions(self):
        leave_request = self.create_request()
        self.client.force_authenticate(self.manager_user)
        response = self.client.get("/api/leave/requests/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("self", response.data["_links"])
        item = response.data["results"][0]
        self.assertIn("self", item["_links"])
        self.assertEqual(item["_links"]["approve"]["href"], f"/api/leave/requests/{leave_request.pk}/approve/")

    def test_manager_own_request_exposes_cancel_but_not_review_actions(self):
        LeaveBalance.objects.create(
            employee=self.manager,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )
        manager_request = self.create_request(user=self.manager_user, employee=self.manager)
        self.client.force_authenticate(self.manager_user)
        response = self.client.get(f"/api/leave/requests/{manager_request.pk}/")
        links = response.data["_links"]
        self.assertIn("cancel", links)
        self.assertNotIn("approve", links)
        self.assertNotIn("reject", links)

    def test_api_root_discovers_collections_and_unpaginated_collections_are_linked(self):
        root = self.client.get("/api/")
        self.assertEqual(root.status_code, 200)
        self.assertIn("employees", root.data["_links"])
        self.client.force_authenticate(self.hr_user)
        response = self.client.get("/api/employees/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.data)
        self.assertIn("_links", response.data["items"][0])

    def test_not_found_errors_use_problem_details(self):
        self.client.force_authenticate(self.hr_user)
        response = self.client.get("/api/employees/999999/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/problem+json")
        self.assertEqual(response.json()["status"], 404)

    def test_employee_request_list_is_scoped_to_the_authenticated_employee(self):
        own_request = self.create_request()
        LeaveBalance.objects.create(
            employee=self.other_employee,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )
        self.create_request(employee=self.other_employee)
        self.client.force_authenticate(self.employee_user)
        response = self.client.get(
            "/api/leave/requests/",
            {"employee": self.other_employee.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

        response = self.client.get("/api/leave/requests/")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(own_request.pk))

    def test_employee_cannot_manage_balances(self):
        self.client.force_authenticate(self.employee_user)
        response = self.client.post(
            "/api/leave/balances/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_manager_can_approve_a_direct_report_through_the_api(self):
        leave_request = self.create_request()
        self.client.force_authenticate(self.manager_user)
        response = self.client.post(
            f"/api/leave/requests/{leave_request.pk}/approve/",
            {"comments": "Approved"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], LeaveRequest.Status.APPROVED)

    def test_employee_can_cancel_own_pending_request_through_the_api(self):
        leave_request = self.create_request()
        self.client.force_authenticate(self.employee_user)
        response = self.client.post(
            f"/api/leave/requests/{leave_request.pk}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], LeaveRequest.Status.CANCELLED)

    def test_hr_can_create_leave_type_and_allocate_balance_through_api(self):
        self.client.force_authenticate(self.hr_user)
        type_response = self.client.post(
            "/api/leave/types/",
            {
                "name": "Sick Leave",
                "description": "",
                "is_paid": True,
                "requires_approval": True,
                "deducts_from_balance": False,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(type_response.status_code, 201)
        balance_response = self.client.post(
            "/api/leave/balances/",
            {
                "employee_id": self.employee.pk,
                "leave_type_id": type_response.data["id"],
                "year": timezone.localdate().year,
                "allocated_days": 15,
            },
            format="json",
        )
        self.assertEqual(balance_response.status_code, 201)
        self.assertEqual(balance_response.data["available_days"], 15)

    def test_manager_sees_only_direct_report_requests(self):
        report_request = self.create_request()
        LeaveBalance.objects.create(
            employee=self.other_employee,
            leave_type=self.leave_type,
            year=timezone.localdate().year,
            allocated_days=10,
        )
        self.create_request(employee=self.other_employee)
        self.client.force_authenticate(self.manager_user)
        response = self.client.get("/api/leave/requests/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(report_request.pk))
