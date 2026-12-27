from django import forms

from master.models import Produk

from .models import LaporanProduksi


class LaporanProduksiForm(forms.ModelForm):
    class Meta:
        model = LaporanProduksi
        fields = (
            "tanggal",
            "shift",
            "produk",
            "target_qty",
            "hasil_bagus",
            "reject_qty",
            "jam_mulai",
            "jam_selesai",
            "downtime_menit",
            "catatan",
        )
        labels = {
            "tanggal": "Tanggal Produksi",
            "shift": "Shift",
            "produk": "Produk (SKU)",
            "target_qty": "Target (pack)",
            "hasil_bagus": "Hasil Bagus (pack)",
            "reject_qty": "Reject / Waste (pack)",
            "jam_mulai": "Jam Mulai (opsional)",
            "jam_selesai": "Jam Selesai (opsional)",
            "downtime_menit": "Downtime (menit)",
            "catatan": "Catatan Kendala",
        }
        widgets = {
            "tanggal": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "shift": forms.Select(attrs={"class": "form-select"}),
            "produk": forms.Select(attrs={"class": "form-select"}),
            "target_qty": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "hasil_bagus": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "reject_qty": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "jam_mulai": forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
            "jam_selesai": forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
            "downtime_menit": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "catatan": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.revisi_dari_id:
            # Revisi tidak boleh mengubah produk/tanggal/shift agar selisih stok akurat.
            self.fields["produk"].disabled = True
            self.fields["tanggal"].disabled = True
            self.fields["shift"].disabled = True
        self.fields["produk"].queryset = Produk.objects.select_related("satuan").filter(is_active=True)


class RevisiLaporanProduksiForm(forms.Form):
    target_qty = forms.IntegerField(
        label="Target (pack)",
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0}),
    )
    hasil_bagus = forms.IntegerField(
        label="Hasil Bagus Baru (pack)",
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0}),
    )
    reject_qty = forms.IntegerField(
        label="Reject / Waste Baru (pack)",
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0}),
    )
    downtime_menit = forms.IntegerField(
        label="Downtime (menit)",
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0}),
    )
    alasan_revisi = forms.CharField(
        label="Alasan Revisi (wajib)",
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )
    catatan = forms.CharField(
        label="Catatan Tambahan",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )
