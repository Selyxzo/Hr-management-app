
from rest_framework import serializers
from common.api import HypermediaModelSerializer, StrictSerializer

from recruitment.models import (
    JobPosition,
    Candidate,
    Application,
    RecruitmentEmail,
    EmailAttachment,
    CandidateNote,
    ApplicationActivity,
)
from employees.models import Employee
from leave_management.models import LeaveType


class JobPositionSerializer(HypermediaModelSerializer):

    class Meta:
        model = JobPosition
        fields = "__all__"
        read_only_fields = [
            "id",
            "created_by",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        title = attrs.get("title", getattr(self.instance, "title", ""))
        department = attrs.get("department", getattr(self.instance, "department", ""))
        if not title.strip():
            raise serializers.ValidationError({"title": "This field cannot be blank."})
        if not department.strip():
            raise serializers.ValidationError({"department": "This field cannot be blank."})
        for field in ("requirements", "responsibilities"):
            value = attrs.get(field, getattr(self.instance, field, []))
            if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                raise serializers.ValidationError({field: "Provide a list of non-empty strings."})
        salary_min = attrs.get(
            "salary_min",
            getattr(self.instance, "salary_min", None)
        )
        salary_max = attrs.get(
            "salary_max",
            getattr(self.instance, "salary_max", None)
        )

        if (
            salary_min is not None
            and salary_max is not None
            and salary_min > salary_max
        ):
            raise serializers.ValidationError({
                "salary_max": "Maximum salary cannot be lower than minimum salary."
            })

        return attrs


class CandidateSerializer(HypermediaModelSerializer):

    class Meta:
        model = Candidate
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "location",
            "linkedin_url",
            "source",
            "extracted_data",
            "ai_summary",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "extracted_data",
            "ai_summary",
            "created_at",
            "updated_at",
        ]

    def validate_email(self, value):
        value = value.strip().lower()

        queryset = Candidate.objects.filter(email__iexact=value)

        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
            raise serializers.ValidationError(
                "A candidate with this email already exists."
            )

        return value

    def validate(self, attrs):
        first_name = attrs.get("first_name", getattr(self.instance, "first_name", ""))
        last_name = attrs.get("last_name", getattr(self.instance, "last_name", ""))
        if not first_name.strip() and not last_name.strip():
            raise serializers.ValidationError({"first_name": "Provide at least a first or last name."})
        return attrs


class EmailAttachmentSerializer(HypermediaModelSerializer):

    class Meta:
        model = EmailAttachment
        fields = [
            "id",
            "original_filename",
            "mime_type",
            "file_size",
            "attachment_type",
            "file",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class RecruitmentEmailSerializer(HypermediaModelSerializer):

    attachments = EmailAttachmentSerializer(many=True, read_only=True)
    ai_suggestions = serializers.SerializerMethodField()

    class Meta:
        model = RecruitmentEmail
        fields = [
            "id",
            "source_provider",
            "source_reference",
            "gmail_message_id",
            "gmail_thread_id",
            "candidate",
            "application",
            "direction",
            "sender",
            "recipient",
            "subject",
            "body",
            "received_at",
            "classification",
            "processing_status",
            "ai_summary",
            "ai_review_note",
            "ai_confidence",
            "ai_suggestions",
            "workflow_type",
            "workflow_record_id",
            "is_archived",
            "archived_at",
            "attachments",
            "created_at",
        ]

        read_only_fields = fields

    def get_ai_suggestions(self, obj):
        metadata = obj.raw_metadata if isinstance(obj.raw_metadata, dict) else {}
        suggestions = metadata.get("ai_suggestions", {})
        return suggestions if isinstance(suggestions, dict) else {}


class ManualRecruitmentInputSerializer(StrictSerializer):
    subject = serializers.CharField(required=False, allow_blank=True, max_length=500)
    sender = serializers.EmailField(required=False, default="manual-upload@manual.invalid")
    recipient = serializers.EmailField(required=False, default="hr@workspace.local")
    body = serializers.CharField(required=False, allow_blank=True)
    classification_hint = serializers.ChoiceField(
        choices=[
            "APPLICATION",
            "LEAVE_REQUEST",
            "OFFBOARDING",
            "FOLLOW_UP",
            "INTERVIEW",
            "OTHER",
            "UNKNOWN",
        ],
        required=False,
        default="UNKNOWN",
    )
    force_hr_review = serializers.BooleanField(required=False, default=False)
    employee_id = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.filter(status=Employee.Status.ACTIVE),
        required=False,
        write_only=True,
    )

    def validate(self, attrs):
        return attrs


class EmailManualReviewSerializer(StrictSerializer):
    action = serializers.ChoiceField(choices=["APPLICATION", "LEAVE_REQUEST", "OFFBOARDING", "DISMISS"])
    candidate_email = serializers.EmailField(required=False)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=30)
    position_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee", queryset=Employee.objects.filter(status=Employee.Status.ACTIVE), required=False
    )
    leave_type_id = serializers.PrimaryKeyRelatedField(
        source="leave_type", queryset=LeaveType.objects.filter(is_active=True), required=False
    )
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    notification_date = serializers.DateField(required=False)
    last_working_day = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=5000)

    def validate(self, attrs):
        action = attrs["action"]
        allowed = {
            "APPLICATION": {"action", "candidate_email", "first_name", "last_name", "phone", "position_id"},
            "LEAVE_REQUEST": {"action", "employee_id", "leave_type_id", "start_date", "end_date", "reason"},
            "OFFBOARDING": {"action", "employee_id", "notification_date", "last_working_day", "reason"},
            "DISMISS": {"action"},
        }[action]
        extra = set(getattr(self, "initial_data", {})) - allowed
        if extra:
            raise serializers.ValidationError({key: "This field does not apply to the selected review action." for key in sorted(extra)})
        required = {
            "APPLICATION": {"candidate_email"},
            "LEAVE_REQUEST": {"employee_id", "leave_type_id", "start_date", "end_date"},
            "OFFBOARDING": {"employee_id", "notification_date", "last_working_day"},
            "DISMISS": set(),
        }[action]
        missing = required - set(getattr(self, "initial_data", {}))
        if missing:
            raise serializers.ValidationError({key: "This field is required for the selected review action." for key in sorted(missing)})
        if action == "APPLICATION" and not (attrs.get("first_name", "").strip() or attrs.get("last_name", "").strip()):
            raise serializers.ValidationError({"first_name": "Provide at least a first or last name."})
        if action == "LEAVE_REQUEST" and attrs["start_date"] > attrs["end_date"]:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        if action == "OFFBOARDING" and attrs["notification_date"] > attrs["last_working_day"]:
            raise serializers.ValidationError({"last_working_day": "Last working day cannot be before the notice date."})
        return attrs


class ApplicationActivitySerializer(HypermediaModelSerializer):
    actor_email = serializers.EmailField(
        source="actor.email",
        read_only=True,
        default=None
    )

    class Meta:
        model = ApplicationActivity
        fields = [
            "id",
            "actor",
            "actor_email",
            "action",
            "description",
            "old_status",
            "new_status",
            "created_at",
        ]
        read_only_fields = fields


class CandidateNoteSerializer(HypermediaModelSerializer):
    author_email = serializers.EmailField(
        source="author.email",
        read_only=True,
        default=None
    )

    class Meta:
        model = CandidateNote
        fields = [
            "id",
            "candidate",
            "author",
            "author_email",
            "content",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "candidate",
            "author",
            "author_email",
            "created_at",
        ]


class ApplicationListSerializer(HypermediaModelSerializer):
    candidate_name = serializers.SerializerMethodField()
    candidate_email = serializers.EmailField(
        source="candidate.email",
        read_only=True
    )
    position_title_suggestion = serializers.SerializerMethodField()
    hired_employee_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    position_title = serializers.CharField(
        source="position.title",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Application
        fields = [
            "id",
            "candidate",
            "candidate_name",
            "candidate_email",
            "position",
            "position_title",
            "position_title_suggestion",
            "hired_employee_id",
            "status",
            "ai_summary",
            "ai_match_score",
            "applied_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_candidate_name(self, obj):
        return f"{obj.candidate.first_name} {obj.candidate.last_name}".strip()

    def get_position_title_suggestion(self, obj):
        ai_analysis = obj.ai_analysis if isinstance(obj.ai_analysis, dict) else {}
        value = ai_analysis.get("position_title", "")
        return value if isinstance(value, str) else ""


class ApplicationDetailSerializer(ApplicationListSerializer):
    emails = RecruitmentEmailSerializer(many=True, read_only=True)
    activities = ApplicationActivitySerializer(many=True, read_only=True)

    class Meta(ApplicationListSerializer.Meta):
        fields = ApplicationListSerializer.Meta.fields + [
            "ai_analysis",
            "emails",
            "activities",
        ]


class ApplicationCreateSerializer(StrictSerializer):
    candidate_id = serializers.UUIDField()
    position_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)

    def validate_position_id(self, value):
        if value is not None and not JobPosition.objects.filter(
            pk=value, status=JobPosition.Status.OPEN
        ).exists():
            raise serializers.ValidationError("Select an open position, or leave this blank.")
        return value


class ApplicationPositionSerializer(StrictSerializer):
    position_id = serializers.PrimaryKeyRelatedField(
        source="position",
        queryset=JobPosition.objects.filter(status=JobPosition.Status.OPEN),
        required=True,
        allow_null=True,
    )


class ApplicationStatusSerializer(StrictSerializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
    description = serializers.CharField(
        required=False,
        allow_blank=True
    )
    position_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    position_title = serializers.CharField(required=False, allow_blank=True, max_length=150)
    department = serializers.CharField(required=False, allow_blank=True, max_length=100)
    employment_type = serializers.ChoiceField(
        choices=Employee.EmploymentType.choices,
        required=False,
        default=Employee.EmploymentType.FULL_TIME,
    )
    hire_date = serializers.DateField(required=False)
    salary = serializers.DecimalField(
        required=False,
        allow_null=True,
        max_digits=12,
        decimal_places=2,
        min_value=0,
    )

    def validate(self, attrs):
        return attrs


class CandidateNoteCreateSerializer(StrictSerializer):
    content = serializers.CharField()
