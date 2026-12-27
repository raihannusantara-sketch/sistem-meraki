from rest_framework import serializers

from .models import Customer, MappingSKUCustomer, Produk, Satuan


class SatuanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Satuan
        fields = ("id", "kode", "nama", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class ProdukSerializer(serializers.ModelSerializer):
    satuan_kode = serializers.CharField(source="satuan.kode", read_only=True)

    class Meta:
        model = Produk
        fields = (
            "id",
            "kode_sku",
            "nama",
            "satuan",
            "satuan_kode",
            "safety_stock",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "satuan_kode", "created_at", "updated_at")


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = (
            "id",
            "kode_customer",
            "nama",
            "telepon",
            "email",
            "alamat",
            "metode_pembayaran_default",
            "catatan",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class MappingSKUCustomerSerializer(serializers.ModelSerializer):
    customer_kode = serializers.CharField(source="customer.kode_customer", read_only=True)
    produk_sku = serializers.CharField(source="produk.kode_sku", read_only=True)
    satuan_isi_kode = serializers.CharField(source="satuan_isi.kode", read_only=True, default="")

    class Meta:
        model = MappingSKUCustomer
        fields = (
            "id",
            "customer",
            "customer_kode",
            "kode_sku_customer",
            "barcode_customer",
            "produk",
            "produk_sku",
            "nama_sku_customer",
            "po_unit",
            "isi_per_pack",
            "satuan_isi",
            "satuan_isi_kode",
            "catatan",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "customer_kode", "produk_sku", "satuan_isi_kode", "created_at", "updated_at")
