from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog

from .management.commands.seed_master import SEED_PRODUCTS
from .management.commands.seed_segari import SEGARI_MAPPINGS
from .models import Customer, MappingSKUCustomer, Produk, Satuan


class MasterDataAndSeedTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_master",
            password="StrongPassword123!",
            role=User.Role.ADMIN,
        )
        self.client.force_login(self.admin)

    def test_produk_has_no_fifo_fefo_or_expiry_fields(self):
        field_names = {f.name for f in Produk._meta.get_fields()}
        self.assertNotIn("umur_simpan_bulan", field_names)
        self.assertNotIn("expired_date", field_names)
        self.assertNotIn("tanggal_expired", field_names)
        self.assertNotIn("fefo", field_names)
        self.assertNotIn("fifo", field_names)

    def test_master_crud_and_soft_delete_with_audit(self):
        # Create Satuan
        resp = self.client.post(reverse("master:satuan_create"), {"kode": "PACK", "nama": "Pack", "is_active": True})
        self.assertEqual(resp.status_code, 302)
        satuan = Satuan.objects.get(kode="pack")

        # Create Produk
        resp = self.client.post(
            reverse("master:produk_create"),
            {"kode_sku": "sku100", "nama": "Produk Uji", "satuan": satuan.pk, "safety_stock": 10, "is_active": True},
        )
        self.assertEqual(resp.status_code, 302)
        produk = Produk.objects.get(kode_sku="SKU100")

        # Update Produk -> check diff in AuditLog
        resp = self.client.post(
            reverse("master:produk_update", args=[produk.pk]),
            {"kode_sku": "SKU100", "nama": "Produk Uji Revisi", "satuan": satuan.pk, "safety_stock": 25, "is_active": True},
        )
        self.assertEqual(resp.status_code, 302)
        update_log = AuditLog.objects.filter(
            action=AuditLog.Action.UPDATE,
            model_name="master.produk",
            object_id=str(produk.pk),
        ).first()
        self.assertIsNotNone(update_log)
        self.assertEqual(update_log.changes["nama"]["before"], "Produk Uji")
        self.assertEqual(update_log.changes["nama"]["after"], "Produk Uji Revisi")
        self.assertEqual(update_log.changes["safety_stock"]["after"], 25)

        # Create Customer & Mapping SKU (while produk is still active)
        self.client.post(
            reverse("master:customer_create"),
            {
                "kode_customer": "cust-01",
                "nama": "Toko Berkah",
                "telepon": "08111",
                "email": "toko@example.com",
                "alamat": "Jl. Mawar 1",
                "catatan": "Prioritas",
                "is_active": True,
            },
        )
        customer = Customer.objects.get(kode_customer="CUST-01")
        map_resp = self.client.post(
            reverse("master:mapping_create"),
            {
                "customer": customer.pk,
                "kode_sku_customer": "tb-99",
                "produk": produk.pk,
                "nama_sku_customer": "Nama di PO",
                "catatan": "",
                "is_active": True,
            },
        )
        self.assertEqual(map_resp.status_code, 302)
        mapping = MappingSKUCustomer.objects.get(customer=customer, kode_sku_customer="TB-99")
        self.assertEqual(mapping.produk, produk)

        # Toggle active (soft delete)
        resp = self.client.post(reverse("master:produk_toggle_active", args=[produk.pk]))
        self.assertEqual(resp.status_code, 302)
        produk.refresh_from_db()
        self.assertFalse(produk.is_active)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.DEACTIVATE,
                model_name="master.produk",
                object_id=str(produk.pk),
            ).exists()
        )

        # Inactive produk cannot be selected in a new mapping
        reject_resp = self.client.post(
            reverse("master:mapping_create"),
            {
                "customer": customer.pk,
                "kode_sku_customer": "tb-100",
                "produk": produk.pk,
                "nama_sku_customer": "Harus Ditolak",
                "catatan": "",
                "is_active": True,
            },
        )
        self.assertEqual(reject_resp.status_code, 200)
        self.assertFalse(MappingSKUCustomer.objects.filter(kode_sku_customer="TB-100").exists())

    def test_mapping_unique_constraint(self):
        satuan = Satuan.objects.create(kode="pcs", nama="Pieces")
        produk = Produk.objects.create(kode_sku="SKU001", nama="Cireng Rujak", satuan=satuan)
        customer = Customer.objects.create(kode_customer="C01", nama="Customer 1")
        MappingSKUCustomer.objects.create(customer=customer, kode_sku_customer="EXT1", produk=produk)
        with self.assertRaises(IntegrityError):
            MappingSKUCustomer.objects.create(customer=customer, kode_sku_customer="EXT1", produk=produk)

    def test_seed_master_creates_35_products_and_is_idempotent(self):
        self.assertEqual(len(SEED_PRODUCTS), 35)
        out1 = StringIO()
        call_command("seed_master", stdout=out1)
        out2 = StringIO()
        call_command("seed_master", stdout=out2)

        self.assertEqual(Satuan.objects.filter(kode="pack").count(), 1)
        self.assertEqual(Satuan.objects.filter(kode="pcs").count(), 1)
        self.assertEqual(Satuan.objects.filter(kode="gram").count(), 1)
        self.assertEqual(Produk.objects.count(), 35)
        self.assertEqual(Produk.objects.filter(satuan__kode="pack").count(), 35)
        self.assertEqual(Produk.objects.get(kode_sku="SKU001").nama, "Cireng Rujak")
        self.assertEqual(Produk.objects.get(kode_sku="SKU035").nama, "Pastel")
        self.assertIn("sudah ada: 35", out2.getvalue())

    def test_seed_segari_switches_to_pack_and_seeds_28_mappings(self):
        # Simulasikan data awal Tahap 1 yang memakai satuan pcs
        pcs = Satuan.objects.create(kode="pcs", nama="Pieces")
        Produk.objects.create(kode_sku="SKU001", nama="Cireng Rujak", satuan=pcs)

        self.assertEqual(len(SEGARI_MAPPINGS), 28)
        out1 = StringIO()
        call_command("seed_segari", stdout=out1)
        out2 = StringIO()
        call_command("seed_segari", stdout=out2)

        self.assertEqual(Produk.objects.filter(satuan__kode="pack").count(), 35)
        segari = Customer.objects.get(kode_customer="CUST-SGR")
        self.assertEqual(segari.metode_pembayaran_default, "TOP - 14 Hari")
        self.assertEqual(MappingSKUCustomer.objects.filter(customer=segari).count(), 28)

        rujak = MappingSKUCustomer.objects.get(customer=segari, kode_sku_customer="31332000033")
        self.assertEqual(rujak.produk.kode_sku, "SKU001")
        self.assertEqual(rujak.barcode_customer, "SGR31332000033")
        self.assertEqual(rujak.po_unit, "10 pcs / pack")
        self.assertEqual(rujak.isi_per_pack, 10)
        self.assertEqual(rujak.satuan_isi.kode, "pcs")

        baso_aci = MappingSKUCustomer.objects.get(customer=segari, kode_sku_customer="31332000136")
        self.assertEqual(baso_aci.produk.kode_sku, "SKU007")
        self.assertEqual(baso_aci.satuan_isi.kode, "gram")
        self.assertEqual(baso_aci.isi_per_pack, 100)
        self.assertIn("sudah ada=28", out2.getvalue())
