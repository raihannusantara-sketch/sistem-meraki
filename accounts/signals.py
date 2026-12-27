from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from audit.models import AuditLog
from audit.services import log_audit


@receiver(user_logged_in)
def audit_user_login(sender, request, user, **kwargs):
    log_audit(
        action=AuditLog.Action.LOGIN,
        user=user,
        request=request,
        instance=user,
        model_name="accounts.user",
        object_repr=user.username,
    )


@receiver(user_logged_out)
def audit_user_logout(sender, request, user, **kwargs):
    if user is not None:
        log_audit(
            action=AuditLog.Action.LOGOUT,
            user=user,
            request=request,
            instance=user,
            model_name="accounts.user",
            object_repr=user.username,
        )
