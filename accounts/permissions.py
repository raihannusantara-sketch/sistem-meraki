from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from audit.models import AuditLog
from audit.services import log_audit

from .models import User


def _record_access_denied(request, detail: str = ""):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        log_audit(
            action=AuditLog.Action.ACCESS_DENIED,
            request=request,
            model_name="access_control",
            object_repr=request.path,
            changes={"method": request.method, "detail": detail},
        )


def role_required(*allowed_roles):
    """Decorator enforcing server-side role check for function-based views."""
    roles_set = set(allowed_roles)

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.has_any_role(roles_set):
                _record_access_denied(request, f"Butuh role: {sorted(roles_set)}")
                raise PermissionDenied("Anda tidak memiliki hak akses untuk halaman ini.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


class RoleRequiredMixin(LoginRequiredMixin):
    """Mixin enforcing server-side role check for class-based views."""

    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.allowed_roles and not request.user.has_any_role(self.allowed_roles):
            _record_access_denied(request, f"Butuh role: {list(self.allowed_roles)}")
            raise PermissionDenied("Anda tidak memiliki hak akses untuk halaman ini.")
        return super().dispatch(request, *args, **kwargs)


class IsAdminRole(BasePermission):
    message = "Hanya Admin yang dapat mengakses resource ini."

    def has_permission(self, request, view):
        user = request.user
        allowed = bool(user and user.is_authenticated and user.has_any_role({User.Role.ADMIN}))
        if not allowed and user and user.is_authenticated:
            _record_access_denied(request, "DRF IsAdminRole")
        return allowed


class IsAdminOrOwnerReadOnly(BasePermission):
    message = "Hanya Admin atau Owner yang dapat mengakses data ini."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            allowed = user.has_any_role({User.Role.ADMIN, User.Role.OWNER})
        else:
            allowed = False
        if not allowed:
            _record_access_denied(request, "DRF IsAdminOrOwnerReadOnly")
        return allowed


class MasterDataPermission(BasePermission):
    """Admin: full read/write. Owner & Gudang: read-only."""

    message = "Anda tidak memiliki izin mengubah data master."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            allowed = user.has_any_role({User.Role.ADMIN, User.Role.OWNER, User.Role.GUDANG})
        else:
            allowed = user.has_any_role({User.Role.ADMIN})
        if not allowed:
            _record_access_denied(request, "DRF MasterDataPermission")
        return allowed


class AllRolesReadOnlyPermission(BasePermission):
    """Admin, Gudang, Owner: read-only."""

    message = "Data ini bersifat read-only."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            allowed = user.has_any_role({User.Role.ADMIN, User.Role.OWNER, User.Role.GUDANG})
        else:
            allowed = False
        if not allowed:
            _record_access_denied(request, "DRF AllRolesReadOnlyPermission")
        return allowed


class GudangWriteAllReadPermission(BasePermission):
    """All roles can read; only Gudang can create/update drafts."""

    message = "Hanya peran Gudang yang dapat membuat atau mengubah data ini."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            allowed = user.has_any_role({User.Role.ADMIN, User.Role.OWNER, User.Role.GUDANG})
        else:
            allowed = user.has_any_role({User.Role.GUDANG})
        if not allowed:
            _record_access_denied(request, "DRF GudangWriteAllReadPermission")
        return allowed
