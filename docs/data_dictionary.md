# Data Dictionary — Dasbor Analitik & Data Wrangling UMKM Maltajaya (Capstone A26-CS197)

Dokumen ini menjelaskan struktur, tipe data, aturan pembersihan (*data wrangling*), dan sumber aktif setiap dataset yang digunakan pada dasbor analitik **UMKM Maltajaya**.

- **Sumber Live Google Sheets (`[gsheets]` — Google Apps Script):** Membaca langsung 4 tab operasional utama pada workbook *KENAN Processed* (`PATUNG`, `SALIB`, `Sheet1`, dan `Sheet2`) melalui `utils/sheet_parser.py` dan `utils/gsheets_sync.py`.
- **Sumber Live Aplikasi Web (`[backend]` — Backend Express + Neon PostgreSQL):** Membaca endpoint `GET /api/v1/ds/datasets/:key` (`piutang`, `mutasi_stok`, `kas_bulanan`) menggunakan token sesi Owner & Manajer (`?token=...`) melalui `utils/app_access.py`.
- **Pipeline Lokal Reproduksibel (Opsional):** `scripts/wrangle_kenan.py` + `scripts/kode_resolver.py` menghasilkan `KENAN Processed.xlsx`, `data/processed/*.csv`, dan `data/review/*.csv` dari file mentah `KENAN.xlsx` (*read-only*).

> **Catatan Privasi (Capstone A26-CS197):** File `*.xlsx`, `data/processed/`, `data/review/`, `.env`, dan `.streamlit/secrets.toml` diblokir oleh `.gitignore` agar data riil UMKM (nama karyawan, nominal gaji, data pelanggan/toko) tidak pernah ter-push ke repositori GitHub publik. Di antarmuka dasbor, **Mode Privasi** aktif secara bawaan untuk menyamarkan nama karyawan, pelanggan, toko, dan kota menjadi alias deterministik (`Karyawan-01`, `Toko-01`, `Kota-01`).

---

## 1. Master Produk (`PATUNG` & `SALIB`)

Diekstrak langsung dari tab `PATUNG` (**1.743 produk**) dan `SALIB` (**1.168 produk**) — total **2.911 SKU bersih** setelah pembersihan baris kosong, header berulang, banner sub-kategori, serta deduplikasi 5 baris identik.

| Kolom | Tipe | Nullable | Deskripsi & Aturan Pembersihan |
| :--- | :--- | :--- | :--- |
| `product_uid` | String | Tidak | Surrogate Primary Key unik per baris katalog. |
| `kode` | String | Tidak | **Kode SKU bersih** (UPPERCASE, bebas spasi). Baris tanpa kode valid disaring pada loader dasbor. |
| `kode_source` | String | Tidak | Asal kode terverifikasi (`ORIGINAL`, `IMPUTED_FROM_SIBLING`, atau `REASSIGNED_DUPLICATE`). |
| `kategori` | String | Tidak | Kategori sheet utama: `PATUNG` atau `SALIB`. |
| `sub_kategori` | String | Tidak | Judul tabel / sub-kategori produk hasil *forward-fill* dari banner kategori di sheet `PATUNG` dan `SALIB` (termasuk deteksi dinamis `PERLENGKAPAN NATAL` dan `PATUNG PIETA`). |
| `nama_barang` | String | Tidak | Nama barang bersih: UPPERCASE, tanpa spasi ganda, tanda baca ujung dihapus, satuan diseragamkan (`15 CM`→`15CM`, `23,5CM`→`23.5CM`, `17CN`→`17CM`), serta koreksi ejaan deterministik (`EVORY→IVORY`, `LORDES→LOURDES`, `PERJUAMUAN→PERJAMUAN`, `CREM/KREAM/KREM→CREAM`, `BENEDIT'S/BENEDICTS→BENEDICT'S`). |
| `ukuran_cm` | Float | Ya | Ukuran produk dalam sentimeter hasil ekstraksi regex `(\d+(?:[.,]\d+)?)\s*CM` dari `nama_barang`. |
| `harga_jual` | Integer | Ya | Harga jual satuan dalam Rupiah. |
| `source_row` | Integer | Ya | Nomor baris sumber pada sheet `PATUNG` atau `SALIB`. |

---

## 2. Absensi Karyawan (`Sheet1` / `ABSENSI_CLEAN`)

Format *tidy/long* hasil unpivot blok absensi `Sheet1` (`A:AZ`, 23 karyawan harian × 14 hari = **322 baris**).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `periode` | String | Periode absensi 2 mingguan (mis. `10 OKT SD 23 OKT 26`). |
| `tanggal` | Date (ISO) | Tanggal absensi format `YYYY-MM-DD`. |
| `nama_karyawan` | String | Nama karyawan ternormalisasi (disamarkan menjadi `Karyawan-XX` saat Mode Privasi aktif). |
| `masuk` | Float | Status kehadiran harian (`1.0` = hadir penuh, `0.0` = tidak hadir; nilai `> 1.0` ditandai pada audit). |
| `lembur_jam` | Float | Jumlah jam lembur pada tanggal tersebut (subkolom `L`). |
| `telat_menit` | Float | Durasi keterlambatan dalam menit pada subkolom `T`. |
| `prima` | Float | Indikator kehadiran prima / premi kerajinan (subkolom `P`). |
| `catatan` | String | Catatan hari Minggu (1 kolom absensi) atau penanda anomali nilai masuk. |
| `source_row` | Integer | Nomor baris sumber di `Sheet1`. |

---

## 3. Rekap Payroll (`Sheet1` / `PAYROLL_CLEAN`)

Hasil ekstraksi blok rekap penggajian `Sheet1` (`BH:BT`) untuk karyawan harian maupun perajin borongan (**72 karyawan** pada periode Oktober; total `jumlah_kotor` terverifikasi cocok dengan subtotal Blok 1 + Blok 2).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `periode` | String | Periode penggajian 14 hari. |
| `blok_payroll` | String | `BLOK_1` (karyawan harian & borongan khusus) atau `BLOK_2` (perajin borongan & prodo). |
| `tipe_gaji` | String | `HARIAN_KANTORAN`, `BORONGAN_KHUSUS_BLOK1`, `BORONGAN`, atau `PRODO`. |
| `nama_karyawan` | String | Nama karyawan ternormalisasi (disamarkan menjadi `Karyawan-XX` saat Mode Privasi aktif). |
| `nama_raw` | String | Penulisan asli nama pada sumber (ikut disamarkan saat Mode Privasi aktif). |
| `tarif_harian_atau_borongan` | Float | Tarif harian atau nominal borongan dasar. |
| `tarif_lembur_perjam` | Float | Tarif lembur per jam. |
| `tarif_premi_kerajinan` | Float | Tarif premi kerajinan per hari prima. |
| `hari_masuk` | Float | Total hari masuk dalam periode. |
| `jam_lembur` | Float | Total jam lembur dalam periode. |
| `hari_kerajinan` | Float | Total hari prima dalam periode. |
| `jumlah_kotor` | Float | Total gaji kotor sebelum potongan. |
| `pot_bon` | Float | Potongan kasbon. |
| `pot_sebrak_angsuran` | Float | Potongan sebrak / angsuran. |
| `pot_dansos` | Float | Potongan dana sosial. |
| `pot_lain` | Float | *(Opsional — skema sistem Backend)* Gabungan potongan lain & prodo. |
| `pot_telat` | Float | Potongan keterlambatan. |
| `total_terima` | Float | Gaji bersih yang diterima. |
| `total_terima_bulat` | Integer | Gaji bersih dibulatkan ke Rupiah terdekat. |
| `source_row` | Integer | Nomor baris sumber di `Sheet1`. |

---

## 4. Contoh Nota Penjualan (`Sheet2` / `NOTA_SAMPLE_CLEAN`)

Hasil ekstraksi blok nota bertumpuk di `Sheet2` (**8 baris item** dari 4 nota contoh).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `nota_id` | String | Identitas urutan blok nota (`NOTA-001`, `NOTA-002`, dst.). |
| `tanggal` | Date (ISO) | Tanggal nota dalam format `YYYY-MM-DD`. |
| `pelanggan` / `kota` | String | Nama pelanggan & kota tujuan (disamarkan menjadi `Pelanggan-XX` dan `Kota-XX` saat Mode Privasi aktif). |
| `qty` | Integer | Jumlah unit barang pada baris nota. |
| `kode_raw` | String | Kode SKU pada nota mentah (`NULL` apabila belum diisi pada nota manual). |
| `nama_barang_clean` | String | Nama barang hasil normalisasi dan perbaikan ejaan. |
| `harga_satuan` | Integer | Harga satuan dalam Rupiah. |
| `jumlah_excel` / `jumlah_recalc` / `selisih` | Integer | Nilai total tercatat, hasil hitung ulang `qty * harga_satuan`, dan selisihnya. |
| `catatan_issue` | String | Catatan audit baris nota (kode kosong, ketidaksesuaian nama dengan katalog, dll.). |

---

## 5. Dataset Transaksi Aplikasi Web (`GET /api/v1/ds/datasets/:key`)

Disediakan langsung oleh `MaltaJaya-Backend` (Neon PostgreSQL + hasil prediksi risiko `MaltaJaya-AI`) saat dasbor diakses oleh Owner & Manajer:

1. **`piutang` (*Piutang per toko*):** `toko_id`, `nama_toko`, `kota`, `tanggal_nota`, `jatuh_tempo`, `total_tagihan`, `total_bayar`, `sisa_piutang`, `hari_lewat_tempo`, `status_piutang` (`Lunas` / `Tempo Berjalan` / `Menunggak`), `skor_risiko_ai`, dan `kategori_risiko` (`Rendah` / `Sedang` / `Tinggi`).
2. **`mutasi_stok` (*Mutasi stok & penjualan*):** `bulan` (`YYYY-MM`), `kategori`, `sub_kategori`, `stok_masuk_qc` (unit lolos QC), `stok_keluar_nota` (unit terjual pada nota terkonfirmasi), `net_mutasi`, dan `estimasi_nilai_penjualan`.
3. **`kas_bulanan` (*Kas bulanan*):** `bulan` (`YYYY-MM`), `pemasukan`, `pengeluaran`, `arus_kas_bersih`, dan `saldo_akhir` kumulatif 12 bulan terakhir.

---

## 6. Tabel Audit Kualitas Data (`Audit kualitas data`)

Digunakan untuk meninjau konsistensi katalog dan catatan operasional:
1. **`review_harga_ukuran`:** Mendeteksi `MISSING_HARGA` (harga kosong/`<= 0`), `OUTLIER_HARGA_NON_500` (harga tidak kelipatan Rp500), `DUPLICATE_NAMA_BARANG` (nama identik pada kode berbeda), dan `SIZE_MISMATCH_KODE_VS_NAMA` (angka ukuran di akhir kode berbeda dengan ukuran `CM` pada nama barang).
2. **`review_payroll_nota`:** Mendeteksi error formula (`#REF!`), selisih bernilai negatif pada blok slip gaji, anomali kehadiran harian (`masuk > 1.0` atau pengisian kolom hari libur), serta baris nota tanpa kode SKU (`Sheet1` & `Sheet2`).
