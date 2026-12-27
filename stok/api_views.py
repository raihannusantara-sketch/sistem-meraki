from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.models import User
from accounts.permissions import (
    AllRolesReadOnlyPermission,
    GudangWriteAllReadPermission,
    IsAdminRole,
)
from audit.models import AuditLog
from audit.services import log_audit
from master.models import Produk

from .models import PembuanganRusak, StockLedger, StokOpname
from .serializers import (
    PembuanganRusakSerializer,
    StockLedgerSerializer,
    StokOpnameSerializer,
    StokProdukSerializer,
)
from .services import (
    StockServiceError,
    approve_pembuangan_rusak,
    approve_stok_opname,
    generate_doc_code,
    get_stock_keep_map,
    get_stock_totals_map,
    reject_pembuangan_rusak,
    reject_stok_opname,
    submit_pembuangan_rusak,
    submit_stok_opname,
)


class StokProdukViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = StokProdukSerializer
    permission_classes = [AllRolesReadOnlyPermission]

    def get_queryset(self):
        return Produk.objects.select_related("satuan").filter(is_active=True).order_by("kode_sku")

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        items = list(page if page is not None else queryset)
        ids = [p.pk for p in items]
        totals = get_stock_totals_map(ids)
        keeps = get_stock_keep_map(ids)
        for p in items:
            p.stok_total = totals.get(p.pk, 0)
            p.stok_keep = keeps.get(p.pk, 0)
            p.stok_available = p.stok_total - p.stok_keep
        serializer = self.get_serializer(items, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        totals = get_stock_totals_map([instance.pk])
        keeps = get_stock_keep_map([instance.pk])
        instance.stok_total = totals.get(instance.pk, 0)
        instance.stok_keep = keeps.get(instance.pk, 0)
        instance.stok_available = instance.stok_total - instance.stok_keep
        return Response(self.get_serializer(instance).data)


class StockLedgerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StockLedger.objects.select_related("produk", "created_by").all()
    serializer_class = StockLedgerSerializer
    permission_classes = [AllRolesReadOnlyPermission]

    def get_queryset(self):
        qs = super().get_queryset()
        produk_id = self.request.query_params.get("produk")
        movement = self.request.query_params.get("movement_type")
        if produk_id and produk_id.isdigit():
            qs = qs.filter(produk_id=int(produk_id))
        if movement:
            qs = qs.filter(movement_type=movement)
        return qs


class StokOpnameViewSet(viewsets.ModelViewSet):
    queryset = StokOpname.objects.select_related("created_by", "approved_by").prefetch_related("items__produk")
    serializer_class = StokOpnameSerializer
    permission_classes = [GudangWriteAllReadPermission]

    def perform_create(self, serializer):
        kode = generate_doc_code(StokOpname, "kode_opname", "OPN", serializer.validated_data.get("tanggal"))
        instance = serializer.save(kode_opname=kode, created_by=self.request.user)
        log_audit(action=AuditLog.Action.CREATE, request=self.request, instance=instance)

    def perform_update(self, serializer):
        if serializer.instance.status != StokOpname.Status.DRAFT:
            raise ValidationError("Stok opname yang sudah diajukan atau diputuskan tidak dapat diubah.")
        instance = serializer.save()
        log_audit(action=AuditLog.Action.UPDATE, request=self.request, instance=instance)

    def perform_destroy(self, instance):
        raise ValidationError("Dokumen stok opname tidak boleh dihapus.")

    @action(detail=True, methods=["post"], permission_classes=[GudangWriteAllReadPermission])
    def submit(self, request, pk=None):
        opname = self.get_object()
        try:
            submit_stok_opname(opname.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        opname.refresh_from_db()
        return Response(self.get_serializer(opname).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def approve(self, request, pk=None):
        opname = self.get_object()
        try:
            _, adjusted = approve_stok_opname(opname.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        opname.refresh_from_db()
        data = self.get_serializer(opname).data
        data["adjusted_items"] = adjusted
        return Response(data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def reject(self, request, pk=None):
        opname = self.get_object()
        reason = request.data.get("alasan", "")
        try:
            reject_stok_opname(opname.pk, request.user, reason, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        opname.refresh_from_db()
        return Response(self.get_serializer(opname).data)


class PembuanganRusakViewSet(viewsets.ModelViewSet):
    queryset = PembuanganRusak.objects.select_related("produk", "created_by", "approved_by")
    serializer_class = PembuanganRusakSerializer
    permission_classes = [GudangWriteAllReadPermission]

    def perform_create(self, serializer):
        kode = generate_doc_code(
            PembuanganRusak, "kode_pembuangan", "RSK", serializer.validated_data.get("tanggal")
        )
        instance = serializer.save(kode_pembuangan=kode, created_by=self.request.user)
        log_audit(action=AuditLog.Action.CREATE, request=self.request, instance=instance)

    def perform_update(self, serializer):
        if serializer.instance.status != PembuanganRusak.Status.DRAFT:
            raise ValidationError(
                "Dokumen pembuangan barang rusak yang sudah diajukan atau diputuskan tidak dapat diubah."
            )
        instance = serializer.save()
        log_audit(action=AuditLog.Action.UPDATE, request=self.request, instance=instance)

    def perform_destroy(self, instance):
        raise ValidationError("Dokumen pembuangan barang rusak tidak boleh dihapus.")

    @action(detail=True, methods=["post"], permission_classes=[GudangWriteAllReadPermission])
    def submit(self, request, pk=None):
        obj = self.get_object()
        try:
            submit_pembuangan_rusak(obj.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def approve(self, request, pk=None):
        obj = self.get_object()
        try:
            approve_pembuangan_rusak(obj.pk, request.user, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def reject(self, request, pk=None):
        obj = self.get_object()
        reason = request.data.get("alasan", "")
        try:
            reject_pembuangan_rusak(obj.pk, request.user, reason, request=request)
        except StockServiceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)
