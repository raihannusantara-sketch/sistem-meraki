from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from accounts.models import User
from accounts.permissions import RoleRequiredMixin
from audit.models import AuditLog
from audit.services import compute_diff, log_audit, snapshot_model

from .forms import CustomerForm, MappingSKUCustomerForm, ProdukForm, SatuanForm
from .models import Customer, MappingSKUCustomer, Produk, Satuan

READ_ROLES = (User.Role.ADMIN, User.Role.OWNER, User.Role.GUDANG)
WRITE_ROLES = (User.Role.ADMIN,)


class AuditedCreateView(RoleRequiredMixin, CreateView):
    allowed_roles = WRITE_ROLES
    audit_fields: list[str] = []
    entity_label: str = "Data"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_audit(
            action=AuditLog.Action.CREATE,
            request=self.request,
            instance=self.object,
            changes={"after": snapshot_model(self.object, self.audit_fields)},
        )
        messages.success(self.request, f"{self.entity_label} '{self.object}' berhasil ditambahkan.")
        return response


class AuditedUpdateView(RoleRequiredMixin, UpdateView):
    allowed_roles = WRITE_ROLES
    audit_fields: list[str] = []
    entity_label: str = "Data"

    def form_valid(self, form):
        old_obj = self.model.objects.get(pk=self.object.pk)
        before = snapshot_model(old_obj, self.audit_fields)
        response = super().form_valid(form)
        after = snapshot_model(self.object, self.audit_fields)
        diff = compute_diff(before, after)
        if diff:
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=self.request,
                instance=self.object,
                changes=diff,
            )
        messages.success(self.request, f"{self.entity_label} '{self.object}' berhasil diperbarui.")
        return response


class BaseToggleActiveView(RoleRequiredMixin, View):
    allowed_roles = WRITE_ROLES
    model = None
    redirect_url_name = ""
    entity_label = "Data"

    def post(self, request, pk):
        obj = get_object_or_404(self.model, pk=pk)
        before = obj.is_active
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active", "updated_at"])
        action = AuditLog.Action.ACTIVATE if obj.is_active else AuditLog.Action.DEACTIVATE
        log_audit(
            action=action,
            request=request,
            instance=obj,
            changes={"is_active": {"before": before, "after": obj.is_active}},
        )
        status_label = "diaktifkan" if obj.is_active else "dinonaktifkan"
        messages.success(request, f"{self.entity_label} '{obj}' berhasil {status_label}.")
        return redirect(self.redirect_url_name)


# --- Satuan ---
class SatuanListView(RoleRequiredMixin, ListView):
    model = Satuan
    template_name = "master/satuan_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = READ_ROLES

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        if q:
            qs = qs.filter(Q(kode__icontains=q) | Q(nama__icontains=q))
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        return ctx


class SatuanCreateView(AuditedCreateView):
    model = Satuan
    form_class = SatuanForm
    template_name = "master/satuan_form.html"
    success_url = reverse_lazy("master:satuan_list")
    audit_fields = ["kode", "nama", "is_active"]
    entity_label = "Satuan"


class SatuanUpdateView(AuditedUpdateView):
    model = Satuan
    form_class = SatuanForm
    template_name = "master/satuan_form.html"
    success_url = reverse_lazy("master:satuan_list")
    audit_fields = ["kode", "nama", "is_active"]
    entity_label = "Satuan"


class SatuanToggleActiveView(BaseToggleActiveView):
    model = Satuan
    redirect_url_name = "master:satuan_list"
    entity_label = "Satuan"


# --- Produk ---
class ProdukListView(RoleRequiredMixin, ListView):
    model = Produk
    template_name = "master/produk_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = READ_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("satuan")
        q = self.request.GET.get("q", "").strip()
        satuan_id = self.request.GET.get("satuan", "").strip()
        status = self.request.GET.get("status", "").strip()
        if q:
            qs = qs.filter(Q(kode_sku__icontains=q) | Q(nama__icontains=q))
        if satuan_id.isdigit():
            qs = qs.filter(satuan_id=int(satuan_id))
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_satuan"] = self.request.GET.get("satuan", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["satuan_list"] = Satuan.objects.all()
        return ctx


class ProdukCreateView(AuditedCreateView):
    model = Produk
    form_class = ProdukForm
    template_name = "master/produk_form.html"
    success_url = reverse_lazy("master:produk_list")
    audit_fields = ["kode_sku", "nama", "satuan", "safety_stock", "is_active"]
    entity_label = "Produk"


class ProdukUpdateView(AuditedUpdateView):
    model = Produk
    form_class = ProdukForm
    template_name = "master/produk_form.html"
    success_url = reverse_lazy("master:produk_list")
    audit_fields = ["kode_sku", "nama", "satuan", "safety_stock", "is_active"]
    entity_label = "Produk"


class ProdukToggleActiveView(BaseToggleActiveView):
    model = Produk
    redirect_url_name = "master:produk_list"
    entity_label = "Produk"


# --- Customer ---
class CustomerListView(RoleRequiredMixin, ListView):
    model = Customer
    template_name = "master/customer_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = READ_ROLES

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        if q:
            qs = qs.filter(
                Q(kode_customer__icontains=q)
                | Q(nama__icontains=q)
                | Q(telepon__icontains=q)
                | Q(email__icontains=q)
            )
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        return ctx


class CustomerCreateView(AuditedCreateView):
    model = Customer
    form_class = CustomerForm
    template_name = "master/customer_form.html"
    success_url = reverse_lazy("master:customer_list")
    audit_fields = [
        "kode_customer",
        "nama",
        "telepon",
        "email",
        "alamat",
        "metode_pembayaran_default",
        "catatan",
        "is_active",
    ]
    entity_label = "Customer"


class CustomerUpdateView(AuditedUpdateView):
    model = Customer
    form_class = CustomerForm
    template_name = "master/customer_form.html"
    success_url = reverse_lazy("master:customer_list")
    audit_fields = [
        "kode_customer",
        "nama",
        "telepon",
        "email",
        "alamat",
        "metode_pembayaran_default",
        "catatan",
        "is_active",
    ]
    entity_label = "Customer"


class CustomerToggleActiveView(BaseToggleActiveView):
    model = Customer
    redirect_url_name = "master:customer_list"
    entity_label = "Customer"


# --- Mapping SKU Customer ---
class MappingListView(RoleRequiredMixin, ListView):
    model = MappingSKUCustomer
    template_name = "master/mapping_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = READ_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("customer", "produk", "produk__satuan", "satuan_isi")
        q = self.request.GET.get("q", "").strip()
        customer_id = self.request.GET.get("customer", "").strip()
        status = self.request.GET.get("status", "").strip()
        if q:
            qs = qs.filter(
                Q(kode_sku_customer__icontains=q)
                | Q(barcode_customer__icontains=q)
                | Q(nama_sku_customer__icontains=q)
                | Q(po_unit__icontains=q)
                | Q(customer__nama__icontains=q)
                | Q(customer__kode_customer__icontains=q)
                | Q(produk__kode_sku__icontains=q)
                | Q(produk__nama__icontains=q)
            )
        if customer_id.isdigit():
            qs = qs.filter(customer_id=int(customer_id))
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_customer"] = self.request.GET.get("customer", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["customers"] = Customer.objects.all()
        return ctx


class MappingCreateView(AuditedCreateView):
    model = MappingSKUCustomer
    form_class = MappingSKUCustomerForm
    template_name = "master/mapping_form.html"
    success_url = reverse_lazy("master:mapping_list")
    audit_fields = [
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
    ]
    entity_label = "Mapping SKU"


class MappingUpdateView(AuditedUpdateView):
    model = MappingSKUCustomer
    form_class = MappingSKUCustomerForm
    template_name = "master/mapping_form.html"
    success_url = reverse_lazy("master:mapping_list")
    audit_fields = [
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
    ]
    entity_label = "Mapping SKU"


class MappingToggleActiveView(BaseToggleActiveView):
    model = MappingSKUCustomer
    redirect_url_name = "master:mapping_list"
    entity_label = "Mapping SKU"
