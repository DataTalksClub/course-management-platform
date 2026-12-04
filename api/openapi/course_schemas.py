from courses.models.course import (
    Course,
    CourseRegistration,
    EmailCampaign,
    RegistrationCampaign,
)

from .primitives import (
    JSON,
    array_of,
    model_object_schema,
    model_properties,
    ref,
)

COURSE_SUMMARY_REF = ref("CourseSummary")
COURSES_ARRAY = array_of(COURSE_SUMMARY_REF)
HOMEWORK_SUMMARY_REF = ref("HomeworkSummary")
HOMEWORK_SUMMARY_ARRAY = array_of(HOMEWORK_SUMMARY_REF)
PROJECT_SUMMARY_REF = ref("ProjectSummary")
PROJECT_SUMMARY_ARRAY = array_of(PROJECT_SUMMARY_REF)
REGISTRATION_CAMPAIGN_REF = ref("RegistrationCampaign")
REGISTRATION_CAMPAIGN_ARRAY = array_of(REGISTRATION_CAMPAIGN_REF)
EMAIL_CAMPAIGN_REF = ref("EmailCampaign")
EMAIL_CAMPAIGN_ARRAY = array_of(EMAIL_CAMPAIGN_REF)
REGISTRATION_COUNT_REF = ref("RegistrationCount")
REGISTRATION_COUNT_ARRAY = array_of(REGISTRATION_COUNT_REF)
REGISTRATION_STATS_REF = ref("RegistrationStats")
COURSE_REGISTRATION_REF = ref("CourseRegistration")
COURSE_REGISTRATION_ARRAY = array_of(COURSE_REGISTRATION_REF)

COURSE_SUMMARY_SCHEMA = model_object_schema(
    Course,
    [
        "slug",
        "title",
        "description",
        "start_date",
        "starts_at",
        "end_date",
        "registration_url",
        "github_repo_url",
        "finished",
        "visible",
    ],
    required_fields=["slug", "title", "description", "finished"],
)
COURSE_CREATE_SCHEMA = model_object_schema(
    Course,
    [
        "slug",
        "title",
        "description",
        "start_date",
        "starts_at",
        "end_date",
        "registration_url",
        "github_repo_url",
        "social_media_hashtag",
        "faq_document_url",
        "min_projects_to_pass",
        "homework_problems_comments_field",
        "project_passing_score",
        "finished",
        "visible",
    ],
    required_fields=["slug", "title"],
)
COURSE_PATCH_PROPERTIES = model_properties(
    Course,
    [
        "title",
        "description",
        "start_date",
        "starts_at",
        "end_date",
        "registration_url",
        "github_repo_url",
        "social_media_hashtag",
        "faq_document_url",
        "min_projects_to_pass",
        "homework_problems_comments_field",
        "project_passing_score",
        "finished",
        "visible",
    ],
)
COURSE_DETAIL_EXTRA_PROPERTIES = {
    "homeworks": HOMEWORK_SUMMARY_ARRAY,
    "projects": PROJECT_SUMMARY_ARRAY,
}
COURSE_DETAIL_SCHEMA = model_object_schema(
    Course,
    [
        "slug",
        "title",
        "description",
        "start_date",
        "starts_at",
        "end_date",
        "registration_url",
        "github_repo_url",
        "finished",
        "visible",
        "social_media_hashtag",
        "faq_document_url",
        "min_projects_to_pass",
        "homework_problems_comments_field",
        "project_passing_score",
    ],
    extra_properties=COURSE_DETAIL_EXTRA_PROPERTIES,
)
REGISTRATION_CAMPAIGN_BASE_PROPERTIES = model_properties(
    RegistrationCampaign,
    [
        "slug",
        "title",
        "edition_label",
        "is_active",
        "marketing_markdown",
        "meta_description",
        "hero_image_url",
        "video_url",
    ],
)
REGISTRATION_CAMPAIGN_CURRENT_COURSE_SCHEMA = {
    "type": ["string", "null"],
    "description": "Slug of the currently promoted course.",
}
REGISTRATION_CAMPAIGN_CURRENT_COURSE_INPUT_SCHEMA = {
    "type": ["string", "null"],
}
REGISTRATION_CAMPAIGN_PROPERTIES = {
    **REGISTRATION_CAMPAIGN_BASE_PROPERTIES,
    "current_course": REGISTRATION_CAMPAIGN_CURRENT_COURSE_SCHEMA,
}
REGISTRATION_CAMPAIGN_INPUT_PROPERTIES = {
    **REGISTRATION_CAMPAIGN_BASE_PROPERTIES,
    "current_course": REGISTRATION_CAMPAIGN_CURRENT_COURSE_INPUT_SCHEMA,
}
EMAIL_CAMPAIGN_EXTRA_PROPERTIES = {
    "registration_campaign": {
        "type": "string",
        "description": "Slug of the parent registration campaign.",
    },
}
EMAIL_CAMPAIGN_SCHEMA = model_object_schema(
    EmailCampaign,
    ["id", "subject", "preview_text", "body_markdown", "status"],
    extra_properties=EMAIL_CAMPAIGN_EXTRA_PROPERTIES,
)
EMAIL_CAMPAIGN_INPUT_PROPERTIES = model_properties(
    EmailCampaign,
    ["subject", "preview_text", "body_markdown"],
)
COURSE_REGISTRATION_EXTRA_PROPERTIES = {
    "campaign": {"type": "string"},
    "course": {"type": ["string", "null"]},
    "role_display": {"type": "string"},
}
COURSE_REGISTRATION_SCHEMA = model_object_schema(
    CourseRegistration,
    [
        "id",
        "email",
        "name",
        "company_name",
        "country",
        "region",
        "role",
        "comment",
        "linkedin_url",
        "github_url",
        "accepted_newsletter",
        "accepted_nebius_sharing",
        "auto_approved_at",
        "created_at",
    ],
    extra_properties=COURSE_REGISTRATION_EXTRA_PROPERTIES,
)
COURSE_REGISTRATION_CREATE_ITEM_SCHEMA = model_object_schema(
    CourseRegistration,
    [
        "email",
        "name",
        "company_name",
        "country",
        "role",
        "comment",
        "accepted_newsletter",
    ],
    required_fields=["email"],
)
COURSE_REGISTRATION_PATCH_SCHEMA = model_object_schema(
    CourseRegistration,
    [
        "name",
        "company_name",
        "country",
        "role",
        "comment",
        "accepted_newsletter",
    ],
)
COURSE_REGISTRATIONS_BULK_CREATE_SCHEMA = {
    "type": "object",
    "required": ["registrations"],
    "properties": {
        "registrations": array_of(COURSE_REGISTRATION_CREATE_ITEM_SCHEMA),
    },
}
COURSE_REGISTRATION_CREATE_RESULT_SCHEMA = {
    "type": "object",
    "required": ["status"],
    "properties": {
        "status": {
            "type": "string",
            "enum": ["created", "skipped", "error"],
        },
        "email": {"type": "string"},
        "id": {"type": "integer"},
        "reason": {"type": "string"},
        "errors": JSON,
    },
}
COURSE_REGISTRATIONS_BULK_CREATE_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "created": {"type": "integer"},
        "skipped": {"type": "integer"},
        "errors": {"type": "integer"},
        "results": array_of(COURSE_REGISTRATION_CREATE_RESULT_SCHEMA),
    },
}
COURSE_REGISTRATION_CHANGE_EMAIL_SCHEMA = {
    "type": "object",
    "required": ["email"],
    "properties": {
        "email": {"type": "string"},
        "update_user": {"type": "boolean", "default": True},
        "dry_run": {"type": "boolean", "default": False},
    },
}
COURSE_REGISTRATION_CHANGE_EMAIL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "applied": {"type": "boolean"},
        "old_email": {"type": "string"},
        "new_email": {"type": "string"},
        "user_id": {"type": "integer", "nullable": True},
        "user_action": {"type": "string"},
        "enrollment_id": {"type": "integer", "nullable": True},
        "enrollment_created": {"type": "boolean"},
        "emails_queued": {"type": "integer"},
        "registration": COURSE_REGISTRATION_REF,
    },
}
COURSE_REGISTRATIONS_APPROVE_BATCH_SCHEMA = {
    "type": "object",
    "required": ["ids"],
    "properties": {
        "ids": array_of({"type": "integer"}),
    },
}
COURSE_REGISTRATIONS_APPROVE_BATCH_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "approved": array_of(COURSE_REGISTRATION_REF),
        "skipped": array_of(
            {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "reason": {"type": "string"},
                },
            }
        ),
    },
}
COURSE_REGISTRATIONS_REJECT_BATCH_SCHEMA = {
    "type": "object",
    "required": ["ids"],
    "properties": {
        "ids": array_of({"type": "integer"}),
        "custom_message": {"type": "string"},
    },
}
COURSE_REGISTRATIONS_REJECT_BATCH_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "rejected": array_of(COURSE_REGISTRATION_REF),
        "skipped": array_of(
            {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "reason": {"type": "string"},
                },
            }
        ),
    },
}

COURSE_REGISTRATION_REASSIGN_COURSE_SCHEMA = {
    "type": "object",
    "required": ["to_course"],
    "additionalProperties": False,
    "properties": {
        "from_course": {"type": ["string", "null"]},
        "to_course": {"type": ["string", "null"]},
        "created_from": {"type": ["string", "null"], "format": "date-time"},
        "created_before": {"type": ["string", "null"], "format": "date-time"},
        "registration_ids": {
            "type": ["array", "null"],
            "items": {"type": "integer"},
        },
        "reconcile_relay": {"type": "boolean", "default": True},
        "dry_run": {"type": "boolean", "default": True},
    },
}

COURSE_REGISTRATION_REASSIGN_COURSE_RESULT_SCHEMA = {
    "type": "object",
    "required": [
        "applied",
        "campaign",
        "from_course",
        "to_course",
        "campaign_total",
        "matched_count",
        "eligible_count",
        "reassigned_count",
        "retained_count",
        "target_count_before",
        "target_count_after",
        "relay_removed_count",
        "relay_upserted_count",
        "relay_skipped_count",
        "relay_events_queued",
        "emails_queued",
    ],
    "properties": {
        "applied": {"type": "boolean"},
        "campaign": {"type": "string"},
        "from_course": {"type": ["string", "null"]},
        "to_course": {"type": ["string", "null"]},
        "campaign_total": {"type": "integer"},
        "matched_count": {"type": "integer"},
        "eligible_count": {"type": "integer"},
        "reassigned_count": {"type": "integer"},
        "retained_count": {"type": "integer"},
        "target_count_before": {"type": "integer"},
        "target_count_after": {"type": "integer"},
        "relay_removed_count": {"type": "integer"},
        "relay_upserted_count": {"type": "integer"},
        "relay_skipped_count": {"type": "integer"},
        "relay_events_queued": {"type": "integer"},
        "emails_queued": {"type": "integer"},
    },
}

COURSE_SCHEMAS = {
    "Error": {
        "type": "object",
        "required": ["error"],
        "properties": {
            "error": {"type": "string"},
            "code": {"type": "string"},
            "details": JSON,
        },
    },
    "Deleted": {
        "type": "object",
        "required": ["deleted"],
        "properties": {"deleted": {"type": "boolean"}},
    },
    "Health": {
        "type": "object",
        "required": ["status", "version"],
        "properties": {
            "status": {"type": "string"},
            "version": {"type": "string"},
        },
    },
    "CourseSummary": COURSE_SUMMARY_SCHEMA,
    "CoursesList": {
        "type": "object",
        "required": ["courses"],
        "properties": {"courses": COURSES_ARRAY},
    },
    "CourseCreate": COURSE_CREATE_SCHEMA,
    "CoursePatch": {
        "type": "object",
        "additionalProperties": False,
        "properties": COURSE_PATCH_PROPERTIES,
    },
    "CourseDetail": COURSE_DETAIL_SCHEMA,
    "RegistrationCampaign": {
        "type": "object",
        "properties": REGISTRATION_CAMPAIGN_PROPERTIES,
    },
    "RegistrationCampaignCreate": {
        "type": "object",
        "required": ["slug", "title"],
        "additionalProperties": False,
        "properties": REGISTRATION_CAMPAIGN_INPUT_PROPERTIES,
    },
    "RegistrationCampaignPatch": {
        "type": "object",
        "additionalProperties": False,
        "properties": REGISTRATION_CAMPAIGN_INPUT_PROPERTIES,
    },
    "RegistrationCampaignsList": {
        "type": "object",
        "required": ["registration_campaigns"],
        "properties": {
            "registration_campaigns": REGISTRATION_CAMPAIGN_ARRAY,
        },
    },
    "CourseRegistration": COURSE_REGISTRATION_SCHEMA,
    "RegistrationCount": {
        "type": "object",
        "properties": {
            "value": {"type": "string"},
            "count": {"type": "integer"},
        },
    },
    "RegistrationStats": {
        "type": "object",
        "properties": {
            "total": {"type": "integer"},
            "by_role": REGISTRATION_COUNT_ARRAY,
            "by_country": REGISTRATION_COUNT_ARRAY,
            "by_region": REGISTRATION_COUNT_ARRAY,
        },
    },
    "RegistrationCampaignRegistrations": {
        "type": "object",
        "properties": {
            "campaign": REGISTRATION_CAMPAIGN_REF,
            "stats": REGISTRATION_STATS_REF,
            "count": {
                "type": "integer",
                "description": "Registrations matching the filters.",
            },
            "limit": {"type": "integer"},
            "offset": {"type": "integer"},
            "registrations": COURSE_REGISTRATION_ARRAY,
        },
    },
    "EmailCampaign": EMAIL_CAMPAIGN_SCHEMA,
    "EmailCampaignCreate": {
        "type": "object",
        "required": ["subject"],
        "additionalProperties": False,
        "properties": EMAIL_CAMPAIGN_INPUT_PROPERTIES,
    },
    "EmailCampaignsList": {
        "type": "object",
        "required": ["email_campaigns"],
        "properties": {
            "email_campaigns": EMAIL_CAMPAIGN_ARRAY,
        },
    },
    "CourseRegistrationsBulkCreate": COURSE_REGISTRATIONS_BULK_CREATE_SCHEMA,
    "CourseRegistrationsBulkCreateResult": (
        COURSE_REGISTRATIONS_BULK_CREATE_RESULT_SCHEMA
    ),
    "CourseRegistrationsApproveBatch": (
        COURSE_REGISTRATIONS_APPROVE_BATCH_SCHEMA
    ),
    "CourseRegistrationsApproveBatchResult": (
        COURSE_REGISTRATIONS_APPROVE_BATCH_RESULT_SCHEMA
    ),
    "CourseRegistrationsRejectBatch": (
        COURSE_REGISTRATIONS_REJECT_BATCH_SCHEMA
    ),
    "CourseRegistrationsRejectBatchResult": (
        COURSE_REGISTRATIONS_REJECT_BATCH_RESULT_SCHEMA
    ),
    "CourseRegistrationPatch": COURSE_REGISTRATION_PATCH_SCHEMA,
    "CourseRegistrationChangeEmail": COURSE_REGISTRATION_CHANGE_EMAIL_SCHEMA,
    "CourseRegistrationChangeEmailResult": (
        COURSE_REGISTRATION_CHANGE_EMAIL_RESULT_SCHEMA
    ),
    "CourseRegistrationReassignCourse": (
        COURSE_REGISTRATION_REASSIGN_COURSE_SCHEMA
    ),
    "CourseRegistrationReassignCourseResult": (
        COURSE_REGISTRATION_REASSIGN_COURSE_RESULT_SCHEMA
    ),
}
