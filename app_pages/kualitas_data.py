"""Data quality audit page covering duplicate codes, price/size anomalies, and payroll/nota findings."""

import altair as alt
import pandas as pd
import streamlit as st

from utils.data import get_master_produk, render_source_banner
from utils.operational_data import get_dataset
from utils.privacy import mask_dataframe

st.caption(
    "Audit kualitas data dari tabel quarantine/review untuk konfirmasi PIC dan Manajer UMKM."
)

privacy_on = st.session_state.get("privacy_masking", True)
selected_kat = st.session_state.get("filter_kategori", "Semua")

df_dup, src_dup, miss_dup = get_dataset("review_duplicate_kode")
df_hu, src_hu, miss_hu = get_dataset("review_harga_ukuran")
df_pn, src_pn, miss_pn = get_dataset("review_payroll_nota")
df_master, src_m, miss_m = get_master_produk()

render_source_banner(src_dup, miss_dup, context="Audit kualitas data")
if df_dup.empty and df_hu.empty and df_pn.empty and df_master.empty:
    st.stop()

if selected_kat != "Semua":
    df_dup = df_dup[df_dup["kategori"] == selected_kat].copy()
    df_hu = df_hu[df_hu["kategori"] == selected_kat].copy()

temp_dup_rows = df_dup[df_dup["kode_source"] == "TEMP_DUPLICATE"] if "kode_source" in df_dup.columns else df_dup
missing_harga_cnt = int((df_hu["issue_type"] == "MISSING_HARGA").sum()) if "issue_type" in df_hu.columns else 0
outlier_harga_cnt = int((df_hu["issue_type"] == "OUTLIER_HARGA_NON_500").sum()) if "issue_type" in df_hu.columns else 0

with st.container(horizontal=True):
    st.metric(
        "Duplikat butuh konfirmasi (-DUP*)",
        len(temp_dup_rows),
        delta="Menunggu tinjauan PIC",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Kelompok kode duplikat",
        int(temp_dup_rows["kode_asli"].nunique()) if not temp_dup_rows.empty else 0,
        delta="Grup SKU terdampak",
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

tab_dup, tab_hu, tab_pn, tab_sum = st.tabs(
    [
        "Duplikat kode (-DUP*)",
        "Harga & ukuran",
        "Payroll & nota",
        "Ringkasan wrangling",
    ]
)

with tab_dup:
    with st.container(border=True):
        st.subheader("Daftar konflik duplikat kode SKU")
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            only_unresolved = st.toggle("Hanya tampilkan yang belum selesai (-DUP*)", value=True)
        with col_f2:
            ctype_opts = sorted(df_dup["conflict_type"].dropna().unique().tolist()) if "conflict_type" in df_dup.columns else []
            ctype_filter = st.multiselect(
                "Tipe konflik",
                options=ctype_opts,
                placeholder="Semua tipe konflik",
            )

        view_dup = df_dup.copy()
        if only_unresolved and "kode_source" in view_dup.columns:
            view_dup = view_dup[view_dup["kode_source"] == "TEMP_DUPLICATE"]
        if ctype_filter:
            view_dup = view_dup[view_dup["conflict_type"].isin(ctype_filter)]

        st.dataframe(
            view_dup,
            hide_index=True,
            alt="Daftar kelompok duplikat kode SKU beserta tipe konflik dan rekomendasi",
            column_config={
                "conflict_type": st.column_config.TextColumn("Tipe konflik"),
                "kode_asli": st.column_config.TextColumn("Kode asli"),
                "kode_hasil": st.column_config.TextColumn("Kode sementara"),
                "kode_source": st.column_config.TextColumn("Sumber kode"),
                "kode_issue": st.column_config.TextColumn("Status"),
                "kategori": st.column_config.TextColumn("Sheet"),
                "sub_kategori": st.column_config.TextColumn("Kategori tabel"),
                "nama_barang": st.column_config.TextColumn("Nama barang"),
                "nama_barang_raw": None,
                "harga_jual": st.column_config.NumberColumn("Harga jual", format="Rp%,d"),
                "source_sheet": None,
                "source_row": st.column_config.NumberColumn("Baris Excel", format="%d"),
                "rekomendasi": st.column_config.TextColumn("Rekomendasi"),
            },
        )

with tab_hu:
    with st.container(border=True):
        st.subheader("Distribusi temuan harga, nama, dan ukuran")
        if not df_hu.empty and "issue_type" in df_hu.columns:
            agg_hu = df_hu["issue_type"].value_counts().reset_index()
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
                options=sorted(df_hu["issue_type"].dropna().unique().tolist()),
                placeholder="Semua jenis temuan",
            )
            view_hu = df_hu[df_hu["issue_type"].isin(issue_pick)] if issue_pick else df_hu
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

with tab_pn:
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
    with st.container(border=True):
        st.subheader("Ringkasan kualitas katalog aktif")
        uploaded = st.session_state.get("uploaded_datasets", {})
        if "wrangling_summary" in uploaded:
            st.dataframe(
                uploaded["wrangling_summary"],
                hide_index=True,
                alt="Ringkasan WRANGLING_SUMMARY dari workbook yang diunggah",
            )
        else:
            status_summary = (
                df_master["status_kode"]
                .value_counts()
                .reset_index()
            )
            status_summary.columns = ["Status kode", "Jumlah produk"]
            status_summary["Persentase (%)"] = (
                status_summary["Jumlah produk"] / max(1, len(df_master)) * 100
            ).round(2)
            st.dataframe(
                status_summary,
                hide_index=True,
                alt="Ringkasan proporsi status kode pada katalog aktif",
                column_config={
                    "Jumlah produk": st.column_config.NumberColumn("Jumlah", format="%,d"),
                    "Persentase (%)": st.column_config.ProgressColumn(
                        "Proporsi", min_value=0, max_value=100, format="%.2f%%"
                    ),
                },
            )
