"""DRF permissions for the frontend-facing API.

ModuleGatePermission enforces subscription module locks at the API level so a
locked module (e.g. Payment, Result) is not only hidden in the UI but also
rejected by the backend data endpoints. Platform/core endpoints (auth, meta,
modules, coaching, super-admin, reports, sms, students, filter options) are
always reachable, and super admins bypass every module check.
"""

from rest_framework.permissions import BasePermission

# Backend path prefix -> product module. Longest prefixes must come first so
# layered paths (e.g. /staff-attendance before /staff) resolve correctly.
MODULE_PATH_PREFIXES = [
    # Scanning covers both halves of one module: the scanner's own endpoints,
    # which have no screen and no login, and the refused-sheet readers the admin
    # panel opens, which do have a screen and do require a signed-in admin. The
    # prefix gates the module either way; the two rules on top of it differ per
    # view, not per path. Listed high up so no broader prefix can claim the path
    # first.
    ("/scanning", "scanning"),
    ("/staff-attendance", "attendance"),
    ("/payment-methods", "payment"),
    ("/parent", "parent"),
    ("/students", None),
    ("/teachers", "people"),
    ("/staff", "people"),
    ("/employees", "people"),
    ("/leaves", "payroll"),
    ("/attendance", "attendance"),
    ("/routines", "routine"),
    ("/results", "result"),
    # Templates are a question-layout tool, not scanning. Institutes without the
    # MCQ module still design and use them; only answer keys, sheets and the scan
    # upload are MCQ-only. Listed explicitly so the intent survives even though
    # the path no longer sits under /omr and so cannot be caught by that gate.
    ("/exam/templates", None),
    ("/omr", "mcq"),
    ("/payments", "payment"),
    ("/salary", "payroll"),
    ("/sms", None),
    ("/events", "news_event"),
    ("/filter-options", None),
    ("/reports", None),
    ("/modules", None),
    ("/coaching", None),
    ("/system", None),
    ("/super-admin", None),
    ("/admin", None),
    ("/auth", None),
    ("/meta", None),
    ("/api", None),
    ("/", None),
]


def module_for_path(path):
    """Return the module key a backend request path belongs to (or None).

    Matching is segment-aware so a prefix only covers whole path segments. A plain
    startswith() would let /omr unlock /omr/<id>/answer-keys
    and /omr/<id>/marks, leaking the MCQ-only endpoints past the gate.
    """
    for prefix, module in MODULE_PATH_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return module
    return None


class ModuleGatePermission(BasePermission):
    """Rejects requests to module-owned endpoints while the module is locked."""

    message = "This feature is not enabled for your institute."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return True
        if getattr(user, "is_superuser", False):
            return True
        from accounts.models import User as CoachUser

        if getattr(user, "role", None) == CoachUser.Role.SUPERADMIN:
            return True
        module = module_for_path(request.path)
        if not module:
            return True
        from core.frontend_views import module_enabled

        return module_enabled(module)


class ScanningModulePermission(BasePermission):
    """Gates the scanning endpoints on the Scanning module alone.

    ``ModuleGatePermission`` lets an unauthenticated request through, which is
    what the rest of the API needs: a locked module only stops a signed-in user,
    and a signed-out one is already stopped by ``IsAuthenticated``. The scanning
    endpoints carry no login and no permission check at all, so for those the
    only thing left to enforce the module is this class, and it has to hold for
    anonymous callers too. Otherwise a locked Scanning module would leave both
    endpoints wide open, which is the opposite of what the module switch means.

    Super admins keep their usual bypass so the platform side can inspect it.
    """

    message = "The Scanning module is not enabled for your institute."

    def has_permission(self, request, view):
        from core.frontend_views import module_enabled

        return module_enabled("scanning")