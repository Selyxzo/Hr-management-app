from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Prefetch, Q
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from common.api import HypermediaModelSerializer, StrictSerializer

from accounts.models import User
from employees.models import Employee
from offboarding.models import OffboardingProcess, OffboardingTask
from offboarding.services import OffboardingService


service = OffboardingService()


def process_queryset():
    return OffboardingProcess.objects.select_related(
        "employee",
        "created_by",
    ).prefetch_related(
        Prefetch(
            "tasks",
            queryset=OffboardingTask.objects.select_related("process"),
        )
    )


class OffboardingPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


class TaskReadSerializer(HypermediaModelSerializer):
    class Meta:
        model = OffboardingTask
        fields = ("id", "process", "title", "description", "status", "completed_by", "completed_at", "created_at")
        read_only_fields = fields


class ProcessReadSerializer(HypermediaModelSerializer):
    employee_name = serializers.SerializerMethodField()
    tasks = TaskReadSerializer(many=True, read_only=True)

    class Meta:
        model = OffboardingProcess
        fields = ("id", "employee", "employee_name", "notification_date", "last_working_day", "reason", "status", "created_by", "created_at", "updated_at", "completed_at", "tasks")
        read_only_fields = fields

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}"


class ProcessCreateSerializer(StrictSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(source="employee", queryset=Employee.objects.all())
    notification_date = serializers.DateField()
    last_working_day = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True)


class ProcessUpdateSerializer(StrictSerializer):
    notification_date = serializers.DateField(required=False)
    last_working_day = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one field to update.")
        notification_date = attrs.get(
            "notification_date",
            self.instance.notification_date,
        )
        last_working_day = attrs.get(
            "last_working_day",
            self.instance.last_working_day,
        )
        if notification_date > last_working_day:
            raise serializers.ValidationError({
                "last_working_day": "Last working day cannot be before the notice date."
            })
        return attrs


class HRAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.user.role != User.Role.HR_MANAGER:
            raise PermissionDenied("Only HR managers can manage offboarding.")


class OffboardingListCreateView(HRAPIView):
    def get(self, request):
        processes = process_queryset()
        status_value = request.query_params.get("status")
        if status_value:
            if status_value not in OffboardingProcess.Status.values:
                raise ValidationError({"status": "Invalid offboarding status."})
            processes = processes.filter(status=status_value)
        search = request.query_params.get("search")
        if search:
            processes = processes.filter(
                Q(employee__first_name__icontains=search)
                | Q(employee__last_name__icontains=search)
                | Q(employee__email__icontains=search)
                | Q(reason__icontains=search)
            )
        paginator = OffboardingPagination()
        page = paginator.paginate_queryset(processes, request, view=self)
        return paginator.get_paginated_response(
            ProcessReadSerializer(page, many=True, context={"request": request}).data
        )

    def post(self, request):
        serializer = ProcessCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            process = service.create_process(created_by=request.user, **serializer.validated_data)
        except DjangoValidationError as exc:
            raise ValidationError(getattr(exc, "message_dict", exc.messages))
        return Response(ProcessReadSerializer(process, context={"request": request}).data, status=status.HTTP_201_CREATED)


class OffboardingDetailView(HRAPIView):
    def get_process(self, process_id):
        try:
            return process_queryset().get(pk=process_id)
        except OffboardingProcess.DoesNotExist:
            raise Http404

    def get(self, request, process_id):
        return Response(ProcessReadSerializer(self.get_process(process_id), context={"request": request}).data)

    def patch(self, request, process_id):
        process = self.get_process(process_id)
        serializer = ProcessUpdateSerializer(
            process,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        try:
            process = service.update_process(process_id, serializer.validated_data)
        except DjangoValidationError as exc:
            raise ValidationError(getattr(exc, "message_dict", exc.messages))
        process = self.get_process(process_id)
        return Response(ProcessReadSerializer(process, context={"request": request}).data)

    def delete(self, request, process_id):
        process = self.get_process(process_id)
        if process.status == OffboardingProcess.Status.IN_PROGRESS:
            raise ValidationError({
                "process": "Cancel an in-progress offboarding process before deleting it."
            })
        process.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)



class OffboardingTaskListView(HRAPIView):
    def get(self, request, process_id):
        try:
            tasks = OffboardingTask.objects.filter(process_id=process_id).select_related("process")
            if not tasks.exists():
                OffboardingProcess.objects.get(pk=process_id)
        except OffboardingProcess.DoesNotExist:
            raise Http404
        return Response(TaskReadSerializer(tasks, many=True, context={"request": request}).data)


class OffboardingTaskDetailView(HRAPIView):
    def get(self, request, task_id):
        try:
            task = OffboardingTask.objects.select_related("process").get(pk=task_id)
        except OffboardingTask.DoesNotExist:
            raise Http404
        return Response(TaskReadSerializer(task, context={"request": request}).data)


class OffboardingActionView(HRAPIView):
    action = None

    def post(self, request, process_id):
        try:
            if self.action == "complete":
                process = service.complete_process(process_id)
            else:
                process = service.cancel_process(process_id)
        except OffboardingProcess.DoesNotExist:
            raise Http404
        except DjangoValidationError as exc:
            raise ValidationError(getattr(exc, "message_dict", exc.messages))
        process = process_queryset().get(pk=process.pk)
        return Response(ProcessReadSerializer(process, context={"request": request}).data)


class OffboardingTaskActionView(HRAPIView):
    action = "complete"

    def post(self, request, task_id):
        try:
            if self.action == "reopen":
                task = service.reopen_task(task_id)
            else:
                task = service.complete_task(task_id, request.user)
        except OffboardingTask.DoesNotExist:
            raise Http404
        except DjangoValidationError as exc:
            raise ValidationError(getattr(exc, "message_dict", exc.messages))
        return Response(TaskReadSerializer(task, context={"request": request}).data)
