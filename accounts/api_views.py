from rest_framework import viewsets

from audit.models import AuditLog
from audit.services import compute_diff, log_audit, snapshot_model

from .models import User
from .permissions import IsAdminRole
from .serializers import UserSerializer

USER_API_AUDIT_FIELDS = ["username", "first_name", "last_name", "email", "phone", "role", "is_active"]


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAdminRole]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_audit(
            action=AuditLog.Action.CREATE,
            request=self.request,
            instance=instance,
            changes={"after": snapshot_model(instance, USER_API_AUDIT_FIELDS)},
        )

    def perform_update(self, serializer):
        before = snapshot_model(serializer.instance, USER_API_AUDIT_FIELDS)
        password_changed = bool(serializer.validated_data.get("password"))
        instance = serializer.save()
        after = snapshot_model(instance, USER_API_AUDIT_FIELDS)
        diff = compute_diff(before, after)
        if password_changed:
            diff["password"] = "changed via api"
        if diff:
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=self.request,
                instance=instance,
                changes=diff,
            )

    def perform_destroy(self, instance):
        # Soft delete to preserve audit integrity.
        if instance.pk == self.request.user.pk:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Anda tidak dapat menonaktifkan akun Anda sendiri.")
        before = instance.is_active
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        log_audit(
            action=AuditLog.Action.DEACTIVATE,
            request=self.request,
            instance=instance,
            changes={"is_active": {"before": before, "after": False}},
        )
