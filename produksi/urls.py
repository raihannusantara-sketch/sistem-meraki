from django.urls import path

from .views import (
    LaporanApproveView,
    LaporanCreateView,
    LaporanDetailView,
    LaporanListView,
    LaporanReturnView,
    LaporanReviseView,
    LaporanSubmitView,
    LaporanUpdateView,
    RekapProduksiView,
)

app_name = "produksi"

urlpatterns = [
    path("", LaporanListView.as_view(), name="list"),
    path("tambah/", LaporanCreateView.as_view(), name="create"),
    path("rekap/", RekapProduksiView.as_view(), name="rekap"),
    path("<int:pk>/", LaporanDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", LaporanUpdateView.as_view(), name="update"),
    path("<int:pk>/submit/", LaporanSubmitView.as_view(), name="submit"),
    path("<int:pk>/approve/", LaporanApproveView.as_view(), name="approve"),
    path("<int:pk>/return/", LaporanReturnView.as_view(), name="return"),
    path("<int:pk>/revisi/", LaporanReviseView.as_view(), name="revise"),
]
