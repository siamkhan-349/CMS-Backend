"""Bare-route API for the frontend live mode (mirrors mockAdapter).

Wired at the site root (no ``/api`` prefix) and wrapped with the
``{success, message, data}`` envelope. Auth stays at ``/api/auth``.
"""

from django.urls import path

from accounts.frontend_views import (
    AdminCredentialsView,
    ChangePasswordView,
    CoachingUserView,
)
from academics.frontend_views import (
    MetaBatchesView,
    MetaClassesView,
    MetaSubjectsView,
    RoutineViewSet,
)
from attendance.frontend_views import (
    StaffAttendanceViewSet,
    StudentAttendanceViewSet,
)
from core.frontend_views import (
    FilterOptionsView,
    ModulesView,
    ParentChildrenView,
    ParentDashboardView,
    ParentFeesView,
    ReportsOverviewView,
    SuperAdminDashboardView,
    SubscriptionModulesView,
    SystemConfigView,
)
from core.scanning_views import ScanningStatusView, ScanningSubmitView
from events.frontend_views import EventViewSet
from exams.frontend_views import (
    OmrAnswerKeysSaveView,
    OmrAnswerKeysView,
    ExamViewSet,
    OmrMarkDeleteView,
    OmrMarksPostView,
    OmrMarksResetView,
    OmrMarksView,
    OmrReportView,
    OmrRefusedCountsView,
    OmrRefusedGradeView,
    OmrRefusedListView,
    OmrRefusedSubjectsPreviewView,
    OmrRefusedSheetView,
    OmrSyncToResultsView,
    ExamTemplateViewSet,
    OmrUploadView,
    ResultViewSet,
)
from finance.frontend_views import (
    PaymentMethodView,
    PaymentViewSet,
    SalaryViewSet,
)
from sms.frontend_views import (
    SmsBalanceView,
    SmsBulkView,
    SmsMessageView,
    SmsSendView,
    SmsTemplateViewSet,
)
from staff.frontend_views import (
    EmployeeViewSet,
    LeaveViewSet,
    StaffViewSet,
    TeacherViewSet,
)
from students.frontend_views import StudentViewSet

student_actions = {"get": "list", "post": "create"}
student_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
leave_actions = {"get": "list", "post": "create"}
leave_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
training_actions = {"get": "list", "post": "create"}
training_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
result_actions = {"get": "list", "post": "create"}
result_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
omr_exam_actions = {"get": "list", "post": "create"}
omr_exam_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
exam_template_actions = {"get": "list", "post": "create"}
exam_template_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
payment_actions = {"get": "list", "post": "create"}
payment_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
salary_actions = {"get": "list", "post": "create"}
salary_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
template_actions = {"get": "list", "post": "create"}
template_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}
event_actions = {"get": "list", "post": "create"}
event_detail = {"get": "retrieve", "put": "update", "delete": "destroy"}

urlpatterns = [
    # Students
    path("students", StudentViewSet.as_view(student_actions), name="students-list"),
    path("students/bulk", StudentViewSet.as_view({"post": "bulk"}), name="students-bulk"),
    path(
        "students/bulk-status",
        StudentViewSet.as_view({"post": "bulk_status"}),
        name="students-bulk-status",
    ),
    path("students/demo", StudentViewSet.as_view({"get": "demo"}), name="students-demo"),
    path("students/<int:pk>", StudentViewSet.as_view(student_detail), name="students-detail"),
    # Teachers / staff / employees / leaves
    path("teachers", TeacherViewSet.as_view({"get": "list", "post": "create"}), name="teachers-list"),
    path("teachers/<str:public_id>", TeacherViewSet.as_view({"get": "retrieve", "put": "update", "delete": "destroy"}), name="teachers-detail"),
    path("staff", StaffViewSet.as_view({"get": "list", "post": "create"}), name="staff-list"),
    path("staff/<str:public_id>", StaffViewSet.as_view({"get": "retrieve", "put": "update", "delete": "destroy"}), name="staff-detail"),
    path("employees", EmployeeViewSet.as_view({"get": "list"}), name="employees-list"),
    path("leaves", LeaveViewSet.as_view(leave_actions), name="leaves-list"),
    path("leaves/<str:public_id>", LeaveViewSet.as_view(leave_detail), name="leaves-detail"),
    path("leaves/<str:public_id>/approve", LeaveViewSet.as_view({"post": "approve"}), name="leaves-approve"),
    path("leaves/<str:public_id>/reject", LeaveViewSet.as_view({"post": "reject"}), name="leaves-reject"),
    # Attendance
    path("attendance", StudentAttendanceViewSet.as_view({"get": "list", "post": "bulk"}), name="attendance-list"),
    path("attendance/bulk", StudentAttendanceViewSet.as_view({"post": "bulk"}), name="attendance-bulk"),
    path("attendance/summary", StudentAttendanceViewSet.as_view({"get": "summary"}), name="attendance-summary"),
    path("attendance/<str:public_id>", StudentAttendanceViewSet.as_view({"get": "retrieve", "put": "update", "delete": "destroy"}), name="attendance-detail"),
    path("staff-attendance", StaffAttendanceViewSet.as_view({"get": "list"}), name="staff-attendance-list"),
    path("staff-attendance/monthly", StaffAttendanceViewSet.as_view({"get": "monthly"}), name="staff-attendance-monthly"),
    path("staff-attendance/months", StaffAttendanceViewSet.as_view({"get": "months"}), name="staff-attendance-months"),
    path("staff-attendance/bulk", StaffAttendanceViewSet.as_view({"post": "bulk"}), name="staff-attendance-bulk"),
    # Academics / meta
    path("routines", RoutineViewSet.as_view(training_actions), name="routines-list"),
    path("routines/<str:public_id>", RoutineViewSet.as_view(training_detail), name="routines-detail"),
    path("meta/classes", MetaClassesView.as_view(), name="meta-classes"),
    path("meta/batches", MetaBatchesView.as_view(), name="meta-batches"),
    path("meta/subjects", MetaSubjectsView.as_view(), name="meta-subjects"),
    # Exams / results / omr
    path("results", ResultViewSet.as_view(result_actions), name="results-list"),
    path("results/<int:pk>", ResultViewSet.as_view(result_detail), name="results-detail"),
    path("results/<int:pk>/approve", ResultViewSet.as_view({"post": "approve"}), name="results-approve"),
    path("results/<int:pk>/unapprove", ResultViewSet.as_view({"post": "unapprove"}), name="results-unapprove"),
    path("omr", ExamViewSet.as_view(omr_exam_actions), name="omr-list"),
    path("omr/answer-keys", OmrAnswerKeysSaveView.as_view(), name="omr-answer-keys-save"),
    path("omr/marks", OmrMarksPostView.as_view(), name="omr-marks-post"),
    path("omr/sync-to-results", OmrSyncToResultsView.as_view(), name="omr-sync"),
    path("exam/templates", ExamTemplateViewSet.as_view(exam_template_actions), name="exam-templates-list"),
    path("exam/templates/<int:pk>", ExamTemplateViewSet.as_view(exam_template_detail), name="exam-templates-detail"),
    path("omr/<int:pk>", ExamViewSet.as_view(omr_exam_detail), name="omr-detail"),
    path("omr/<str:examId>/answer-keys", OmrAnswerKeysView.as_view(), name="omr-answer-keys"),
    path("omr/<str:examId>/marks", OmrMarksView.as_view(), name="omr-marks"),
    # Declared after the marks list beside it, not before: /omr/<str:examId>/marks
    # would swallow this path and the reset would answer as a marks listing.
    path("omr/<str:examId>/marks/reset", OmrMarksResetView.as_view(), name="omr-marks-reset"),
    path("omr/marks/<str:pk>", OmrMarkDeleteView.as_view(), name="omr-marks-delete"),
    path("omr/<str:examId>/upload", OmrUploadView.as_view(), name="omr-upload"),
    path("omr/<str:examId>/report", OmrReportView.as_view(), name="omr-report"),
    # Finance
    path("payments", PaymentViewSet.as_view(payment_actions), name="payments-list"),
    path("payments/bulk", PaymentViewSet.as_view({"post": "bulk"}), name="payments-bulk"),
    path("payments/<str:public_id>", PaymentViewSet.as_view(payment_detail), name="payments-detail"),
    path("payment-methods", PaymentMethodView.as_view(), name="payment-methods"),
    path("salary", SalaryViewSet.as_view(salary_actions), name="salary-list"),
    path("salary/deductions", SalaryViewSet.as_view({"get": "deductions"}), name="salary-deductions"),
    path("salary/<str:public_id>", SalaryViewSet.as_view(salary_detail), name="salary-detail"),
    # SMS
    path("sms/balance", SmsBalanceView.as_view(), name="sms-balance"),
    path("sms/templates", SmsTemplateViewSet.as_view(template_actions), name="sms-templates-list"),
    path("sms/templates/<str:public_id>", SmsTemplateViewSet.as_view(template_detail), name="sms-templates-detail"),
    path("sms/messages", SmsMessageView.as_view(), name="sms-messages"),
    path("sms/send", SmsSendView.as_view(), name="sms-send"),
    path("sms/bulk", SmsBulkView.as_view(), name="sms-bulk"),
    # Events
    path("events", EventViewSet.as_view(event_actions), name="events-list"),
    path("events/<int:pk>", EventViewSet.as_view(event_detail), name="events-detail"),
    path("events/<int:pk>/publish", EventViewSet.as_view({"post": "publish"}), name="events-publish"),
    path("events/<int:pk>/archive", EventViewSet.as_view({"post": "archive"}), name="events-archive"),
    # Core platform
    # Scanning: the scanner's two endpoints are backend only and carry no login.
    # The refused-sheet readers under the same prefix are the other half of the
    # Scanning module: they are what a signed-in admin uses to see the sheets the
    # scanner handed over and the backend would not grade, so they are gated on
    # the module by the same prefix and, unlike the scanner's, do require a login
    # and an admin role. Listed with the scanner's so the module they share and
    # the two different rules on them are in one place.
    path("scanning/status", ScanningStatusView.as_view(), name="scanning-status"),
    path("scanning/submit", ScanningSubmitView.as_view(), name="scanning-submit"),
    path("scanning/refused/counts", OmrRefusedCountsView.as_view(), name="scanning-refused-counts"),
    path("scanning/exams/<int:examId>/refused", OmrRefusedListView.as_view(), name="scanning-refused-list"),
    # Read-only, but it names a row, so it sits with the writers rather than in
    # the read prefix: it answers "what would settling this sheet do" for one
    # refused sheet, and there is no list it belongs in.
    path("scanning/refused/<int:rowId>/subjects-preview", OmrRefusedSubjectsPreviewView.as_view(), name="scanning-refused-subjects-preview"),
    # The paper behind one refused row, laid out as it was printed. Read-only, so
    # it names a row like the preview above but belongs on the read side: it
    # changes nothing, and the corrections made on it are sent to the grade view
    # below, which is the only thing that writes.
    path("scanning/refused/<int:rowId>/sheet", OmrRefusedSheetView.as_view(), name="scanning-refused-sheet"),
    # Writes, so it is kept off the read prefix above and named for what it does:
    # settling one refused sheet and grading it. Same admin and module gate.
    path("scanning/refused/<int:rowId>/grade", OmrRefusedGradeView.as_view(), name="scanning-refused-grade"),
    path("filter-options", FilterOptionsView.as_view(), name="filter-options"),
    path("filter-options/<str:public_id>", FilterOptionsView.as_view(), name="filter-options-detail"),
    path("super-admin/dashboard", SuperAdminDashboardView.as_view(), name="super-admin-dashboard"),
    path("modules", ModulesView.as_view(), name="modules"),
    path("modules/<str:key>", ModulesView.as_view(), name="modules-detail"),
    path("system/config", SystemConfigView.as_view(), name="system-config"),
    path("coaching/modules", SubscriptionModulesView.as_view(), name="coaching-modules"),
    path("admin/credentials", AdminCredentialsView.as_view(), name="admin-credentials"),
    path("coaching/users", CoachingUserView.as_view(), name="coaching-users"),
    path("coaching/users/<str:public_id>", CoachingUserView.as_view(), name="coaching-users-detail"),
    # Accounts
    path("auth/change-password", ChangePasswordView.as_view(), name="auth-change-password"),
    path("coach-admins/password", ChangePasswordView.as_view(), name="coach-admins-password"),
    # Parent panel
    path("parent/children", ParentChildrenView.as_view(), name="parent-children"),
    path("parent/dashboard", ParentDashboardView.as_view(), name="parent-dashboard"),
    path("parent/fees", ParentFeesView.as_view(), name="parent-fees"),
    # Reports
    path("reports/overview", ReportsOverviewView.as_view(), name="reports-overview"),
]