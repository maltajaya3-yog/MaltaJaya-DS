"""Maltajaya UMKM Analytics & Data Quality Streamlit Dashboard (Capstone A26-CS197)."""

import streamlit as st

st.set_page_config(
    page_title="Dasbor UMKM Maltajaya — A26-CS197",
    page_icon=":material/analytics:",
    layout="wide",
    initial_sidebar_state="locked",
)

# Detect ?compact=true (paired with Streamlit's built-in ?embed=true) for Vite/React iframes
compact_param = str(st.query_params.get("compact", "false")).lower() in ("true", "1", "yes")
st.session_state["embed_mode"] = compact_param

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
            icon=":material/dashboard:",
            default=True,
        ),
    ],
    "Analisis bisnis": [
        st.Page(
            "app_pages/analisis_piutang.py",
            title="Analisis piutang toko",
            icon=":material/account_balance_wallet:",
        ),
        st.Page(
            "app_pages/analisis_penjualan_stok.py",
            title="Penjualan & mutasi stok",
            icon=":material/trending_up:",
        ),
        st.Page(
            "app_pages/analisis_kas.py",
            title="Tren kas bulanan",
            icon=":material/savings:",
        ),
    ],
    "Katalog & Kualitas": [
        st.Page(
            "app_pages/kategori_produk.py",
            title="Grafik kategori",
            icon=":material/bar_chart:",
        ),
        st.Page(
            "app_pages/katalog_produk.py",
            title="Eksplorasi katalog",
            icon=":material/inventory_2:",
        ),
        st.Page(
            "app_pages/kualitas_data.py",
            title="Audit kualitas data",
            icon=":material/fact_check:",
        ),
    ],
    "Operasional & Sumber": [
        st.Page(
            "app_pages/payroll_absensi.py",
            title="Payroll, absensi & nota",
            icon=":material/payments:",
        ),
        st.Page(
            "app_pages/sumber_data_kamus.py",
            title="Sumber data & kamus",
            icon=":material/upload_file:",
        ),
    ],
}

# Saat disematkan di aplikasi web, menu halaman diganti tab di aplikasi, jadi sidebar disembunyikan.
page = st.navigation(
    pages,
    position="hidden" if compact_param else "sidebar",
    expanded=True,
)

if compact_param:
    st.html("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl']{display:none}</style>")

with st.sidebar:
    st.markdown("**UMKM Maltajaya**")
    st.caption("Analitik Kerajinan")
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
        st.caption("Capstone A26-CS197 — UMKM Maltajaya")

if compact_param:
    st.subheader(page.title)
else:
    st.title(page.title, icon=page.icon)

page.run()
