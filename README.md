# Dasbor Analisis Data & Data Wrangling — UMKM Maltajaya (A26-CS197)

Repositori **Data Science** untuk proyek Capstone **A26-CS197** (*Sistem Manajemen Operasional dan Administrasi Internal Terpadu pada UMKM Kerajinan Maltajaya*).

---

## Tentang Proyek

UMKM kerajinan patung dan salib **Maltajaya** (Bantul) sebelumnya mencatat katalog produk, stok, nota penjualan, piutang sekitar 200 toko, absensi, payroll, dan kas secara terpisah di banyak file Excel dan nota manual. Modul Data Science dalam repositori ini bertugas untuk:

1. **Membersihkan & menstandarkan data Excel operasional (`KENAN.xlsx`)** melalui pipeline data wrangling yang reproduksibel dan terdokumentasi ([data_dictionary.md](docs/data_dictionary.md)).
2. **Menyediakan dasbor analitik interaktif (Streamlit)** bagi **Owner, Manajer, dan PIC UMKM** untuk memantau katalog produk (`PATUNG` & `SALIB`), audit kualitas data/kode SKU (`TMP-*` & `-DUP*`), rekap payroll & absensi, serta indikator piutang toko, mutasi stok, dan tren kas bulanan.
3. **Mendukung integrasi ke aplikasi web tim Full-Stack** (Vite + React + Express + PostgreSQL) lewat mode semat (*embed*) di Streamlit Community Cloud.

---

## Tech Stack

- **Bahasa & Runtime:** Python 3.10+
- **Dasbor & Visualisasi:** Streamlit (`>=1.65.0`), Altair (`>=5.0.0`)
- **Pengolahan Data & Excel:** Pandas (`>=2.0.0`), OpenPyXL (`>=3.1.0`)
- **Pengujian:** Python `unittest` + `streamlit.testing.v1.AppTest`
- **Deployment:** Streamlit Community Cloud

---

## Fitur & Halaman Dasbor

- **Ringkasan eksekutif** (`app_pages/ringkasan_eksekutif.py`) — KPI kesiapan katalog & penggajian, analisis piutang toko berisiko, mutasi stok & penjualan, serta tren kas bulanan.
- **Analisis piutang toko** (`app_pages/analisis_piutang.py`) — Pertanyaan bisnis 1: peta risiko sisa piutang vs hari terlambat, umur piutang (belum jatuh tempo, 1–30, 31–60, > 60 hari), tabel prioritas penagihan, serta temuan dan rekomendasi.
- **Penjualan & mutasi stok** (`app_pages/analisis_penjualan_stok.py`) — Pertanyaan bisnis 2: tren unit terjual per jenis, produksi (lolos QC) vs penjualan, jenis yang stoknya terkuras atau menumpuk, serta rekomendasi produksi.
- **Tren kas bulanan** (`app_pages/analisis_kas.py`) — Pertanyaan bisnis 3: pemasukan, pengeluaran, saldo akhir, bulan defisit, serta rekomendasi pengelolaan kas.
- **Grafik kategori** (`app_pages/kategori_produk.py`) — Grafik jumlah produk, status kelengkapan kode SKU, median harga, dan rentang ukuran berdasarkan 18 judul tabel (`PATUNG` & `SALIB`).
- **Eksplorasi katalog** (`app_pages/katalog_produk.py`) — Scatter plot ukuran vs harga serta pencarian seluruh SKU.
- **Audit kualitas data** (`app_pages/kualitas_data.py`) — Audit duplikat `-DUP*`, temuan harga/ukuran, dan temuan audit payroll/nota.
- **Payroll, absensi & nota** (`app_pages/payroll_absensi.py`) — Rekap gaji 2 mingguan, tren kehadiran harian, dan studi kasus nota penjualan dengan **Mode Privasi** aktif secara default.
- **Sumber data & kamus** (`app_pages/sumber_data_kamus.py`) — Unggah `KENAN Processed.xlsx` atau CSV per modul secara privat per sesi, plus tampilan kamus data.

> **Kebijakan Privasi & Sumber Data:**
> Repositori publik **tidak menyimpan data riil UMKM** (`*.xlsx`, `data/processed/`, `data/review/`, `.env`, `.streamlit/secrets.toml` diblokir oleh `.gitignore`). Dasbor hanya menggunakan **data real** dari folder lokal `data/` (saat dijalankan di perangkat berwenang) atau file `KENAN Processed.xlsx` / CSV yang diunggah langsung per sesi melalui halaman **Sumber data & kamus**.

---

## Struktur Proyek

```text
MaltaJaya-DS/
├── .streamlit/
│   └── config.toml                 # Tema & konfigurasi tampilan Streamlit
├── app_pages/                      # Halaman dasbor multipage (st.navigation)
│   ├── ringkasan_eksekutif.py
│   ├── kategori_produk.py
│   ├── katalog_produk.py
│   ├── kualitas_data.py
│   ├── payroll_absensi.py
│   └── sumber_data_kamus.py
├── utils/                          # Adapter sumber data 3-tier & helper masking privasi
│   ├── data.py
│   ├── operational_data.py
│   └── privacy.py
├── scripts/                        # Pipeline data wrangling lokal (untuk file Excel mentah)
│   ├── wrangle_kenan.py
│   └── kode_resolver.py
├── docs/
│   └── data_dictionary.md          # Kamus data hasil wrangling
├── tests/
│   └── test_streamlit_app.py       # Pengujian otomatis AppTest (6 skenario)
├── streamlit_app.py                # Entry point aplikasi Streamlit
└── requirements.txt
```

---

## 1. Memasukkan Repo ke Perangkat Lokal (`git clone`)

Pastikan sudah terpasang **Git** dan **Python 3.10+**, serta akun GitHub Anda sudah menerima undangan **Collaborator** di `maltajaya3-yog/MaltaJaya-DS`.

1. **Clone repositori ke perangkat lokal:**
   ```powershell
   git clone https://github.com/maltajaya3-yog/MaltaJaya-DS.git
   cd MaltaJaya-DS
   ```

2. **Buat branch kerja baru sebelum mengedit kode** (agar `main` tetap bersih):
   ```powershell
   git checkout -b feat/<nama-fitur-anda>
   ```

3. **Sinkronisasi dengan `main` terbaru kapan saja:**
   ```powershell
   git checkout main
   git pull origin main
   ```

---

## 2. Instalasi & Menjalankan di Lokal

### A. Buat Virtual Environment & Install Dependensi

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(Jika aktivasi `.ps1` diblokir PowerShell, jalankan `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` sekali, atau pakai `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.)*

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### B. Jalankan Pengujian Otomatis
```powershell
python -m unittest discover -s tests -v
```
Pastikan seluruh **6 tes** lulus (`OK`).

### C. Jalankan Dasbor Streamlit
```powershell
python -m streamlit run streamlit_app.py --server.port 8501
```
Buka browser ke `http://localhost:8501`.

### D. Menjalankan Pipeline Data Wrangling & Memuat Data Riil Lokal *(Opsional)*
Bagi anggota tim yang memegang file mentah `KENAN.xlsx` secara lokal (jangan pernah di-commit):
1. Letakkan `KENAN.xlsx` di root folder proyek lalu jalankan:
   ```powershell
   python scripts/wrangle_kenan.py
   ```
   Output bersih akan dihasilkan ke `KENAN Processed.xlsx`, `data/processed/`, dan `data/review/` (seluruhnya otomatis diabaikan oleh `.gitignore`), lalu langsung terbaca otomatis oleh dasbor lokal.
2. Atau tanpa menyentuh folder `data/`, buka halaman **Sumber data & kamus** di browser lalu unggah `KENAN Processed.xlsx` / CSV langsung untuk sesi aktif.
3. Dokumentasi langkah demi langkah (gathering, assessing, cleaning, dan pengujian) ada di notebook [`notebooks/01_data_wrangling.ipynb`](notebooks/01_data_wrangling.ipynb). Notebook memanggil fungsi yang sama dengan script dan hanya menampilkan angka agregat. Untuk menjalankannya ulang:
   ```bash
   pip install jupyter
   KENAN_RAW_PATH=/path/ke/KENAN.xlsx jupyter notebook notebooks/01_data_wrangling.ipynb
   ```

### E. Menyematkan Dasbor di Aplikasi Web
Halaman **Analisis** di MaltaJaya-Frontend menyematkan dasbor ini lewat iframe dengan parameter `?embed=true&compact=true`. Pada mode ini sidebar Streamlit disembunyikan karena pilihan halaman sudah tersedia sebagai tab di aplikasi. Atur alamat dasbor di frontend lewat `VITE_DS_DASHBOARD_URL`.

---

## 3. Melihat & Deploy Dasbor Secara Cloud (Streamlit Community Cloud)

### Mengakses Dasbor Live
- **Tampilan penuh:** https://maltajaya-dashboard.streamlit.app/
- **Mode embed (untuk iframe `VITE_DS_DASHBOARD_URL` di `MaltaJaya-Frontend`):**
  `https://maltajaya-dashboard.streamlit.app/?embed=true&compact=true`

> Di lingkungan cloud publik, karena data operasional tidak disimpan di GitHub, halaman akan meminta pengguna berwenang mengunggah `KENAN Processed.xlsx` / CSV di menu **Sumber data & kamus** (atau membaca dari DB/API backend setelah disambungkan), dengan **Mode Privasi** aktif secara default.

### Cara Deploy / Update dari Repo GitHub
1. Buka [Streamlit Community Cloud](https://share.streamlit.io) dan login dengan akun GitHub **`maltajaya3-yog`** (atau akun dengan akses repo).
2. Klik **Create app** dan isi:
   - **Repository:** `maltajaya3-yog/MaltaJaya-DS`
   - **Branch:** `main`
   - **Main file path:** `streamlit_app.py`
3. Untuk sinkronisasi otomatis dari Google Sheets (`PATUNG`, `SALIB`, `Sheet1`, `Sheet2`), isi **Secrets** dengan blok `[gsheets]` (`webapp_url` + `api_token` dari Google Apps Script), atau biarkan kosong bila hanya memakai unggahan sesi manual, lalu klik **Deploy**.

---

### Sumber Data dari Database Aplikasi (Piutang, Mutasi Stok, Kas)
Halaman **Analisis piutang toko**, **Penjualan & mutasi stok**, **Tren kas bulanan**, dan bagian terkait di **Ringkasan eksekutif** membaca data langsung dari database PostgreSQL (Neon) milik aplikasi web, sehingga dasbor online selalu menampilkan transaksi terbaru tanpa menyimpan file data di repositori publik. Urutan sumber: unggahan sesi → database aplikasi → file lokal `data/processed/`.

- Koneksi memakai akun database **hanya-baca**; setiap query juga dijalankan dalam transaksi *read-only*.
- Nama toko tidak pernah dibaca dari database. Dasbor publik hanya menampilkan **kode pelanggan** dan kota.
- Data di-cache 5 menit; transaksi baru di aplikasi muncul paling lambat 5 menit kemudian.

**1. Buat akun hanya-baca di Neon** (Neon Console → SQL Editor, pilih database aplikasi). Ganti `PASSWORD_KUAT`:
```sql
CREATE ROLE dashboard_reader WITH LOGIN PASSWORD 'PASSWORD_KUAT';
GRANT CONNECT ON DATABASE neondb TO dashboard_reader;
GRANT USAGE ON SCHEMA public TO dashboard_reader;
GRANT SELECT ON customers, products, sales_invoices, invoice_items, receivable_entries,
               stock_movements, cash_transactions, ai_risk_predictions,
               v_customer_receivable_balances, v_monthly_cash_summary TO dashboard_reader;
ALTER ROLE dashboard_reader SET default_transaction_read_only = on;
```
Akun ini sengaja tidak diberi akses ke tabel `users`, `employees`, payroll, maupun absensi.

**2. Isi Secrets di Streamlit Community Cloud** (App → Settings → Secrets), memakai connection string Neon dengan user `dashboard_reader`:
```toml
[database]
url = "postgresql://dashboard_reader:PASSWORD_KUAT@HOST-NEON/neondb?sslmode=require"
```
Untuk menjalankan di lokal, isi variabel lingkungan `DS_DATABASE_URL` atau file `.streamlit/secrets.toml` (sudah diabaikan `.gitignore`).

---

## Aturan Privasi & Tim Capstone A26-CS197

- **Aturan Git:** Jangan pernah memaksa commit (`git add -f`) untuk file `.xlsx`, `data/processed/`, `data/review/`, `.env`, maupun `.streamlit/secrets.toml`.
- **Tim Capstone A26-CS197:**
  - **Data Science (Data Wrangling, Analisis & Dasbor Streamlit):** Ezra Abhinaya Pasaribu, Khairunnisa
  - **Next-Gen AI Engineer:** Muhamad Robbi Firmansyah, Muhammad Naufal Rahmanu Anindito
  - **AI Full-Stack Developer:** Dwi Yoanda Febriarsa, Muhammad Arif Rizky Pratama
