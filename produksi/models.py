from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def _default_today():
    return timezone.localdate()


class LaporanProduksi(models.Model):
    class Shift(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full Time"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Diajukan"
        REVISION_REQUESTED = "REVISION_REQUESTED", "Dikembalikan"
        APPROVED = "APPROVED", "Approved"

    kode_laporan = models.CharField(max_length=40, unique=True)
    tanggal = models.DateField(default=_default_today, db_index=True)
    shift = models.CharField(max_length=20, choices=Shift.choices, default=Shift.FULL_TIME)
    produk = models.ForeignKey(
        "master.Produk",
        on_delete=models.PROTECT,
        related_name="laporan_produksi",
    )
    target_qty = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    hasil_bagus = models.PositiveIntegerField(validators=[MinValueValidator(0)])
    reject_qty = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    jam_mulai = models.TimeField(null=True, blank=True)
    jam_selesai = models.TimeField(null=True, blank=True)
    downtime_menit = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    catatan = models.TextField(blank=True, default="")

    status = models.CharField(max_length=25, choices=Status.choices, default=Status.DRAFT, db_index=True)
    alasan_pengembalian = models.TextField(blank=True, default="")

    revisi_dari = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revisi_children",
    )
    nomor_revisi = models.PositiveIntegerField(default=0)
    is_superseded = models.BooleanField(default=False, db_index=True)
    alasan_revisi = models.TextField(blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="produksi_created",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="produksi_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-tanggal", "-id"]
        verbose_name = "Laporan Produksi"
        verbose_name_plural = "Laporan Produksi"

    @property
    def total_produksi(self) -> int:
        return int(self.hasil_bagus) + int(self.reject_qty)

    @property
    def persen_reject(self) -> float:
        total = self.total_produksi
        if total == 0:
            return 0.0
        return round((self.reject_qty / total) * 100.0, 2)

    @property
    def persen_target(self) -> float:
        if self.target_qty == 0:
            return 0.0
        return round((self.hasil_bagus / self.target_qty) * 100.0, 2)

    @property
    def is_editable(self) -> bool:
        return self.status in (self.Status.DRAFT, self.Status.REVISION_REQUESTED)

    @property
    def can_create_revision(self) -> bool:
        return self.status == self.Status.APPROVED and not self.is_superseded

    def __str__(self):
        rev = f" (Rev {self.nomor_revisi})" if self.nomor_revisi > 0 else ""
        return f"{self.kode_laporan}{rev} - {self.produk.kode_sku}"
