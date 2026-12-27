from django.core.validators import MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Satuan(TimeStampedModel):
    kode = models.CharField(max_length=20, unique=True)
    nama = models.CharField(max_length=100)

    class Meta:
        ordering = ["kode"]
        verbose_name = "Satuan"
        verbose_name_plural = "Satuan"

    def save(self, *args, **kwargs):
        self.kode = self.kode.strip().lower()
        self.nama = self.nama.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.kode} ({self.nama})"


class Produk(TimeStampedModel):
    kode_sku = models.CharField(max_length=30, unique=True)
    nama = models.CharField(max_length=150)
    satuan = models.ForeignKey(
        Satuan,
        on_delete=models.PROTECT,
        related_name="produk_list",
    )
    safety_stock = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["kode_sku"]
        verbose_name = "Produk"
        verbose_name_plural = "Produk"

    def save(self, *args, **kwargs):
        self.kode_sku = self.kode_sku.strip().upper()
        self.nama = self.nama.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.kode_sku} - {self.nama}"


class Customer(TimeStampedModel):
    kode_customer = models.CharField(max_length=30, unique=True)
    nama = models.CharField(max_length=150)
    telepon = models.CharField(max_length=30, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    alamat = models.TextField(blank=True, default="")
    metode_pembayaran_default = models.CharField(max_length=60, blank=True, default="")
    catatan = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["kode_customer"]
        verbose_name = "Customer"
        verbose_name_plural = "Customer"

    def save(self, *args, **kwargs):
        self.kode_customer = self.kode_customer.strip().upper()
        self.nama = self.nama.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.kode_customer} - {self.nama}"


class MappingSKUCustomer(TimeStampedModel):
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="sku_mappings",
    )
    kode_sku_customer = models.CharField(max_length=50)
    barcode_customer = models.CharField(max_length=80, blank=True, default="", db_index=True)
    produk = models.ForeignKey(
        Produk,
        on_delete=models.PROTECT,
        related_name="customer_mappings",
    )
    nama_sku_customer = models.CharField(max_length=150, blank=True, default="")
    po_unit = models.CharField(max_length=60, blank=True, default="")
    isi_per_pack = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    satuan_isi = models.ForeignKey(
        Satuan,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mapping_isi_list",
    )
    catatan = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["customer__kode_customer", "kode_sku_customer"]
        verbose_name = "Mapping SKU Customer"
        verbose_name_plural = "Mapping SKU Customer"
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "kode_sku_customer"],
                name="uniq_customer_kode_sku_customer",
            )
        ]

    def save(self, *args, **kwargs):
        self.kode_sku_customer = self.kode_sku_customer.strip().upper()
        self.barcode_customer = self.barcode_customer.strip().upper()
        self.nama_sku_customer = self.nama_sku_customer.strip()
        self.po_unit = self.po_unit.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.customer.kode_customer}:{self.kode_sku_customer} -> {self.produk.kode_sku}"
