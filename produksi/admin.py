from django.contrib import admin

from .models import LaporanProduksi


@admin.register(LaporanProduksi)
class LaporanProduksiAdmin(admin.ModelAdmin):
    list_display = (
        "kode_laporan",
        "tanggal",
        "shift",
        "produk",
        "hasil_bagus",
        "reject_qty",
        "status",
        "nomor_revisi",
        "is_superseded",
        "approved_by",
    )
    list_filter = ("status", "shift", "is_superseded", "tanggal")
    search_fields = ("kode_laporan", "produk__kode_sku", "produk__nama")
    readonly_fields = ("approved_by", "approved_at", "submitted_at", "created_at", "updated_at")

    def has_change_permission(self, request, obj=None):
        if obj is not None and not obj.is_editable:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not obj.is_editable:
            return False
        return super().has_delete_permission(request, obj)
