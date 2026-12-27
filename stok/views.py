import uuid
from datetime import date

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView

from accounts.models import User
from accounts.permissions import RoleRequiredMixin
from audit.models import AuditLog
from audit.services import log_audit
from master.models import Produk

from .forms import (
    PembuanganRusakForm,
    StokAwalManualForm,
    StokAwalUploadForm,
    StokOpnameForm,
    StokOpnameItemForm,
)
from .models import PembuanganRusak, StockLedger, StokAwalBatch, StokOpname, StokOpnameItem
from .services import (
    StockServiceError,
    approve_pembuangan_rusak,
    approve_stok_opname,
    build_stok_awal_template_xlsx,
    commit_stok_awal_batch,
    generate_doc_code,
    get_produk_stock_total,
    get_stock_keep_map,
    get_stock_totals_map,
    parse_stok_awal_file,
    reject_pembuangan_rusak,
    reject_stok_opname,
    submit_pembuangan_rusak,
    submit_stok_opname,
)

ALL_ROLES = (User.Role.ADMIN, User.Role.GUDANG, User.Role.OWNER)
GUDANG_ONLY = (User.Role.GUDANG,)
ADMIN_ONLY = (User.Role.ADMIN,)


class SaldoStokListView(RoleRequiredMixin, ListView):
    model = Produk
    template_name = "stok/saldo_list.html"
    context_object_name = "items"
    paginate_by = 25
    allowed_roles = ALL_ROLES

    def get_queryset(self):
        qs = Produk.objects.select_related("satuan").filter(is_active=True).order_by("kode_sku")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(kode_sku__icontains=q) | Q(nama__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        items = list(ctx["items"])
        ids = [p.pk for p in items]
        totals = get_stock_totals_map(ids)
        keeps = get_stock_keep_map(ids)
        for p in items:
            p.stok_total = totals.get(p.pk, 0)
            p.stok_keep = keeps.get(p.pk, 0)
            p.stok_available = p.stok_total - p.stok_keep
        ctx["items"] = items
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["grand_total"] = sum(get_stock_totals_map().values())
        return ctx


class StockLedgerListView(RoleRequiredMixin, ListView):
    model = StockLedger
    template_name = "stok/ledger_list.html"
    context_object_name = "entries"
    paginate_by = 30
    allowed_roles = ALL_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("produk", "produk__satuan", "created_by")
        q = self.request.GET.get("q", "").strip()
        produk_id = self.request.GET.get("produk", "").strip()
        movement = self.request.GET.get("movement", "").strip()
        if q:
            qs = qs.filter(
                Q(produk__kode_sku__icontains=q)
                | Q(produk__nama__icontains=q)
                | Q(reference_code__icontains=q)
                | Q(note__icontains=q)
            )
        if produk_id.isdigit():
            qs = qs.filter(produk_id=int(produk_id))
        if movement:
            qs = qs.filter(movement_type=movement)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_produk"] = self.request.GET.get("produk", "").strip()
        ctx["selected_movement"] = self.request.GET.get("movement", "").strip()
        ctx["produk_list"] = Produk.objects.order_by("kode_sku")
        ctx["movements"] = StockLedger.MovementType.choices
        return ctx


# --- Stok Opname ---
class StokOpnameListView(RoleRequiredMixin, ListView):
    model = StokOpname
    template_name = "stok/opname_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = ALL_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("created_by", "approved_by").prefetch_related("items")
        status_filter = self.request.GET.get("status", "").strip()
        q = self.request.GET.get("q", "").strip()
        if status_filter:
            qs = qs.filter(status=status_filter)
        if q:
            qs = qs.filter(Q(kode_opname__icontains=q) | Q(catatan__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["statuses"] = StokOpname.Status.choices
        return ctx


class StokOpnameCreateView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "stok/opname_form.html"

    def get(self, request):
        return render(request, self.template_name, {"form": StokOpnameForm()})

    def post(self, request):
        form = StokOpnameForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.kode_opname = generate_doc_code(StokOpname, "kode_opname", "OPN", obj.tanggal)
            obj.created_by = request.user
            obj.save()
            log_audit(action=AuditLog.Action.CREATE, request=request, instance=obj)
            messages.success(request, f"Stok opname {obj.kode_opname} dibuat. Silakan isi hitung fisik.")
            return redirect("stok:opname_detail", pk=obj.pk)
        return render(request, self.template_name, {"form": form})


class StokOpnameDetailView(RoleRequiredMixin, DetailView):
    model = StokOpname
    template_name = "stok/opname_detail.html"
    context_object_name = "opname"
    allowed_roles = ALL_ROLES

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        items = list(self.object.items.select_related("produk", "produk__satuan"))
        if self.object.status == StokOpname.Status.DRAFT:
            totals = get_stock_totals_map([i.produk_id for i in items])
            for item in items:
                item.live_stok_sistem = totals.get(item.produk_id, 0)
                item.live_selisih = int(item.stok_fisik) - item.live_stok_sistem
        ctx["items"] = items
        ctx["item_form"] = StokOpnameItemForm()
        return ctx


class StokOpnameAddItemView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        opname = get_object_or_404(StokOpname, pk=pk)
        if opname.status != StokOpname.Status.DRAFT:
            messages.error(request, "Stok opname sudah terkunci dan tidak bisa diubah.")
            return redirect("stok:opname_detail", pk=pk)

        form = StokOpnameItemForm(request.POST)
        if form.is_valid():
            produk = form.cleaned_data["produk"]
            stok_fisik = form.cleaned_data["stok_fisik"]
            alasan = form.cleaned_data["alasan_selisih"].strip()
            stok_sistem = get_produk_stock_total(produk.pk)
            item, created = StokOpnameItem.objects.update_or_create(
                opname=opname,
                produk=produk,
                defaults={
                    "stok_sistem": stok_sistem,
                    "stok_fisik": stok_fisik,
                    "alasan_selisih": alasan,
                },
            )
            log_audit(
                action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
                request=request,
                instance=item,
                changes={"stok_sistem": stok_sistem, "stok_fisik": stok_fisik, "selisih": item.selisih},
            )
            messages.success(request, f"Item {produk.kode_sku} disimpan (selisih: {item.selisih:+d} pack).")
        else:
            messages.error(request, "Input item opname tidak valid.")
        return redirect("stok:opname_detail", pk=pk)


class StokOpnameLoadAllProductsView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        opname = get_object_or_404(StokOpname, pk=pk)
        if opname.status != StokOpname.Status.DRAFT:
            messages.error(request, "Stok opname sudah terkunci.")
            return redirect("stok:opname_detail", pk=pk)

        produk_list = list(Produk.objects.filter(is_active=True).order_by("kode_sku"))
        totals = get_stock_totals_map([p.pk for p in produk_list])
        created_count = 0
        for p in produk_list:
            sys_qty = totals.get(p.pk, 0)
            _, created = StokOpnameItem.objects.get_or_create(
                opname=opname,
                produk=p,
                defaults={"stok_sistem": sys_qty, "stok_fisik": max(sys_qty, 0)},
            )
            if created:
                created_count += 1
        messages.success(request, f"{created_count} produk ditambahkan ke daftar opname.")
        return redirect("stok:opname_detail", pk=pk)


class StokOpnameBulkSaveItemsView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        opname = get_object_or_404(StokOpname, pk=pk)
        if opname.status != StokOpname.Status.DRAFT:
            messages.error(request, "Stok opname sudah terkunci.")
            return redirect("stok:opname_detail", pk=pk)

        items = list(opname.items.select_related("produk"))
        totals = get_stock_totals_map([i.produk_id for i in items])
        updated = 0
        for item in items:
            raw_fisik = request.POST.get(f"fisik_{item.pk}")
            raw_alasan = request.POST.get(f"alasan_{item.pk}", "").strip()
            if raw_fisik is None or raw_fisik == "":
                continue
            try:
                fisik_val = int(raw_fisik)
                if fisik_val < 0:
                    raise ValueError()
            except ValueError:
                messages.error(request, f"Stok fisik untuk {item.produk.kode_sku} harus bilangan bulat >= 0.")
                continue
            item.stok_sistem = totals.get(item.produk_id, 0)
            item.stok_fisik = fisik_val
            item.alasan_selisih = raw_alasan
            item.save()
            updated += 1
        if updated > 0:
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=request,
                instance=opname,
                changes={"bulk_updated_items": updated},
            )
        messages.success(request, f"{updated} baris hitung fisik berhasil diperbarui.")
        return redirect("stok:opname_detail", pk=pk)


class StokOpnameSubmitView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        try:
            opname = submit_stok_opname(pk, request.user, request=request)
            messages.success(request, f"Stok opname {opname.kode_opname} berhasil diajukan ke Admin.")
        except (StokOpname.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:opname_detail", pk=pk)


class StokOpnameApproveView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        try:
            opname, adjusted = approve_stok_opname(pk, request.user, request=request)
            messages.success(
                request,
                f"Stok opname {opname.kode_opname} di-approve ({adjusted} produk disesuaikan di ledger).",
            )
        except (StokOpname.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:opname_detail", pk=pk)


class StokOpnameRejectView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        reason = request.POST.get("alasan_penolakan", "")
        try:
            opname = reject_stok_opname(pk, request.user, reason, request=request)
            messages.warning(request, f"Stok opname {opname.kode_opname} ditolak.")
        except (StokOpname.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:opname_detail", pk=pk)


# --- Pembuangan Barang Rusak ---
class PembuanganListView(RoleRequiredMixin, ListView):
    model = PembuanganRusak
    template_name = "stok/rusak_list.html"
    context_object_name = "items"
    paginate_by = 20
    allowed_roles = ALL_ROLES

    def get_queryset(self):
        qs = super().get_queryset().select_related("produk", "produk__satuan", "created_by", "approved_by")
        status_filter = self.request.GET.get("status", "").strip()
        q = self.request.GET.get("q", "").strip()
        if status_filter:
            qs = qs.filter(status=status_filter)
        if q:
            qs = qs.filter(
                Q(kode_pembuangan__icontains=q)
                | Q(produk__kode_sku__icontains=q)
                | Q(produk__nama__icontains=q)
                | Q(alasan__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        ctx["statuses"] = PembuanganRusak.Status.choices
        return ctx


class PembuanganCreateView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "stok/rusak_form.html"

    def get(self, request):
        return render(request, self.template_name, {"form": PembuanganRusakForm()})

    def post(self, request):
        form = PembuanganRusakForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.kode_pembuangan = generate_doc_code(PembuanganRusak, "kode_pembuangan", "RSK", obj.tanggal)
            obj.created_by = request.user
            obj.save()
            log_audit(action=AuditLog.Action.CREATE, request=request, instance=obj)
            messages.success(request, f"Draft pembuangan {obj.kode_pembuangan} disimpan.")
            return redirect("stok:rusak_detail", pk=obj.pk)
        return render(request, self.template_name, {"form": form})


class PembuanganDetailView(RoleRequiredMixin, DetailView):
    model = PembuanganRusak
    template_name = "stok/rusak_detail.html"
    context_object_name = "item"
    allowed_roles = ALL_ROLES

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["saldo_saat_ini"] = get_produk_stock_total(self.object.produk_id)
        return ctx


class PembuanganUpdateView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY
    template_name = "stok/rusak_form.html"

    def get(self, request, pk):
        obj = get_object_or_404(PembuanganRusak, pk=pk)
        if obj.status != PembuanganRusak.Status.DRAFT:
            messages.error(request, "Hanya draft yang dapat diedit.")
            return redirect("stok:rusak_detail", pk=pk)
        return render(request, self.template_name, {"form": PembuanganRusakForm(instance=obj), "object": obj})

    def post(self, request, pk):
        obj = get_object_or_404(PembuanganRusak, pk=pk)
        if obj.status != PembuanganRusak.Status.DRAFT:
            messages.error(request, "Hanya draft yang dapat diedit.")
            return redirect("stok:rusak_detail", pk=pk)
        form = PembuanganRusakForm(request.POST, instance=obj)
        if form.is_valid():
            obj = form.save()
            log_audit(action=AuditLog.Action.UPDATE, request=request, instance=obj)
            messages.success(request, f"Draft {obj.kode_pembuangan} diperbarui.")
            return redirect("stok:rusak_detail", pk=pk)
        return render(request, self.template_name, {"form": form, "object": obj})


class PembuanganSubmitView(RoleRequiredMixin, View):
    allowed_roles = GUDANG_ONLY

    def post(self, request, pk):
        try:
            obj = submit_pembuangan_rusak(pk, request.user, request=request)
            messages.success(request, f"Pembuangan {obj.kode_pembuangan} diajukan ke Admin.")
        except (PembuanganRusak.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:rusak_detail", pk=pk)


class PembuanganApproveView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        try:
            obj = approve_pembuangan_rusak(pk, request.user, request=request)
            messages.success(
                request,
                f"Pembuangan {obj.kode_pembuangan} di-approve (-{obj.qty} pack dicatat di ledger).",
            )
        except (PembuanganRusak.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:rusak_detail", pk=pk)


class PembuanganRejectView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def post(self, request, pk):
        reason = request.POST.get("alasan_penolakan", "")
        try:
            obj = reject_pembuangan_rusak(pk, request.user, reason, request=request)
            messages.warning(request, f"Pembuangan {obj.kode_pembuangan} ditolak.")
        except (PembuanganRusak.DoesNotExist, StockServiceError) as exc:
            messages.error(request, str(exc))
        return redirect("stok:rusak_detail", pk=pk)


# --- Import & Input Manual Stok Awal (Admin only) ---
class StokAwalView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY
    template_name = "stok/stok_awal.html"

    def _context(self, manual_form=None, upload_form=None, preview=None):
        return {
            "manual_form": manual_form or StokAwalManualForm(),
            "upload_form": upload_form or StokAwalUploadForm(),
            "manual_token": uuid.uuid4().hex,
            "preview": preview,
            "batches": StokAwalBatch.objects.select_related("created_by")[:15],
        }

    def get(self, request):
        return render(request, self.template_name, self._context())

    def post(self, request):
        mode = request.POST.get("mode", "")

        if mode == "manual":
            manual_form = StokAwalManualForm(request.POST)
            if manual_form.is_valid():
                produk = manual_form.cleaned_data["produk"]
                qty = manual_form.cleaned_data["qty"]
                tanggal = manual_form.cleaned_data["tanggal"]
                catatan = manual_form.cleaned_data["catatan"]
                token = request.POST.get("idempotency_token") or uuid.uuid4().hex
                try:
                    batch = commit_stok_awal_batch(
                        entries=[{"produk_id": produk.pk, "kode_sku": produk.kode_sku, "qty": qty, "catatan": catatan}],
                        user=request.user,
                        source_type=StokAwalBatch.SourceType.MANUAL,
                        tanggal=tanggal,
                        catatan=catatan,
                        idempotency_token=token,
                        request=request,
                    )
                    messages.success(
                        request,
                        f"Stok awal {batch.kode_batch} tersimpan: {produk.kode_sku} +{qty} pack.",
                    )
                    return redirect("stok:stok_awal")
                except StockServiceError as exc:
                    messages.error(request, str(exc))
            return render(request, self.template_name, self._context(manual_form=manual_form))

        if mode == "preview_file":
            upload_form = StokAwalUploadForm(request.POST, request.FILES)
            if upload_form.is_valid():
                uploaded = upload_form.cleaned_data["file"]
                try:
                    valid_rows, error_rows, source_type = parse_stok_awal_file(uploaded)
                except StockServiceError as exc:
                    messages.error(request, str(exc))
                    return render(request, self.template_name, self._context(upload_form=upload_form))

                token = uuid.uuid4().hex
                tanggal = upload_form.cleaned_data["tanggal"]
                catatan = upload_form.cleaned_data["catatan"]
                preview = {
                    "token": token,
                    "tanggal": tanggal.isoformat(),
                    "catatan": catatan,
                    "nama_file": uploaded.name,
                    "source_type": source_type,
                    "valid_rows": valid_rows,
                    "error_rows": error_rows,
                }
                request.session["stok_awal_preview"] = preview
                return render(request, self.template_name, self._context(upload_form=upload_form, preview=preview))
            return render(request, self.template_name, self._context(upload_form=upload_form))

        if mode == "commit_file":
            preview = request.session.get("stok_awal_preview")
            token = request.POST.get("token", "")
            if not preview or preview.get("token") != token:
                messages.error(request, "Sesi preview tidak ditemukan atau sudah dipakai. Silakan upload ulang.")
                return redirect("stok:stok_awal")
            valid_rows = preview.get("valid_rows") or []
            if not valid_rows:
                messages.error(request, "Tidak ada baris valid untuk disimpan.")
                return redirect("stok:stok_awal")
            try:
                batch = commit_stok_awal_batch(
                    entries=valid_rows,
                    user=request.user,
                    source_type=preview["source_type"],
                    tanggal=date.fromisoformat(preview["tanggal"]),
                    nama_file=preview["nama_file"],
                    catatan=preview.get("catatan", ""),
                    idempotency_token=token,
                    request=request,
                )
                request.session.pop("stok_awal_preview", None)
                messages.success(
                    request,
                    f"Import stok awal {batch.kode_batch} selesai ({batch.total_baris} produk masuk ke ledger).",
                )
            except StockServiceError as exc:
                messages.error(request, str(exc))
            return redirect("stok:stok_awal")

        messages.error(request, "Aksi tidak dikenali.")
        return redirect("stok:stok_awal")


class StokAwalTemplateDownloadView(RoleRequiredMixin, View):
    allowed_roles = ADMIN_ONLY

    def get(self, request):
        content = build_stok_awal_template_xlsx()
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="template_stok_awal_meraki.xlsx"'
        return response
