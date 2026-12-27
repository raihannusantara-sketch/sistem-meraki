import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from master.models import Produk, Satuan
from produksi.admin import LaporanProduksiAdmin
from produksi.models import LaporanProduksi

from .admin import PembuanganRusakAdmin, StockLedgerAdmin, StokOpnameAdmin
from .models import PembuanganRusak, StockLedger, StokAwalBatch, StokOpname, StokOpnameItem
from .services import (
    DuplicateMovementError,
    InsufficientStockError,
    InvalidWorkflowStateError,
    approve_pembuangan_rusak,
    approve_stok_opname,
    commit_stok_awal_batch,
    get_produk_stock_total,
    parse_stok_awal_file,
    post_stock_movement,
    submit_pembuangan_rusak,
    submit_stok_opname,
)


class StockLedgerAndOpnameTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="adm_s", password="Password123!", role=User.Role.ADMIN)
        self.gudang = User.objects.create_user(username="gdg_s", password="Password123!", role=User.Role.GUDANG)
        self.owner = User.objects.create_user(username="own_s", password="Password123!", role=User.Role.OWNER)
        self.pack = Satuan.objects.create(kode="pack", nama="Pack")
        self.p1 = Produk.objects.create(kode_sku="SKU001", nama="Cireng Rujak", satuan=self.pack)
        self.p2 = Produk.objects.create(kode_sku="SKU002", nama="Cireng Seblak", satuan=self.pack)

    def test_ledger_idempotency_and_no_negative_stock(self):
        post_stock_movement(
            produk=self.p1,
            movement_type=StockLedger.MovementType.STOK_AWAL,
            qty_change=50,
            reference_type="Test",
            reference_id=1,
            reference_code="TST-1",
            idempotency_key="test:key:1",
            user=self.admin,
        )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 50)

        with self.assertRaises(DuplicateMovementError):
            post_stock_movement(
                produk=self.p1,
                movement_type=StockLedger.MovementType.STOK_AWAL,
                qty_change=50,
                reference_type="Test",
                reference_id=1,
                reference_code="TST-1",
                idempotency_key="test:key:1",
                user=self.admin,
            )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 50)

        with self.assertRaises(InsufficientStockError):
            post_stock_movement(
                produk=self.p1,
                movement_type=StockLedger.MovementType.RUSAK_DIBUANG,
                qty_change=-60,
                reference_type="Test",
                reference_id=2,
                reference_code="TST-2",
                idempotency_key="test:key:2",
                user=self.admin,
            )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 50)

        ma = StockLedgerAdmin(StockLedger, None)
        self.assertFalse(ma.has_add_permission(None))
        self.assertFalse(ma.has_change_permission(None))
        self.assertFalse(ma.has_delete_permission(None))

    def test_opname_workflow_admin_only_and_no_double_approve(self):
        # Stok awal 100
        post_stock_movement(
            produk=self.p1,
            movement_type=StockLedger.MovementType.STOK_AWAL,
            qty_change=100,
            reference_type="Init",
            reference_id=1,
            reference_code="INIT-1",
            idempotency_key="init:opname:p1",
            user=self.admin,
        )

        opname = StokOpname.objects.create(kode_opname="OPN-20261227-001", created_by=self.gudang)
        StokOpnameItem.objects.create(
            opname=opname,
            produk=self.p1,
            stok_sistem=100,
            stok_fisik=92,
            alasan_selisih="8 pack rusak/selisih hitung",
        )
        submit_stok_opname(opname.pk, self.gudang)

        # Owner & Gudang tidak boleh approve opname (403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(reverse("stok:opname_approve", args=[opname.pk])).status_code, 403)
        self.client.force_login(self.gudang)
        self.assertEqual(self.client.post(reverse("stok:opname_approve", args=[opname.pk])).status_code, 403)

        # Produksi masuk +20 saat opname masih SUBMITTED -> tidak boleh tertimpa!
        post_stock_movement(
            produk=self.p1,
            movement_type=StockLedger.MovementType.PRODUKSI_MASUK,
            qty_change=20,
            reference_type="LaporanProduksi",
            reference_id=99,
            reference_code="PRD-99",
            idempotency_key="interim:prod:99",
            user=self.admin,
        )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 120)

        # Admin approve -> selisih (-8) diterapkan ke 120 = 112
        _, adjusted = approve_stok_opname(opname.pk, self.admin)
        self.assertEqual(adjusted, 1)
        self.assertEqual(get_produk_stock_total(self.p1.pk), 112)

        # Approve kedua kali ditolak dan stok tetap 112
        with self.assertRaises(InvalidWorkflowStateError):
            approve_stok_opname(opname.pk, self.admin)
        self.assertEqual(get_produk_stock_total(self.p1.pk), 112)

    def test_pembuangan_rusak_approval_and_double_approve(self):
        post_stock_movement(
            produk=self.p1,
            movement_type=StockLedger.MovementType.STOK_AWAL,
            qty_change=30,
            reference_type="Init",
            reference_id=1,
            reference_code="INIT-R",
            idempotency_key="init:rusak:p1",
            user=self.admin,
        )
        rusak = PembuanganRusak.objects.create(
            kode_pembuangan="RSK-20261227-001",
            produk=self.p1,
            qty=5,
            alasan="Kemasan sobek",
            created_by=self.gudang,
        )
        submit_pembuangan_rusak(rusak.pk, self.gudang)

        # Owner tidak boleh approve
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(reverse("stok:rusak_approve", args=[rusak.pk])).status_code, 403)

        # Admin approve -> 30 - 5 = 25
        approve_pembuangan_rusak(rusak.pk, self.admin)
        self.assertEqual(get_produk_stock_total(self.p1.pk), 25)

        # Double approve ditolak
        with self.assertRaises(InvalidWorkflowStateError):
            approve_pembuangan_rusak(rusak.pk, self.admin)
        self.assertEqual(get_produk_stock_total(self.p1.pk), 25)

    def test_import_stok_awal_excel_validation_and_idempotency(self):
        # Buat file Excel berisi baris valid, SKU salah, qty salah, dan duplikat
        wb = Workbook()
        ws = wb.active
        ws.append(["kode_sku", "qty", "catatan"])
        ws.append(["SKU001", 40, "Saldo awal"])
        ws.append(["SKU999", 10, "Tidak ada"])
        ws.append(["SKU002", -5, "Negatif"])
        ws.append(["SKU001", 20, "Duplikat"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile("stok.xlsx", buf.read())

        valid, errors, source_type = parse_stok_awal_file(uploaded)
        self.assertEqual(source_type, StokAwalBatch.SourceType.EXCEL)
        self.assertEqual(len(valid), 1)
        self.assertEqual(valid[0]["kode_sku"], "SKU001")
        self.assertEqual(len(errors), 3)

        # Commit dengan token yang sama dua kali -> hanya sekali masuk ledger!
        commit_stok_awal_batch(
            entries=valid,
            user=self.admin,
            source_type=source_type,
            nama_file="stok.xlsx",
            idempotency_token="tok-abc-123",
        )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 40)

        with self.assertRaises(DuplicateMovementError):
            commit_stok_awal_batch(
                entries=valid,
                user=self.admin,
                source_type=source_type,
                nama_file="stok.xlsx",
                idempotency_token="tok-abc-123",
            )
        self.assertEqual(get_produk_stock_total(self.p1.pk), 40)

        # Gudang & Owner tidak boleh akses halaman import stok awal
        self.client.force_login(self.gudang)
        self.assertEqual(self.client.get(reverse("stok:stok_awal")).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("stok:stok_awal")).status_code, 403)

    def test_api_and_admin_locks_plus_bulk_save_audit(self):
        post_stock_movement(
            produk=self.p1,
            movement_type=StockLedger.MovementType.STOK_AWAL,
            qty_change=50,
            reference_type="Init",
            reference_id=1,
            reference_code="INIT-LOCK",
            idempotency_key="init:lock:p1",
            user=self.admin,
        )

        # Opname bulk save writes AuditLog
        opname = StokOpname.objects.create(kode_opname="OPN-LOCK-1", created_by=self.gudang)
        item = StokOpnameItem.objects.create(opname=opname, produk=self.p1, stok_sistem=50, stok_fisik=50)
        self.client.force_login(self.gudang)
        self.client.post(
            reverse("stok:opname_bulk_save", args=[opname.pk]),
            {f"fisik_{item.pk}": "48", f"alasan_{item.pk}": "Selisih 2"},
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.Action.UPDATE,
                model_name="stok.stokopname",
                object_id=str(opname.pk),
            ).exists()
        )
        submit_stok_opname(opname.pk, self.gudang)
        approve_stok_opname(opname.pk, self.admin)

        # Pembuangan rusak approved
        rusak = PembuanganRusak.objects.create(
            kode_pembuangan="RSK-LOCK-1",
            produk=self.p1,
            qty=2,
            alasan="Rusak",
            created_by=self.gudang,
        )
        submit_pembuangan_rusak(rusak.pk, self.gudang)
        approve_pembuangan_rusak(rusak.pk, self.admin)

        # DRF API PATCH/DELETE rejected on approved opname & rusak
        api = APIClient()
        api.force_authenticate(user=self.gudang)
        self.assertEqual(
            api.patch(f"/api/stok-opname/{opname.pk}/", {"catatan": "Ubah"}, format="json").status_code,
            400,
        )
        self.assertEqual(api.delete(f"/api/stok-opname/{opname.pk}/").status_code, 400)
        self.assertEqual(
            api.patch(f"/api/pembuangan-rusak/{rusak.pk}/", {"qty": 1}, format="json").status_code,
            400,
        )
        self.assertEqual(api.delete(f"/api/pembuangan-rusak/{rusak.pk}/").status_code, 400)

        # Django Admin locked for non-draft records
        opname.refresh_from_db()
        rusak.refresh_from_db()
        opn_admin = StokOpnameAdmin(StokOpname, None)
        rsk_admin = PembuanganRusakAdmin(PembuanganRusak, None)
        lap_admin = LaporanProduksiAdmin(LaporanProduksi, None)
        self.assertFalse(opn_admin.has_change_permission(None, opname))
        self.assertFalse(opn_admin.has_delete_permission(None, opname))
        self.assertFalse(rsk_admin.has_change_permission(None, rusak))
        self.assertFalse(rsk_admin.has_delete_permission(None, rusak))

        lap = LaporanProduksi.objects.create(
            kode_laporan="PRD-LOCK-1",
            produk=self.p1,
            hasil_bagus=10,
            status=LaporanProduksi.Status.APPROVED,
            created_by=self.gudang,
        )
        self.assertFalse(lap_admin.has_change_permission(None, lap))
        self.assertFalse(lap_admin.has_delete_permission(None, lap))
