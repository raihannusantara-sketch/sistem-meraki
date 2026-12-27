from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        CREATE = "CREATE", "Tambah Data"
        UPDATE = "UPDATE", "Ubah Data"
        DEACTIVATE = "DEACTIVATE", "Nonaktifkan"
        ACTIVATE = "ACTIVATE", "Aktifkan"
        SUBMIT = "SUBMIT", "Ajukan"
        APPROVE = "APPROVE", "Approve"
        RETURN = "RETURN", "Kembalikan"
        REJECT = "REJECT", "Tolak"
        REVISE = "REVISE", "Revisi"
        IMPORT = "IMPORT", "Import Data"
        ACCESS_DENIED = "ACCESS_DENIED", "Akses Ditolak"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    username_snapshot = models.CharField(max_length=150, blank=True, default="")
    role_snapshot = models.CharField(max_length=30, blank=True, default="")
    action = models.CharField(max_length=20, choices=Action.choices, db_index=True)
    model_name = models.CharField(max_length=100, blank=True, default="", db_index=True)
    object_id = models.CharField(max_length=64, blank=True, default="")
    object_repr = models.CharField(max_length=255, blank=True, default="")
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Log"
        indexes = [
            models.Index(fields=["model_name", "object_id"]),
        ]

    def __str__(self):
        actor = self.username_snapshot or "system"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {actor} - {self.action} {self.model_name}"
