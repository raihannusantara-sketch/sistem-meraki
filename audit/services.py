from typing import Any

from django.db.models import Model

from .models import AuditLog


def get_client_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def serialize_value(val: Any) -> Any:
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, Model):
        return str(val)
    return str(val)


def snapshot_model(instance: Model, fields: list[str]) -> dict[str, Any]:
    return {field: serialize_value(getattr(instance, field, None)) for field in fields}


def compute_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    diff: dict[str, dict[str, Any]] = {}
    keys = set(before.keys()) | set(after.keys())
    for key in sorted(keys):
        old = before.get(key)
        new = after.get(key)
        if old != new:
            diff[key] = {"before": old, "after": new}
    return diff


def log_audit(
    *,
    action: str,
    user=None,
    request=None,
    instance: Model | None = None,
    model_name: str = "",
    object_id: str = "",
    object_repr: str = "",
    changes: dict[str, Any] | None = None,
) -> AuditLog:
    if user is None and request is not None:
        req_user = getattr(request, "user", None)
        if req_user is not None and getattr(req_user, "is_authenticated", False):
            user = req_user

    if instance is not None:
        model_name = model_name or instance._meta.label_lower
        object_id = object_id or str(instance.pk or "")
        object_repr = object_repr or str(instance)[:255]

    username_snapshot = ""
    role_snapshot = ""
    if user is not None and getattr(user, "is_authenticated", False):
        username_snapshot = user.username
        role_snapshot = getattr(user, "role", "") or ("superuser" if user.is_superuser else "")
    elif user is not None and hasattr(user, "username"):
        username_snapshot = user.username
        role_snapshot = getattr(user, "role", "")

    user_agent = ""
    if request is not None:
        user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:255]

    return AuditLog.objects.create(
        user=user if (user is not None and getattr(user, "pk", None)) else None,
        username_snapshot=username_snapshot,
        role_snapshot=role_snapshot,
        action=action,
        model_name=model_name,
        object_id=object_id,
        object_repr=object_repr[:255],
        changes=changes or {},
        ip_address=get_client_ip(request),
        user_agent=user_agent,
    )
