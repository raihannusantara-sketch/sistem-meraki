from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from audit.models import AuditLog
from master.models import Customer, MappingSKUCustomer, Produk, Satuan

from .models import User


class AuthAndRoleAccessTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            username="admin_test",
            password="StrongPassword123!",
            role=User.Role.ADMIN,
        )
        self.gudang_user = User.objects.create_user(
            username="gudang_test",
            password="StrongPassword123!",
            role=User.Role.GUDANG,
        )
        self.owner_user = User.objects.create_user(
            username="owner_test",
            password="StrongPassword123!",
            role=User.Role.OWNER,
        )
        self.satuan = Satuan.objects.create(kode="pcs", nama="Pieces")
        self.produk = Produk.objects.create(kode_sku="SKU001", nama="Cireng Rujak", satuan=self.satuan)
        self.customer = Customer.objects.create(kode_customer="CUST01", nama="Toko A")
        self.mapping = MappingSKUCustomer.objects.create(
            customer=self.customer,
            kode_sku_customer="A-001",
            produk=self.produk,
        )

    def test_unauthenticated_redirects_to_login(self):
        resp = self.client.get(reverse("accounts:home"))
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={reverse('accounts:home')}")

        resp_master = self.client.get(reverse("master:produk_list"))
        self.assertEqual(resp_master.status_code, 302)

    def test_login_and_logout_write_audit_log(self):
        logged_in = self.client.login(username="admin_test", password="StrongPassword123!")
        self.assertTrue(logged_in)
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.LOGIN, username_snapshot="admin_test").exists()
        )
        self.client.post(reverse("accounts:logout"))
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.LOGOUT, username_snapshot="admin_test").exists()
        )

    def test_admin_can_access_user_management_and_create_user(self):
        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(resp.status_code, 200)

        post_resp = self.client.post(
            reverse("accounts:user_create"),
            {
                "username": "staff_baru",
                "first_name": "Budi",
                "last_name": "Santoso",
                "email": "budi@example.com",
                "phone": "08123456789",
                "role": User.Role.GUDANG,
                "is_active": True,
                "password1": "SafePass#9876",
                "password2": "SafePass#9876",
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        new_user = User.objects.get(username="staff_baru")
        self.assertEqual(new_user.role, User.Role.GUDANG)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.CREATE,
                model_name="accounts.user",
                object_id=str(new_user.pk),
            ).exists()
        )

    def test_gudang_cannot_manage_users_or_write_master_or_view_audit(self):
        self.client.force_login(self.gudang_user)
        # Can read master lists
        for name in ("master:produk_list", "master:satuan_list", "master:customer_list", "master:mapping_list"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        # Forbidden on user management, master writes, and audit log
        forbidden_urls = [
            reverse("accounts:user_list"),
            reverse("accounts:user_create"),
            reverse("audit:list"),
            reverse("master:produk_create"),
            reverse("master:produk_update", args=[self.produk.pk]),
            reverse("master:satuan_create"),
            reverse("master:customer_create"),
            reverse("master:mapping_create"),
        ]
        for url in forbidden_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403, f"Expected 403 for {url}, got {resp.status_code}")

        self.assertEqual(
            self.client.post(reverse("master:produk_toggle_active", args=[self.produk.pk])).status_code,
            403,
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.ACCESS_DENIED,
                username_snapshot="gudang_test",
            ).exists()
        )

    def test_owner_readonly_master_and_audit_but_no_write_or_users(self):
        self.client.force_login(self.owner_user)
        for name in (
            "accounts:home",
            "master:produk_list",
            "master:satuan_list",
            "master:customer_list",
            "master:mapping_list",
            "audit:list",
        ):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        for url in (
            reverse("accounts:user_list"),
            reverse("master:produk_create"),
            reverse("master:customer_update", args=[self.customer.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 403)

        self.assertEqual(
            self.client.post(reverse("master:produk_toggle_active", args=[self.produk.pk])).status_code,
            403,
        )

    def test_drf_api_permissions(self):
        api = APIClient()
        # Unauthenticated -> 403 (SessionAuth without login)
        self.assertEqual(api.get("/api/produk/").status_code, 403)

        # Gudang: read produk OK, create produk 403, audit log 403, users 403
        api.force_authenticate(user=self.gudang_user)
        self.assertEqual(api.get("/api/produk/").status_code, 200)
        self.assertEqual(
            api.post("/api/produk/", {"kode_sku": "SKU999", "nama": "Tes", "satuan": self.satuan.pk}).status_code,
            403,
        )
        self.assertEqual(api.get("/api/audit-log/").status_code, 403)
        self.assertEqual(api.get("/api/users/").status_code, 403)

        # Owner: read audit log OK, write produk 403, users 403
        api.force_authenticate(user=self.owner_user)
        self.assertEqual(api.get("/api/audit-log/").status_code, 200)
        self.assertEqual(
            api.post("/api/satuan/", {"kode": "box", "nama": "Box"}).status_code,
            403,
        )
        self.assertEqual(api.get("/api/users/").status_code, 403)

        # Admin: full CRUD on master & read audit log
        api.force_authenticate(user=self.admin_user)
        resp = api.post("/api/satuan/", {"kode": "box", "nama": "Box"})
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(api.get("/api/users/").status_code, 200)
        self.assertEqual(api.get("/api/audit-log/").status_code, 200)
        # Soft delete via API DELETE
        satuan_id = resp.data["id"]
        del_resp = api.delete(f"/api/satuan/{satuan_id}/")
        self.assertEqual(del_resp.status_code, 204)
        self.assertFalse(Satuan.objects.get(pk=satuan_id).is_active)
