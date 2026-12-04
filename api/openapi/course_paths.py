from .primitives import (
    OperationData,
    operation,
    ref,
    request_body,
    response,
    schema_response,
)


COURSES_LIST_REF = ref("CoursesList")
COURSE_DETAIL_REF = ref("CourseDetail")
COURSE_CREATE_REF = ref("CourseCreate")
COURSE_PATCH_REF = ref("CoursePatch")
REGISTRATION_CAMPAIGNS_LIST_REF = ref("RegistrationCampaignsList")
REGISTRATION_CAMPAIGN_REF = ref("RegistrationCampaign")
REGISTRATION_CAMPAIGN_CREATE_REF = ref("RegistrationCampaignCreate")
REGISTRATION_CAMPAIGN_PATCH_REF = ref("RegistrationCampaignPatch")
REGISTRATION_CAMPAIGN_REGISTRATIONS_REF = ref(
    "RegistrationCampaignRegistrations"
)
EMAIL_CAMPAIGNS_LIST_REF = ref("EmailCampaignsList")
EMAIL_CAMPAIGN_REF = ref("EmailCampaign")
EMAIL_CAMPAIGN_CREATE_REF = ref("EmailCampaignCreate")
COURSE_REGISTRATIONS_BULK_CREATE_REF = ref("CourseRegistrationsBulkCreate")
COURSE_REGISTRATIONS_BULK_CREATE_RESULT_REF = ref(
    "CourseRegistrationsBulkCreateResult"
)
COURSE_REGISTRATIONS_APPROVE_BATCH_REF = ref("CourseRegistrationsApproveBatch")
COURSE_REGISTRATIONS_APPROVE_BATCH_RESULT_REF = ref(
    "CourseRegistrationsApproveBatchResult"
)
COURSE_REGISTRATIONS_REJECT_BATCH_REF = ref("CourseRegistrationsRejectBatch")
COURSE_REGISTRATIONS_REJECT_BATCH_RESULT_REF = ref(
    "CourseRegistrationsRejectBatchResult"
)
COURSE_REGISTRATION_REF = ref("CourseRegistration")
COURSE_REGISTRATION_PATCH_REF = ref("CourseRegistrationPatch")
ERROR_REF = ref("Error")
COURSES_LIST_SUCCESS_RESPONSE = response("Course list", COURSES_LIST_REF)
COURSES_CREATE_SUCCESS_RESPONSE = response(
    "Created course",
    COURSE_DETAIL_REF,
)
INVALID_REQUEST_RESPONSE = response("Invalid request", ERROR_REF)
COURSE_DETAIL_SUCCESS_RESPONSE = response("Course details", COURSE_DETAIL_REF)
COURSE_NOT_FOUND_RESPONSE = response("Course not found", ERROR_REF)
COURSE_PATCH_SUCCESS_RESPONSE = response("Updated course", COURSE_DETAIL_REF)
INVALID_FIELD_RESPONSE = response("Invalid field", ERROR_REF)
REGISTRATION_CAMPAIGNS_LIST_SUCCESS_RESPONSE = response(
    "Registration campaign list",
    REGISTRATION_CAMPAIGNS_LIST_REF,
)
REGISTRATION_CAMPAIGN_CREATE_SUCCESS_RESPONSE = response(
    "Created registration campaign",
    REGISTRATION_CAMPAIGN_REF,
)
REGISTRATION_CAMPAIGN_DETAIL_SUCCESS_RESPONSE = response(
    "Registration campaign",
    REGISTRATION_CAMPAIGN_REF,
)
REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE = response(
    "Registration campaign not found",
    ERROR_REF,
)
REGISTRATION_CAMPAIGN_PATCH_SUCCESS_RESPONSE = response(
    "Updated registration campaign",
    REGISTRATION_CAMPAIGN_REF,
)
REGISTRATION_CAMPAIGN_REGISTRATIONS_SUCCESS_RESPONSE = response(
    "Registration campaign registrations",
    REGISTRATION_CAMPAIGN_REGISTRATIONS_REF,
)
EMAIL_CAMPAIGNS_LIST_SUCCESS_RESPONSE = response(
    "Email campaign list",
    EMAIL_CAMPAIGNS_LIST_REF,
)
EMAIL_CAMPAIGN_CREATE_SUCCESS_RESPONSE = response(
    "Created email campaign",
    EMAIL_CAMPAIGN_REF,
)
COURSE_REGISTRATIONS_BULK_CREATE_SUCCESS_RESPONSE = response(
    "Bulk registration creation results",
    COURSE_REGISTRATIONS_BULK_CREATE_RESULT_REF,
)
COURSE_REGISTRATION_DETAIL_SUCCESS_RESPONSE = response(
    "Registration",
    COURSE_REGISTRATION_REF,
)
COURSE_REGISTRATION_PATCH_SUCCESS_RESPONSE = response(
    "Updated registration",
    COURSE_REGISTRATION_REF,
)
COURSE_REGISTRATION_NOT_FOUND_RESPONSE = response(
    "Registration not found",
    ERROR_REF,
)

COURSES_LIST_RESPONSES = {
    "200": COURSES_LIST_SUCCESS_RESPONSE,
}
COURSES_LIST_DATA = OperationData(
    "api_courses_list",
    ["Courses"],
    "List courses",
    COURSES_LIST_RESPONSES,
)
COURSES_LIST_OPERATION = operation(COURSES_LIST_DATA)

COURSES_CREATE_RESPONSES = {
    "201": COURSES_CREATE_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
}
COURSES_CREATE_BODY = request_body(COURSE_CREATE_REF)
COURSES_CREATE_DATA = OperationData(
    "api_courses_list",
    ["Courses"],
    "Create course",
    COURSES_CREATE_RESPONSES,
    body=COURSES_CREATE_BODY,
)
COURSES_CREATE_OPERATION = operation(COURSES_CREATE_DATA)

COURSE_DETAIL_RESPONSES = {
    "200": COURSE_DETAIL_SUCCESS_RESPONSE,
    "404": COURSE_NOT_FOUND_RESPONSE,
}
COURSE_DETAIL_DATA = OperationData(
    "api_course_detail",
    ["Courses"],
    "Get course details",
    COURSE_DETAIL_RESPONSES,
)
COURSE_DETAIL_OPERATION = operation(COURSE_DETAIL_DATA)

COURSE_PATCH_RESPONSES = {
    "200": COURSE_PATCH_SUCCESS_RESPONSE,
    "400": INVALID_FIELD_RESPONSE,
    "404": COURSE_NOT_FOUND_RESPONSE,
}
COURSE_PATCH_BODY = request_body(COURSE_PATCH_REF)
COURSE_PATCH_DATA = OperationData(
    "api_course_detail",
    ["Courses"],
    "Update course",
    COURSE_PATCH_RESPONSES,
    body=COURSE_PATCH_BODY,
)
COURSE_PATCH_OPERATION = operation(COURSE_PATCH_DATA)

REGISTRATION_CAMPAIGNS_RESPONSES = {
    "200": REGISTRATION_CAMPAIGNS_LIST_SUCCESS_RESPONSE,
}
REGISTRATION_CAMPAIGNS_DATA = OperationData(
    "api_registration_campaigns",
    ["Registration Campaigns"],
    "List registration campaigns",
    REGISTRATION_CAMPAIGNS_RESPONSES,
)
REGISTRATION_CAMPAIGNS_OPERATION = operation(REGISTRATION_CAMPAIGNS_DATA)

REGISTRATION_CAMPAIGN_CREATE_RESPONSES = {
    "201": REGISTRATION_CAMPAIGN_CREATE_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
}
REGISTRATION_CAMPAIGN_CREATE_BODY = request_body(
    REGISTRATION_CAMPAIGN_CREATE_REF
)
REGISTRATION_CAMPAIGN_CREATE_DATA = OperationData(
    "api_registration_campaigns",
    ["Registration Campaigns"],
    "Create registration campaign",
    REGISTRATION_CAMPAIGN_CREATE_RESPONSES,
    body=REGISTRATION_CAMPAIGN_CREATE_BODY,
)
REGISTRATION_CAMPAIGN_CREATE_OPERATION = operation(
    REGISTRATION_CAMPAIGN_CREATE_DATA
)

REGISTRATION_CAMPAIGN_DETAIL_RESPONSES = {
    "200": REGISTRATION_CAMPAIGN_DETAIL_SUCCESS_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
REGISTRATION_CAMPAIGN_DETAIL_DATA = OperationData(
    "api_registration_campaign_detail",
    ["Registration Campaigns"],
    "Get registration campaign",
    REGISTRATION_CAMPAIGN_DETAIL_RESPONSES,
)
REGISTRATION_CAMPAIGN_DETAIL_OPERATION = operation(
    REGISTRATION_CAMPAIGN_DETAIL_DATA
)

REGISTRATION_CAMPAIGN_PATCH_RESPONSES = {
    "200": REGISTRATION_CAMPAIGN_PATCH_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
REGISTRATION_CAMPAIGN_PATCH_BODY = request_body(
    REGISTRATION_CAMPAIGN_PATCH_REF
)
REGISTRATION_CAMPAIGN_PATCH_DATA = OperationData(
    "api_registration_campaign_detail",
    ["Registration Campaigns"],
    "Update registration campaign",
    REGISTRATION_CAMPAIGN_PATCH_RESPONSES,
    body=REGISTRATION_CAMPAIGN_PATCH_BODY,
)
REGISTRATION_CAMPAIGN_PATCH_OPERATION = operation(
    REGISTRATION_CAMPAIGN_PATCH_DATA
)

REGISTRATION_CAMPAIGN_REGISTRATIONS_RESPONSES = {
    "200": REGISTRATION_CAMPAIGN_REGISTRATIONS_SUCCESS_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
REGISTRATION_CAMPAIGN_REGISTRATIONS_DATA = OperationData(
    "api_registration_campaign_registrations",
    ["Registration Campaigns"],
    "List registration campaign registrations and stats",
    REGISTRATION_CAMPAIGN_REGISTRATIONS_RESPONSES,
    parameters=[
        {"name": name, "in": "query", "required": False, "schema": schema}
        for name, schema in (
            ("q", {"type": "string"}),
            ("role", {"type": "string"}),
            ("country", {"type": "string"}),
            ("region", {"type": "string"}),
            ("status", {"type": "string"}),
            ("accepted_nebius_sharing", {"type": "boolean"}),
            ("limit", {"type": "integer", "default": 100, "maximum": 500}),
            ("offset", {"type": "integer", "default": 0, "minimum": 0}),
        )
    ],
    description=(
        "Newest first (created_at, then id). Page through every match with "
        "offset until offset reaches count. Requires a staff token."
    ),
)
REGISTRATION_CAMPAIGN_REGISTRATIONS_OPERATION = operation(
    REGISTRATION_CAMPAIGN_REGISTRATIONS_DATA
)

EMAIL_CAMPAIGNS_RESPONSES = {
    "200": EMAIL_CAMPAIGNS_LIST_SUCCESS_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
EMAIL_CAMPAIGNS_DATA = OperationData(
    "api_registration_campaign_emails",
    ["Registration Campaigns"],
    "List email campaigns for a registration campaign",
    EMAIL_CAMPAIGNS_RESPONSES,
    description=(
        "Lists the draft/synced/queued/cancelled email campaigns for a "
        "registration campaign. Requires a staff token."
    ),
)
EMAIL_CAMPAIGNS_OPERATION = operation(EMAIL_CAMPAIGNS_DATA)

EMAIL_CAMPAIGN_CREATE_RESPONSES = {
    "201": EMAIL_CAMPAIGN_CREATE_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
EMAIL_CAMPAIGN_CREATE_BODY = request_body(EMAIL_CAMPAIGN_CREATE_REF)
EMAIL_CAMPAIGN_CREATE_DATA = OperationData(
    "api_registration_campaign_emails",
    ["Registration Campaigns"],
    "Create an email campaign",
    EMAIL_CAMPAIGN_CREATE_RESPONSES,
    body=EMAIL_CAMPAIGN_CREATE_BODY,
    description=(
        "Creates a draft email campaign under a registration campaign. "
        "This only defines content (subject/preview_text/body_markdown) — "
        "sending (sync/preview/test send/queue) is only available from the "
        "cadmin web interface, never via this API. Requires a staff token."
    ),
)
EMAIL_CAMPAIGN_CREATE_OPERATION = operation(EMAIL_CAMPAIGN_CREATE_DATA)

COURSE_REGISTRATIONS_BULK_CREATE_RESPONSES = {
    "201": COURSE_REGISTRATIONS_BULK_CREATE_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
COURSE_REGISTRATIONS_BULK_CREATE_BODY = request_body(
    COURSE_REGISTRATIONS_BULK_CREATE_REF
)
COURSE_REGISTRATIONS_BULK_CREATE_DATA = OperationData(
    "api_registration_campaign_registrations",
    ["Registration Campaigns"],
    "Bulk create registrations for a campaign",
    COURSE_REGISTRATIONS_BULK_CREATE_RESPONSES,
    body=COURSE_REGISTRATIONS_BULK_CREATE_BODY,
    description=(
        "Creates registrations from a list of {email, name, company_name, "
        "country, role, comment, accepted_newsletter} objects. Existing "
        "campaign+email registrations are skipped, not overwritten. "
        "Requires a staff token."
    ),
)
COURSE_REGISTRATIONS_BULK_CREATE_OPERATION = operation(
    COURSE_REGISTRATIONS_BULK_CREATE_DATA
)

COURSE_REGISTRATIONS_APPROVE_BATCH_RESPONSES = {
    "200": response(
        "Bulk registration approval results",
        COURSE_REGISTRATIONS_APPROVE_BATCH_RESULT_REF,
    ),
    "400": INVALID_REQUEST_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
COURSE_REGISTRATIONS_APPROVE_BATCH_BODY = request_body(
    COURSE_REGISTRATIONS_APPROVE_BATCH_REF
)
COURSE_REGISTRATIONS_APPROVE_BATCH_DATA = OperationData(
    "api_registration_campaign_approve_batch",
    ["Registration Campaigns"],
    "Bulk approve pending registrations for a campaign",
    COURSE_REGISTRATIONS_APPROVE_BATCH_RESPONSES,
    body=COURSE_REGISTRATIONS_APPROVE_BATCH_BODY,
    description=(
        "Approves up to 100 pending registrations (by id) with the normal "
        "approve path: each approval queues the applicant decision email "
        "and awards referral points. Already-approved ids are reported as "
        "approved without re-sending anything; unknown or non-pending ids "
        "are reported as skipped. Requires a staff token."
    ),
)
COURSE_REGISTRATIONS_APPROVE_BATCH_OPERATION = operation(
    COURSE_REGISTRATIONS_APPROVE_BATCH_DATA
)

COURSE_REGISTRATIONS_REJECT_BATCH_RESPONSES = {
    "200": response(
        "Bulk registration rejection results",
        COURSE_REGISTRATIONS_REJECT_BATCH_RESULT_REF,
    ),
    "400": INVALID_REQUEST_RESPONSE,
    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
}
COURSE_REGISTRATIONS_REJECT_BATCH_BODY = request_body(
    COURSE_REGISTRATIONS_REJECT_BATCH_REF
)
COURSE_REGISTRATIONS_REJECT_BATCH_DATA = OperationData(
    "api_registration_campaign_reject_batch",
    ["Registration Campaigns"],
    "Bulk reject pending registrations for a campaign",
    COURSE_REGISTRATIONS_REJECT_BATCH_RESPONSES,
    body=COURSE_REGISTRATIONS_REJECT_BATCH_BODY,
    description=(
        "Rejects up to 100 pending registrations (by id) with the normal "
        "reject path: each rejection queues the applicant decision email. "
        "Already-rejected ids are reported as rejected without re-sending "
        "anything; unknown or non-pending ids are reported as skipped. "
        "Requires a staff token."
    ),
)
COURSE_REGISTRATIONS_REJECT_BATCH_OPERATION = operation(
    COURSE_REGISTRATIONS_REJECT_BATCH_DATA
)

COURSE_REGISTRATION_DETAIL_RESPONSES = {
    "200": COURSE_REGISTRATION_DETAIL_SUCCESS_RESPONSE,
    "404": COURSE_REGISTRATION_NOT_FOUND_RESPONSE,
}
COURSE_REGISTRATION_DETAIL_DATA = OperationData(
    "api_registration_campaign_registration_detail",
    ["Registration Campaigns"],
    "Get a single registration",
    COURSE_REGISTRATION_DETAIL_RESPONSES,
)
COURSE_REGISTRATION_DETAIL_OPERATION = operation(
    COURSE_REGISTRATION_DETAIL_DATA
)

COURSE_REGISTRATION_PATCH_RESPONSES = {
    "200": COURSE_REGISTRATION_PATCH_SUCCESS_RESPONSE,
    "400": INVALID_REQUEST_RESPONSE,
    "404": COURSE_REGISTRATION_NOT_FOUND_RESPONSE,
}
COURSE_REGISTRATION_PATCH_BODY = request_body(COURSE_REGISTRATION_PATCH_REF)
COURSE_REGISTRATION_PATCH_DATA = OperationData(
    "api_registration_campaign_registration_detail",
    ["Registration Campaigns"],
    "Update a single registration",
    COURSE_REGISTRATION_PATCH_RESPONSES,
    body=COURSE_REGISTRATION_PATCH_BODY,
    description=(
        "Updates fields on a single registration (e.g. correcting a "
        "country value). Email cannot be changed. Requires a staff token."
    ),
)
COURSE_REGISTRATION_PATCH_OPERATION = operation(
    COURSE_REGISTRATION_PATCH_DATA
)

COURSE_REGISTRATION_CHANGE_EMAIL_RESPONSES = {
    "200": response(
        "Email change result",
        ref("CourseRegistrationChangeEmailResult"),
    ),
    "400": INVALID_REQUEST_RESPONSE,
    "404": COURSE_REGISTRATION_NOT_FOUND_RESPONSE,
    "409": response(
        "duplicate_registration, conflicting_user or unchanged",
        ERROR_REF,
    ),
}
COURSE_REGISTRATION_CHANGE_EMAIL_OPERATION = operation(
    OperationData(
        "api_registration_campaign_registration_change_email",
        ["Registration Campaigns"],
        "Change a registration email (no mail sent)",
        COURSE_REGISTRATION_CHANGE_EMAIL_RESPONSES,
        body=request_body(ref("CourseRegistrationChangeEmail")),
        description=(
            "Staff correction of a registration email. Rejects (409) a "
            "duplicate registration in the same campaign or a user "
            "conflict. Recomputes email_normalized, links the single "
            "matching user (or updates the linked user's email/username "
            "when update_user is true), creates the Enrollment for an "
            "approved registration, and re-syncs Relay lists. Never "
            "queues or sends email. dry_run=true validates only."
        ),
    )
)

COURSE_PATHS_BY_URL_NAME = {
    "api_courses_list": {
        "get": COURSES_LIST_OPERATION,
        "post": COURSES_CREATE_OPERATION,
    },
    "api_course_detail": {
        "get": COURSE_DETAIL_OPERATION,
        "patch": COURSE_PATCH_OPERATION,
    },
    "api_registration_campaigns": {
        "get": REGISTRATION_CAMPAIGNS_OPERATION,
        "post": REGISTRATION_CAMPAIGN_CREATE_OPERATION,
    },
    "api_registration_approval_notifications_reconcile": {
        "get": operation(
            OperationData(
                "api_registration_approval_notifications_reconcile",
                ["Registration Campaigns"],
                "Reconcile approved registrations without sent approval emails",
                {
                    "200": response("Reconciliation report", {"type": "object"}),
                    "403": schema_response("Staff token required", "Error"),
                },
                parameters=[
                    {"name": "campaign", "in": "query", "required": False, "schema": {"type": "string"}},
                    {"name": "active_only", "in": "query", "required": False, "schema": {"type": "boolean", "default": True}},
                    {"name": "include_registrations", "in": "query", "required": False, "schema": {"type": "boolean", "default": True}},
                ],
                description=(
                    "Reports approved registrations lacking a sent application-approved "
                    "ApplicationNotification row. Requires a staff token."
                ),
            )
        ),
    },
    "api_registration_campaign_detail": {
        "get": REGISTRATION_CAMPAIGN_DETAIL_OPERATION,
        "patch": REGISTRATION_CAMPAIGN_PATCH_OPERATION,
    },
    "api_registration_campaign_registrations": {
        "get": REGISTRATION_CAMPAIGN_REGISTRATIONS_OPERATION,
        "post": COURSE_REGISTRATIONS_BULK_CREATE_OPERATION,
    },
    "api_registration_campaign_approve_batch": {
        "post": COURSE_REGISTRATIONS_APPROVE_BATCH_OPERATION,
    },
    "api_registration_campaign_reject_batch": {
        "post": COURSE_REGISTRATIONS_REJECT_BATCH_OPERATION,
    },
    "api_registration_campaign_reassign_course": {
        "post": operation(
            OperationData(
                "api_registration_campaign_reassign_course",
                ["Registration Campaigns"],
                "Reassign campaign registrations to another course or waitlist",
                {
                    "200": response(
                        "Course reassignment result",
                        ref("CourseRegistrationReassignCourseResult"),
                    ),
                    "400": INVALID_REQUEST_RESPONSE,
                    "404": REGISTRATION_CAMPAIGN_NOT_FOUND_RESPONSE,
                    "409": response(
                        "Source and target courses are the same",
                        ERROR_REF,
                    ),
                },
                body=request_body(ref("CourseRegistrationReassignCourse")),
                description=(
                    "Staff-only in-place reassignment of matching "
                    "registrations to a target course or waitlist (null). "
                    "Preserves identity, consent, email confirmation, and "
                    "enrollment/submission history; reconciles only eligible "
                    "Relay list memberships without sending mail. "
                    "dry_run=true by default."
                ),
            )
        ),
    },
    "api_registration_campaign_registration_detail": {
        "get": COURSE_REGISTRATION_DETAIL_OPERATION,
        "patch": COURSE_REGISTRATION_PATCH_OPERATION,
    },
    "api_registration_campaign_registration_change_email": {
        "post": COURSE_REGISTRATION_CHANGE_EMAIL_OPERATION,
    },
    "api_registration_campaign_emails": {
        "get": EMAIL_CAMPAIGNS_OPERATION,
        "post": EMAIL_CAMPAIGN_CREATE_OPERATION,
    },
}
