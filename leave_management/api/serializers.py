from rest_framework import serializers
from common.api import HypermediaModelSerializer, StrictSerializer

from employees.models import Employee
from leave_management.models import (
    LeaveApproval,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)


class LeaveTypeWriteSerializer(HypermediaModelSerializer):
    ALLOWED_FIELDS = {
        "name",
        "description",
        "is_paid",
        "requires_approval",
        "deducts_from_balance",
        "is_active",
    }

    class Meta:
        model = LeaveType
        fields = [
            "name",
            "description",
            "is_paid",
            "requires_approval",
            "deducts_from_balance",
            "is_active",
        ]

    def validate(self, attrs):
        unknown = set(getattr(self, "initial_data", {})) - self.ALLOWED_FIELDS
        if unknown:
            raise serializers.ValidationError(
                {field: "This field cannot be supplied." for field in sorted(unknown)}
            )
        return attrs


class LeaveTypeReadSerializer(HypermediaModelSerializer):
    class Meta:
        model = LeaveType
        fields = [
            "id",
            "name",
            "description",
            "is_paid",
            "requires_approval",
            "deducts_from_balance",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class LeaveRequestCreateSerializer(StrictSerializer):
    leave_type = serializers.PrimaryKeyRelatedField(
        queryset=LeaveType.objects.filter(is_active=True)
    )
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True)

    PROTECTED_FIELDS = {
        "employee",
        "employee_id",
        "status",
        "total_days",
        "reviewed_by",
        "reviewed_at",
    }

    def validate(self, attrs):
        supplied_protected = self.PROTECTED_FIELDS.intersection(
            getattr(self, "initial_data", {})
        )
        if supplied_protected:
            raise serializers.ValidationError(
                {
                    field: "This field is assigned by the server."
                    for field in sorted(supplied_protected)
                }
            )
        allowed_fields = {
            "leave_type",
            "start_date",
            "end_date",
            "reason",
        }
        unknown = set(getattr(self, "initial_data", {})) - allowed_fields
        if unknown:
            raise serializers.ValidationError(
                {field: "This field cannot be supplied." for field in sorted(unknown)}
            )
        if attrs["start_date"] > attrs["end_date"]:
            raise serializers.ValidationError(
                {"end_date": "End date cannot be before start date."}
            )
        return attrs


class LeaveRequestReadSerializer(HypermediaModelSerializer):
    employee_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    leave_type_name = serializers.CharField(
        source="leave_type.name",
        read_only=True,
    )
    reviewed_by_email = serializers.CharField(
        source="reviewed_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = LeaveRequest
        fields = [
            "id",
            "employee_id",
            "employee_name",
            "leave_type",
            "leave_type_name",
            "start_date",
            "end_date",
            "total_days",
            "reason",
            "status",
            "submitted_at",
            "reviewed_at",
            "reviewed_by",
            "reviewed_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}"


class LeaveReviewSerializer(StrictSerializer):
    comments = serializers.CharField(required=False, allow_blank=True)


class LeaveApprovalReadSerializer(HypermediaModelSerializer):
    approver_email = serializers.CharField(source="approver.email", read_only=True)

    class Meta:
        model = LeaveApproval
        fields = [
            "id",
            "leave_request",
            "approver",
            "approver_email",
            "decision",
            "comments",
            "created_at",
        ]
        read_only_fields = fields


class LeaveBalanceWriteSerializer(HypermediaModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=Employee.objects.all(),
        required=False,
    )
    leave_type_id = serializers.PrimaryKeyRelatedField(
        source="leave_type",
        queryset=LeaveType.objects.all(),
        required=False,
    )
    year = serializers.IntegerField(min_value=1, max_value=9999, required=False)
    allocated_days = serializers.IntegerField(
        min_value=0,
        max_value=32767,
        required=False,
    )

    class Meta:
        model = LeaveBalance
        fields = ["employee_id", "leave_type_id", "year", "allocated_days"]

    def validate(self, attrs):
        input_fields = set(getattr(self, "initial_data", {}))
        if self.instance is None:
            unknown = input_fields - {
                "employee_id",
                "leave_type_id",
                "year",
                "allocated_days",
            }
            if unknown:
                raise serializers.ValidationError(
                    {
                        field: "This field cannot be supplied."
                        for field in sorted(unknown)
                    }
                )
            required = {"employee", "leave_type", "year", "allocated_days"}
            missing = required - set(attrs)
            if missing:
                raise serializers.ValidationError(
                    {field: "This field is required." for field in sorted(missing)}
                )
        elif input_fields - {"allocated_days"}:
            raise serializers.ValidationError(
                "Only allocated_days can be changed on an existing balance."
            )
        return attrs


class LeaveBalanceReadSerializer(HypermediaModelSerializer):
    employee_name = serializers.SerializerMethodField()
    leave_type_name = serializers.CharField(
        source="leave_type.name",
        read_only=True,
    )
    available_days = serializers.IntegerField(read_only=True)

    class Meta:
        model = LeaveBalance
        fields = [
            "id",
            "employee",
            "employee_name",
            "leave_type",
            "leave_type_name",
            "year",
            "allocated_days",
            "used_days",
            "available_days",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}"
