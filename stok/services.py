import csv
import io
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from audit.models import AuditLog
from audit.services import log_audit
from master.models import Produk

from .models import PembuanganRusak, StockLedger, StokAwalBatch, StokOpname


class StockServiceError(Exception):
    """Base domain error for stock ledger & workflow operations."""


class DuplicateMovementError(StockServiceError):
    """Raised when an idempotency key has already been posted to StockLedger."""


class InsufficientStockError(StockServiceError):
    """Raised when a stock movement would result in a negative balance."""


class InvalidWorkflowStateError(StockServiceError):
    """Raised when an action is not valid for the current document status."""


def generate_doc_code(model_cls, field_name: str, prefix: str, target_date=None) -> str:
    d = target_date or timezone.localdate()
    date_part = d.strftime("%Y%m%d")
    full_prefix = f"{prefix}-{date_part}-"
    existing_codes = (
        model_cls.objects.filter(**{f"{field_name}__startswith": full_prefix})
        .order_by(f"-{field_name}")
        .values_list(field_name, flat=True)
    )
    next_seq = 1
    for code in existing_codes:
        suffix = code[len(full_prefix) :]
        if suffix.isdigit():
            next_seq = int(suffix) + 1
            break
    return f"{full_prefix}{next_seq:03d}"


def get_produk_stock_total(produk_id: int) -> int:
    return (
        StockLedger.objects.filter(produk_id=produk_id)
        .aggregate(total=Coalesce(Sum("qty_change"), 0))["total"]
    )


def get_stock_totals_map(produk_ids: list[int] | None = None) -> dict[int, int]:
    qs = StockLedger.objects.all()
    if produk_ids is not None:
        qs = qs.filter(produk_id__in=produk_ids)
    rows = qs.values("produk_id").annotate(total=Coalesce(Sum("qty_change"), 0))
    return {row["produk_id"]: int(row["total"]) for row in rows}


def get_stock_keep_map(produk_ids: list[int] | None = None) -> dict[int, int]:
    """Tahap 2: stok keep selalu 0 (akan otomatis dihitung dari SO aktif di Tahap 3)."""
    return {}


@transaction.atomic
def post_stock_movement(
    *,
    produk: Produk | int,
    movement_type: str,
    qty_change: int,
    reference_type: str,
    reference_id: str | int,
    reference_code: str,
    idempotency_key: str,
    user=None,
    note: str = "",
) -> StockLedger:
    if qty_change == 0:
        raise StockServiceError("Perubahan stok tidak boleh 0.")

    produk_id = produk.pk if isinstance(produk, Produk) else int(produk)
    locked_produk = Produk.objects.select_for_update().get(pk=produk_id)

    if StockLedger.objects.filter(idempotency_key=idempotency_key).exists():
        raise DuplicateMovementError(
            f"Mutasi stok dengan kunci '{idempotency_key}' sudah pernah dicatat."
        )

    current_balance = get_produk_stock_total(locked_produk.pk)
    new_balance = current_balance + int(qty_change)
    if new_balance < 0:
        raise InsufficientStockError(
            f"Stok {locked_produk.kode_sku} tidak mencukupi "
            f"(saldo: {current_balance}, perubahan: {qty_change})."
        )

    try:
        entry = StockLedger.objects.create(
            produk=locked_produk,
            movement_type=movement_type,
            qty_change=int(qty_change),
            balance_after=new_balance,
            reference_type=reference_type,
            reference_id=str(reference_id),
            reference_code=reference_code,
            idempotency_key=idempotency_key,
            note=note,
            created_by=user,
        )
    except IntegrityError as exc:
        raise DuplicateMovementError(
            f"Mutasi stok dengan kunci '{idempotency_key}' sudah pernah dicatat."
        ) from exc

    return entry


@transaction.atomic
def submit_stok_opname(opname_id: int, user, request=None) -> StokOpname:
    opname = StokOpname.objects.select_for_update().get(pk=opname_id)
    if opname.status != StokOpname.Status.DRAFT:
        raise InvalidWorkflowStateError("Hanya stok opname berstatus Draft yang dapat diajukan.")

    items = list(opname.items.select_related("produk").order_by("produk_id"))
    if not items:
        raise StockServiceError("Stok opname belum memiliki baris produk.")

    # Lock products in deterministic order and snapshot stok_sistem upon submission.
    locked_produk_ids = [item.produk_id for item in items]
    list(Produk.objects.select_for_update().filter(pk__in=locked_produk_ids).order_by("pk"))
    totals_map = get_stock_totals_map(locked_produk_ids)

    for item in items:
        item.stok_sistem = totals_map.get(item.produk_id, 0)
        item.selisih = int(item.stok_fisik) - int(item.stok_sistem)
        if item.selisih != 0 and not item.alasan_selisih.strip():
            raise StockServiceError(
                f"Alasan selisih wajib diisi untuk produk {item.produk.kode_sku} "
                f"(selisih: {item.selisih:+d})."
            )
        item.save(update_fields=["stok_sistem", "selisih"])

    opname.status = StokOpname.Status.SUBMITTED
    opname.submitted_at = timezone.now()
    opname.alasan_penolakan = ""
    opname.save(update_fields=["status", "submitted_at", "alasan_penolakan", "updated_at"])

    log_audit(
        action=AuditLog.Action.SUBMIT,
        user=user,
        request=request,
        instance=opname,
        changes={"status": {"before": "DRAFT", "after": "SUBMITTED"}, "jumlah_item": len(items)},
    )
    return opname


@transaction.atomic
def approve_stok_opname(opname_id: int, user, request=None) -> tuple[StokOpname, int]:
    opname = StokOpname.objects.select_for_update().get(pk=opname_id)
    if opname.status != StokOpname.Status.SUBMITTED:
        raise InvalidWorkflowStateError(
            "Stok opname tidak bisa di-approve (status harus Diajukan / belum pernah di-approve)."
        )

    items = list(opname.items.select_related("produk").order_by("produk_id"))
    if not items:
        raise StockServiceError("Stok opname tidak memiliki baris produk.")

    adjusted_count = 0
    for item in items:
        if item.selisih == 0:
            continue
        post_stock_movement(
            produk=item.produk_id,
            movement_type=StockLedger.MovementType.OPNAME_ADJUSTMENT,
            qty_change=item.selisih,
            reference_type="StokOpname",
            reference_id=opname.pk,
            reference_code=opname.kode_opname,
            idempotency_key=f"opname:approve:{opname.pk}:{item.pk}",
            user=user,
            note=f"Opname {opname.kode_opname}: {item.alasan_selisih}".strip(),
        )
        adjusted_count += 1

    opname.status = StokOpname.Status.APPROVED
    opname.approved_by = user
    opname.approved_at = timezone.now()
    opname.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])

    log_audit(
        action=AuditLog.Action.APPROVE,
        user=user,
        request=request,
        instance=opname,
        changes={
            "status": {"before": "SUBMITTED", "after": "APPROVED"},
            "adjusted_items": adjusted_count,
        },
    )
    return opname, adjusted_count


@transaction.atomic
def reject_stok_opname(opname_id: int, user, reason: str, request=None) -> StokOpname:
    reason = (reason or "").strip()
    if not reason:
        raise StockServiceError("Alasan penolakan wajib diisi.")

    opname = StokOpname.objects.select_for_update().get(pk=opname_id)
    if opname.status != StokOpname.Status.SUBMITTED:
        raise InvalidWorkflowStateError("Hanya stok opname berstatus Diajukan yang dapat ditolak.")

    opname.status = StokOpname.Status.REJECTED
    opname.alasan_penolakan = reason
    opname.approved_by = user
    opname.approved_at = timezone.now()
    opname.save(update_fields=["status", "alasan_penolakan", "approved_by", "approved_at", "updated_at"])

    log_audit(
        action=AuditLog.Action.REJECT,
        user=user,
        request=request,
        instance=opname,
        changes={"status": {"before": "SUBMITTED", "after": "REJECTED"}, "alasan": reason},
    )
    return opname


@transaction.atomic
def submit_pembuangan_rusak(pembuangan_id: int, user, request=None) -> PembuanganRusak:
    obj = PembuanganRusak.objects.select_for_update().get(pk=pembuangan_id)
    if obj.status != PembuanganRusak.Status.DRAFT:
        raise InvalidWorkflowStateError("Hanya dokumen berstatus Draft yang dapat diajukan.")

    obj.status = PembuanganRusak.Status.SUBMITTED
    obj.submitted_at = timezone.now()
    obj.alasan_penolakan = ""
    obj.save(update_fields=["status", "submitted_at", "alasan_penolakan", "updated_at"])

    log_audit(
        action=AuditLog.Action.SUBMIT,
        user=user,
        request=request,
        instance=obj,
        changes={"status": {"before": "DRAFT", "after": "SUBMITTED"}, "qty": obj.qty},
    )
    return obj


@transaction.atomic
def approve_pembuangan_rusak(pembuangan_id: int, user, request=None) -> PembuanganRusak:
    obj = PembuanganRusak.objects.select_for_update().get(pk=pembuangan_id)
    if obj.status != PembuanganRusak.Status.SUBMITTED:
        raise InvalidWorkflowStateError(
            "Dokumen pembuangan barang rusak tidak bisa di-approve "
            "(status harus Diajukan / belum pernah di-approve)."
        )

    post_stock_movement(
        produk=obj.produk_id,
        movement_type=StockLedger.MovementType.RUSAK_DIBUANG,
        qty_change=-int(obj.qty),
        reference_type="PembuanganRusak",
        reference_id=obj.pk,
        reference_code=obj.kode_pembuangan,
        idempotency_key=f"rusak:approve:{obj.pk}",
        user=user,
        note=f"Rusak/dibuang: {obj.alasan}",
    )

    obj.status = PembuanganRusak.Status.APPROVED
    obj.approved_by = user
    obj.approved_at = timezone.now()
    obj.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])

    log_audit(
        action=AuditLog.Action.APPROVE,
        user=user,
        request=request,
        instance=obj,
        changes={"status": {"before": "SUBMITTED", "after": "APPROVED"}, "qty_keluar": obj.qty},
    )
    return obj


@transaction.atomic
def reject_pembuangan_rusak(pembuangan_id: int, user, reason: str, request=None) -> PembuanganRusak:
    reason = (reason or "").strip()
    if not reason:
        raise StockServiceError("Alasan penolakan wajib diisi.")

    obj = PembuanganRusak.objects.select_for_update().get(pk=pembuangan_id)
    if obj.status != PembuanganRusak.Status.SUBMITTED:
        raise InvalidWorkflowStateError("Hanya dokumen berstatus Diajukan yang dapat ditolak.")

    obj.status = PembuanganRusak.Status.REJECTED
    obj.alasan_penolakan = reason
    obj.approved_by = user
    obj.approved_at = timezone.now()
    obj.save(update_fields=["status", "alasan_penolakan", "approved_by", "approved_at", "updated_at"])

    log_audit(
        action=AuditLog.Action.REJECT,
        user=user,
        request=request,
        instance=obj,
        changes={"status": {"before": "SUBMITTED", "after": "REJECTED"}, "alasan": reason},
    )
    return obj


def _parse_int_qty(raw_val: Any) -> int | None:
    if raw_val is None or raw_val == "":
        return None
    if isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, int):
        return raw_val
    if isinstance(raw_val, float):
        if raw_val.is_integer():
            return int(raw_val)
        return None
    text = str(raw_val).strip().replace(",", "")
    if not text:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    if not num.is_integer():
        return None
    return int(num)


def parse_stok_awal_file(uploaded_file) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Parse .xlsx or .csv stock opening template -> (valid_rows, error_rows, source_type)."""
    filename = (getattr(uploaded_file, "name", "") or "").lower()
    raw_rows: list[tuple[int, dict[str, Any]]] = []

    if filename.endswith(".xlsx"):
        source_type = StokAwalBatch.SourceType.EXCEL
        wb = load_workbook(uploaded_file, read_only=True, data_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        header_row = next(iter_rows, None)
        if not header_row:
            wb.close()
            return [], [{"baris": 1, "error": "File Excel kosong."}], source_type
        headers = [str(h or "").strip().lower() for h in header_row]
        required = {"kode_sku", "qty"}
        if not required.issubset(set(headers)):
            wb.close()
            return (
                [],
                [{"baris": 1, "error": "Header wajib mengandung kolom: kode_sku, qty (opsional: catatan)."}],
                source_type,
            )
        for line_no, vals in enumerate(iter_rows, start=2):
            if not vals or all(v is None or str(v).strip() == "" for v in vals):
                continue
            row_dict = {headers[i]: (vals[i] if i < len(vals) else "") for i in range(len(headers)) if headers[i]}
            raw_rows.append((line_no, row_dict))
        wb.close()
    elif filename.endswith(".csv"):
        source_type = StokAwalBatch.SourceType.CSV
        content = uploaded_file.read()
        if isinstance(content, bytes):
            content = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(content))
        headers = [str(h or "").strip().lower() for h in (reader.fieldnames or [])]
        if not {"kode_sku", "qty"}.issubset(set(headers)):
            return (
                [],
                [{"baris": 1, "error": "Header CSV wajib mengandung kolom: kode_sku, qty (opsional: catatan)."}],
                source_type,
            )
        for line_no, row in enumerate(reader, start=2):
            normalized = {str(k or "").strip().lower(): v for k, v in row.items()}
            if all(str(v or "").strip() == "" for v in normalized.values()):
                continue
            raw_rows.append((line_no, normalized))
    else:
        raise StockServiceError("Format file tidak didukung. Gunakan .xlsx atau .csv.")

    produk_map = {
        p.kode_sku.upper(): p
        for p in Produk.objects.select_related("satuan").filter(is_active=True)
    }
    valid_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []
    seen_skus: set[str] = set()

    for line_no, r in raw_rows:
        kode_sku = str(r.get("kode_sku") or "").strip().upper()
        catatan = str(r.get("catatan") or "").strip()
        qty = _parse_int_qty(r.get("qty"))

        if not kode_sku:
            error_rows.append({"baris": line_no, "kode_sku": "-", "error": "kode_sku kosong."})
            continue
        if kode_sku in seen_skus:
            error_rows.append({"baris": line_no, "kode_sku": kode_sku, "error": "Duplikat kode_sku dalam file."})
            continue
        produk = produk_map.get(kode_sku)
        if not produk:
            error_rows.append(
                {"baris": line_no, "kode_sku": kode_sku, "error": "SKU tidak ditemukan atau nonaktif."}
            )
            continue
        if qty is None or qty <= 0:
            error_rows.append(
                {"baris": line_no, "kode_sku": kode_sku, "error": "qty harus berupa bilangan bulat > 0."}
            )
            continue

        seen_skus.add(kode_sku)
        valid_rows.append(
            {
                "baris": line_no,
                "produk_id": produk.pk,
                "kode_sku": produk.kode_sku,
                "nama_produk": produk.nama,
                "satuan": produk.satuan.kode,
                "qty": qty,
                "catatan": catatan,
            }
        )

    return valid_rows, error_rows, source_type


@transaction.atomic
def commit_stok_awal_batch(
    *,
    entries: list[dict[str, Any]],
    user,
    source_type: str,
    tanggal=None,
    nama_file: str = "",
    catatan: str = "",
    idempotency_token: str = "",
    request=None,
) -> StokAwalBatch:
    if not entries:
        raise StockServiceError("Tidak ada baris stok awal yang valid untuk disimpan.")

    d = tanggal or timezone.localdate()
    kode_batch = generate_doc_code(StokAwalBatch, "kode_batch", "SA", d)
    batch = StokAwalBatch.objects.create(
        kode_batch=kode_batch,
        tanggal=d,
        source_type=source_type,
        nama_file=nama_file[:255],
        total_baris=len(entries),
        catatan=catatan,
        created_by=user,
    )

    key_prefix = f"stok_awal:{idempotency_token}" if idempotency_token else f"stok_awal:{batch.pk}"
    for item in entries:
        qty = int(item["qty"])
        if qty <= 0:
            raise StockServiceError(f"Qty stok awal harus > 0 ({item.get('kode_sku', '-')}).")
        produk_id = int(item["produk_id"])
        note_text = (item.get("catatan") or catatan or f"Stok awal {kode_batch}").strip()
        post_stock_movement(
            produk=produk_id,
            movement_type=StockLedger.MovementType.STOK_AWAL,
            qty_change=qty,
            reference_type="StokAwalBatch",
            reference_id=batch.pk,
            reference_code=batch.kode_batch,
            idempotency_key=f"{key_prefix}:{produk_id}",
            user=user,
            note=note_text,
        )

    log_audit(
        action=AuditLog.Action.IMPORT if source_type != StokAwalBatch.SourceType.MANUAL else AuditLog.Action.CREATE,
        user=user,
        request=request,
        instance=batch,
        changes={
            "source_type": source_type,
            "nama_file": nama_file,
            "total_baris": len(entries),
            "total_qty": sum(int(e["qty"]) for e in entries),
        },
    )
    return batch


def build_stok_awal_template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Stok Awal"
    ws.append(["kode_sku", "qty", "catatan"])
    ws.append(["SKU001", 50, "Contoh stok awal Cireng Rujak (pack)"])
    ws.append(["SKU002", 30, "Contoh stok awal Cireng Seblak (pack)"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
