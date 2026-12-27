from datetime import date

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import (
    AllRolesReadOnlyPermission,
    GudangWriteAllReadPermission,
    IsAdminRole,
)
from audit.models import AuditLog
from audit.services import log_audit
from stok.services import StockServiceError, generate_doc_code

from .models import LaporanProduksi
from .serializers import LaporanProduksiSerializer
from .services import (
    approve_laporan_produksi,
    build_rekap_produksi,
    create_revision_from_approved,
    return_laporan_produksi,
    submit_laporan_produksi,
)


class LaporanProduksiViewSet(viewsets.ModelViewSet):
    queryset = LaporanProduksi.objects.select_related("produk", "created_by", "approved_by", "revisi_dari")
    serializer_class = LaporanProduksiSerializer
    permission_classes = [GudangWriteAllReadPermission]

    def perform_create(self, serializer):
        kode = generate_doc_code(
            LaporanProduksi, "kode_laporan", "PRD", serializer.validated_data.get("tanggal")
        )
        instance = serializer.save(kode_laporan=kode, created_by=self.request.user)
        log_audit(action=AuditLog.Action.CREATE, request=self.request, instance=instance)

    def perform_update(self, serializer):
        if not serializer.instance.is_editable:
            raise ValidationError("Laporan yang sudah diajukan atau Approved tidak dapat diubah langsung.")
        instance = serializer.save()
        log_audit(action=AuditLog.Action.UPDATE, request=self.request, instance=instance)

    def perform_destroy(self, instance):
        raise ValidationError("Laporan produksi tidak boleh dihapus.")

    @action(detail=True, methods=["post"], permission_classes=[GudangWriteAllReadPermission])
    def submit(self, request, pk=None):
        laporan = self.get_object()
        try:
            submit_laporan_produksi(laporan.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        laporan.refresh_from_db()
        return Response(self.get_serializer(laporan).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def approve(self, request, pk=None):
        laporan = self.get_object()
        try:
            _, qty_posted = approve_laporan_produksi(laporan.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        laporan.refresh_from_db()
        data = self.get_serializer(laporan).data
        data["qty_posted_to_ledger"] = qty_posted
        return Response(data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole], url_path="return")
    def return_for_revision(self, request, pk=None):
        laporan = self.get_object()
        reason = request.data.get("alasan", "")
        try:
            return_laporan_produksi(laporan.pk, request.user, reason, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        laporan.refresh_from_db()
        return Response(self.get_serializer(laporan).data)

    @action(detail=True, methods=["post"], permission_classes=[GudangWriteAllReadPermission])
    def revise(self, request, pk=None):
        parent = self.get_object()
        try:
            rev = create_revision_from_approved(
                parent.pk,
                target_qty=int(request.data.get("target_qty", parent.target_qty)),
                hasil_bagus=int(request.data.get("hasil_bagus", parent.hasil_bagus)),
                reject_qty=int(request.data.get("reject_qty", parent.reject_qty)),
                downtime_menit=int(request.data.get("downtime_menit", parent.downtime_menit)),
                alasan_revisi=request.data.get("alasan_revisi", ""),
                catatan=request.data.get("catatan", parent.catatan),
                user=request.user,
                request=request,
            )
        except (StockServiceError, ValueError, TypeError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(rev).data, status=status.HTTP_201_CREATED)


class RekapProduksiAPIView(APIView):
    permission_classes = [AllRolesReadOnlyPermission]

    def get(self, request):
        periode = request.query_params.get("periode", "harian")
        start_str = request.query_params.get("start")
        end_str = request.query_params.get("end")
        produk_str = request.query_params.get("produk")
        start_date = date.fromisoformat(start_str) if start_str else None
        end_date = date.fromisoformat(end_str) if end_str else None
        produk_id = int(produk_str) if produk_str and produk_str.isdigit() else None
        rows = build_rekap_produksi(
            periode=periode,
            start_date=start_date,
            end_date=end_date,
            produk_id=produk_id,
        )
        return Response({"periode": periode, "results": rows})
