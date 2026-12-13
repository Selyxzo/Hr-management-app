import uuid
from pathlib import Path

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from employees.models import Employee, EmployeeCV
from employees.services.employee_service import EmployeeService

from employees.api.permissions import IsHRManager
from employees.api.serializers import (
    EmployeeCVSerializer,
    EmployeeWriteSerializer,
    EmployeeReadSerializer,
    EmployeeStatusSerializer,
)
from recruitment.models import Application
from recruitment.api.serializers import EmailAttachmentSerializer
from recruitment.services.recruitment_service import RecruitmentService


employee_service = EmployeeService()
recruitment_service = RecruitmentService()


class EmployeePagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


def handle_service_error(exception):
    if hasattr(exception, "message_dict"):
        raise ValidationError(exception.message_dict)

    raise ValidationError(exception.messages)


class EmployeeListCreateView(APIView):

    permission_classes = [IsAuthenticated, IsHRManager]
    pagination_class = EmployeePagination

    def get(self, request):
        employees = employee_service.get_all()

        employee_status = request.query_params.get("status")
        department = request.query_params.get("department")
        search = request.query_params.get("search")

        if employee_status:
            if employee_status not in Employee.Status.values:
                raise ValidationError({"status": "Invalid employee status."})
            employees = employees.filter(status=employee_status)

        if department:
            employees = employees.filter(
                department__icontains=department
            )

        if search:
            employees = employees.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
                | Q(employee_number__icontains=search)
            )

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(employees, request, view=self)
        serializer = EmployeeReadSerializer(page, many=True)
        response = paginator.get_paginated_response(serializer.data)
        response.data["items"] = response.data["results"]
        return response

    def post(self, request):
        serializer = EmployeeWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            employee = employee_service.create(
                **serializer.validated_data
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(
            EmployeeReadSerializer(employee).data,
            status=status.HTTP_201_CREATED
        )


class EmployeeDetailView(APIView):

    permission_classes = [IsAuthenticated, IsHRManager]

    def get_object(self, employee_id):
        try:
            return employee_service.get_by_id(employee_id)
        except Employee.DoesNotExist:
            raise NotFound("Employee not found.")

    def get(self, request, employee_id):
        employee = self.get_object(employee_id)

        data = EmployeeReadSerializer(employee).data
        hired_application = Application.objects.select_related("candidate").filter(
            hired_employee=employee
        ).first()
        candidate_data = (
            hired_application.candidate.extracted_data
            if hired_application
            and isinstance(hired_application.candidate.extracted_data, dict)
            else {}
        )
        extracted_skills = candidate_data.get("skills", [])
        data["skills"] = (
            [
                skill.strip()
                for skill in extracted_skills
                if isinstance(skill, str) and skill.strip()
            ]
            if isinstance(extracted_skills, list)
            else []
        )
        email_cv_attachments = EmailAttachmentSerializer(
            recruitment_service.get_cv_attachments(employee_id=employee.pk),
            many=True,
            context={"request": request},
        ).data
        profile_cv_attachments = EmployeeCVSerializer(
            employee.cv_files.all(),
            many=True,
            context={"request": request},
        ).data
        data["cv_attachments"] = sorted(
            [*email_cv_attachments, *profile_cv_attachments],
            key=lambda attachment: attachment["created_at"],
            reverse=True,
        )
        return Response(data)

    def patch(self, request, employee_id):
        employee = self.get_object(employee_id)

        serializer = EmployeeWriteSerializer(
            employee,
            data=request.data,
            partial=True
        )

        serializer.is_valid(raise_exception=True)

        try:
            employee = employee_service.update(
                employee,
                **serializer.validated_data
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(
            EmployeeReadSerializer(employee).data
        )

    def delete(self, request, employee_id):
        employee = self.get_object(employee_id)
        if employee.status == Employee.Status.ACTIVE:
            raise ValidationError({
                "employee": "Deactivate or offboard an employee before deleting the record."
            })
        if (
            employee.leave_requests.exists()
            or employee.offboarding_processes.exists()
            or hasattr(employee, "hired_application")
        ):
            raise ValidationError({
                "employee": "This employee cannot be deleted because people-operation records are linked to it."
            })
        employee.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmployeeStatusView(APIView):

    permission_classes = [IsAuthenticated, IsHRManager]

    def post(self, request, employee_id):
        try:
            employee = employee_service.get_by_id(employee_id)
        except Employee.DoesNotExist:
            raise NotFound("Employee not found.")

        serializer = EmployeeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            employee = employee_service.change_status(
                employee,
                **serializer.validated_data
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(
            EmployeeReadSerializer(employee).data
        )


class EmployeeCVUploadView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def post(self, request, employee_id):
        try:
            employee = employee_service.get_by_id(employee_id)
        except Employee.DoesNotExist:
            raise NotFound("Employee not found.")
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise ValidationError({"file": "Select a CV file to upload."})

        original_filename = Path(
            uploaded_file.name.replace("\\", "/")
        ).name
        extension = original_filename.rsplit(".", 1)[-1].lower()
        if "." not in original_filename or extension not in {"pdf", "docx", "txt"}:
            raise ValidationError({
                "file": "Supported CV formats are PDF, DOCX, and TXT."
            })
        if uploaded_file.size == 0:
            raise ValidationError({"file": "The uploaded file is empty."})

        with transaction.atomic():
            cv = EmployeeCV.objects.create(
                employee=employee,
                original_filename=original_filename[:255],
                mime_type=getattr(uploaded_file, "content_type", "") or "",
                file_size=uploaded_file.size,
                uploaded_by=request.user,
            )
            cv.file.save(
                f"{uuid.uuid4().hex}.{extension}",
                ContentFile(uploaded_file.read()),
                save=True,
            )

        return Response(
            EmployeeCVSerializer(cv, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
