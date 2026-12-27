from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts.api_views import UserViewSet
from audit.api_views import AuditLogViewSet
from master.api_views import (
    CustomerViewSet,
    MappingSKUCustomerViewSet,
    ProdukViewSet,
    SatuanViewSet,
)
from produksi.api_views import LaporanProduksiViewSet, RekapProduksiAPIView
from stok.api_views import (
    PembuanganRusakViewSet,
    StockLedgerViewSet,
    StokOpnameViewSet,
    StokProdukViewSet,
)

router = DefaultRouter()
router.register("users", UserViewSet, basename="api-user")
router.register("satuan", SatuanViewSet, basename="api-satuan")
router.register("produk", ProdukViewSet, basename="api-produk")
router.register("customer", CustomerViewSet, basename="api-customer")
router.register("mapping-sku", MappingSKUCustomerViewSet, basename="api-mapping-sku")
router.register("audit-log", AuditLogViewSet, basename="api-audit-log")
router.register("stok-produk", StokProdukViewSet, basename="api-stok-produk")
router.register("stock-ledger", StockLedgerViewSet, basename="api-stock-ledger")
router.register("stok-opname", StokOpnameViewSet, basename="api-stok-opname")
router.register("pembuangan-rusak", PembuanganRusakViewSet, basename="api-pembuangan-rusak")
router.register("laporan-produksi", LaporanProduksiViewSet, basename="api-laporan-produksi")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/rekap-produksi/", RekapProduksiAPIView.as_view(), name="api-rekap-produksi"),
    path("api/", include(router.urls)),
    path("api-auth/", include("rest_framework.urls")),
    path("master/", include("master.urls")),
    path("stok/", include("stok.urls")),
    path("produksi/", include("produksi.urls")),
    path("audit/", include("audit.urls")),
    path("", include("accounts.urls")),
]
