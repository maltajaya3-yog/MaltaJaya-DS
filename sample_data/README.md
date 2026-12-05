# Sample Data Sintetis (`sample_data/`) — Capstone A26-CS197

> **PERHATIAN:** Seluruh file CSV di folder ini adalah **DATA SINTETIS (DUMMY) untuk demo publik, pengujian otomatis, dan deployment Streamlit Community Cloud**. Data ini **bukan** data operasional riil UMKM Maltajaya.

Sesuai kebijakan privasi pada `[Asah 2026] Project Plan - A26-CS197.pdf` (hal. 6, 7, 12):
- Data riil UMKM (`KENAN.xlsx`, `KENAN Processed.xlsx`, `data/processed/`, `data/review/`) tidak di-commit ke repositori publik (diblokir di `.gitignore`).
- Ketika aplikasi dijalankan secara lokal dan folder `data/processed/` tersedia, dasbor otomatis membaca data hasil wrangling lokal (dengan opsi Mode Privasi/Masking aktif default).
- Ketika aplikasi dijalankan di Streamlit Community Cloud (atau saat mode demo dipilih), dasbor otomatis beralih ke `sample_data/` dengan banner `[DATA SINTETIS DEMO]` yang terlihat jelas.
- Pengguna berwenang tetap dapat memuat file `KENAN Processed.xlsx` atau CSV operasional secara privat per sesi melalui halaman **Sumber data & kamus**.

## Daftar File Sintetis
1. `master_produk_sample.csv` — Katalog produk sintetis `PATUNG` & `SALIB` dengan 18 `sub_kategori` (termasuk contoh `TMP-*` dan `-DUP*`).
2. `review_missing_kode_sample.csv` — Sampel item berkode sementara `TMP-*` untuk demo halaman **Penanganan kode TMP**.
3. `review_duplicate_kode_sample.csv` — Sampel konflik duplikat kode `-DUP*`.
4. `review_harga_ukuran_sample.csv` — Sampel temuan anomali harga dan ukuran.
5. `review_payroll_nota_sample.csv` — Sampel temuan audit sheet payroll dan nota.
6. `payroll_rekap_sample.csv` — Rekap gaji sintetis 2 mingguan (4 `tipe_gaji`, `BLOK_1` & `BLOK_2`).
7. `absensi_karyawan_sample.csv` — Log kehadiran harian sintetis (14 hari).
8. `nota_sample.csv` — Contoh 4 nota penjualan sintetis.
9. `piutang_toko_sample.csv` — Data piutang sintetis lintas toko mitra (nilai piutang, jatuh tempo, hari keterlambatan, status pembayaran, skor risiko AI sintetis).
10. `mutasi_stok_sample.csv` — Data mutasi stok masuk (lolos QC) dan keluar (nota penjualan) sintetis per kategori & bulan.
11. `kas_bulanan_sample.csv` — Data pemasukan, pengeluaran, dan saldo kas bulanan sintetis (12 bulan).
