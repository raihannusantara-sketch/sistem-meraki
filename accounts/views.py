from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from audit.models import AuditLog
from audit.services import compute_diff, log_audit, snapshot_model
from master.models import Customer, MappingSKUCustomer, Produk, Satuan
from produksi.models import LaporanProduksi
from stok.models import PembuanganRusak, StokOpname
from stok.services import get_stock_totals_map

from .forms import (
    StyledLoginForm,
    UserCreateForm,
    UserResetPasswordForm,
    UserUpdateForm,
)
from .models import User
from .permissions import RoleRequiredMixin

USER_AUDIT_FIELDS = ["username", "first_name", "last_name", "email", "phone", "role", "is_active"]


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = StyledLoginForm
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["total_produk"] = Produk.objects.filter(is_active=True).count()
        ctx["total_satuan"] = Satuan.objects.filter(is_active=True).count()
        ctx["total_customer"] = Customer.objects.filter(is_active=True).count()
        ctx["total_mapping"] = MappingSKUCustomer.objects.filter(is_active=True).count()
        ctx["total_stok_fisik"] = sum(get_stock_totals_map().values())
        ctx["pending_produksi"] = LaporanProduksi.objects.filter(status=LaporanProduksi.Status.SUBMITTED).count()
        ctx["pending_opname"] = StokOpname.objects.filter(status=StokOpname.Status.SUBMITTED).count()
        ctx["pending_rusak"] = PembuanganRusak.objects.filter(status=PembuanganRusak.Status.SUBMITTED).count()
        ctx["total_pending_approval"] = (
            ctx["pending_produksi"] + ctx["pending_opname"] + ctx["pending_rusak"]
        )
        if self.request.user.has_any_role((User.Role.ADMIN,)):
            ctx["total_users"] = User.objects.filter(is_active=True).count()
        if self.request.user.has_any_role((User.Role.ADMIN, User.Role.OWNER)):
            ctx["recent_logs"] = AuditLog.objects.select_related("user")[:8]
        return ctx


class UserListView(RoleRequiredMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 20
    allowed_roles = (User.Role.ADMIN,)

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        role = self.request.GET.get("role", "").strip()
        status = self.request.GET.get("status", "").strip()
        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        if role:
            qs = qs.filter(role=role)
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_role"] = self.request.GET.get("role", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["roles"] = User.Role.choices
        return ctx


class UserCreateView(RoleRequiredMixin, CreateView):
    model = User
    form_class = UserCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")
    allowed_roles = (User.Role.ADMIN,)

    def form_valid(self, form):
        response = super().form_valid(form)
        log_audit(
            action=AuditLog.Action.CREATE,
            request=self.request,
            instance=self.object,
            changes={"after": snapshot_model(self.object, USER_AUDIT_FIELDS)},
        )
        messages.success(self.request, f"User '{self.object.username}' berhasil ditambahkan.")
        return response


class UserUpdateView(RoleRequiredMixin, UpdateView):
    model = User
    form_class = UserUpdateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")
    allowed_roles = (User.Role.ADMIN,)

    def form_valid(self, form):
        old_instance = User.objects.get(pk=self.object.pk)
        before = snapshot_model(old_instance, USER_AUDIT_FIELDS)
        response = super().form_valid(form)
        after = snapshot_model(self.object, USER_AUDIT_FIELDS)
        diff = compute_diff(before, after)
        if diff:
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=self.request,
                instance=self.object,
                changes=diff,
            )
        messages.success(self.request, f"User '{self.object.username}' berhasil diperbarui.")
        return response


class UserToggleActiveView(RoleRequiredMixin, View):
    allowed_roles = (User.Role.ADMIN,)

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if target.pk == request.user.pk:
            messages.error(request, "Anda tidak bisa menonaktifkan akun Anda sendiri.")
            return redirect("accounts:user_list")
        before = target.is_active
        target.is_active = not target.is_active
        target.save(update_fields=["is_active", "updated_at"])
        action = AuditLog.Action.ACTIVATE if target.is_active else AuditLog.Action.DEACTIVATE
        log_audit(
            action=action,
            request=request,
            instance=target,
            changes={"is_active": {"before": before, "after": target.is_active}},
        )
        status_label = "diaktifkan" if target.is_active else "dinonaktifkan"
        messages.success(request, f"User '{target.username}' berhasil {status_label}.")
        return redirect("accounts:user_list")


class UserResetPasswordView(RoleRequiredMixin, View):
    allowed_roles = (User.Role.ADMIN,)
    template_name = "accounts/user_password_form.html"

    def get(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        form = UserResetPasswordForm(user=target)
        return render(request, self.template_name, {"form": form, "target_user": target})

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        form = UserResetPasswordForm(user=target, data=request.POST)
        if form.is_valid():
            form.save()
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=request,
                instance=target,
                changes={"password": "reset by admin"},
            )
            messages.success(request, f"Password user '{target.username}' berhasil direset.")
            return redirect("accounts:user_list")
        return render(request, self.template_name, {"form": form, "target_user": target})
