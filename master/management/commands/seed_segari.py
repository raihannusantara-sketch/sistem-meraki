from django.core.management.base import BaseCommand
from django.db import transaction

from audit.models import AuditLog
from audit.services import log_audit
from master.models import Customer, MappingSKUCustomer, Produk, Satuan

from .seed_master import SEED_PRODUCTS, SEED_UNITS

# 28 item yang diekstrak dari 2 foto PO asli PT Sayur Untuk Semua (Segari):
# - 250626-PO-318898-SUS-MCR-Jadetabek/1 (19 item)
# - 050326-PO-296815-SUS-MCR-Jadetabek/1 (25 item)
# Format tuple: (kode_sku_internal, segari_id, barcode, nama_po_segari, po_unit, isi_per_pack, satuan_isi_kode)
SEGARI_MAPPINGS = [
    ("SKU001", "31332000033", "SGR31332000033", "Rujak Cireng", "10 pcs / pack", 10, "pcs"),
    ("SKU002", "31332000452", "SGR31332000452", "Cireng Sambel Seblak Segari", "10 pcs / pack", 10, "pcs"),
    ("SKU003", "31332000134", "SGR31332000134", "Cireng Putih", "6 pcs / pack", 6, "pcs"),
    ("SKU004", "31332000032", "SGR31332000032", "Cilok Bumbu Kacang", "10 pcs / pack", 10, "pcs"),
    ("SKU005", "31332000133", "SGR31332000133", "Cilok Crispy Keju", "10 pcs / pack", 10, "pcs"),
    ("SKU006", "31332000135", "SGR31332000135", "Cilor", "5 pcs / pack", 5, "pcs"),
    ("SKU007", "31332000136", "SGR31332000136", "Baso Aci", "100 gram / pack", 100, "gram"),
    ("SKU008", "31332000031", "SGR31332000031", "Pisang Coklat Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU009", "31332000553", "SGR31332000553", "Cireng Ayam Suwir Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU010", "31332000028", "SGR31332000028", "Risol Mayo Smoked Beef Segari", "5 pcs / pack", 5, "pcs"),
    ("SKU011", "31332000893", "SGR31332000893", "Tahu Aci Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU013", "31332000551", "SGR31332000551", "Combro Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU014", "31332000030", "SGR31332000030", "Bakwan Sayur Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU015", "31332000029", "SGR31332000029", "Martabak Telur Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU016", "31332000387", "SGR31332000387", "Pisang Molen Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU018", "31332000026", "SGR31332000026", "Tahu Mercon Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU019", "31332000656", "SGR31332000656", "Bakwan Jagung Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU020", "31332000682", "SGR31332000682", "Abon Ayam Segari", "80 gram / pack", 80, "gram"),
    ("SKU021", "31332000153", "SGR31332000153", "Lalampa Segari", "5 pcs / pack", 5, "pcs"),
    ("SKU025", "31332001025", "SGR31332001025", "Roti Maryam Frozen Chocolate Cheese", "5 pcs / pack", 5, "pcs"),
    ("SKU026", "31332001023", "SGR31332001023", "Kebab Frozen Mini", "5 pcs / pack", 5, "pcs"),
    ("SKU027", "31332000895", "SGR31332000895", "Udang Rambutan Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU028", "31332000894", "SGR31332000894", "Udang Keju Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU029", "31332000896", "SGR31332000896", "Siomay Goreng Bumbu Kacang Segari", "8 pcs / pack", 8, "pcs"),
    ("SKU030", "31332000184", "SGR31332000184", "Sosis Solo Segari", "6 pcs / pack", 6, "pcs"),
    ("SKU031", "31332000389", "SGR31332000389", "Donut Regular Segari", "4 pcs / pack", 4, "pcs"),
    ("SKU032", "31332000388", "SGR31332000388", "Tempe Mendoan Frozen Segari", "4 pcs / pack", 4, "pcs"),
    ("SKU035", "31332000027", "SGR31332000027", "Pastel Segari", "6 pcs / pack", 6, "pcs"),
]


class Command(BaseCommand):
    help = (
        "Seed idempotent data Segari (PT Sayur Untuk Semua), "
        "selaraskan satuan produk SKU001-SKU035 ke 'pack', "
        "dan isi 28 mapping SKU Segari beserta barcode & PO Unit."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        units = {}
        for kode, nama in SEED_UNITS:
            satuan, created = Satuan.objects.get_or_create(
                kode=kode,
                defaults={"nama": nama, "is_active": True},
            )
            units[kode] = satuan
            if created:
                log_audit(
                    action=AuditLog.Action.CREATE,
                    instance=satuan,
                    changes={"source": "seed_segari", "kode": kode, "nama": nama},
                )

        satuan_pack = units["pack"]

        # Pastikan 35 produk ada dan menggunakan satuan stok 'pack' (Opsi A).
        produk_created = 0
        produk_switched = 0
        for idx, nama in enumerate(SEED_PRODUCTS, start=1):
            kode_sku = f"SKU{idx:03d}"
            produk, created = Produk.objects.get_or_create(
                kode_sku=kode_sku,
                defaults={
                    "nama": nama,
                    "satuan": satuan_pack,
                    "safety_stock": 0,
                    "is_active": True,
                },
            )
            if created:
                produk_created += 1
                log_audit(
                    action=AuditLog.Action.CREATE,
                    instance=produk,
                    changes={"source": "seed_segari", "kode_sku": kode_sku, "nama": nama, "satuan": "pack"},
                )
            elif produk.satuan_id != satuan_pack.pk:
                old_kode = produk.satuan.kode
                produk.satuan = satuan_pack
                produk.save(update_fields=["satuan", "updated_at"])
                produk_switched += 1
                log_audit(
                    action=AuditLog.Action.UPDATE,
                    instance=produk,
                    changes={"source": "seed_segari", "satuan": {"before": old_kode, "after": "pack"}},
                )

        # Seed Customer Segari
        customer, cust_created = Customer.objects.get_or_create(
            kode_customer="CUST-SGR",
            defaults={
                "nama": "PT Sayur Untuk Semua (Segari)",
                "email": "farand@segari.id",
                "alamat": (
                    "Jl. Halim Perdana Kusuma No.61, RT.005/RW.004, "
                    "Batuceper, Kota Tangerang, Banten 15122"
                ),
                "metode_pembayaran_default": "TOP - 14 Hari",
                "catatan": "Pelanggan utama (Segari). Satuan PO: pack.",
                "is_active": True,
            },
        )
        if cust_created:
            log_audit(
                action=AuditLog.Action.CREATE,
                instance=customer,
                changes={"source": "seed_segari", "kode_customer": "CUST-SGR", "nama": customer.nama},
            )

        # Seed 28 Mapping SKU Segari
        mapping_created = 0
        mapping_updated = 0
        mapping_existing = 0
        for kode_sku, segari_id, barcode, nama_po, po_unit, isi_per_pack, satuan_isi_kode in SEGARI_MAPPINGS:
            produk = Produk.objects.get(kode_sku=kode_sku)
            satuan_isi = units[satuan_isi_kode]
            mapping, created = MappingSKUCustomer.objects.get_or_create(
                customer=customer,
                kode_sku_customer=segari_id,
                defaults={
                    "barcode_customer": barcode,
                    "produk": produk,
                    "nama_sku_customer": nama_po,
                    "po_unit": po_unit,
                    "isi_per_pack": isi_per_pack,
                    "satuan_isi": satuan_isi,
                    "is_active": True,
                },
            )
            if created:
                mapping_created += 1
                log_audit(
                    action=AuditLog.Action.CREATE,
                    instance=mapping,
                    changes={
                        "source": "seed_segari",
                        "kode_sku_customer": segari_id,
                        "barcode_customer": barcode,
                        "produk": kode_sku,
                        "po_unit": po_unit,
                    },
                )
            else:
                # Lengkapi field baru bila masih kosong tanpa menimpa editan manual user
                changed = {}
                if not mapping.barcode_customer:
                    mapping.barcode_customer = barcode
                    changed["barcode_customer"] = {"before": "", "after": barcode}
                if not mapping.po_unit:
                    mapping.po_unit = po_unit
                    changed["po_unit"] = {"before": "", "after": po_unit}
                if mapping.isi_per_pack is None:
                    mapping.isi_per_pack = isi_per_pack
                    changed["isi_per_pack"] = {"before": None, "after": isi_per_pack}
                if mapping.satuan_isi_id is None:
                    mapping.satuan_isi = satuan_isi
                    changed["satuan_isi"] = {"before": None, "after": satuan_isi_kode}
                if changed:
                    mapping.save()
                    mapping_updated += 1
                    changed["source"] = "seed_segari"
                    log_audit(
                        action=AuditLog.Action.UPDATE,
                        instance=mapping,
                        changes=changed,
                    )
                else:
                    mapping_existing += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed Segari selesai: produk baru={produk_created}, "
                f"produk diubah ke pack={produk_switched}, "
                f"customer CUST-SGR={'baru' if cust_created else 'sudah ada'}, "
                f"mapping baru={mapping_created}, dilengkapi={mapping_updated}, "
                f"sudah ada={mapping_existing}."
            )
        )
