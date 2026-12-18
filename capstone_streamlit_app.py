"""Capstone deployment entrypoint; original analytics pages, synthetic data only."""
import os
from pathlib import Path
from tempfile import gettempdir
import streamlit as st

CAPSTONE_API = "https://maltajaya-capstone-api.vercel.app/api/v1"
os.environ["DS_API_BASE_URL"] = CAPSTONE_API
os.environ["DS_ALLOW_ANONYMOUS"] = "0"
from utils import app_access, data, operational_data, gsheets_sync

st.set_page_config(page_title="Dasbor Maltajaya Capstone", layout="wide", initial_sidebar_state="locked")
if app_access.api_base_url() != CAPSTONE_API or app_access.anonymous_allowed() or gsheets_sync.is_gsheets_configured():
    st.error("Konfigurasi Capstone harus menggunakan API sintetis dan autentikasi Owner.")
    st.stop()
app_access.require_owner_access()

fixture_dir = Path(gettempdir()) / "maltajaya_capstone_synthetic"
fixture_dir.mkdir(parents=True, exist_ok=True)
fixtures = {
    "master_produk_clean.csv": """product_uid,kode,kode_source,kategori,sub_kategori,nama_barang,ukuran_cm,harga_jual
SYN-001,P-001,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria,30,175000
SYN-002,P-002,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria,60,450000
SYN-003,P-003,SYNTHETIC,PATUNG,Patung rohani,Patung Hati Kudus Yesus,40,275000
SYN-004,P-004,SYNTHETIC,PATUNG,Patung rohani,Patung Santo Yosef,40,265000
SYN-005,P-005,SYNTHETIC,PATUNG,Patung rohani,Patung Santo Antonius,30,185000
SYN-006,P-006,SYNTHETIC,PATUNG,Patung rohani,Patung Malaikat Pelindung,25,150000
SYN-007,P-007,SYNTHETIC,PATUNG,Patung rohani,Patung Pieta,35,395000
SYN-008,P-008,SYNTHETIC,PATUNG,Patung rohani,Patung Keluarga Kudus,30,325000
SYN-009,P-009,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria Fatima,100,1450000
SYN-010,P-010,SYNTHETIC,PATUNG,Patung rohani,Patung Contoh Capstone,30,120000
SYN-011,S-001,SYNTHETIC,SALIB,Salib dinding,Salib Dinding,30,120000
SYN-012,S-002,SYNTHETIC,SALIB,Salib dinding,Salib Dinding,50,210000
SYN-013,S-003,SYNTHETIC,SALIB,Salib altar,Salib Altar,60,520000
""",
    "payroll_rekap_clean.csv": """periode,blok_payroll,tipe_gaji,nama_karyawan,hari_masuk,jam_lembur,jumlah_kotor,pot_bon,pot_dansos,pot_lain,pot_telat,total_terima,total_terima_bulat
2026-12,BLOK_1,Borongan,Perajin Cetak Demo,0,0,40000,0,0,0,0,40000,40000
2026-12,BLOK_1,Borongan,Perajin Cat Demo,0,0,40000,0,0,0,0,40000,40000
2026-12,BLOK_2,Harian,Petugas Rias Demo,5,2,472500,0,0,0,1875,470625,470625
2026-12,BLOK_2,Harian,Petugas Plastik Demo,5,0,425000,0,0,0,0,425000,425000
""",
    "absensi_karyawan_clean.csv": """periode,tanggal,nama_karyawan,masuk,lembur_jam,telat_menit,catatan
2026-12,2026-12-07,Petugas Rias Demo,1,0,0,SINTETIS
2026-12,2026-12-08,Petugas Rias Demo,1,0,0,SINTETIS
2026-12,2026-12-09,Petugas Rias Demo,1,2,0,SINTETIS
2026-12,2026-12-10,Petugas Rias Demo,1,0,10,SINTETIS
2026-12,2026-12-11,Petugas Rias Demo,1,0,0,SINTETIS
2026-12,2026-12-07,Petugas Plastik Demo,1,0,0,SINTETIS
2026-12,2026-12-08,Petugas Plastik Demo,1,0,0,SINTETIS
2026-12,2026-12-09,Petugas Plastik Demo,1,0,0,SINTETIS
2026-12,2026-12-10,Petugas Plastik Demo,1,0,0,SINTETIS
2026-12,2026-12-11,Petugas Plastik Demo,1,0,0,SINTETIS
""",
    "nota_sample_clean.csv": """nota_id,tanggal,pelanggan,qty,nama_barang_clean,harga_satuan,subtotal,jumlah
SYN-N01,2026-12-10,Toko Contoh Beta,3,Salib Dinding,120000,360000,360000
""",
    "review_harga_dan_ukuran.csv": "issue_type,kategori,kode,nama_barang,detail\n",
    "review_payroll_dan_nota.csv": "source_sheet,cell_ref,issue_type,detail\n",
}
for filename, content in fixtures.items():
    path = fixture_dir / filename
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")

data.MASTER_PRODUK_PATH = fixture_dir / "master_produk_clean.csv"
for spec in operational_data.DATASET_SPECS.values():
    spec["local"] = fixture_dir / spec["local"].name
operational_data.SOURCE_LABEL = "Aplikasi Capstone (sintetis)"

compact = str(st.query_params.get("compact", "false")).lower() in ("true", "1", "yes")
st.session_state["embed_mode"] = compact
st.session_state["uploaded_datasets"] = {}
st.session_state.setdefault("filter_kategori", "Semua")
st.session_state.setdefault("privacy_masking", True)
st.caption("ASAH A26-CS197 • Versi Capstone dengan data sintetis.")

pages = {
    "Ringkasan": [st.Page("app_pages/ringkasan_eksekutif.py", title="Ringkasan eksekutif", default=True)],
    "Analisis bisnis": [
        st.Page("app_pages/analisis_piutang.py", title="Analisis piutang toko"),
        st.Page("app_pages/analisis_penjualan_stok.py", title="Penjualan & mutasi stok"),
        st.Page("app_pages/analisis_kas.py", title="Tren kas bulanan"),
    ],
    "Katalog & kualitas": [
        st.Page("app_pages/kategori_produk.py", title="Grafik kategori"),
        st.Page("app_pages/katalog_produk.py", title="Eksplorasi katalog"),
        st.Page("app_pages/kualitas_data.py", title="Audit kualitas data"),
    ],
    "Operasional": [st.Page("app_pages/payroll_absensi.py", title="Payroll, absensi & nota")],
}
page = st.navigation(pages, position="hidden" if compact else "sidebar")
if compact:
    st.html("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none}</style>")
with st.sidebar:
    st.segmented_control("Kategori sheet", options=["Semua", "PATUNG", "SALIB"], key="filter_kategori")
    st.toggle("Mode privasi", key="privacy_masking")
st.title(page.title)
page.run()
