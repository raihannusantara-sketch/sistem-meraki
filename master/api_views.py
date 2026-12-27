from rest_framework import viewsets

from accounts.permissions import MasterDataPermission
from audit.models import AuditLog
from audit.services import compute_diff, log_audit, snapshot_model

from .models import Customer, MappingSKUCustomer, Produk, Satuan
from .serializers import (
    CustomerSerializer,
    MappingSKUCustomerSerializer,
    ProdukSerializer,
    SatuanSerializer,
)


class AuditedMasterViewSet(viewsets.ModelViewSet):
    permission_classes = [MasterDataPermission]
    audit_fields: list[str] = []

    def perform_create(self, serializer):
        instance = serializer.save()
        log_audit(
            action=AuditLog.Action.CREATE,
            request=self.request,
            instance=instance,
            changes={"after": snapshot_model(instance, self.audit_fields)},
        )

    def perform_update(self, serializer):
        before = snapshot_model(serializer.instance, self.audit_fields)
        instance = serializer.save()
        after = snapshot_model(instance, self.audit_fields)
        diff = compute_diff(before, after)
        if diff:
            log_audit(
                action=AuditLog.Action.UPDATE,
                request=self.request,
                instance=instance,
                changes=diff,
            )

    def perform_destroy(self, instance):
        # Soft delete to preserve data integrity.
        before = instance.is_active
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        log_audit(
            action=AuditLog.Action.DEACTIVATE,
            request=self.request,
            instance=instance,
            changes={"is_active": {"before": before, "after": False}},
        )


class SatuanViewSet(AuditedMasterViewSet):
    queryset = Satuan.objects.all()
    serializer_class = SatuanSerializer
    audit_fields = ["kode", "nama", "is_active"]


class ProdukViewSet(AuditedMasterViewSet):
    queryset = Produk.objects.select_related("satuan").all()
    serializer_class = ProdukSerializer
    audit_fields = ["kode_sku", "nama", "satuan", "safety_stock", "is_active"]


class CustomerViewSet(AuditedMasterViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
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


class MappingSKUCustomerViewSet(AuditedMasterViewSet):
    queryset = MappingSKUCustomer.objects.select_related("customer", "produk", "satuan_isi").all()
    serializer_class = MappingSKUCustomerSerializer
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
