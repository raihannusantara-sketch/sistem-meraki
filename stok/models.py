from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def _default_today():
    return timezone.localdate()


class StockLedger(models.Model):
    class MovementType(models.TextChoices):
        STOK_AWAL = "STOK_AWAL", "Stok Awal"
        PRODUKSI_MASUK = "PRODUKSI_MASUK", "Produksi Masuk"
        REVISI_PRODUKSI = "REVISI_PRODUKSI", "Revisi Produksi"
        DO_KELUAR = "DO_KELUAR", "DO Keluar"
        OPNAME_ADJUSTMENT = "OPNAME_ADJUSTMENT", "Penyesuaian Opname"
        RUSAK_DIBUANG = "RUSAK_DIBUANG", "Barang Rusak Dibuang"

    produk = models.ForeignKey(
        "master.Produk",
        on_delete=models.PROTECT,
        related_name="stock_ledger_entries",
    )
    movement_type = models.CharField(max_length=25, choices=MovementType.choices, db_index=True)
    qty_change = models.IntegerField()
    balance_after = models.IntegerField()
    reference_type = models.CharField(max_length=50, db_index=True)
    reference_id = models.CharField(max_length=64, blank=True, default="")
    reference_code = models.CharField(max_length=60, blank=True, default="", db_index=True)
    idempotency_key = models.CharField(max_length=120, unique=True)
    note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Ledger Stok"
        verbose_name_plural = "Ledger Stok"
        indexes = [
            models.Index(fields=["produk", "created_at"]),
            models.Index(fields=["reference_type", "reference_id"]),
        ]

    def __str__(self):
        sign = "+" if self.qty_change > 0 else ""
        return f"{self.produk.kode_sku} {sign}{self.qty_change} ({self.movement_type})"


class StokAwalBatch(models.Model):
    class SourceType(models.TextChoices):
        MANUAL = "MANUAL", "Input Manual"
        EXCEL = "EXCEL", "Upload Excel"
        CSV = "CSV", "Upload CSV"

    kode_batch = models.CharField(max_length=40, unique=True)
    tanggal = models.DateField(default=_default_today)
    source_type = models.CharField(max_length=15, choices=SourceType.choices, default=SourceType.MANUAL)
    nama_file = models.CharField(max_length=255, blank=True, default="")
    total_baris = models.PositiveIntegerField(default=0)
    catatan = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stok_awal_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Batch Stok Awal"
        verbose_name_plural = "Batch Stok Awal"

    def __str__(self):
        return f"{self.kode_batch} ({self.get_source_type_display()})"


class StokOpname(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Diajukan"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Ditolak"

    kode_opname = models.CharField(max_length=40, unique=True)
    tanggal = models.DateField(default=_default_today, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    catatan = models.TextField(blank=True, default="")
    alasan_penolakan = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="opname_created",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="opname_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Stok Opname"
        verbose_name_plural = "Stok Opname"

    def __str__(self):
        return f"{self.kode_opname} ({self.tanggal})"


class StokOpnameItem(models.Model):
    opname = models.ForeignKey(StokOpname, on_delete=models.CASCADE, related_name="items")
    produk = models.ForeignKey("master.Produk", on_delete=models.PROTECT, related_name="opname_items")
    stok_sistem = models.IntegerField(default=0)
    stok_fisik = models.PositiveIntegerField(validators=[MinValueValidator(0)])
    selisih = models.IntegerField(default=0)
    alasan_selisih = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["produk__kode_sku"]
        verbose_name = "Detail Stok Opname"
        verbose_name_plural = "Detail Stok Opname"
        constraints = [
            models.UniqueConstraint(fields=["opname", "produk"], name="uniq_opname_produk"),
        ]

    def save(self, *args, **kwargs):
        self.selisih = int(self.stok_fisik) - int(self.stok_sistem)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.opname.kode_opname} - {self.produk.kode_sku} ({self.selisih:+d})"


class PembuanganRusak(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Diajukan"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Ditolak"

    kode_pembuangan = models.CharField(max_length=40, unique=True)
    tanggal = models.DateField(default=_default_today, db_index=True)
    produk = models.ForeignKey("master.Produk", on_delete=models.PROTECT, related_name="pembuangan_rusak")
    qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    alasan = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    alasan_penolakan = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pembuangan_created",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pembuangan_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Pembuangan Barang Rusak"
        verbose_name_plural = "Pembuangan Barang Rusak"

    def __str__(self):
        return f"{self.kode_pembuangan} - {self.produk.kode_sku} ({self.qty})"
