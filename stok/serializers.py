from rest_framework import serializers

from master.models import Produk

from .models import PembuanganRusak, StockLedger, StokOpname, StokOpnameItem


class StokProdukSerializer(serializers.ModelSerializer):
    satuan_kode = serializers.CharField(source="satuan.kode", read_only=True)
    stok_total = serializers.IntegerField(read_only=True)
    stok_keep = serializers.IntegerField(read_only=True)
    stok_available = serializers.IntegerField(read_only=True)

    class Meta:
        model = Produk
        fields = (
            "id",
            "kode_sku",
            "nama",
            "satuan_kode",
            "safety_stock",
            "stok_total",
            "stok_keep",
            "stok_available",
        )


class StockLedgerSerializer(serializers.ModelSerializer):
    produk_sku = serializers.CharField(source="produk.kode_sku", read_only=True)
    produk_nama = serializers.CharField(source="produk.nama", read_only=True)
    movement_type_display = serializers.CharField(source="get_movement_type_display", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")

    class Meta:
        model = StockLedger
        fields = (
            "id",
            "produk",
            "produk_sku",
            "produk_nama",
            "movement_type",
            "movement_type_display",
            "qty_change",
            "balance_after",
            "reference_type",
            "reference_id",
            "reference_code",
            "idempotency_key",
            "note",
            "created_by_username",
            "created_at",
        )
        read_only_fields = fields


class StokOpnameItemSerializer(serializers.ModelSerializer):
    produk_sku = serializers.CharField(source="produk.kode_sku", read_only=True)
    produk_nama = serializers.CharField(source="produk.nama", read_only=True)

    class Meta:
        model = StokOpnameItem
        fields = (
            "id",
            "produk",
            "produk_sku",
            "produk_nama",
            "stok_sistem",
            "stok_fisik",
            "selisih",
            "alasan_selisih",
        )
        read_only_fields = ("id", "stok_sistem", "selisih", "produk_sku", "produk_nama")


class StokOpnameSerializer(serializers.ModelSerializer):
    items = StokOpnameItemSerializer(many=True, read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")
    approved_by_username = serializers.CharField(source="approved_by.username", read_only=True, default="")

    class Meta:
        model = StokOpname
        fields = (
            "id",
            "kode_opname",
            "tanggal",
            "status",
            "catatan",
            "alasan_penolakan",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "items",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "kode_opname",
            "status",
            "alasan_penolakan",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "items",
            "created_at",
            "updated_at",
        )


class PembuanganRusakSerializer(serializers.ModelSerializer):
    produk_sku = serializers.CharField(source="produk.kode_sku", read_only=True)
    produk_nama = serializers.CharField(source="produk.nama", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")
    approved_by_username = serializers.CharField(source="approved_by.username", read_only=True, default="")

    class Meta:
        model = PembuanganRusak
        fields = (
            "id",
            "kode_pembuangan",
            "tanggal",
            "produk",
            "produk_sku",
            "produk_nama",
            "qty",
            "alasan",
            "status",
            "alasan_penolakan",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "kode_pembuangan",
            "status",
            "alasan_penolakan",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "created_at",
            "updated_at",
        )
