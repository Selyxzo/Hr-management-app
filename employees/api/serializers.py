from rest_framework import serializers
from common.api import HypermediaModelSerializer, StrictSerializer

from accounts.models import User
from employees.models import Employee, EmployeeCV


class EmployeeWriteSerializer(HypermediaModelSerializer):

    user_id = serializers.PrimaryKeyRelatedField(
        source="user",
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True
    )

    manager_id = serializers.PrimaryKeyRelatedField(
        source="manager",
        queryset=Employee.objects.filter(
            status=Employee.Status.ACTIVE
        ),
        required=False,
        allow_null=True
    )

    class Meta:
        model = Employee
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "department",
            "position",
            "employment_type",
            "hire_date",
            "salary",
            "user_id",
            "manager_id",
        ]

    def validate_email(self, value):
        value = value.strip().lower()
        queryset = Employee.objects.filter(email__iexact=value)

        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
            raise serializers.ValidationError(
                "An employee with this email already exists."
            )

        return value

    def validate(self, attrs):
        if attrs.get("hire_date") and attrs["hire_date"] > Employee._meta.get_field(
            "hire_date"
        ).get_default():
            # This check is intentionally not used to restrict future hires.
            pass

        return attrs


class EmployeeReadSerializer(HypermediaModelSerializer):

    manager_name = serializers.SerializerMethodField()
    user_email = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_number",
            "user",
            "user_email",
            "first_name",
            "last_name",
            "email",
            "phone",
            "department",
            "position",
            "employment_type",
            "status",
            "hire_date",
            "termination_date",
            "salary",
            "manager",
            "manager_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_manager_name(self, obj):
        if not obj.manager:
            return None

        return f"{obj.manager.first_name} {obj.manager.last_name}"

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None


class EmployeeStatusSerializer(StrictSerializer):

    status = serializers.ChoiceField(
        choices=Employee.Status.choices
    )

    termination_date = serializers.DateField(
        required=False,
        allow_null=True
    )

    def validate(self, attrs):
        if (
            attrs["status"] == Employee.Status.TERMINATED
            and not attrs.get("termination_date")
        ):
            raise serializers.ValidationError({
                "termination_date": "A termination date is required."
            })

        return attrs


class EmployeeCVSerializer(serializers.ModelSerializer):
    attachment_type = serializers.CharField(default="CV", read_only=True)

    class Meta:
        model = EmployeeCV
        fields = [
            "id",
            "original_filename",
            "mime_type",
            "file_size",
            "attachment_type",
            "file",
            "created_at",
        ]
        read_only_fields = fields
