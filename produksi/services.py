from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from audit.models import AuditLog
from audit.services import log_audit
from stok.models import StockLedger
from stok.services import (
    InvalidWorkflowStateError,
    StockServiceError,
    generate_doc_code,
    post_stock_movement,
)

from .models import LaporanProduksi


class ProduksiServiceError(StockServiceError):
    """Domain error for production workflow operations."""


@transaction.atomic
def submit_laporan_produksi(laporan_id: int, user, request=None) -> LaporanProduksi:
    laporan = LaporanProduksi.objects.select_for_update().get(pk=laporan_id)
    if not laporan.is_editable:
        raise InvalidWorkflowStateError(
            "Hanya laporan berstatus Draft atau Dikembalikan yang dapat diajukan."
        )
    if laporan.hasil_bagus == 0 and laporan.reject_qty == 0:
        raise ProduksiServiceError("Hasil bagus atau reject wajib lebih dari 0 sebelum diajukan.")

    old_status = laporan.status
    laporan.status = LaporanProduksi.Status.SUBMITTED
    laporan.submitted_at = timezone.now()
    laporan.alasan_pengembalian = ""
    laporan.save(update_fields=["status", "submitted_at", "alasan_pengembalian", "updated_at"])

    log_audit(
        action=AuditLog.Action.SUBMIT,
        user=user,
        request=request,
        instance=laporan,
        changes={"status": {"before": old_status, "after": "SUBMITTED"}, "hasil_bagus": laporan.hasil_bagus},
    )
    return laporan


@transaction.atomic
def approve_laporan_produksi(laporan_id: int, user, request=None) -> tuple[LaporanProduksi, int]:
    """
    Approve laporan produksi (atau revisi) secara atomic dan idempotent.
    3 lapis pengaman anti double-approve:
    1. transaction.atomic()
    2. select_for_update() pada LaporanProduksi (dan revisi_dari bila ada) + cek status == SUBMITTED
    3. UNIQUE idempotency_key di StockLedger (produksi:approve:<id>)
    """
    laporan = LaporanProduksi.objects.select_for_update().get(pk=laporan_id)
    if laporan.status != LaporanProduksi.Status.SUBMITTED:
        raise InvalidWorkflowStateError(
            "Laporan tidak dapat di-approve (status harus Diajukan / sudah pernah di-approve)."
        )

    if laporan.revisi_dari_id:
        parent = LaporanProduksi.objects.select_for_update().get(pk=laporan.revisi_dari_id)
        if parent.status != LaporanProduksi.Status.APPROVED:
            raise ProduksiServiceError("Laporan induk belum berstatus Approved.")
        if parent.is_superseded:
            raise ProduksiServiceError("Laporan induk sudah digantikan oleh revisi lain yang Approved.")

        delta = int(laporan.hasil_bagus) - int(parent.hasil_bagus)
        if delta != 0:
            post_stock_movement(
                produk=laporan.produk_id,
                movement_type=StockLedger.MovementType.REVISI_PRODUKSI,
                qty_change=delta,
                reference_type="LaporanProduksi",
                reference_id=laporan.pk,
                reference_code=laporan.kode_laporan,
                idempotency_key=f"produksi:approve:{laporan.pk}",
                user=user,
                note=(
                    f"Revisi {laporan.kode_laporan} atas {parent.kode_laporan} "
                    f"({parent.hasil_bagus} -> {laporan.hasil_bagus}, selisih {delta:+d}). "
                    f"{laporan.alasan_revisi}"
                ).strip(),
            )
        parent.is_superseded = True
        parent.save(update_fields=["is_superseded", "updated_at"])
        qty_posted = delta
    else:
        qty_posted = int(laporan.hasil_bagus)
        if qty_posted > 0:
            post_stock_movement(
                produk=laporan.produk_id,
                movement_type=StockLedger.MovementType.PRODUKSI_MASUK,
                qty_change=qty_posted,
                reference_type="LaporanProduksi",
                reference_id=laporan.pk,
                reference_code=laporan.kode_laporan,
                idempotency_key=f"produksi:approve:{laporan.pk}",
                user=user,
                note=f"Produksi masuk {laporan.kode_laporan} ({laporan.get_shift_display()})",
            )

    laporan.status = LaporanProduksi.Status.APPROVED
    laporan.approved_by = user
    laporan.approved_at = timezone.now()
    laporan.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])

    log_audit(
        action=AuditLog.Action.APPROVE,
        user=user,
        request=request,
        instance=laporan,
        changes={
            "status": {"before": "SUBMITTED", "after": "APPROVED"},
            "qty_posted_to_ledger": qty_posted,
            "nomor_revisi": laporan.nomor_revisi,
        },
    )
    return laporan, qty_posted


@transaction.atomic
def return_laporan_produksi(laporan_id: int, user, reason: str, request=None) -> LaporanProduksi:
    reason = (reason or "").strip()
    if not reason:
        raise ProduksiServiceError("Alasan pengembalian wajib diisi.")

    laporan = LaporanProduksi.objects.select_for_update().get(pk=laporan_id)
    if laporan.status != LaporanProduksi.Status.SUBMITTED:
        raise InvalidWorkflowStateError("Hanya laporan berstatus Diajukan yang dapat dikembalikan.")

    laporan.status = LaporanProduksi.Status.REVISION_REQUESTED
    laporan.alasan_pengembalian = reason
    laporan.save(update_fields=["status", "alasan_pengembalian", "updated_at"])

    log_audit(
        action=AuditLog.Action.RETURN,
        user=user,
        request=request,
        instance=laporan,
        changes={"status": {"before": "SUBMITTED", "after": "REVISION_REQUESTED"}, "alasan": reason},
    )
    return laporan


@transaction.atomic
def create_revision_from_approved(
    parent_id: int,
    *,
    hasil_bagus: int,
    reject_qty: int,
    target_qty: int,
    downtime_menit: int,
    alasan_revisi: str,
    catatan: str,
    user,
    request=None,
) -> LaporanProduksi:
    alasan_revisi = (alasan_revisi or "").strip()
    if not alasan_revisi:
        raise ProduksiServiceError("Alasan revisi wajib diisi.")

    parent = LaporanProduksi.objects.select_for_update().get(pk=parent_id)
    if parent.status != LaporanProduksi.Status.APPROVED:
        raise InvalidWorkflowStateError("Hanya laporan berstatus Approved yang dapat direvisi.")
    if parent.is_superseded:
        raise ProduksiServiceError("Laporan ini sudah memiliki revisi Approved yang lebih baru.")

    # Cegah dua draft revisi aktif sekaligus untuk laporan induk yang sama
    existing_open = LaporanProduksi.objects.filter(
        revisi_dari=parent,
        status__in=[
            LaporanProduksi.Status.DRAFT,
            LaporanProduksi.Status.SUBMITTED,
            LaporanProduksi.Status.REVISION_REQUESTED,
        ],
    ).exists()
    if existing_open:
        raise ProduksiServiceError(
            "Masih ada draft/pengajuan revisi aktif untuk laporan ini. Selesaikan terlebih dahulu."
        )

    next_rev = parent.nomor_revisi + 1
    kode = generate_doc_code(LaporanProduksi, "kode_laporan", "PRD", parent.tanggal)
    rev = LaporanProduksi.objects.create(
        kode_laporan=kode,
        tanggal=parent.tanggal,
        shift=parent.shift,
        produk=parent.produk,
        target_qty=target_qty,
        hasil_bagus=hasil_bagus,
        reject_qty=reject_qty,
        jam_mulai=parent.jam_mulai,
        jam_selesai=parent.jam_selesai,
        downtime_menit=downtime_menit,
        catatan=catatan,
        status=LaporanProduksi.Status.DRAFT,
        revisi_dari=parent,
        nomor_revisi=next_rev,
        alasan_revisi=alasan_revisi,
        created_by=user,
    )

    log_audit(
        action=AuditLog.Action.REVISE,
        user=user,
        request=request,
        instance=rev,
        changes={
            "revisi_dari": parent.kode_laporan,
            "nomor_revisi": next_rev,
            "hasil_bagus": {"before": parent.hasil_bagus, "after": hasil_bagus},
            "alasan_revisi": alasan_revisi,
        },
    )
    return rev


def build_rekap_produksi(
    *,
    periode: str = "harian",
    start_date=None,
    end_date=None,
    produk_id: int | None = None,
) -> list[dict]:
    qs = (
        LaporanProduksi.objects.filter(
            status=LaporanProduksi.Status.APPROVED,
            is_superseded=False,
        )
        .select_related("produk", "produk__satuan")
    )
    if start_date:
        qs = qs.filter(tanggal__gte=start_date)
    if end_date:
        qs = qs.filter(tanggal__lte=end_date)
    if produk_id:
        qs = qs.filter(produk_id=produk_id)

    if periode == "mingguan":
        trunc = TruncWeek("tanggal")
    elif periode == "bulanan":
        trunc = TruncMonth("tanggal")
    else:
        periode = "harian"
        trunc = TruncDay("tanggal")

    rows = (
        qs.annotate(period_bucket=trunc)
        .values("period_bucket", "produk_id", "produk__kode_sku", "produk__nama", "produk__satuan__kode")
        .annotate(
            total_target=Sum("target_qty"),
            total_bagus=Sum("hasil_bagus"),
            total_reject=Sum("reject_qty"),
            total_downtime=Sum("downtime_menit"),
        )
        .order_by("-period_bucket", "produk__kode_sku")
    )

    results = []
    for row in rows:
        bagus = int(row["total_bagus"] or 0)
        reject = int(row["total_reject"] or 0)
        target = int(row["total_target"] or 0)
        downtime = int(row["total_downtime"] or 0)
        total_output = bagus + reject
        persen_reject = round((reject / total_output) * 100.0, 2) if total_output > 0 else 0.0
        persen_target = round((bagus / target) * 100.0, 2) if target > 0 else 0.0
        results.append(
            {
                "periode_date": row["period_bucket"],
                "produk_id": row["produk_id"],
                "kode_sku": row["produk__kode_sku"],
                "nama_produk": row["produk__nama"],
                "satuan": row["produk__satuan__kode"],
                "target": target,
                "hasil_bagus": bagus,
                "reject": reject,
                "downtime_menit": downtime,
                "persen_reject": persen_reject,
                "persen_target": persen_target,
            }
        )
    return results
