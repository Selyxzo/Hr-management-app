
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

    class Meta:
        model = RecruitmentEmail
        fields = [
            "id",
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
            "ai_confidence",
            "workflow_type",
            "workflow_record_id",
            "attachments",
            "created_at",
        ]

        read_only_fields = fields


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
    position_title = serializers.CharField(
        source="position.title",
        read_only=True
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
            "status",
            "ai_summary",
            "ai_match_score",
            "applied_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_candidate_name(self, obj):
        return f"{obj.candidate.first_name} {obj.candidate.last_name}".strip()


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
    position_id = serializers.IntegerField()


class ApplicationStatusSerializer(StrictSerializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
    description = serializers.CharField(
        required=False,
        allow_blank=True
    )


class CandidateNoteCreateSerializer(StrictSerializer):
    content = serializers.CharField()
