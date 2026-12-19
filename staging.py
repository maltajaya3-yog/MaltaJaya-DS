import os
os.environ["DS_API_BASE_URL"]="https://maltajaya-ops-staging-ai.vercel.app/staging"
"""Maltajaya UMKM Analytics & Data Quality Streamlit Dashboard (Capstone A26-CS197)."""

from pathlib import Path

import streamlit as st

from utils.app_access import require_owner_access
from utils.gsheets_sync import is_gsheets_configured, trigger_gsheets_sync

_SIDEBAR_LOGO = Path(__file__).resolve().parent / "logo" / "logo_sidebar.png"
LOGO_PATH = _SIDEBAR_LOGO if _SIDEBAR_LOGO.exists() else Path(__file__).resolve().parent / "logo" / "Full color.png"

st.set_page_config(
    page_title="Dasbor UMKM Maltajaya — A26-CS197",
    layout="wide",
    initial_sidebar_state="locked",
)

# Detect ?compact=true (paired with Streamlit's built-in ?embed=true) for Vite/React iframes
compact_param = str(st.query_params.get("compact", "false")).lower() in ("true", "1", "yes")
st.session_state["embed_mode"] = compact_param

# Semua halaman berisi data UMKM: wajib token Owner & Manajer dari aplikasi web.
from utils import app_access, operational_data
if app_access.api_base_url() != "https://maltajaya-ops-staging-ai.vercel.app/staging" or app_access.anonymous_allowed() or is_gsheets_configured():
    st.error("Staging terisolasi membutuhkan API staging dan autentikasi Owner tanpa Sheets.")
    st.stop()
require_owner_access()
operational_data.SOURCE_LABEL="Staging operasional (sintetis)"
import tempfile
fixtures={'payroll_rekap_clean.csv': 'periode,blok_payroll,tipe_gaji,nama_karyawan,hari_masuk,jam_lembur,jumlah_kotor,pot_bon,pot_dansos,pot_lain,pot_telat,total_terima,total_terima_bulat\n2026-12,BLOK_1,Borongan,Perajin Cetak Demo,0,0,40000,0,0,0,0,40000,40000\n2026-12,BLOK_1,Borongan,Perajin Cat Demo,0,0,40000,0,0,0,0,40000,40000\n2026-12,BLOK_2,Harian,Petugas Rias Demo,5,2,472500,0,0,0,1875,470625,470625\n2026-12,BLOK_2,Harian,Petugas Plastik Demo,5,0,425000,0,0,0,0,425000,425000\n', 'review_harga_dan_ukuran.csv': 'issue_type,kategori,kode,nama_barang,detail\n', 'absensi_karyawan_clean.csv': 'periode,tanggal,nama_karyawan,masuk,lembur_jam,telat_menit,catatan\n2026-12,2026-12-07,Petugas Rias Demo,1,0,0,SINTETIS\n2026-12,2026-12-08,Petugas Rias Demo,1,0,0,SINTETIS\n2026-12,2026-12-09,Petugas Rias Demo,1,2,0,SINTETIS\n2026-12,2026-12-10,Petugas Rias Demo,1,0,10,SINTETIS\n2026-12,2026-12-11,Petugas Rias Demo,1,0,0,SINTETIS\n2026-12,2026-12-07,Petugas Plastik Demo,1,0,0,SINTETIS\n2026-12,2026-12-08,Petugas Plastik Demo,1,0,0,SINTETIS\n2026-12,2026-12-09,Petugas Plastik Demo,1,0,0,SINTETIS\n2026-12,2026-12-10,Petugas Plastik Demo,1,0,0,SINTETIS\n2026-12,2026-12-11,Petugas Plastik Demo,1,0,0,SINTETIS\n', 'master_produk_clean.csv': 'product_uid,kode,kode_source,kategori,sub_kategori,nama_barang,ukuran_cm,harga_jual\nSYN-001,P-001,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria,30,175000\nSYN-002,P-002,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria,60,450000\nSYN-003,P-003,SYNTHETIC,PATUNG,Patung rohani,Patung Hati Kudus Yesus,40,275000\nSYN-004,P-004,SYNTHETIC,PATUNG,Patung rohani,Patung Santo Yosef,40,265000\nSYN-005,P-005,SYNTHETIC,PATUNG,Patung rohani,Patung Santo Antonius,30,185000\nSYN-006,P-006,SYNTHETIC,PATUNG,Patung rohani,Patung Malaikat Pelindung,25,150000\nSYN-007,P-007,SYNTHETIC,PATUNG,Patung rohani,Patung Pieta,35,395000\nSYN-008,P-008,SYNTHETIC,PATUNG,Patung rohani,Patung Keluarga Kudus,30,325000\nSYN-009,P-009,SYNTHETIC,PATUNG,Patung rohani,Patung Bunda Maria Fatima,100,1450000\nSYN-010,P-010,SYNTHETIC,PATUNG,Patung rohani,Patung Contoh Staging,30,120000\nSYN-011,S-001,SYNTHETIC,SALIB,Salib dinding,Salib Dinding,30,120000\nSYN-012,S-002,SYNTHETIC,SALIB,Salib dinding,Salib Dinding,50,210000\nSYN-013,S-003,SYNTHETIC,SALIB,Salib altar,Salib Altar,60,520000\n', 'nota_sample_clean.csv': 'nota_id,tanggal,pelanggan,qty,nama_barang_clean,harga_satuan,subtotal,jumlah\nSYN-N01,2026-12-10,Toko Contoh Beta,3,Salib Dinding,120000,360000,360000\n', 'review_payroll_dan_nota.csv': 'source_sheet,cell_ref,issue_type,detail\n'}
@st.cache_resource
def synthetic_directory():
    root = Path(tempfile.mkdtemp(prefix="ops-staging-"))
    for name,content in fixtures.items():
        (root/name).write_text(content,encoding="utf-8")
    return root
for spec in operational_data.DATASET_SPECS.values():
    spec["local"] = synthetic_directory() / spec["local"].name
st.caption("STAGING • Data sintetis")

if not compact_param and LOGO_PATH.exists():
    st.logo(str(LOGO_PATH), size="large")

if "filter_kategori" not in st.session_state:
    st.session_state["filter_kategori"] = "Semua"
if "privacy_masking" not in st.session_state:
    st.session_state["privacy_masking"] = True
if "uploaded_datasets" not in st.session_state:
    st.session_state["uploaded_datasets"] = {}

pages = {
    "Ringkasan": [
        st.Page(
            "app_pages/ringkasan_eksekutif.py",
            title="Ringkasan eksekutif",
            default=True,
        ),
    ],
    "Analisis bisnis": [
        st.Page(
            "app_pages/analisis_piutang.py",
            title="Analisis piutang toko",
        ),
        st.Page(
            "app_pages/analisis_penjualan_stok.py",
            title="Penjualan & mutasi stok",
        ),
        st.Page(
            "app_pages/analisis_kas.py",
            title="Tren kas bulanan",
        ),
    ],
    "Katalog & Kualitas": [
        st.Page(
            "app_pages/kategori_produk.py",
            title="Grafik kategori",
        ),
        st.Page(
            "app_pages/katalog_produk.py",
            title="Eksplorasi katalog",
        ),
        st.Page(
            "app_pages/kualitas_data.py",
            title="Audit kualitas data",
        ),
    ],
    "Operasional & Sumber": [
        st.Page(
            "app_pages/payroll_absensi.py",
            title="Payroll, absensi & nota",
        ),
        st.Page(
            "app_pages/sumber_data_kamus.py",
            title="Sumber data & kamus",
        ),
    ],
}

# Menu dirender manual dengan st.page_link agar judul grup benar-benar statis tanpa collapse/dropdown.
page = st.navigation(pages, position="hidden")

if compact_param:
    st.html("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none}</style>")

with st.sidebar:
    if not compact_param:
        for section, section_pages in pages.items():
            st.caption(section)
            for item in section_pages:
                st.page_link(item, label=item.title, width="stretch")
        st.divider()
    st.subheader("Kontrol global")
    st.segmented_control(
        "Kategori sheet",
        options=["Semua", "PATUNG", "SALIB"],
        key="filter_kategori",
    )
    st.toggle(
        "Mode privasi (samarkan nama)",
        key="privacy_masking",
        help="Menyamarkan nama karyawan, toko, pelanggan, dan kota untuk kebutuhan demo atau publik.",
    )
    if not compact_param:
        if is_gsheets_configured():
            if st.button("Sinkronkan Google Sheets", width="stretch"):
                trigger_gsheets_sync()
                st.rerun()
            st.caption("Sync otomatis Google Sheets (5 mnt)")
        st.caption("Capstone A26-CS197 — UMKM Maltajaya")

if compact_param:
    st.subheader(page.title)
else:
    st.title(page.title)

page.run()
