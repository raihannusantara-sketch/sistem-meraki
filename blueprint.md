# Blueprint Sistem Informasi Stok Opname dan Purchase Order dengan Prediksi Produksi Menggunakan Regresi Linear pada PT Meraki Cipta Rasa

> Diselaraskan dengan proposal skripsi (**Raihan Nusantara — 221011450189, Universitas Pamulang, 2026**) dan contoh dokumen **Purchase Order (PO) asli PT Sayur Untuk Semua (Segari)**.

## 1. Gambaran Umum & Tujuan
Sistem web terintegrasi untuk **PT Meraki Cipta Rasa** yang menggabungkan:
- **Master Data**: produk (35 SKU), satuan (`pack`, `pcs`, `gram`), customer, mapping SKU customer (beserta ID, barcode, dan kemasan PO Unit), user & role.
- **Produksi harian**: pencatatan hasil produksi tiap hari/shift dengan mekanisme approval sebelum masuk stok.
- **Purchase Order (PO) & Sales Order (SO)**: pencatatan PO dari customer (utama: **PT Sayur Untuk Semua / Segari**) melalui input manual, upload **PDF format Segari**, atau Excel lewat API.
- **Stok & Stok Opname**: satu sistem stok berbasis **ledger** (mutasi tercatat di dalam `transaction.atomic`) dalam satuan **`pack`**, lengkap dengan pencatatan stok opname dan penyesuaian (adjustment) yang di-approve Owner.
- **Prediksi Produksi**: menggunakan **Regresi Linear Sederhana** (`Y = a + bX`) dari **data historis Purchase Order**, dievaluasi dengan **Koefisien Determinasi (R²)** dan **Mean Absolute Percentage Error (MAPE)**.

### Tujuan
- Pencatatan produksi harian, stok, stok opname, dan PO rapi serta memiliki jejak audit.
- Stok selalu jelas: **stok total**, **stok keep** (dari SO yang belum dikirim), dan **stok available**.
- PO dari Segari/customer masuk cepat tanpa ketik ulang satu per satu (dengan Mapping SKU + barcode + kemasan PO Unit).
- Tersedia rekomendasi produksi berbasis data historis PO (sebagai informasi pendukung keputusan, bukan keputusan otomatis).

## 2. Teknologi & Lingkungan
- **Bahasa**: Python `3.12.10`
- **Framework**: Django `4.2.30` (LTS) + Django REST Framework
- **Database**: MySQL/MariaDB (`sistem_meraki` — di XAMPP berjalan pada MariaDB `10.4.32`, kompatibel MySQL; catatan: naskah proposal mencantumkan MySQL `8.4.13`)
- **Tampilan**: HTML responsif dengan Bootstrap 5 (tema warna logo **Meraki Cipta Rasa**: oranye `#EE8031`, hitam arang `#181818`, krem hangat `#FAF7F4`)
- **Olah Dokumen PO**: `pandas`, `openpyxl` (Excel), parser PDF (Tahap 3)
- **Prediksi**: Regresi Linear Sederhana (`Y = a + bX`), evaluasi `R²` & `MAPE`
- **Keamanan**: password di-hash, rahasia di `.env`, otorisasi server-side per role, audit log read-only

## 3. Peran & Hak Akses (Dicek di Server)
| Peran | Tugas Utama |
|---|---|
| **Admin** | Kelola user dan master data (produk, satuan, customer, mapping SKU), terima draft PO & input/upload PO (manual, PDF Segari, Excel/API), konfirmasi SO, **approve seluruh transaksi** (laporan produksi, stok opname, pembuangan barang rusak), import/input stok awal, lihat hasil prediksi |
| **Gudang** | Lihat PO/SO yang sudah dimasukkan Admin (*read-only*, tidak mengubah PO), input & submit laporan produksi harian (Full Time), buat Delivery Order (DO) dan keluarkan barang, input & submit stok opname serta pembuangan barang rusak |
| **Owner** | **Monitoring saja (read-only)**: pantau dashboard, semua laporan, saldo & ledger stok, rekap produksi, PO/SO, prediksi & evaluasi (`R²`/`MAPE`), dan audit log |

Semua perubahan penting dan akses yang ditolak (`403`) dicatat pada **Audit Log** (siapa, role, kapan, aksi, diff sebelum–sesudah, IP).

## 4. Alur Bisnis Utama
```text
Draft PO dari Segari / customer diterima Admin (PDF / Excel / chat)
        ↓
Admin input / upload file PO ke sistem (validasi + Mapping SKU & barcode)
        ↓
PO tersimpan → menjadi Sales Order (SO) internal → stok keep terbentuk
        ↓
Gudang lihat PO/SO (read-only) → input laporan produksi harian → Submit
        ↓
Admin approve laporan produksi → stok fisik bertambah (lewat ledger)
        ↓
Gudang buat Delivery Order (DO) / Surat Jalan (bisa partial delivery)
        ↓
Stok fisik & stok keep berkurang (lewat ledger)
```

## 5. Fitur Utama

### Fitur 1: Master Data & Hak Akses (Tahap 1 — Selesai & Disesuaikan)
- **Satuan stok internal**: **`pack`** (menyamakan dengan satuan PO Segari sehingga `1 PO Qty = 1 pack`). Satuan `pcs` dan `gram` disimpan sebagai satuan isi/referensi kemasan.
- **Produk**: 35 SKU (`SKU001`–`SKU035`), default satuan **`pack`**, `safety_stock`, soft-delete (`is_active`). **Tanpa** FIFO, FEFO, batch, maupun tanggal kedaluwarsa.
- **Customer**: kode, nama, telepon, email, alamat pengantaran default, `metode_pembayaran_default` (mis. `TOP - 14 Hari`), catatan.
- **Mapping SKU Customer**: memetakan ID/kode SKU customer ke `Produk` internal, dilengkapi:
  - `kode_sku_customer` (ID barang di PO Segari, mis. `31332000033`)
  - `barcode_customer` (mis. `SGR31332000033`)
  - `nama_sku_customer` (nama barang versi Segari, mis. `Rujak Cireng`)
  - `po_unit` (info kemasan PO, mis. `10 pcs / pack`, `100 gram / pack`)
  - `isi_per_pack` & `satuan_isi` (mis. `10` + `pcs`, atau `100` + `gram`)
- **Seed Segari**: Customer `CUST-SGR` (**PT Sayur Untuk Semua / Segari**) dan **28 Mapping SKU** dari 2 dokumen PO asli Segari.

### Fitur 2: Laporan Produksi Harian & Stok (Tahap 2)
- Gudang mencatat laporan produksi harian: tanggal, shift (`Full Time`), produk (`pack`), target, hasil bagus, reject/waste, jam mulai–selesai, downtime, catatan.
- Alur status: `Draft` → `Submitted` → `Approved` (atau dikembalikan untuk diperbaiki).
- Saat `Approved`, hasil bagus otomatis menambah stok lewat **ledger** di dalam `transaction.atomic`. Laporan `Approved` terkunci (koreksi lewat revisi tercatat).
- Tiga angka stok per produk (satuan `pack`):
  - **Stok Total** = seluruh stok fisik di gudang (hasil penjumlahan ledger)
  - **Stok Keep** = jumlah SO aktif yang belum dikirim (otomatis, bukan input manual)
  - **Stok Available** = `Stok Total - Stok Keep`
- Angka stok **tidak boleh** diedit langsung; semua perubahan lewat transaksi ledger (`PRODUKSI_MASUK`, `DO_KELUAR`, `OPNAME_ADJUSTMENT`, `RUSAK_DIBUANG`).

### Fitur 3: Purchase Order (PO), Sales Order (SO), DO & Upload PDF/Excel (Tahap 3)
Struktur PO mengacu pada dokumen asli **PT Sayur Untuk Semua (Segari)**:
- **Header PO**:
  - `no_po` (format panjang dengan `/` dan `-`, contoh: `250626-PO-318898-SUS-MCR-Jadetabek/1`, `050326-PO-296815-SUS-MCR-Jadetabek/1`, anti-duplikat)
  - `customer` (`PT Sayur Untuk Semua / Segari`)
  - `waktu_transaksi` (tanggal PO)
  - `estimasi_pengantaran` (tanggal kirim)
  - `alamat_pengantaran` (default: `Jl. Halim Perdana Kusuma No.61, RT.005/RW.004, Batuceper, Kota Tangerang, Banten 15122`)
  - `metode_pengantaran`, `no_kendaraan`
  - `metode_pembayaran` (`TOP - 14 Hari`)
  - `catatan`, `status` (`Baru` → `Dikonfirmasi` → `Dalam Produksi` → `Sebagian Terkirim` → `Selesai` / `Batal`)
- **Detail Baris PO**:
  - `id_barang_customer` (ID Segari), `barcode_customer` (`SGR...`), `produk` (hasil mapping otomatis), `nama_barang_po`, `po_qty` (desimal didukung, mis. `390.0`), `po_unit` (info kemasan, mis. `10 pcs / pack`), `inv_qty`, `inv_unit`, `qty_inner`.
- **Jalur masuk PO (khusus Admin)**:
  1. Input manual di web.
  2. Upload file **PDF format Segari** atau **Excel** melalui endpoint API dengan validasi tiap baris (kolom lengkap, SKU/mapping dikenal, qty valid, tanggal valid, anti duplikat `no_po`).
  3. Endpoint API untuk integrasi langsung.
- **Gudang**: akses **read-only** ke PO/SO, membuat **DO / Surat Jalan** (mendukung pengiriman bertahap / partial delivery).

### Fitur 4: Stok Opname (Tahap 4)
- Gudang menghitung fisik per produk (satuan `pack`) lalu input hasilnya.
- Sistem membandingkan stok fisik vs stok sistem dan menampilkan selisih.
- Jika ada selisih, dibuat dokumen **adjustment** lengkap dengan alasan dan harus di-approve **Admin**.
- Setelah `Approved`, penyesuaian masuk lewat **ledger** di dalam `transaction.atomic`.

### Fitur 5: Prediksi Produksi — Regresi Linear Sederhana (Tahap 5)
- Sumber data: **data historis Purchase Order** per produk (satuan `pack`).
- Model: **Regresi Linear Sederhana** dengan persamaan `Y = a + bX`:
  - `Y` = nilai variabel terikat (hasil prediksi permintaan/kebutuhan produksi)
  - `X` = variabel bebas (indeks periode waktu / historis PO)
  - `a` = konstanta (intersep)
  - `b` = koefisien regresi (kemiringan)
- Rekomendasi produksi: `prediksi permintaan + safety stock - stok available` (informasi pendukung keputusan, bukan keputusan otomatis).
- Evaluasi akurasi model:
  - **Koefisien Determinasi (`R²`)** (rentang `0`–`1`)
  - **MAPE** (`(100% / n) * Σ |(Yt - Ŷt) / Yt|`, mengabaikan baris `Yt = 0` dengan catatan jelas)
- Grafik aktual vs prediksi.

### Fitur 6: Dashboard, Laporan, & Pengujian (Tahap 6)
- Dashboard sesuai role: stok total/keep/available, produksi hari ini, PO berjalan, rekomendasi produksi.
- Export laporan ke Excel/PDF (termasuk cetak Surat Jalan / DO).
- Pengujian fungsional **Black Box Testing** dan uji responsif di laptop & HP (Android/iOS).

## 6. Batasan Masalah (Sesuai Skripsi)
- Lokasi produksi dan gudang hanya satu (tidak ada transfer antar gudang).
- **Tidak** menggunakan FIFO, FEFO, batch, ataupun tanggal kedaluwarsa.
- Satuan stok internal adalah **`pack`** (menyesuaikan dokumen PO Segari; isi per pack seperti `10 pcs / pack` atau `100 gram / pack` dicatat pada Mapping SKU).
- Tidak membahas perencanaan bahan baku, keuangan, penggajian, maupun akuntansi.
- Hasil prediksi hanya sebagai **informasi pendukung** bagi perusahaan, bukan keputusan produksi otomatis.

## 7. Data Identitas Vendor & Customer Utama (Referensi)
- **Vendor / Perusahaan**: PT Meraki Cipta Rasa (PIC & kontak disimpan opsional di `.env` agar tidak hardcoded di kode sumber).
- **Customer Utama**: PT Sayur Untuk Semua (**Segari**)
  - Alamat Pengantaran: `Jl. Halim Perdana Kusuma No.61, RT.005/RW.004, Batuceper, Kota Tangerang, Banten 15122`
  - Metode Pembayaran: `TOP - 14 Hari`
  - Email Kontak PO: `farand@segari.id`

## 8. Rencana Pengerjaan Bertahap (Prototype)
- **Tahap 1**: Setup Django + MySQL, login, role (`admin`/`gudang`/`owner`), master produk/satuan/customer/mapping SKU (termasuk satuan `pack`, barcode & PO Unit, seed 35 produk + customer Segari + 28 mapping SKU Segari), audit log.
- **Tahap 2**: Laporan produksi harian (approval) + ledger stok (`pack`) + stok total/keep/available.
- **Tahap 3**: PO (manual + upload PDF Segari & Excel/API khusus Admin), SO, DO/Surat Jalan (partial delivery), Gudang read-only PO/SO.
- **Tahap 4**: Stok opname dan adjustment (approval Admin) — dipercepat ke Tahap 2 sesuai permintaan.
- **Tahap 5**: Prediksi produksi Regresi Linear Sederhana (`Y = a + bX`) + evaluasi `R²` & `MAPE` + grafik.
- **Tahap 6**: Dashboard lengkap, laporan, Black Box Testing, dan uji responsif perangkat.

## 9. Daftar 35 Produk (`SKU001`–`SKU035`, Satuan Stok: `pack`)
1. `SKU001` Cireng Rujak — Segari: `31332000033` / `Rujak Cireng` (`10 pcs / pack`)
2. `SKU002` Cireng Seblak — Segari: `31332000452` / `Cireng Sambel Seblak Segari` (`10 pcs / pack`)
3. `SKU003` Cireng Putih — Segari: `31332000134` / `Cireng Putih` (`6 pcs / pack`)
4. `SKU004` Cilok Kacang — Segari: `31332000032` / `Cilok Bumbu Kacang` (`10 pcs / pack`)
5. `SKU005` Cilok Keju — Segari: `31332000133` / `Cilok Crispy Keju` (`10 pcs / pack`)
6. `SKU006` Cilor — Segari: `31332000135` / `Cilor` (`5 pcs / pack`)
7. `SKU007` Bakso Aci — Segari: `31332000136` / `Baso Aci` (`100 gram / pack`)
8. `SKU008` Pisang Coklat — Segari: `31332000031` / `Pisang Coklat Segari` (`6 pcs / pack`)
9. `SKU009` Cireng Suwir — Segari: `31332000553` / `Cireng Ayam Suwir Segari` (`6 pcs / pack`)
10. `SKU010` Risol Mayo — Segari: `31332000028` / `Risol Mayo Smoked Beef Segari` (`5 pcs / pack`)
11. `SKU011` Tahu Aci — Segari: `31332000893` / `Tahu Aci Segari` (`6 pcs / pack`)
12. `SKU012` Pisang Goreng Wijen
13. `SKU013` Combro — Segari: `31332000551` / `Combro Segari` (`6 pcs / pack`)
14. `SKU014` Bakwan Sayur — Segari: `31332000030` / `Bakwan Sayur Segari` (`6 pcs / pack`)
15. `SKU015` Martabak Telur — Segari: `31332000029` / `Martabak Telur Segari` (`6 pcs / pack`)
16. `SKU016` Molen — Segari: `31332000387` / `Pisang Molen Segari` (`6 pcs / pack`)
17. `SKU017` Panada
18. `SKU018` Tahu Mercon — Segari: `31332000026` / `Tahu Mercon Segari` (`6 pcs / pack`)
19. `SKU019` Bakwan Jagung — Segari: `31332000656` / `Bakwan Jagung Segari` (`6 pcs / pack`)
20. `SKU020` Abon Ayam — Segari: `31332000682` / `Abon Ayam Segari` (`80 gram / pack`)
21. `SKU021` Lalampa — Segari: `31332000153` / `Lalampa Segari` (`5 pcs / pack`)
22. `SKU022` Lontong
23. `SKU023` Samosa Frozen
24. `SKU024` Roti Maryam Original
25. `SKU025` Roti Maryam Coklat Keju — Segari: `31332001025` / `Roti Maryam Frozen Chocolate Cheese` (`5 pcs / pack`)
26. `SKU026` Kebab Frozen — Segari: `31332001023` / `Kebab Frozen Mini` (`5 pcs / pack`)
27. `SKU027` Udang Rambutan — Segari: `31332000895` / `Udang Rambutan Segari` (`6 pcs / pack`)
28. `SKU028` Udang Keju — Segari: `31332000894` / `Udang Keju Segari` (`6 pcs / pack`)
29. `SKU029` Siomay Goreng — Segari: `31332000896` / `Siomay Goreng Bumbu Kacang Segari` (`8 pcs / pack`)
30. `SKU030` Sosis Solo — Segari: `31332000184` / `Sosis Solo Segari` (`6 pcs / pack`)
31. `SKU031` Donut — Segari: `31332000389` / `Donut Regular Segari` (`4 pcs / pack`)
32. `SKU032` Tempe — Segari: `31332000388` / `Tempe Mendoan Frozen Segari` (`4 pcs / pack`)
33. `SKU033` Roti Coklat
34. `SKU034` Roti Mozarela
35. `SKU035` Pastel — Segari: `31332000027` / `Pastel Segari` (`6 pcs / pack`)
