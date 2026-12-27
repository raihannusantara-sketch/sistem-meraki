from django.urls import path

from .views import (
    PembuanganApproveView,
    PembuanganCreateView,
    PembuanganDetailView,
    PembuanganListView,
    PembuanganRejectView,
    PembuanganSubmitView,
    PembuanganUpdateView,
    SaldoStokListView,
    StockLedgerListView,
    StokAwalTemplateDownloadView,
    StokAwalView,
    StokOpnameAddItemView,
    StokOpnameApproveView,
    StokOpnameBulkSaveItemsView,
    StokOpnameCreateView,
    StokOpnameDetailView,
    StokOpnameListView,
    StokOpnameLoadAllProductsView,
    StokOpnameRejectView,
    StokOpnameSubmitView,
)

app_name = "stok"

urlpatterns = [
    path("saldo/", SaldoStokListView.as_view(), name="saldo_list"),
    path("ledger/", StockLedgerListView.as_view(), name="ledger_list"),
    path("stok-awal/", StokAwalView.as_view(), name="stok_awal"),
    path("stok-awal/template/", StokAwalTemplateDownloadView.as_view(), name="stok_awal_template"),

    path("opname/", StokOpnameListView.as_view(), name="opname_list"),
    path("opname/tambah/", StokOpnameCreateView.as_view(), name="opname_create"),
    path("opname/<int:pk>/", StokOpnameDetailView.as_view(), name="opname_detail"),
    path("opname/<int:pk>/tambah-item/", StokOpnameAddItemView.as_view(), name="opname_add_item"),
    path("opname/<int:pk>/muat-semua/", StokOpnameLoadAllProductsView.as_view(), name="opname_load_all"),
    path("opname/<int:pk>/simpan-fisik/", StokOpnameBulkSaveItemsView.as_view(), name="opname_bulk_save"),
    path("opname/<int:pk>/submit/", StokOpnameSubmitView.as_view(), name="opname_submit"),
    path("opname/<int:pk>/approve/", StokOpnameApproveView.as_view(), name="opname_approve"),
    path("opname/<int:pk>/reject/", StokOpnameRejectView.as_view(), name="opname_reject"),

    path("rusak/", PembuanganListView.as_view(), name="rusak_list"),
    path("rusak/tambah/", PembuanganCreateView.as_view(), name="rusak_create"),
    path("rusak/<int:pk>/", PembuanganDetailView.as_view(), name="rusak_detail"),
    path("rusak/<int:pk>/edit/", PembuanganUpdateView.as_view(), name="rusak_update"),
    path("rusak/<int:pk>/submit/", PembuanganSubmitView.as_view(), name="rusak_submit"),
    path("rusak/<int:pk>/approve/", PembuanganApproveView.as_view(), name="rusak_approve"),
    path("rusak/<int:pk>/reject/", PembuanganRejectView.as_view(), name="rusak_reject"),
]
