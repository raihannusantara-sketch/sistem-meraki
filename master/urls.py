from django.urls import path

from .views import (
    CustomerCreateView,
    CustomerListView,
    CustomerToggleActiveView,
    CustomerUpdateView,
    MappingCreateView,
    MappingListView,
    MappingToggleActiveView,
    MappingUpdateView,
    ProdukCreateView,
    ProdukListView,
    ProdukToggleActiveView,
    ProdukUpdateView,
    SatuanCreateView,
    SatuanListView,
    SatuanToggleActiveView,
    SatuanUpdateView,
)

app_name = "master"

urlpatterns = [
    path("satuan/", SatuanListView.as_view(), name="satuan_list"),
    path("satuan/tambah/", SatuanCreateView.as_view(), name="satuan_create"),
    path("satuan/<int:pk>/edit/", SatuanUpdateView.as_view(), name="satuan_update"),
    path("satuan/<int:pk>/toggle-active/", SatuanToggleActiveView.as_view(), name="satuan_toggle_active"),

    path("produk/", ProdukListView.as_view(), name="produk_list"),
    path("produk/tambah/", ProdukCreateView.as_view(), name="produk_create"),
    path("produk/<int:pk>/edit/", ProdukUpdateView.as_view(), name="produk_update"),
    path("produk/<int:pk>/toggle-active/", ProdukToggleActiveView.as_view(), name="produk_toggle_active"),

    path("customer/", CustomerListView.as_view(), name="customer_list"),
    path("customer/tambah/", CustomerCreateView.as_view(), name="customer_create"),
    path("customer/<int:pk>/edit/", CustomerUpdateView.as_view(), name="customer_update"),
    path("customer/<int:pk>/toggle-active/", CustomerToggleActiveView.as_view(), name="customer_toggle_active"),

    path("mapping-sku/", MappingListView.as_view(), name="mapping_list"),
    path("mapping-sku/tambah/", MappingCreateView.as_view(), name="mapping_create"),
    path("mapping-sku/<int:pk>/edit/", MappingUpdateView.as_view(), name="mapping_update"),
    path("mapping-sku/<int:pk>/toggle-active/", MappingToggleActiveView.as_view(), name="mapping_toggle_active"),
]
