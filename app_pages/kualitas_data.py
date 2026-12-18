"""Data quality audit page covering price/size anomalies, payroll/nota findings, and catalog summary."""

import altair as alt
import pandas as pd
import streamlit as st

from utils.data import get_master_produk, render_source_banner
from utils.operational_data import get_dataset
from utils.privacy import mask_dataframe

st.caption(
    "Audit kualitas data untuk anomali harga, ukuran, dan catatan operasional payroll/nota."
)

privacy_on = st.session_state.get("privacy_masking", True)
selected_kat = st.session_state.get("filter_kategori", "Semua")

df_hu, src_hu, miss_hu = get_dataset("review_harga_ukuran")
df_pn, src_pn, miss_pn = get_dataset("review_payroll_nota")
df_master, src_m, miss_m = get_master_produk()

render_source_banner(src_hu, miss_hu, context="Audit kualitas data")
if df_hu.empty and df_pn.empty and df_master.empty:
    st.stop()

if not df_hu.empty and "kode" in df_hu.columns:
    hu_kode = df_hu["kode"].fillna("").astype(str).str.upper()
    df_hu = df_hu[~(hu_kode.str.startswith("TMP-") | hu_kode.str.contains("-DUP", regex=False))].copy()

if selected_kat != "Semua" and not df_hu.empty and "kategori" in df_hu.columns:
    df_hu = df_hu[df_hu["kategori"] == selected_kat].copy()
if selected_kat != "Semua" and not df_master.empty:
    df_master = df_master[df_master["kategori"] == selected_kat].copy()

missing_harga_cnt = int((df_hu["issue_type"] == "MISSING_HARGA").sum()) if "issue_type" in df_hu.columns else 0
outlier_harga_cnt = int((df_hu["issue_type"] == "OUTLIER_HARGA_NON_500").sum()) if "issue_type" in df_hu.columns else 0

with st.container(horizontal=True):
    st.metric(
        "Total produk katalog",
        f"{len(df_master):,}".replace(",", "."),
        delta="Semua kategori" if selected_kat == "Semua" else selected_kat,
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Isu harga (kosong / outlier)",
        f"{missing_harga_cnt} / {outlier_harga_cnt}",
        delta="Perlu verifikasi harga",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Total temuan harga & ukuran",
        len(df_hu),
        delta="Dari katalog aktif",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Temuan payroll & nota",
        len(df_pn),
        delta="Catatan operasional",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

tab_hu, tab_pn, tab_sum = st.tabs(
    [
        "Harga & ukuran",
        "Payroll & nota",
        "Ringkasan katalog",
    ],
    on_change="rerun",
)


@st.fragment
def _render_hu_tab(df_in: pd.DataFrame) -> None:
    with st.container(border=True):
        st.subheader("Distribusi temuan harga, nama, dan ukuran")
        if not df_in.empty and "issue_type" in df_in.columns:
            agg_hu = df_in["issue_type"].value_counts().reset_index()
            agg_hu.columns = ["issue_type", "jumlah"]
            chart_hu = (
                alt.Chart(agg_hu)
                .mark_bar(cornerRadiusEnd=3, color="#c0703a")
                .encode(
                    y=alt.Y("issue_type:N", sort="-x", title=None, axis=alt.Axis(labelLimit=240)),
                    x=alt.X("jumlah:Q", title="Jumlah temuan"),
                    tooltip=[
                        alt.Tooltip("issue_type:N", title="Jenis temuan"),
                        alt.Tooltip("jumlah:Q", title="Jumlah"),
                    ],
                )
                .properties(height=max(160, len(agg_hu) * 32))
            )
            st.altair_chart(chart_hu, alt="Grafik jumlah temuan berdasarkan jenis isu harga dan ukuran")

            issue_pick = st.multiselect(
                "Filter jenis temuan",
                options=sorted(df_in["issue_type"].dropna().unique().tolist()),
                placeholder="Semua jenis temuan",
            )
            view_hu = df_in[df_in["issue_type"].isin(issue_pick)] if issue_pick else df_in
            st.dataframe(
                view_hu,
                hide_index=True,
                alt="Tabel detail temuan missing harga, outlier harga, duplikat nama, dan mismatch ukuran",
                column_config={
                    "issue_type": st.column_config.TextColumn("Jenis temuan"),
                    "kategori": st.column_config.TextColumn("Sheet"),
                    "kode": st.column_config.TextColumn("Kode"),
                    "kode_raw": None,
                    "nama_barang": st.column_config.TextColumn("Nama barang"),
                    "harga_jual": st.column_config.NumberColumn("Harga jual", format="Rp%,d"),
                    "detail": st.column_config.TextColumn("Detail temuan"),
                    "source_sheet": None,
                    "source_row": st.column_config.NumberColumn("Baris Excel", format="%d"),
                },
            )
        else:
            st.info("Tidak ada temuan harga atau ukuran untuk filter aktif.")


with tab_hu:
    if tab_hu.open:
        _render_hu_tab(df_hu)

with tab_pn:
    if tab_pn.open:
        with st.container(border=True):
            st.subheader("Temuan audit Sheet1 (payroll/absensi) & Sheet2 (nota)")
            masked_pn = mask_dataframe(df_pn, privacy_on, {"nama_karyawan": "Karyawan"})
            if privacy_on:
                st.caption("Mode Privasi aktif: nama karyawan pada daftar temuan disamarkan.")
            st.dataframe(
                masked_pn,
                hide_index=True,
                alt="Daftar temuan formula #REF!, nilai negatif slip gaji, anomali absensi, dan isu nota",
                column_config={
                    "source_sheet": st.column_config.TextColumn("Sheet"),
                    "cell_ref": st.column_config.TextColumn("Sel"),
                    "issue_type": st.column_config.TextColumn("Jenis temuan"),
                    "nama_karyawan": st.column_config.TextColumn("Karyawan"),
                    "nilai": st.column_config.TextColumn("Nilai"),
                    "formula": st.column_config.TextColumn("Formula"),
                    "detail": st.column_config.TextColumn("Keterangan"),
                },
            )

with tab_sum:
    if tab_sum.open:
        with st.container(border=True):
            st.subheader("Ringkasan katalog produk aktif")
            if df_master.empty:
                st.info("Data master produk belum dimuat.")
            else:
                cat_summary = (
                    df_master.groupby("kategori", as_index=False)
                    .agg(
                        jumlah_produk=("product_uid", "count"),
                        kategori_tabel=("sub_kategori", "nunique"),
                        median_harga=("harga_jual", "median"),
                    )
                )
                cat_summary["Persentase (%)"] = (
                    cat_summary["jumlah_produk"] / max(1, len(df_master)) * 100
                ).round(2)
                st.dataframe(
                    cat_summary,
                    hide_index=True,
                    alt="Ringkasan jumlah produk, kategori tabel, dan median harga per sheet",
                    column_config={
                        "kategori": st.column_config.TextColumn("Sheet"),
                        "jumlah_produk": st.column_config.NumberColumn("Jumlah produk", format="%,d"),
                        "kategori_tabel": st.column_config.NumberColumn("Kategori tabel", format="%d"),
                        "median_harga": st.column_config.NumberColumn("Median harga", format="Rp%,d"),
                        "Persentase (%)": st.column_config.ProgressColumn(
                            "Proporsi", min_value=0, max_value=100, format="%.2f%%"
                        ),
                    },
                )
