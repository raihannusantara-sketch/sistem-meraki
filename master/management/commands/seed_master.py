from django.core.management.base import BaseCommand
from django.db import transaction

from audit.models import AuditLog
from audit.services import log_audit
from master.models import Produk, Satuan

# Daftar 35 produk dari BLUEPRINT.md (urutan 1 s.d. 35 -> SKU001 s.d. SKU035)
SEED_PRODUCTS = [
    "Cireng Rujak",
    "Cireng Seblak",
    "Cireng Putih",
    "Cilok Kacang",
    "Cilok Keju",
    "Cilor",
    "Bakso Aci",
    "Pisang Coklat",
    "Cireng Suwir",
    "Risol Mayo",
    "Tahu Aci",
    "Pisang Goreng Wijen",
    "Combro",
    "Bakwan Sayur",
    "Martabak Telur",
    "Molen",
    "Panada",
    "Tahu Mercon",
    "Bakwan Jagung",
    "Abon Ayam",
    "Lalampa",
    "Lontong",
    "Samosa Frozen",
    "Roti Maryam Original",
    "Roti Maryam Coklat Keju",
    "Kebab Frozen",
    "Udang Rambutan",
    "Udang Keju",
    "Siomay Goreng",
    "Sosis Solo",
    "Donut",
    "Tempe",
    "Roti Coklat",
    "Roti Mozarela",
    "Pastel",
]

SEED_UNITS = [
    ("pack", "Pack"),
    ("pcs", "Pieces"),
    ("gram", "Gram"),
]


class Command(BaseCommand):
    help = "Seed idempotent satuan (pack, pcs, gram) dan 35 produk (SKU001-SKU035, satuan stok pack)."

    @transaction.atomic
    def handle(self, *args, **options):
        units = {}
        new_units = []
        for kode, nama in SEED_UNITS:
            satuan, created = Satuan.objects.get_or_create(
                kode=kode,
                defaults={"nama": nama, "is_active": True},
            )
            units[kode] = satuan
            if created:
                new_units.append(kode)
                log_audit(
                    action=AuditLog.Action.CREATE,
                    instance=satuan,
                    changes={"source": "seed_master", "kode": kode, "nama": nama},
                )

        satuan_pack = units["pack"]
        created_count = 0
        existing_count = 0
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
                created_count += 1
                log_audit(
                    action=AuditLog.Action.CREATE,
                    instance=produk,
                    changes={
                        "source": "seed_master",
                        "kode_sku": kode_sku,
                        "nama": nama,
                        "satuan": "pack",
                    },
                )
            else:
                existing_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed master selesai: satuan baru={new_units or '-'}, "
                f"produk baru: {created_count}, sudah ada: {existing_count}."
            )
        )
