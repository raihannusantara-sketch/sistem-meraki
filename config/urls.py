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

router = DefaultRouter()
router.register("users", UserViewSet, basename="api-user")
router.register("satuan", SatuanViewSet, basename="api-satuan")
router.register("produk", ProdukViewSet, basename="api-produk")
router.register("customer", CustomerViewSet, basename="api-customer")
router.register("mapping-sku", MappingSKUCustomerViewSet, basename="api-mapping-sku")
router.register("audit-log", AuditLogViewSet, basename="api-audit-log")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(router.urls)),
    path("api-auth/", include("rest_framework.urls")),
    path("master/", include("master.urls")),
    path("audit/", include("audit.urls")),
    path("", include("accounts.urls")),
]
