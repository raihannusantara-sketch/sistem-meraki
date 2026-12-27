from django.contrib import admin

from .models import Customer, MappingSKUCustomer, Produk, Satuan


@admin.register(Satuan)
class SatuanAdmin(admin.ModelAdmin):
    list_display = ("kode", "nama", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("kode", "nama")


@admin.register(Produk)
class ProdukAdmin(admin.ModelAdmin):
    list_display = ("kode_sku", "nama", "satuan", "safety_stock", "is_active", "updated_at")
    list_filter = ("satuan", "is_active")
    search_fields = ("kode_sku", "nama")


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("kode_customer", "nama", "metode_pembayaran_default", "telepon", "email", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("kode_customer", "nama", "telepon", "email")


@admin.register(MappingSKUCustomer)
class MappingSKUCustomerAdmin(admin.ModelAdmin):
    list_display = (
        "customer",
        "kode_sku_customer",
        "barcode_customer",
        "produk",
        "nama_sku_customer",
        "po_unit",
        "is_active",
        "updated_at",
    )
    list_filter = ("customer", "is_active", "satuan_isi")
    search_fields = (
        "kode_sku_customer",
        "barcode_customer",
        "nama_sku_customer",
        "po_unit",
        "customer__nama",
        "produk__kode_sku",
        "produk__nama",
    )
