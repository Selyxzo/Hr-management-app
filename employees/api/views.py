from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from employees.models import Employee
from employees.services.employee_service import EmployeeService

from employees.api.permissions import IsHRManager
from employees.api.serializers import (
    EmployeeWriteSerializer,
    EmployeeReadSerializer,
    EmployeeStatusSerializer,
)


employee_service = EmployeeService()


def handle_service_error(exception):
    if hasattr(exception, "message_dict"):
        raise ValidationError(exception.message_dict)

    raise ValidationError(exception.messages)


class EmployeeListCreateView(APIView):

    permission_classes = [IsAuthenticated, IsHRManager]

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
                department__iexact=department
            )

        if search:
            employees = employees.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
                | Q(employee_number__icontains=search)
            )

        serializer = EmployeeReadSerializer(
            employees,
            many=True
        )

        return Response(serializer.data)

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

        return Response(
            EmployeeReadSerializer(employee).data
        )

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
