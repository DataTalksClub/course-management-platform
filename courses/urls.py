from django.urls import path, re_path
from django.views.generic.base import RedirectView

from .views import course
from .views import course_calendar
from .views import course_enrollment
from .views import course_leaderboard
from .views import course_list
from .views import course_project_submissions
from .views import dashboard
from .views import homework
from .views import homework_statistics
from .views import homework_submissions
from .views import project
from .views import project_eval
from .views import project_eval_actions
from .views import project_eval_submit
from .views import project_results
from .views import project_statistics
from .views import project_submissions
from .views import registration
from .views import registration_confirmation
from .views import robots
from .views import wrapped


urlpatterns = [
    path("robots.txt", robots.robots_txt_view, name="robots_txt"),
    path("", course_list.course_list, name="course_list"),
    path(
        "register/confirm/<str:token>/",
        registration_confirmation.registration_confirm_view,
        name="registration_confirm",
    ),
    path(
        "register/resend-confirmation/",
        registration_confirmation.registration_confirmation_resend_view,
        name="registration_confirmation_resend",
    ),
    path(
        "register/fix-email/",
        registration_confirmation.registration_confirmation_fix_email_view,
        name="registration_confirmation_fix_email",
    ),
    path(
        "register/<slug:campaign_slug>/",
        registration.registration_campaign_view,
        name="registration_campaign",
    ),
    path(
        "register/<slug:campaign_slug>/also/",
        registration.registration_cross_sell_view,
        name="registration_cross_sell",
    ),
    path(
        "courses/<slug:course_slug>/",
        course.legacy_course_redirect,
        name="legacy_course",
    ),
    path("wrapped/<int:year>/", wrapped.wrapped_view, name="wrapped"),
    path("wrapped/<int:year>/<int:student_id>/", wrapped.user_wrapped_view, name="user_wrapped"),
    path(
        "<slug:course_slug>/calendar.ics",
        course_calendar.course_calendar_view,
        name="course_calendar",
    ),
    re_path(
        r"^mlops-zoomcamp-2026/?$",
        RedirectView.as_view(
            url="https://datatalks.club/courses/mlops-zoomcamp",
            permanent=True,
            query_string=True,
        ),
        name="mlops_zoomcamp_2026_redirect",
    ),
    path(
        "<slug:course_slug>/",
        course.course_view,
        name="course",
    ),
    path(
        "<slug:course_slug>/projects",
        course_project_submissions.list_all_project_submissions_view,
        name="list_all_project_submissions",
    ),
    path(
        "<slug:course_slug>/leaderboard",
        course_leaderboard.leaderboard_view,
        name="leaderboard",
    ),
    path(
        "<slug:course_slug>/leaderboard/<int:enrollment_id>/",
        course_leaderboard.leaderboard_score_breakdown_view,
        name="leaderboard_score_breakdown",
    ),
    path(
        "<slug:course_slug>/leaderboard/<int:enrollment_id>/report",
        course_leaderboard.leaderboard_complaint_view,
        name="leaderboard_complaint",
    ),
    path(
        "<slug:course_slug>/enrollment/toggle",
        course_enrollment.update_enrollment_toggle,
        name="update_enrollment_toggle",
    ),
    path(
        "<slug:course_slug>/enrollment",
        course_enrollment.enrollment_view,
        name="enrollment",
    ),
    path(
        "<slug:course_slug>/dashboard",
        dashboard.dashboard_view,
        name="dashboard",
    ),

    # project
    path(
        "<slug:course_slug>/project/<slug:project_slug>",
        project.project_view,
        name="project",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/list",
        project_submissions.projects_list_view,
        name="project_list",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/eval",
        project_eval.projects_eval_view,
        name="projects_eval",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/results",
        project_results.project_results,
        name="project_results",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/stats",
        project_statistics.project_statistics,
        name="project_statistics",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/submissions",
        project_submissions.project_submissions,
        name="project_submissions",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/eval/<int:review_id>",
        project_eval_submit.projects_eval_submit,
        name="projects_eval_submit",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/eval/add/<int:submission_id>",
        project_eval_actions.projects_eval_add,
        name="projects_eval_add",
    ),
    path(
        "<slug:course_slug>/project/<slug:project_slug>/eval/delete/<int:review_id>",
        project_eval_actions.projects_eval_delete,
        name="projects_eval_delete",
    ),

    # homework
    path(
        "<slug:course_slug>/homework/<slug:homework_slug>",
        homework.homework_view,
        name="homework",
    ),
    path(
        "<slug:course_slug>/homework/<slug:homework_slug>/stats",
        homework_statistics.homework_statistics,
        name="homework_statistics",
    ),
    path(
        "<slug:course_slug>/homework/<slug:homework_slug>/submissions",
        homework_submissions.homework_submissions,
        name="homework_submissions",
    ),
]
