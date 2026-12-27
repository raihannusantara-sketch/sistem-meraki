from rest_framework import serializers

from .models import LaporanProduksi


class LaporanProduksiSerializer(serializers.ModelSerializer):
    produk_sku = serializers.CharField(source="produk.kode_sku", read_only=True)
    produk_nama = serializers.CharField(source="produk.nama", read_only=True)
    shift_display = serializers.CharField(source="get_shift_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    persen_reject = serializers.FloatField(read_only=True)
    persen_target = serializers.FloatField(read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")
    approved_by_username = serializers.CharField(source="approved_by.username", read_only=True, default="")

    class Meta:
        model = LaporanProduksi
        fields = (
            "id",
            "kode_laporan",
            "tanggal",
            "shift",
            "shift_display",
            "produk",
            "produk_sku",
            "produk_nama",
            "target_qty",
            "hasil_bagus",
            "reject_qty",
            "jam_mulai",
            "jam_selesai",
            "downtime_menit",
            "catatan",
            "status",
            "status_display",
            "alasan_pengembalian",
            "revisi_dari",
            "nomor_revisi",
            "is_superseded",
            "alasan_revisi",
            "persen_reject",
            "persen_target",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "kode_laporan",
            "status",
            "status_display",
            "alasan_pengembalian",
            "revisi_dari",
            "nomor_revisi",
            "is_superseded",
            "alasan_revisi",
            "persen_reject",
            "persen_target",
            "created_by_username",
            "submitted_at",
            "approved_by_username",
            "approved_at",
            "created_at",
            "updated_at",
        )
