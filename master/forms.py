from django import forms

from .models import Customer, MappingSKUCustomer, Produk, Satuan


class BootstrapFormMixin:
    def _apply_bootstrap_classes(self):
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.update({"class": "form-check-input"})
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.update({"class": "form-select"})
            else:
                field.widget.attrs.update({"class": "form-control"})


class SatuanForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Satuan
        fields = ("kode", "nama", "is_active")
        labels = {
            "kode": "Kode Satuan",
            "nama": "Nama Satuan",
            "is_active": "Aktif",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class ProdukForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Produk
        fields = ("kode_sku", "nama", "satuan", "safety_stock", "is_active")
        labels = {
            "kode_sku": "Kode SKU",
            "nama": "Nama Produk",
            "satuan": "Satuan",
            "safety_stock": "Safety Stock",
            "is_active": "Aktif",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["satuan"].queryset = Satuan.objects.filter(is_active=True) | Satuan.objects.filter(pk=self.instance.satuan_id)
        else:
            self.fields["satuan"].queryset = Satuan.objects.filter(is_active=True)
        self._apply_bootstrap_classes()


class CustomerForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = (
            "kode_customer",
            "nama",
            "telepon",
            "email",
            "alamat",
            "metode_pembayaran_default",
            "catatan",
            "is_active",
        )
        labels = {
            "kode_customer": "Kode Customer",
            "nama": "Nama Customer",
            "telepon": "No. Telepon",
            "email": "Email",
            "alamat": "Alamat Pengantaran Default",
            "metode_pembayaran_default": "Metode Pembayaran Default (TOP)",
            "catatan": "Catatan",
            "is_active": "Aktif",
        }
        widgets = {
            "alamat": forms.Textarea(attrs={"rows": 2}),
            "catatan": forms.Textarea(attrs={"rows": 2}),
            "metode_pembayaran_default": forms.TextInput(attrs={"placeholder": "Contoh: TOP - 14 Hari"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class MappingSKUCustomerForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = MappingSKUCustomer
        fields = (
            "customer",
            "kode_sku_customer",
            "barcode_customer",
            "produk",
            "nama_sku_customer",
            "po_unit",
            "isi_per_pack",
            "satuan_isi",
            "catatan",
            "is_active",
        )
        labels = {
            "customer": "Customer",
            "kode_sku_customer": "ID / Kode SKU Customer",
            "barcode_customer": "Barcode Customer (opsional)",
            "produk": "Produk Internal (SKU)",
            "nama_sku_customer": "Nama Barang di PO Customer (opsional)",
            "po_unit": "PO Unit / Kemasan (opsional)",
            "isi_per_pack": "Isi per Pack (opsional)",
            "satuan_isi": "Satuan Isi (opsional)",
            "catatan": "Catatan",
            "is_active": "Aktif",
        }
        widgets = {
            "catatan": forms.Textarea(attrs={"rows": 2}),
            "po_unit": forms.TextInput(attrs={"placeholder": "Contoh: 10 pcs / pack"}),
            "barcode_customer": forms.TextInput(attrs={"placeholder": "Contoh: SGR31332000033"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["customer"].queryset = Customer.objects.filter(is_active=True) | Customer.objects.filter(pk=self.instance.customer_id)
            self.fields["produk"].queryset = Produk.objects.filter(is_active=True) | Produk.objects.filter(pk=self.instance.produk_id)
            if self.instance.satuan_isi_id:
                self.fields["satuan_isi"].queryset = Satuan.objects.filter(is_active=True) | Satuan.objects.filter(pk=self.instance.satuan_isi_id)
            else:
                self.fields["satuan_isi"].queryset = Satuan.objects.filter(is_active=True)
        else:
            self.fields["customer"].queryset = Customer.objects.filter(is_active=True)
            self.fields["produk"].queryset = Produk.objects.filter(is_active=True)
            self.fields["satuan_isi"].queryset = Satuan.objects.filter(is_active=True)
        self._apply_bootstrap_classes()
