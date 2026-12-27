from django.test import TestCase

from accounts.models import User

from .admin import AuditLogAdmin
from .models import AuditLog
from .services import compute_diff, log_audit


class AuditLogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="auditor",
            password="StrongPassword123!",
            role=User.Role.ADMIN,
        )

    def test_compute_diff(self):
        before = {"nama": "A", "qty": 1, "same": True}
        after = {"nama": "B", "qty": 1, "same": True}
        diff = compute_diff(before, after)
        self.assertEqual(diff, {"nama": {"before": "A", "after": "B"}})

    def test_log_audit_snapshots_user_and_role(self):
        entry = log_audit(
            action=AuditLog.Action.CREATE,
            user=self.user,
            model_name="master.produk",
            object_id="1",
            object_repr="SKU001 - Cireng Rujak",
            changes={"after": {"kode_sku": "SKU001"}},
        )
        self.assertEqual(entry.username_snapshot, "auditor")
        self.assertEqual(entry.role_snapshot, "admin")

    def test_audit_admin_is_readonly(self):
        ma = AuditLogAdmin(AuditLog, None)
        self.assertFalse(ma.has_add_permission(None))
        self.assertFalse(ma.has_change_permission(None))
        self.assertFalse(ma.has_delete_permission(None))
