from django.contrib import admin

from .models import PembuanganRusak, StockLedger, StokAwalBatch, StokOpname, StokOpnameItem


@admin.register(StockLedger)
class StockLedgerAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "produk",
        "movement_type",
        "qty_change",
        "balance_after",
        "reference_code",
        "created_by",
    )
    list_filter = ("movement_type", "reference_type")
    search_fields = ("produk__kode_sku", "produk__nama", "reference_code", "idempotency_key")
    readonly_fields = [f.name for f in StockLedger._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class StokOpnameItemInline(admin.TabularInline):
    model = StokOpnameItem
    extra = 0
    readonly_fields = ("stok_sistem", "selisih")


@admin.register(StokOpname)
class StokOpnameAdmin(admin.ModelAdmin):
    list_display = ("kode_opname", "tanggal", "status", "created_by", "approved_by", "approved_at")
    list_filter = ("status", "tanggal")
    search_fields = ("kode_opname", "catatan")
    inlines = [StokOpnameItemInline]

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.status != StokOpname.Status.DRAFT:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status != StokOpname.Status.DRAFT:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(PembuanganRusak)
class PembuanganRusakAdmin(admin.ModelAdmin):
    list_display = ("kode_pembuangan", "tanggal", "produk", "qty", "status", "created_by", "approved_by")
    list_filter = ("status", "tanggal")
    search_fields = ("kode_pembuangan", "produk__kode_sku", "alasan")

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.status != PembuanganRusak.Status.DRAFT:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status != PembuanganRusak.Status.DRAFT:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(StokAwalBatch)
class StokAwalBatchAdmin(admin.ModelAdmin):
    list_display = ("kode_batch", "tanggal", "source_type", "total_baris", "created_by", "created_at")
    list_filter = ("source_type", "tanggal")
    readonly_fields = [f.name for f in StokAwalBatch._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
