"""Data source management, Excel/CSV uploader, and Data Dictionary viewer."""

import pandas as pd
import streamlit as st

from utils.app_access import (
    API_DATASETS,
    SOURCE_LABEL as APP_SOURCE_LABEL,
    anonymous_allowed,
    api_base_url,
    load_from_app,
)
from utils.data import get_master_produk
from utils.gsheets_sync import (
    get_gsheets_config,
    get_live_gsheets_datasets,
    is_gsheets_configured,
    trigger_gsheets_sync,
)
from utils.operational_data import (
    DATASET_SPECS,
    get_dataset,
    load_data_dictionary_markdown,
    parse_uploaded_csv,
    parse_uploaded_workbook,
)

st.caption(
    "Unggah `KENAN Processed.xlsx` atau file CSV terpisah untuk sesi privat, "
    "atau pelajari kamus data hasil wrangling."
)

if "uploaded_datasets" not in st.session_state:
    st.session_state["uploaded_datasets"] = {}

tab_upload, tab_status, tab_dict = st.tabs(
    ["Unggah data sesi", "Status sumber data", "Data dictionary"],
    on_change="rerun",
)

with tab_upload:
    if tab_upload.open:
        col_xlsx, col_csv = st.columns(2)

        with col_xlsx:
            with st.container(border=True):
                st.subheader("Unggah workbook Excel terproses")
                st.caption(
                    "Mendukung `KENAN Processed.xlsx` (sheet `MASTER_PRODUK_CLEAN`, "
                    "`ABSENSI_CLEAN`, `PAYROLL_CLEAN`, `NOTA_SAMPLE_CLEAN`, `REVIEW_HARGA_UKURAN`, "
                    "`REVIEW_PAYROLL_NOTA`, serta opsional `PIUTANG_CLEAN`, `MUTASI_STOK_CLEAN`, `KAS_BULANAN_CLEAN`)."
                )
                xlsx_file = st.file_uploader(
                    "Pilih file Excel (.xlsx)",
                    type=["xlsx"],
                    key="upload_xlsx_workbook",
                )
                if xlsx_file is not None:
                    if st.button(
                        "Muat workbook ke sesi aktif",
                        type="primary",
                    ):
                        with st.spinner("Memvalidasi sheet dan kolom workbook..."):
                            try:
                                loaded, warns = parse_uploaded_workbook(xlsx_file.getvalue())
                            except Exception as exc:
                                st.error(f"Gagal membaca file Excel: {exc}")
                            else:
                                if not loaded:
                                    st.error(
                                        "Tidak ada sheet terproses yang cocok di workbook ini. "
                                        "Pastikan mengunggah `KENAN Processed.xlsx`."
                                    )
                                else:
                                    st.session_state["uploaded_datasets"].update(loaded)
                                    st.success(
                                        f"Berhasil memuat {len(loaded)} sheet ke sesi aktif: "
                                        f"{', '.join(sorted(loaded.keys()))}."
                                    )
                                    for w in warns:
                                        st.warning(w)

        with col_csv:
            with st.container(border=True):
                st.subheader("Unggah CSV per modul")
                st.caption(
                    "Gunakan untuk memperbarui satu dataset tertentu, termasuk data baru "
                    "piutang toko, mutasi stok, atau kas bulanan."
                )
                target_key = st.selectbox(
                    "Target dataset",
                    options=list(DATASET_SPECS.keys()),
                    format_func=lambda k: DATASET_SPECS[k]["label"],
                )
                req_cols = sorted(DATASET_SPECS[target_key]["required_cols"])
                st.caption(f"Kolom wajib: `{', '.join(req_cols)}`")

                csv_file = st.file_uploader(
                    "Pilih file CSV",
                    type=["csv"],
                    key="upload_single_csv",
                )
                if csv_file is not None:
                    if st.button(
                        "Validasi & muat CSV",
                        type="primary",
                    ):
                        df_parsed, err = parse_uploaded_csv(csv_file.getvalue(), target_key)
                        if err:
                            st.error(err)
                        elif df_parsed is not None:
                            st.session_state["uploaded_datasets"][target_key] = df_parsed
                            st.success(
                                f"Dataset `{DATASET_SPECS[target_key]['label']}` dimuat "
                                f"({len(df_parsed):,} baris).".replace(",", ".")
                            )

        if st.session_state["uploaded_datasets"]:
            with st.container(horizontal=True):
                st.badge(
                    f"{len(st.session_state['uploaded_datasets'])} dataset unggahan aktif di sesi ini",
                    color="green",
                )
                if st.button("Hapus semua data unggahan sesi"):
                    st.session_state["uploaded_datasets"] = {}
                    st.toast("Data unggahan sesi dihapus; kembali ke sumber default.")
                    st.rerun()

with tab_status:
    if tab_status.open:
        with st.container(border=True):
            st.subheader("Koneksi Backend Aplikasi (Owner & Manajer)")
            be_url = api_base_url()
            has_token = bool(st.session_state.get("ds_token"))
            st.caption(
                "Menyuplai dataset transaksi real (`piutang`, `mutasi_stok`, `kas_bulanan`) "
                "saat dasbor dibuka dari menu Analisis data di aplikasi web Maltajaya."
            )
            if be_url:
                st.badge(f"Endpoint terpasang: {be_url}", color="green")
                if has_token:
                    st.caption("Sesi saat ini memakai token Owner & Manajer dari aplikasi web.")
                elif anonymous_allowed():
                    st.caption("Mode akses anonim lokal (`DS_ALLOW_ANONYMOUS=1`) aktif; tanpa `?token=`.")
            else:
                st.info(
                    "Endpoint backend belum diisi pada `[backend] api_url` di `.streamlit/secrets.toml` "
                    "atau Secrets Streamlit Cloud."
                )
                with st.expander("Contoh format .streamlit/secrets.toml (Backend)"):
                    st.code(
                        '[backend]\n'
                        'api_url = "https://maltajaya-neon-preview-api.vercel.app/api/v1"\n',
                        language="toml",
                    )

        with st.container(border=True):
            st.subheader("Sinkronisasi live Google Sheets")
            spreadsheet_id, _, _, _ = get_gsheets_config()
            st.caption(
                f"Spreadsheet ID acuan: `{spreadsheet_id}` — membaca tab "
                "`PATUNG`, `SALIB`, `Sheet1` (absensi & payroll), dan `Sheet2` (contoh nota)."
            )
            if is_gsheets_configured():
                live_ds, g_err = get_live_gsheets_datasets()
                col_s1, col_s2 = st.columns([3, 1], vertical_alignment="center")
                with col_s1:
                    if g_err:
                        st.error(f"Gagal sinkronisasi Google Sheets: {g_err}")
                    else:
                        st.badge(
                            f"Terhubung — {len(live_ds)} dataset sinkron otomatis setiap 5 menit",
                            color="green",
                        )
                with col_s2:
                    if st.button("Sinkronkan sekarang", width="stretch"):
                        trigger_gsheets_sync()
                        st.rerun()
            else:
                live_ds, g_err = {}, None
                st.info(
                    "Endpoint **Google Apps Script** belum dipasang di `.streamlit/secrets.toml` "
                    "(lokal) atau menu **Secrets** Streamlit Cloud. Tambahkan `webapp_url` dan `api_token` "
                    "pada blok `[gsheets]` untuk mengaktifkan sinkronisasi otomatis."
                )
                with st.expander("Contoh format .streamlit/secrets.toml (Apps Script)"):
                    st.code(
                        '[gsheets]\n'
                        'webapp_url = "https://script.google.com/macros/s/AKfycb.../exec"\n'
                        'api_token = "ganti-dengan-token-rahasia-panjang"\n',
                        language="toml",
                    )

        with st.container(border=True):
            st.subheader("Status aktif setiap dataset")
            uploaded_ds = st.session_state.get("uploaded_datasets", {})
            rows = []
            for key, spec in DATASET_SPECS.items():
                if key in uploaded_ds:
                    df_d, src, is_missing = uploaded_ds[key], "Unggahan sesi", False
                elif key in API_DATASETS and (df_app := load_from_app(key)) is not None:
                    df_d, src, is_missing = df_app, APP_SOURCE_LABEL, False
                elif key in live_ds:
                    df_d, src, is_missing = live_ds[key], "Google Sheets (live)", False
                else:
                    df_d, src, is_missing = get_master_produk() if key == "master_produk" else get_dataset(key)
                rows.append(
                    {
                        "Dataset": spec["label"],
                        "Sheet acuan": spec["sheet"],
                        "Sumber aktif": src,
                        "Status": "Belum dimuat" if is_missing else "Tersedia",
                        "Jumlah baris": len(df_d),
                    }
                )
            st.dataframe(
                pd.DataFrame(rows),
                hide_index=True,
                alt="Status sumber aktif dan jumlah baris seluruh dataset dasbor",
                column_config={
                    "Jumlah baris": st.column_config.NumberColumn("Baris", format="%,d"),
                },
            )

with tab_dict:
    if tab_dict.open:
        with st.container(border=True):
            st.subheader("Kamus data (`docs/data_dictionary.md`)")
            st.markdown(load_data_dictionary_markdown())
