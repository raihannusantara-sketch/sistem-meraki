from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from master.models import Produk, Satuan
from stok.models import StockLedger
from stok.services import get_produk_stock_total

from .models import LaporanProduksi
from .services import (
    InvalidWorkflowStateError,
    approve_laporan_produksi,
    build_rekap_produksi,
    create_revision_from_approved,
    return_laporan_produksi,
    submit_laporan_produksi,
)


class ProduksiWorkflowAndAntiDoubleApproveTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="adm_p", password="Password123!", role=User.Role.ADMIN)
        self.gudang = User.objects.create_user(username="gdg_p", password="Password123!", role=User.Role.GUDANG)
        self.owner = User.objects.create_user(username="own_p", password="Password123!", role=User.Role.OWNER)
        self.pack = Satuan.objects.create(kode="pack", nama="Pack")
        self.produk = Produk.objects.create(kode_sku="SKU001", nama="Cireng Rujak", satuan=self.pack)

    def test_shift_only_full_time(self):
        choices = list(LaporanProduksi.Shift.choices)
        self.assertEqual(len(choices), 1)
        self.assertEqual(choices[0][0], "FULL_TIME")

    def test_full_workflow_and_double_approve_prevented(self):
        # Gudang buat draft -> submit
        self.client.force_login(self.gudang)
        resp = self.client.post(
            reverse("produksi:create"),
            {
                "tanggal": "2026-12-27",
                "shift": "FULL_TIME",
                "produk": self.produk.pk,
                "target_qty": 100,
                "hasil_bagus": 90,
                "reject_qty": 10,
                "downtime_menit": 15,
                "catatan": "Awal",
            },
        )
        self.assertEqual(resp.status_code, 302)
        lap = LaporanProduksi.objects.first()
        self.assertEqual(lap.status, LaporanProduksi.Status.DRAFT)
        self.client.post(reverse("produksi:submit", args=[lap.pk]))
        lap.refresh_from_db()
        self.assertEqual(lap.status, LaporanProduksi.Status.SUBMITTED)

        # Admin balikin -> Gudang perbaiki -> Submit ulang
        return_laporan_produksi(lap.pk, self.admin, "Cek ulang hasil bagus")
        lap.refresh_from_db()
        self.assertEqual(lap.status, LaporanProduksi.Status.REVISION_REQUESTED)
        self.client.post(
            reverse("produksi:update", args=[lap.pk]),
            {
                "tanggal": "2026-12-27",
                "shift": "FULL_TIME",
                "produk": self.produk.pk,
                "target_qty": 100,
                "hasil_bagus": 95,
                "reject_qty": 5,
                "downtime_menit": 15,
                "catatan": "Sudah dicek ulang",
            },
        )
        submit_laporan_produksi(lap.pk, self.gudang)

        # Admin approve pertama kali -> stok naik 95
        self.client.force_login(self.admin)
        self.client.post(reverse("produksi:approve", args=[lap.pk]))
        self.assertEqual(get_produk_stock_total(self.produk.pk), 95)
        self.assertEqual(StockLedger.objects.filter(produk=self.produk).count(), 1)

        # Approve kedua kali (HTTP) -> stok tetap 95, ledger tetap 1!
        self.client.post(reverse("produksi:approve", args=[lap.pk]))
        self.assertEqual(get_produk_stock_total(self.produk.pk), 95)
        self.assertEqual(StockLedger.objects.filter(produk=self.produk).count(), 1)

        # Approve kedua kali (service) -> raises InvalidWorkflowStateError
        with self.assertRaises(InvalidWorkflowStateError):
            approve_laporan_produksi(lap.pk, self.admin)

        # Approve kedua kali (API) -> HTTP 400, stok tetap 95
        api = APIClient()
        api.force_authenticate(user=self.admin)
        api_resp = api.post(f"/api/laporan-produksi/{lap.pk}/approve/")
        self.assertEqual(api_resp.status_code, 400)
        self.assertEqual(get_produk_stock_total(self.produk.pk), 95)
        self.assertEqual(StockLedger.objects.filter(produk=self.produk).count(), 1)

        # Laporan APPROVED terkunci (tidak bisa diedit via web maupun API)
        api.force_authenticate(user=self.gudang)
        patch_resp = api.patch(f"/api/laporan-produksi/{lap.pk}/", {"hasil_bagus": 500}, format="json")
        self.assertEqual(patch_resp.status_code, 400)
        lap.refresh_from_db()
        self.assertEqual(lap.hasil_bagus, 95)

    def test_revision_posts_only_delta_and_rekap_does_not_double_count(self):
        lap = LaporanProduksi.objects.create(
            kode_laporan="PRD-20261227-001",
            tanggal=date(2026, 12, 27),
            shift="FULL_TIME",
            produk=self.produk,
            target_qty=100,
            hasil_bagus=100,
            reject_qty=5,
            downtime_menit=10,
            created_by=self.gudang,
        )
        submit_laporan_produksi(lap.pk, self.gudang)
        approve_laporan_produksi(lap.pk, self.admin)
        self.assertEqual(get_produk_stock_total(self.produk.pk), 100)

        # Revisi dari 100 -> 85 (selisih -15)
        rev = create_revision_from_approved(
            lap.pk,
            target_qty=100,
            hasil_bagus=85,
            reject_qty=20,
            downtime_menit=25,
            alasan_revisi="Ditemukan 15 pack rusak saat hitung ulang",
            catatan="Revisi 1",
            user=self.gudang,
        )
        submit_laporan_produksi(rev.pk, self.gudang)
        _, delta = approve_laporan_produksi(rev.pk, self.admin)
        self.assertEqual(delta, -15)
        self.assertEqual(get_produk_stock_total(self.produk.pk), 85)
        self.assertEqual(StockLedger.objects.filter(produk=self.produk).count(), 2)

        # Double approve revisi ditolak
        with self.assertRaises(InvalidWorkflowStateError):
            approve_laporan_produksi(rev.pk, self.admin)
        self.assertEqual(get_produk_stock_total(self.produk.pk), 85)

        # Rekap harian, mingguan, bulanan hanya hitung versi revisi terbaru (85 bagus, 20 reject, 25 downtime)
        for periode in ("harian", "mingguan", "bulanan"):
            rows = build_rekap_produksi(periode=periode, produk_id=self.produk.pk)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["hasil_bagus"], 85)
            self.assertEqual(rows[0]["reject"], 20)
            self.assertEqual(rows[0]["downtime_menit"], 25)
            self.assertEqual(rows[0]["persen_reject"], round(20 / 105 * 100, 2))

    def test_role_permissions_owner_monitoring_only_and_admin_approves(self):
        lap = LaporanProduksi.objects.create(
            kode_laporan="PRD-20261227-010",
            tanggal=date(2026, 12, 27),
            shift="FULL_TIME",
            produk=self.produk,
            target_qty=50,
            hasil_bagus=40,
            reject_qty=2,
            created_by=self.gudang,
        )
        submit_laporan_produksi(lap.pk, self.gudang)

        # Owner hanya boleh lihat (GET 200), semua aksi tulis/approve -> 403
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("produksi:list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("produksi:rekap")).status_code, 200)
        self.assertEqual(self.client.get(reverse("produksi:create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("produksi:approve", args=[lap.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("produksi:return", args=[lap.pk])).status_code, 403)

        # Gudang tidak boleh approve/return
        self.client.force_login(self.gudang)
        self.assertEqual(self.client.post(reverse("produksi:approve", args=[lap.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("produksi:return", args=[lap.pk])).status_code, 403)

        # Admin tidak boleh input laporan produksi gudang (khusus approve/return)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("produksi:create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("produksi:list")).status_code, 200)
