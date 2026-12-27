from django import forms
from django.utils import timezone

from master.models import Produk

from .models import PembuanganRusak, StokOpname, StokOpnameItem


class StokOpnameForm(forms.ModelForm):
    class Meta:
        model = StokOpname
        fields = ("tanggal", "catatan")
        labels = {"tanggal": "Tanggal Opname", "catatan": "Catatan"}
        widgets = {
            "tanggal": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "catatan": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }


class StokOpnameItemForm(forms.ModelForm):
    class Meta:
        model = StokOpnameItem
        fields = ("produk", "stok_fisik", "alasan_selisih")
        labels = {
            "produk": "Produk (SKU)",
            "stok_fisik": "Stok Fisik (pack)",
            "alasan_selisih": "Alasan Selisih (wajib bila ada selisih)",
        }
        widgets = {
            "produk": forms.Select(attrs={"class": "form-select"}),
            "stok_fisik": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "alasan_selisih": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["produk"].queryset = Produk.objects.select_related("satuan").filter(is_active=True)


class PembuanganRusakForm(forms.ModelForm):
    class Meta:
        model = PembuanganRusak
        fields = ("tanggal", "produk", "qty", "alasan")
        labels = {
            "tanggal": "Tanggal",
            "produk": "Produk (SKU)",
            "qty": "Jumlah Rusak / Dibuang (pack)",
            "alasan": "Alasan Pembuangan",
        }
        widgets = {
            "tanggal": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "produk": forms.Select(attrs={"class": "form-select"}),
            "qty": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "alasan": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["produk"].queryset = Produk.objects.select_related("satuan").filter(is_active=True)


class StokAwalManualForm(forms.Form):
    tanggal = forms.DateField(
        label="Tanggal",
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    produk = forms.ModelChoiceField(
        label="Produk (SKU)",
        queryset=Produk.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    qty = forms.IntegerField(
        label="Qty Stok Awal (pack)",
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1}),
    )
    catatan = forms.CharField(
        label="Catatan",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: Saldo awal gudang"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["produk"].queryset = Produk.objects.select_related("satuan").filter(is_active=True)


class StokAwalUploadForm(forms.Form):
    tanggal = forms.DateField(
        label="Tanggal",
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    file = forms.FileField(
        label="File Excel (.xlsx) atau CSV (.csv)",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".xlsx,.csv"}),
    )
    catatan = forms.CharField(
        label="Catatan Batch (opsional)",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
