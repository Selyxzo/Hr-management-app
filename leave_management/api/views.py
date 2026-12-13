from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from employees.models import Employee
from leave_management.api.permissions import IsManagerOrHRManager
from leave_management.api.serializers import (
    LeaveApprovalReadSerializer,
    LeaveApprovalSettingsSerializer,
    LeaveBalanceReadSerializer,
    LeaveBalanceWriteSerializer,
    LeaveRequestCreateSerializer,
    LeaveRequestOnBehalfCreateSerializer,
    LeaveRequestUpdateSerializer,
    LeaveRequestReadSerializer,
    LeaveReviewSerializer,
    LeaveTypeReadSerializer,
    LeaveTypeWriteSerializer,
)
from leave_management.models import (
    LeaveApproval,
    LeaveApprovalSettings,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)
from leave_management.services import LeaveService


leave_service = LeaveService()


def handle_service_error(error):
    if isinstance(error, DjangoPermissionDenied):
        raise PermissionDenied(str(error))
    if hasattr(error, "message_dict"):
        raise ValidationError(error.message_dict)
    raise ValidationError(error.messages)


class LeavePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class PaginatedAPIView(APIView):
    pagination_class = LeavePagination

    def paginated_response(self, request, queryset, serializer_class):
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = serializer_class(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


class LeaveTypeListCreateView(PaginatedAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return self.paginated_response(
            request,
            leave_service.get_leave_types(request.user),
            LeaveTypeReadSerializer,
        )

    def post(self, request):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can manage leave types.")
        serializer = LeaveTypeWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            leave_type = leave_service.create_leave_type(serializer.validated_data)
        except DjangoValidationError as exc:
            handle_service_error(exc)
        except IntegrityError:
            raise ValidationError({"name": "A leave type with this name already exists."})
        return Response(
            LeaveTypeReadSerializer(leave_type, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveTypeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, leave_type_id):
        try:
            return leave_service.get_leave_types(request.user).get(pk=leave_type_id)
        except LeaveType.DoesNotExist:
            raise NotFound("Leave type not found.")

    def get(self, request, leave_type_id):
        return Response(
            LeaveTypeReadSerializer(
                self.get_object(request, leave_type_id), context={"request": request}
            ).data
        )

    def patch(self, request, leave_type_id):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can manage leave types.")
        serializer = LeaveTypeWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            leave_type = leave_service.update_leave_type(
                leave_type_id,
                serializer.validated_data,
            )
        except LeaveType.DoesNotExist:
            raise NotFound("Leave type not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)
        except IntegrityError:
            raise ValidationError({"name": "A leave type with this name already exists."})
        return Response(LeaveTypeReadSerializer(leave_type, context={"request": request}).data)

    def delete(self, request, leave_type_id):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can manage leave types.")
        leave_type = self.get_object(request, leave_type_id)
        if leave_type.leave_requests.exists() or leave_type.balances.exists():
            raise ValidationError({
                "leave_type": "This leave type cannot be deleted because requests or balances use it."
            })
        leave_type.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaveRequestListCreateView(PaginatedAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            queryset = leave_service.get_requests(
                request.user,
                request.query_params,
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return self.paginated_response(
            request,
            queryset,
            LeaveRequestReadSerializer,
        )

    def post(self, request):
        serializer = LeaveRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            leave_request = leave_service.create_request(
                request.user,
                serializer.validated_data,
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return Response(
            LeaveRequestReadSerializer(leave_request, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveRequestOnBehalfCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can create requests for employees.")
        serializer = LeaveRequestOnBehalfCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        employee = values.pop("employee")
        try:
            leave_request = leave_service.create_request_for_employee(employee, values)
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return Response(
            LeaveRequestReadSerializer(leave_request, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, request_id):
        try:
            leave_request = leave_service.get_request(request.user, request_id)
        except LeaveRequest.DoesNotExist:
            raise NotFound("Leave request not found.")
        return Response(LeaveRequestReadSerializer(leave_request, context={"request": request}).data)

    def patch(self, request, request_id):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can edit leave requests.")
        try:
            leave_request = leave_service.get_request(request.user, request_id)
        except LeaveRequest.DoesNotExist:
            raise NotFound("Leave request not found.")
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError({"leave_request": "Only pending requests can be edited."})
        if leave_request.approvals.exists():
            raise ValidationError({
                "leave_request": "Requests with review history cannot be edited."
            })
        serializer = LeaveRequestUpdateSerializer(
            leave_request,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        try:
            leave_request = leave_service.update_request(
                request_id,
                serializer.validated_data,
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return Response(
            LeaveRequestReadSerializer(
                leave_request,
                context={"request": request},
            ).data
        )

    def delete(self, request, request_id):
        leave_request = leave_service.get_request(request.user, request_id)
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError({
                "leave_request": "Only pending leave requests can be deleted."
            })
        if leave_request.approvals.exists():
            raise ValidationError({
                "leave_request": "Leave requests with review history cannot be deleted."
            })
        leave_request.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaveRequestActionView(APIView):
    action = None

    def get_permissions(self):
        if self.action == "cancel":
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsManagerOrHRManager()]

    def post(self, request, request_id):
        serializer = LeaveReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comments = serializer.validated_data.get("comments", "")
        try:
            if self.action == "approve":
                leave_request = leave_service.approve_request(
                    request.user,
                    request_id,
                    comments,
                )
            elif self.action == "reject":
                leave_request = leave_service.reject_request(
                    request.user,
                    request_id,
                    comments,
                )
            elif self.action == "archive":
                leave_request = leave_service.archive_request(
                    request.user,
                    request_id,
                )
            elif self.action == "restore":
                leave_request = leave_service.restore_request(
                    request.user,
                    request_id,
                )
            else:
                leave_request = leave_service.cancel_request(
                    request.user,
                    request_id,
                    comments,
                )
        except LeaveRequest.DoesNotExist:
            raise NotFound("Leave request not found.")
        except DjangoPermissionDenied as exc:
            handle_service_error(exc)
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return Response(LeaveRequestReadSerializer(leave_request, context={"request": request}).data)


class LeaveApprovalHistoryView(PaginatedAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, request_id):
        try:
            leave_request = leave_service.get_request(request.user, request_id)
        except LeaveRequest.DoesNotExist:
            raise NotFound("Leave request not found.")
        return self.paginated_response(
            request,
            leave_service.get_approval_history(leave_request),
            LeaveApprovalReadSerializer,
        )


class LeaveApprovalDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, approval_id):
        from leave_management.models import LeaveApproval
        try:
            approval = LeaveApproval.objects.select_related("leave_request").get(pk=approval_id)
            leave_service.get_request(request.user, approval.leave_request_id)
        except (LeaveApproval.DoesNotExist, LeaveRequest.DoesNotExist):
            raise NotFound("Leave approval event not found.")
        return Response(LeaveApprovalReadSerializer(approval).data)


class LeaveApprovalListView(PaginatedAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        visible_requests = leave_service.get_requests(request.user).values("pk")
        approvals = LeaveApproval.objects.filter(
            leave_request_id__in=visible_requests
        ).select_related("approver", "leave_request")
        request_id = request.query_params.get("leave_request")
        if request_id:
            try:
                request_id = leave_service._parse_uuid(request_id, "leave_request")
            except DjangoValidationError as exc:
                handle_service_error(exc)
            approvals = approvals.filter(leave_request_id=request_id)
        return self.paginated_response(request, approvals, LeaveApprovalReadSerializer)


class LeaveApprovalSettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        settings_row = LeaveApprovalSettings.get_solo()
        return Response(
            LeaveApprovalSettingsSerializer(settings_row).data
        )

    def patch(self, request):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can change leave approval settings.")
        settings_row = LeaveApprovalSettings.get_solo()
        serializer = LeaveApprovalSettingsSerializer(
            settings_row,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        settings_row.mode = serializer.validated_data.get(
            "mode",
            settings_row.mode,
        )
        settings_row.hybrid_max_days = serializer.validated_data.get(
            "hybrid_max_days",
            settings_row.hybrid_max_days,
        )
        settings_row.recruitment_mode = serializer.validated_data.get(
            "recruitment_mode",
            settings_row.recruitment_mode,
        )
        settings_row.recruitment_auto_min_confidence = serializer.validated_data.get(
            "recruitment_auto_min_confidence",
            settings_row.recruitment_auto_min_confidence,
        )
        settings_row.offboarding_mode = serializer.validated_data.get(
            "offboarding_mode",
            settings_row.offboarding_mode,
        )
        settings_row.offboarding_auto_min_confidence = serializer.validated_data.get(
            "offboarding_auto_min_confidence",
            settings_row.offboarding_auto_min_confidence,
        )
        settings_row.updated_by = request.user
        settings_row.save()
        return Response(LeaveApprovalSettingsSerializer(settings_row).data)


class LeaveBalanceListCreateView(PaginatedAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            queryset = leave_service.get_balances(
                request.user,
                request.query_params,
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return self.paginated_response(
            request,
            queryset,
            LeaveBalanceReadSerializer,
        )

    def post(self, request):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can allocate leave balances.")
        serializer = LeaveBalanceWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            balance = leave_service.create_balance(serializer.validated_data)
        except (Employee.DoesNotExist, LeaveType.DoesNotExist):
            raise NotFound("Employee or leave type not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)
        except IntegrityError:
            raise ValidationError(
                {"balance": "A balance already exists for this employee, type, and year."}
            )
        return Response(
            LeaveBalanceReadSerializer(balance, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveBalanceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, balance_id):
        try:
            return leave_service.get_balances(request.user).get(pk=balance_id)
        except LeaveBalance.DoesNotExist:
            raise NotFound("Leave balance not found.")

    def get(self, request, balance_id):
        return Response(
            LeaveBalanceReadSerializer(
                self.get_object(request, balance_id), context={"request": request}
            ).data
        )

    def patch(self, request, balance_id):
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can update leave balances.")
        serializer = LeaveBalanceWriteSerializer(
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        try:
            balance = leave_service.update_balance(
                balance_id,
                serializer.validated_data,
            )
        except LeaveBalance.DoesNotExist:
            raise NotFound("Leave balance not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)
        return Response(LeaveBalanceReadSerializer(balance, context={"request": request}).data)
