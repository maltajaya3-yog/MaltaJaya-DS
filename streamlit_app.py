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
require_owner_access()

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
