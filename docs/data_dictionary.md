# Data Dictionary — Hasil Data Wrangling `KENAN.xlsx` (Capstone A26-CS197)

Dokumen ini menjelaskan struktur, tipe data, aturan pembersihan (*data wrangling*), dan petunjuk pemakaian dataset hasil olahan dari `KENAN.xlsx` (UMKM Maltajaya).

- **Sumber mentah (Read-Only)**: `KENAN.xlsx` (tidak pernah dimodifikasi oleh pipeline).
- **Pipeline reproduksibel**: `scripts/wrangle_kenan.py` + `scripts/kode_resolver.py` (*Hybrid Formatting-Preserving Mode — Paket B*).
- **Output Excel terproses**: `KENAN Processed.xlsx` (**16 sheet**):
  - **5 sheet asli (formatting, warna, border, *merged cells*, formula, & gambar dipertahankan)** dengan perbaikan nilai *in-place* + *highlight*/*Comment*: `PATUNG`, `SALIB`, `Sheet1`, `Sheet2`, `Sheet3`.
    - Pada `PATUNG` & `SALIB` asli: **40 kode kosong di-impute berpola dari saudara** + **13 baris (6 kelompok) duplikat varian yang polanya pasti diselesaikan langsung** (highlight hijau lembut + Comment), **122 kode kosong belum pasti di-impute `TMP-PTG-###` / `TMP-SLB-###`** (highlight kuning + Comment + usulan), sedangkan **29 baris (13 kelompok) konflik duplikat yang belum pasti tetap mempertahankan kode aslinya** (highlight merah muda + Comment).
  - **6 sheet tabel datar bersih (Excel Table resmi + border)**: `PATUNG_CLEAN`, `SALIB_CLEAN`, `MASTER_PRODUK_CLEAN`, `ABSENSI_CLEAN`, `PAYROLL_CLEAN`, `NOTA_SAMPLE_CLEAN`.
  - **4 sheet review/quarantine (Excel Table)** + **1 sheet ringkasan**: `REVIEW_MISSING_KODE`, `REVIEW_DUPLICATE_KODE`, `REVIEW_HARGA_UKURAN`, `REVIEW_PAYROLL_NOTA`, `WRANGLING_SUMMARY`.
- **Output CSV siap pakai**: `data/processed/` (`patung_clean.csv`, `salib_clean.csv`, `master_produk_clean.csv`, `master_produk_strict_valid.csv`, dll.) dan `data/review/`.

> **Catatan Privasi (Project Plan A26-CS197)**: File `KENAN.xlsx`, `KENAN Processed.xlsx`, `data/processed/`, dan `data/review/` sudah dimasukkan ke `.gitignore` agar data riil UMKM (nama karyawan, nominal gaji, data pelanggan) tidak ter-push ke repositori GitHub publik.

---

## 1. Master Produk (`PATUNG_CLEAN`, `SALIB_CLEAN`, `MASTER_PRODUK_CLEAN`)

Tersedia di sheet `PATUNG_CLEAN`, `SALIB_CLEAN`, dan `MASTER_PRODUK_CLEAN` (berformat Excel Table) pada `KENAN Processed.xlsx` serta file CSV:
- `data/processed/patung_clean.csv` (**1.743 produk**) & `data/processed/salib_clean.csv` (**1.168 produk**).
- `data/processed/master_produk_clean.csv` — **2.911 produk** (termasuk item dengan kode sementara `TMP-*` / `-DUP*` agar tim Full-Stack bisa langsung *seeding* seluruh katalog).
- `data/processed/master_produk_strict_valid.csv` — **2.707 produk** (`status_data == "VALID"`, hanya produk berkode asli unik & harga valid > 0).

| Kolom | Tipe | Nullable | Deskripsi & Aturan Pembersihan |
| :--- | :--- | :--- | :--- |
| `no` *(khusus sheet PATUNG_CLEAN & SALIB_CLEAN)* | Integer | Tidak | Nomor urut bersih `1..N` per kategori (menggantikan kolom `No` lama yang kosong/reset). |
| `product_uid` | String | Tidak | Surrogate Primary Key unik (`PRD-0001` s.d. `PRD-2911`). |
| `kode` | String | Tidak | **Kode SKU unik** (UPPERCASE, bebas spasi). Paket B: 40 item kosong ber-saudara jelas di-impute berpola (`IMPUTED_FROM_SIBLING`), 11 baris duplikat varian diselesaikan dari pola saudara (`REASSIGNED_DUPLICATE`), sisanya memakai `TMP-PTG-###` / `TMP-SLB-###` atau `-DUP1`/`-DUP2`. |
| `kode_raw` | String | Ya | Nilai kode persis dari `KENAN.xlsx` (untuk audit/traceability). |
| `kode_source` | String | Tidak | Asal kode final: `ORIGINAL`, `IMPUTED_FROM_SIBLING`, `REASSIGNED_DUPLICATE`, `TEMP_MISSING`, atau `TEMP_DUPLICATE`. |
| `kode_issue` | String | Ya | Rincian alasan resolusi/status kode (mis. `MISSING_KODE_IMPUTED_SIBLING`, `MISSING_KODE_TEMP_NO_SIBLING`, `MISSING_KODE_TEMP_COLLISION`, `DUP_VARIANT_REASSIGNED`, `DUP_PRICE_CONFLICT`). |
| `kode_usulan` | String | Ya | Saran kode berpola untuk item yang masih `TEMP_MISSING` (mis. nomor model baru `max+1` atau prefix+model saudara `?`) sebagai bahan konfirmasi UMKM. |
| `kategori` | String | Tidak | Kategori utama: `PATUNG` atau `SALIB`. |
| `sub_kategori` | String | Tidak | Sub-kategori hasil *forward-fill* dari banner Excel (termasuk perbaikan `PERLENGKAPAN NATAL` di `C1583` dan `PATUNG PIETA` di baris `907`). |
| `nama_barang` | String | Tidak | Nama barang bersih: UPPERCASE, tanpa spasi ganda/ujung, tanda baca akhir dihapus, satuan diseragamkan (`15 CM`→`15CM`, `23,5CM`→`23.5CM`, `17CN`→`17CM`, `16CMMUTIARA`→`16CM MUTIARA`), serta koreksi typo deterministik (`EVORY→IVORY`, `LORDES→LOURDES`, `PERJUAMUAN→PERJAMUAN`, `CREM/KREAM/KREM→CREAM`, `BENEDIT'S/BENEDICTS→BENEDICT'S`, `M→CM`, `PT.→PT`). |
| `nama_barang_raw` | String | Tidak | Nama barang asli dari `KENAN.xlsx`. |
| `ukuran_cm` | Float | Ya | Ukuran produk dalam sentimeter hasil ekstraksi regex `(\d+(?:[.,]\d+)?)\s*CM` dari `nama_barang`. |
| `harga_jual` | Integer | Ya | Harga jual dalam Rupiah (`Int64`). Tersisa kosong pada 1 item (`PATUNG` baris 579; `SALIB` baris 894 `BDM13S250S` sudah diisi `5.184.500` sesuai konfirmasi UMKM). |
| `status_data` | String | Tidak | Status kualitas data: `VALID`, `IMPUTED_KODE_FROM_SIBLING`, `REASSIGNED_DUPLICATE_KODE`, `MISSING_KODE_TMP`, `MISSING_KODE_AND_HARGA`, `MISSING_HARGA`, `DUPLICATE_KODE_DIFF_NAME_SAME_PRICE`, atau `DUPLICATE_KODE_CONFLICT_NAME_AND_PRICE`. |
| `spelling_fixes` | String | Ya | Daftar aturan koreksi ejaan yang diterapkan pada baris tersebut (dipisahkan `; `). |
| `source_sheet` | String | Tidak | Nama sheet sumber di `KENAN.xlsx` (`PATUNG` / `SALIB`). |
| `source_row` | Integer | Tidak | Nomor baris sumber pada `KENAN.xlsx`. |

### Cara Pakai untuk Tim Lain
- **Full-Stack (Database Seeding)**:
  - Untuk *production/strict seeding*, gunakan `master_produk_strict_valid.csv` (`kode` dijamin unik & harga valid).
  - Untuk *staging/demo lengkap*, gunakan `master_produk_clean.csv` dan tampilkan badge peringatan pada UI jika `status_data != 'VALID'`.
- **Data Science (Analisis & Streamlit)**:
  - Gunakan `kategori`, `sub_kategori`, `ukuran_cm`, dan `harga_jual` untuk analisis rentang harga & struktur katalog produk.

---

## 2. Absensi Karyawan (`ABSENSI_CLEAN` / `data/processed/absensi_karyawan_clean.csv`)

Format *tidy/long* hasil unpivot blok absensi `Sheet1` (`A:BE`, 23 karyawan harian × 14 hari = **322 baris**).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `periode` | String | Periode absensi (`10 OKT SD 23 OKT 26`). |
| `tanggal` | Date (ISO) | Tanggal absensi (`2026-10-10` s.d. `2026-10-23`). |
| `nama_karyawan` | String | Nama karyawan bersih (UPPERCASE, trimmed). |
| `masuk` | Float | Status hadir (`1.0` = masuk, `0.0` = tidak masuk; anomali `1.5` pada TOTOK tgl 11 Okt). |
| `lembur_jam` | Float | Jumlah jam lembur pada tanggal tersebut (kolom `L`). |
| `telat_menit` | Float | Nilai keterlambatan pada kolom `T` (dipakai sebagai menit dalam formula potongan `BC/60*BJ`). |
| `prima` | Float | Indikator kehadiran prima / premi kerajinan (kolom `P`). |
| `catatan` | String | Penanda khusus hari Minggu (tanggal 11 & 18 yang hanya memiliki 1 kolom pada Excel). |
| `source_row` | Integer | Nomor baris sumber di `Sheet1`. |

---

## 3. Rekap Payroll (`PAYROLL_CLEAN` / `data/processed/payroll_rekap_clean.csv`)

Hasil ekstraksi blok rekap gaji `Sheet1` (`BG:BT`) tanpa baris placeholder kosong (**72 karyawan**; total `jumlah_kotor` = **Rp184.119.696**, terverifikasi 100% cocok dengan subtotal Blok 1 `Rp28.433.101` + Blok 2 `Rp155.686.595` pada Excel).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `periode` | String | Periode penggajian (`10 OKT SD 23 OKT 26`). |
| `blok_payroll` | String | `BLOK_1` (baris 4–36) atau `BLOK_2` (baris 46–95). |
| `tipe_gaji` | String | `HARIAN_KANTORAN`, `BORONGAN_KHUSUS_BLOK1`, `BORONGAN`, atau `PRODO`. |
| `nama_karyawan` | String | Nama karyawan ternormalisasi (UPPERCASE). |
| `nama_raw` | String | Nama asli di Excel (mis. `bogo/SAHID`). |
| `tarif_harian_atau_borongan` | Float | Tarif harian (karyawan tetap) atau nominal borongan. |
| `tarif_lembur_perjam` | Float | Tarif lembur per jam (`BJ`). |
| `tarif_premi_kerajinan` | Float | Tarif premi kerajinan per hari prima (`BK`). |
| `hari_masuk` | Float | Total hari masuk (`BL`). |
| `jam_lembur` | Float | Total jam lembur (`BM`). |
| `hari_kerajinan` | Float | Total hari prima (`BN`). |
| `jumlah_kotor` | Float | Total sebelum potongan (`BO`). |
| `pot_bon` | Float | Potongan kasbon (`BP`). |
| `pot_sebrak_angsuran` | Float | Potongan sebrak/angsuran (`BQ`). |
| `pot_dansos` | Float | Potongan dana sosial (`BR`). |
| `pot_telat` | Float | Potongan keterlambatan (`BS`). |
| `total_terima` | Float | Gaji bersih (`BT`, dibulatkan 2 desimal). |
| `total_terima_bulat` | Integer | Gaji bersih dibulatkan ke Rupiah terdekat. |
| `source_row` | Integer | Nomor baris sumber di `Sheet1`. |

---

## 4. Contoh Nota Penjualan (`NOTA_SAMPLE_CLEAN` / `data/processed/nota_sample_clean.csv`)

Hasil ekstraksi 4 blok nota bertumpuk di `Sheet2` (**8 baris item**).

| Kolom | Tipe | Deskripsi |
| :--- | :--- | :--- |
| `nota_id` | String | ID nota (`NOTA-001` s.d. `NOTA-004`). |
| `tanggal` | Date (ISO) | Konversi dari Excel serial date (`44981`→`2023-02-24`, `45968`→`2025-11-07`, `46277`→`2026-09-12`). |
| `pelanggan` / `kota` | String | Nama pelanggan & kota tujuan (masking wajib sebelum publikasi). |
| `qty` | Integer | Jumlah item dibeli. |
| `kode_raw` | String | Kode produk di nota (seluruhnya `NULL` pada file mentah). |
| `nama_barang_raw` / `nama_barang_clean` | String | Nama barang asli & bersih (memperbaiki typo `KOLEKTER→KOLEKTE`). |
| `harga_satuan` | Integer | Harga satuan di nota (Rp). |
| `jumlah_excel` / `jumlah_recalc` / `selisih` | Integer | Total baris dari Excel, hasil hitung ulang `qty * harga_satuan`, dan selisihnya (`0`). |
| `catatan_issue` | String | Daftar isu terdeteksi pada item nota (missing kode, hardcoded, mismatch katalog). |

---

## 5. Tabel Review / Quarantine (Bahan Konfirmasi ke PIC / Manajer UMKM)

Tersedia di sheet berwarna merah pada `KENAN Processed.xlsx` dan folder `data/review/`:

1. **`REVIEW_MISSING_KODE` (`review_missing_kode.csv`)**: **162 item** tanpa kode asli (59 `PATUNG`, 103 `SALIB`) lengkap dengan `kode_hasil`, `kode_source`, `kode_issue`, `kode_usulan`, dan `source_row`.
2. **`REVIEW_DUPLICATE_KODE` (`review_duplicate_kode.csv`)**: **42 baris** dari **20 kelompok kode duplikat** (`CONFLICT_NAME_AND_PRICE` & `DIFF_NAME_SAME_PRICE`), menampilkan `kode_asli`, `kode_hasil`, `kode_source`, dan rekomendasi tindak lanjut.
3. **`REVIEW_HARGA_UKURAN` (`review_harga_dan_ukuran.csv`)**: **166 temuan** mencakup missing harga (1), outlier harga `53.700` (1), duplikat nama barang, dan mismatch ukuran antara kode vs nama.
4. **`REVIEW_PAYROLL_NOTA` (`review_payroll_dan_nota.csv`)**: **22 temuan** mencakup 2 error `#REF!` (`CT130`, `CD173`), 4 nilai negatif (`-220.161,11`), anomali absensi Minggu (`G17=1.5`), anomali `masuk=2.0` (`T5` YUNARTO), inkonsistensi nama (`tommy`, `FAJER`), serta typo & mismatch item nota (`Sheet2`).
5. **`dropped_exact_duplicates.csv`**: **5 baris** duplikat 100% identik di `PATUNG` yang dihapus otomatis (`MLD015MB100`, `MLD015ME100`, `MLD015MM100`, `MLD015PLB100` baris 335–338, dan `PJ011PP34` baris 906).
