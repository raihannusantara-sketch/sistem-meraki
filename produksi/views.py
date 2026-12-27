from datetime import date

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView

from accounts.models import User
from accounts.permissions import RoleRequiredMixin
from audit.models import AuditLog
from audit.services import log_audit
from master.models import Produk
from stok.models import StockLedger
from stok.services import StockServiceError, generate_doc_code

from .forms import LaporanProduksiForm, RevisiLaporanProduksiForm
from .models import LaporanProduksi
from .services import (
    approve_laporan_produksi,
    build_rekap_produksi,
    create_revision_from_approved,
    return_laporan_produksi,
    submit_laporan_produksi,
)

ALL_ROLES = (User.Role.ADMIN, User.Role.GUDANG, User.Role.OWNER)
GUDANG_ONLY = (User.Role.GUDANG,)
ADMIN_ONLY = (User.Role.ADMIN,)


class LaporanListView(RoleRequiredMixin, ListView):
    model = LaporanProduksi
    template_name = "produksi/laporan_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = ALL_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("produk", "produk__satuan", "created_by", "approved_by")
        q = self.request.GET.get("q", "").strip()
        status_filter = self.request.GET.get("status", "").strip()
        produk_id = self.request.GET.get("produk", "").strip()
        if q:
            qs = qs.filter(
                Q(kode_laporan__icontains=q)
                | Q(produk__kode_sku__icontains=q)
                | Q(produk__nama__icontains=q)
                | Q(catatan__icontains=q)
            )
        if status_filter:
            qs = qs.filter(status=status_filter)
        if produk_id.isdigit():
            qs = qs.filter(produk_id=int(produk_id))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["selected_produk"] = self.request.GET.get("produk", "").strip()
        ctx["statuses"] = LaporanProduksi.Status.choices
        ctx["produk_list"] = Produk.objects.order_by("kode_sku")
        return ctx


class LaporanCreateView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "produksi/laporan_form.html"

    def get(self, request):
        return render(request, self.template_name, {"form": LaporanProduksiForm()})

    def post(self, request):
        form = LaporanProduksiForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.kode_laporan = generate_doc_code(LaporanProduksi, "kode_laporan", "PRD", obj.tanggal)
            obj.created_by = request.user
            obj.save()
            log_audit(action=AuditLog.Action.CREATE, request=request, instance=obj)
            messages.success(request, f"Draft laporan produksi {obj.kode_laporan} disimpan.")
            return redirect("produksi:detail", pk=obj.pk)
        return render(request, self.template_name, {"form": form})


class LaporanDetailView(RoleRequiredMixin, DetailView):
    model = LaporanProduksi
    template_name = "produksi/laporan_detail.html"
    context_object_name = "laporan"
    allowed_roles = ALL_ROLES

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["ledger_entries"] = StockLedger.objects.filter(
            reference_type="LaporanProduksi",
            reference_id=str(self.object.pk),
        ).select_related("created_by")
        ctx["revisions"] = self.object.revisi_children.order_by("-nomor_revisi")
        return ctx


class LaporanUpdateView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "produksi/laporan_form.html"

    def get(self, request, pk):
        obj = get_object_or_404(LaporanProduksi, pk=pk)
        if not obj.is_editable:
            messages.error(request, "Laporan ini sudah terkunci dan tidak dapat diedit.")
            return redirect("produksi:detail", pk=pk)
        return render(request, self.template_name, {"form": LaporanProduksiForm(instance=obj), "object": obj})

    def post(self, request, pk):
        obj = get_object_or_404(LaporanProduksi, pk=pk)
        if not obj.is_editable:
            messages.error(request, "Laporan ini sudah terkunci dan tidak dapat diedit.")
            return redirect("produksi:detail", pk=pk)
        form = LaporanProduksiForm(request.POST, instance=obj)
        if form.is_valid():
            obj = form.save()
            log_audit(action=AuditLog.Action.UPDATE, request=request, instance=obj)
            messages.success(request, f"Laporan {obj.kode_laporan} berhasil diperbarui.")
            return redirect("produksi:detail", pk=pk)
        return render(request, self.template_name, {"form": form, "object": obj})


class LaporanSubmitView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        try:
            obj = submit_laporan_produksi(pk, request.user, request=request)
            messages.success(request, f"Laporan {obj.kode_laporan} berhasil diajukan ke Admin.")
        except (LaporanProduksi.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("produksi:detail", pk=pk)


class LaporanApproveView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        try:
            obj, qty_posted = approve_laporan_produksi(pk, request.user, request=request)
            messages.success(
                request,
                f"Laporan {obj.kode_laporan} di-approve (perubahan stok ledger: {qty_posted:+d} pack).",
            )
        except (LaporanProduksi.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("produksi:detail", pk=pk)


class LaporanReturnView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        reason = request.POST.get("alasan_pengembalian", "")
        try:
            obj = return_laporan_produksi(pk, request.user, reason, request=request)
            messages.warning(request, f"Laporan {obj.kode_laporan} dikembalikan ke Gudang untuk diperbaiki.")
        except (LaporanProduksi.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("produksi:detail", pk=pk)


class LaporanReviseView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "produksi/laporan_revise_form.html"

    def get(self, request, pk):
        parent = get_object_or_404(LaporanProduksi, pk=pk)
        if not parent.can_create_revision:
            messages.error(request, "Revisi hanya dapat dibuat dari laporan Approved terbaru.")
            return redirect("produksi:detail", pk=pk)
        form = RevisiLaporanProduksiForm(
            initial={
                "target_qty": parent.target_qty,
                "hasil_bagus": parent.hasil_bagus,
                "reject_qty": parent.reject_qty,
                "downtime_menit": parent.downtime_menit,
                "catatan": parent.catatan,
            }
        )
        return render(request, self.template_name, {"parent": parent, "form": form})

    def post(self, request, pk):
        parent = get_object_or_404(LaporanProduksi, pk=pk)
        form = RevisiLaporanProduksiForm(request.POST)
        if form.is_valid():
            try:
                rev = create_revision_from_approved(
                    parent.pk,
                    target_qty=form.cleaned_data["target_qty"],
                    hasil_bagus=form.cleaned_data["hasil_bagus"],
                    reject_qty=form.cleaned_data["reject_qty"],
                    downtime_menit=form.cleaned_data["downtime_menit"],
                    alasan_revisi=form.cleaned_data["alasan_revisi"],
                    catatan=form.cleaned_data["catatan"],
                    user=request.user,
                    request=request,
                )
                messages.success(request, f"Draft revisi {rev.kode_laporan} dibuat. Silakan ajukan ke Admin.")
                return redirect("produksi:detail", pk=rev.pk)
            except (LaporanProduksi.DoesNotExist, StockServiceError) as exc:
                messages.error(request, str(exc))
        return render(request, self.template_name, {"parent": parent, "form": form})


class RekapProduksiView(RoleRequiredMixin, View):
    allowed_roles = ALL_ROLES
    template_name = "produksi/rekap.html"

    def get(self, request):
        periode = request.GET.get("periode", "harian").strip().lower()
        if periode not in ("harian", "mingguan", "bulanan"):
            periode = "harian"
        start_str = request.GET.get("start", "").strip()
        end_str = request.GET.get("end", "").strip()
        produk_str = request.GET.get("produk", "").strip()

        start_date = None
        end_date = None
        try:
            if start_str:
                start_date = date.fromisoformat(start_str)
            if end_str:
                end_date = date.fromisoformat(end_str)
        except ValueError:
            messages.error(request, "Format tanggal filter tidak valid.")

        produk_id = int(produk_str) if produk_str.isdigit() else None
        rows = build_rekap_produksi(
            periode=periode,
            start_date=start_date,
            end_date=end_date,
            produk_id=produk_id,
        )

        total_target = sum(r["target"] for r in rows)
        total_bagus = sum(r["hasil_bagus"] for r in rows)
        total_reject = sum(r["reject"] for r in rows)
        total_downtime = sum(r["downtime_menit"] for r in rows)
        total_output = total_bagus + total_reject
        summary = {
            "target": total_target,
            "hasil_bagus": total_bagus,
            "reject": total_reject,
            "downtime_menit": total_downtime,
            "persen_reject": round((total_reject / total_output) * 100.0, 2) if total_output else 0.0,
            "persen_target": round((total_bagus / total_target) * 100.0, 2) if total_target else 0.0,
        }

        return render(
            request,
            self.template_name,
            {
                "periode": periode,
                "start_str": start_str,
                "end_str": end_str,
                "selected_produk": produk_str,
                "produk_list": Produk.objects.order_by("kode_sku"),
                "rows": rows,
                "summary": summary,
            },
        )
