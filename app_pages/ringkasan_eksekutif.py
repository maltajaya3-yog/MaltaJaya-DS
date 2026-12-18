"""Executive overview answering business questions and summarizing wrangling readiness."""

import altair as alt
import pandas as pd
import streamlit as st

from utils.data import format_rupiah, get_master_produk, render_source_banner
from utils.operational_data import get_dataset
from utils.privacy import mask_dataframe


@st.fragment
def _render_piutang_tab(df_piutang: pd.DataFrame, src: str, is_missing: bool, privacy_on: bool) -> None:
    render_source_banner(src, is_missing, context="Piutang per toko")
    if df_piutang.empty:
        return

    df_piu_view = mask_dataframe(
        df_piutang,
        privacy_on,
        {"nama_toko": "Toko", "kota": "Kota"},
    )

    f1, f2 = st.columns(2)
    with f1:
        status_opts = sorted(df_piu_view["status_piutang"].dropna().unique().tolist())
        sel_status = st.pills(
            "Status piutang",
            options=status_opts,
            selection_mode="multi",
        )
    with f2:
        risk_opts = (
            sorted(df_piu_view["kategori_risiko"].dropna().unique().tolist())
            if "kategori_risiko" in df_piu_view.columns
            else []
        )
        sel_risk = st.pills(
            "Kategori risiko AI",
            options=risk_opts,
            selection_mode="multi",
        )

    piu_filt = df_piu_view.copy()
    if sel_status:
        piu_filt = piu_filt[piu_filt["status_piutang"].isin(sel_status)]
    if sel_risk and "kategori_risiko" in piu_filt.columns:
        piu_filt = piu_filt[piu_filt["kategori_risiko"].isin(sel_risk)]

    total_sisa = float(piu_filt["sisa_piutang"].sum()) if not piu_filt.empty else 0.0
    menunggak_df = piu_filt[piu_filt["hari_lewat_tempo"] > 0]
    high_risk_cnt = (
        int((piu_filt["kategori_risiko"] == "Tinggi").sum())
        if "kategori_risiko" in piu_filt.columns
        else 0
    )

    with st.container(horizontal=True):
        st.metric("Total sisa piutang", format_rupiah(total_sisa), border=True)
        st.metric("Toko lewat jatuh tempo", len(menunggak_df), border=True)
        st.metric(
            "Nominal lewat jatuh tempo",
            format_rupiah(float(menunggak_df["sisa_piutang"].sum()) if not menunggak_df.empty else 0),
            border=True,
        )
        st.metric("Toko risiko tinggi", high_risk_cnt, border=True)

    col_p1, col_p2 = st.columns([3, 2])
    with col_p1:
        with st.container(border=True):
            st.subheader("Top 10 toko dengan sisa piutang terbesar")
            top_piu = piu_filt[piu_filt["sisa_piutang"] > 0].nlargest(10, "sisa_piutang")
            if top_piu.empty:
                st.info("Tidak ada sisa piutang untuk filter yang dipilih.")
            else:
                color_field = "kategori_risiko:N" if "kategori_risiko" in top_piu.columns else "status_piutang:N"
                chart_piu = (
                    alt.Chart(top_piu)
                    .mark_bar(cornerRadiusEnd=3)
                    .encode(
                        y=alt.Y("nama_toko:N", sort="-x", title=None, axis=alt.Axis(labelLimit=180)),
                        x=alt.X("sisa_piutang:Q", title="Sisa piutang (Rp)"),
                        color=alt.Color(
                            color_field,
                            title="Risiko / status",
                            scale=alt.Scale(
                                domain=["Tinggi", "Sedang", "Rendah"],
                                range=["#974330", "#cfa649", "#456a41"],
                            ),
                            legend=alt.Legend(orient="top"),
                        ),
                        tooltip=[
                            alt.Tooltip("nama_toko:N", title="Toko"),
                            alt.Tooltip("sisa_piutang:Q", title="Sisa piutang", format=",.0f"),
                            alt.Tooltip("hari_lewat_tempo:Q", title="Lewat tempo (hari)"),
                            alt.Tooltip("status_piutang:N", title="Status"),
                        ],
                    )
                    .properties(height=300)
                )
                st.altair_chart(
                    chart_piu,
                    alt="Grafik 10 toko dengan sisa piutang terbesar diwarnai berdasarkan kategori risiko",
                )

    with col_p2:
        with st.container(border=True):
            st.subheader("Rekomendasi tindak lanjut")
            if not menunggak_df.empty:
                worst = menunggak_df.sort_values(
                    ["hari_lewat_tempo", "sisa_piutang"], ascending=False
                ).iloc[0]
                st.markdown(
                    f"- **Prioritas penagihan utama**: `{worst['nama_toko']}` "
                    f"(sisa **{format_rupiah(worst['sisa_piutang'])}**, lewat **{int(worst['hari_lewat_tempo'])} hari**).\n"
                    f"- Terdapat **{len(menunggak_df)} toko** melewati jatuh tempo dengan total "
                    f"**{format_rupiah(float(menunggak_df['sisa_piutang'].sum()))}**.\n"
                    "- Jadwalkan konfirmasi pembayaran bertahap untuk kelompok **Risiko Tinggi** "
                    "sebelum membuka limit tempo baru."
                )
            else:
                st.markdown("- Seluruh piutang pada filter aktif berada dalam kondisi lancar.")
            if privacy_on:
                st.caption("Mode Privasi aktif: nama toko dan kota disamarkan.")

    with st.container(border=True):
        st.subheader("Daftar piutang per toko")
        st.dataframe(
            piu_filt.sort_values(["hari_lewat_tempo", "sisa_piutang"], ascending=False),
            hide_index=True,
            alt="Tabel rincian piutang per toko beserta hari keterlambatan dan skor risiko",
            column_config={
                "total_tagihan": st.column_config.NumberColumn("Tagihan", format="Rp%,d"),
                "total_bayar": st.column_config.NumberColumn("Terbayar", format="Rp%,d"),
                "sisa_piutang": st.column_config.NumberColumn("Sisa piutang", format="Rp%,d"),
                "hari_lewat_tempo": st.column_config.NumberColumn("Lewat (hari)", format="%d"),
                "skor_risiko_ai": st.column_config.ProgressColumn(
                    "Skor risiko AI", min_value=0.0, max_value=1.0, format="%.2f"
                ),
            },
        )


def _render_mutasi_tab(df_mutasi: pd.DataFrame, src: str, is_missing: bool, selected_kat: str) -> None:
    render_source_banner(src, is_missing, context="Mutasi stok & penjualan")
    if df_mutasi.empty:
        return

    mut_df = df_mutasi if selected_kat == "Semua" else df_mutasi[df_mutasi["kategori"] == selected_kat]
    if mut_df.empty:
        st.info("Tidak ada data mutasi stok untuk kategori yang dipilih.")
        return

    total_in = int(mut_df["stok_masuk_qc"].sum())
    total_out = int(mut_df["stok_keluar_nota"].sum())
    net_mut = total_in - total_out

    with st.container(horizontal=True):
        st.metric("Stok masuk (lolos QC)", f"{total_in:,}".replace(",", "."), border=True)
        st.metric("Stok keluar (nota)", f"{total_out:,}".replace(",", "."), border=True)
        st.metric("Selisih bersih stok", f"{net_mut:+,}".replace(",", "."), border=True)

    c_m1, c_m2 = st.columns(2)
    with c_m1:
        with st.container(border=True):
            st.subheader("Tren mutasi stok bulanan")
            monthly_mut = (
                mut_df.groupby("bulan", as_index=False)[["stok_masuk_qc", "stok_keluar_nota"]]
                .sum()
                .melt(id_vars="bulan", var_name="jenis", value_name="unit")
            )
            monthly_mut["jenis"] = monthly_mut["jenis"].map(
                {"stok_masuk_qc": "Masuk (Lolos QC)", "stok_keluar_nota": "Keluar (Nota)"}
            )
            chart_mut = (
                alt.Chart(monthly_mut)
                .mark_line(point=True, strokeWidth=2.5)
                .encode(
                    x=alt.X("bulan:N", title="Bulan"),
                    y=alt.Y("unit:Q", title="Jumlah unit"),
                    color=alt.Color(
                        "jenis:N",
                        title="Alur stok",
                        scale=alt.Scale(
                            domain=["Masuk (Lolos QC)", "Keluar (Nota)"],
                            range=["#456a41", "#cfa649"],
                        ),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=["bulan", "jenis", "unit"],
                )
                .properties(height=300)
            )
            st.altair_chart(chart_mut, alt="Tren bulanan stok masuk lolos QC dibandingkan stok keluar nota")

    with c_m2:
        with st.container(border=True):
            st.subheader("Kategori paling aktif bergerak")
            sub_mut = (
                mut_df.groupby(["kategori", "sub_kategori"], as_index=False)["stok_keluar_nota"]
                .sum()
                .sort_values("stok_keluar_nota", ascending=False)
            )
            chart_sub_mut = (
                alt.Chart(sub_mut)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y("sub_kategori:N", sort="-x", title=None, axis=alt.Axis(labelLimit=210)),
                    x=alt.X("stok_keluar_nota:Q", title="Total unit keluar"),
                    color=alt.Color(
                        "kategori:N",
                        title="Sheet",
                        scale=alt.Scale(domain=["PATUNG", "SALIB"], range=["#456a41", "#cfa649"]),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=["kategori", "sub_kategori", "stok_keluar_nota"],
                )
                .properties(height=300)
            )
            st.altair_chart(chart_sub_mut, alt="Ranking sub-kategori berdasarkan total unit keluar")


def _render_kas_tab(df_kas: pd.DataFrame, src: str, is_missing: bool) -> None:
    render_source_banner(src, is_missing, context="Kas bulanan")
    if df_kas.empty:
        return

    tot_masuk = float(df_kas["pemasukan"].sum())
    tot_keluar = float(df_kas["pengeluaran"].sum())
    saldo_terakhir = float(df_kas["saldo_akhir"].iloc[-1])

    with st.container(horizontal=True):
        st.metric("Total pemasukan", format_rupiah(tot_masuk), border=True)
        st.metric("Total pengeluaran", format_rupiah(tot_keluar), border=True)
        st.metric("Surplus / defisit", format_rupiah(tot_masuk - tot_keluar), border=True)
        st.metric("Saldo kas akhir", format_rupiah(saldo_terakhir), border=True)

    c_k1, c_k2 = st.columns(2)
    with c_k1:
        with st.container(border=True):
            st.subheader("Pemasukan vs pengeluaran bulanan")
            kas_long = df_kas[["bulan", "pemasukan", "pengeluaran"]].melt(
                id_vars="bulan", var_name="jenis", value_name="nominal"
            )
            kas_long["jenis"] = kas_long["jenis"].map(
                {"pemasukan": "Pemasukan", "pengeluaran": "Pengeluaran"}
            )
            chart_kas = (
                alt.Chart(kas_long)
                .mark_bar(cornerRadiusEnd=2)
                .encode(
                    x=alt.X("bulan:N", title="Bulan"),
                    y=alt.Y("nominal:Q", title="Nominal (Rp)"),
                    xOffset="jenis:N",
                    color=alt.Color(
                        "jenis:N",
                        title="Arus kas",
                        scale=alt.Scale(
                            domain=["Pemasukan", "Pengeluaran"],
                            range=["#456a41", "#974330"],
                        ),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=[
                        alt.Tooltip("bulan:N", title="Bulan"),
                        alt.Tooltip("jenis:N", title="Jenis"),
                        alt.Tooltip("nominal:Q", title="Nominal", format=",.0f"),
                    ],
                )
                .properties(height=300)
            )
            st.altair_chart(chart_kas, alt="Perbandingan pemasukan dan pengeluaran kas per bulan")

    with c_k2:
        with st.container(border=True):
            st.subheader("Tren saldo kas akhir")
            chart_saldo = (
                alt.Chart(df_kas)
                .mark_area(line={"color": "#0f2227"}, color="#E5E2DC")
                .encode(
                    x=alt.X("bulan:N", title="Bulan"),
                    y=alt.Y("saldo_akhir:Q", title="Saldo akhir (Rp)"),
                    tooltip=[
                        alt.Tooltip("bulan:N", title="Bulan"),
                        alt.Tooltip("saldo_akhir:Q", title="Saldo akhir", format=",.0f"),
                    ],
                )
                .properties(height=300)
            )
            st.altair_chart(chart_saldo, alt="Grafik area perkembangan saldo kas akhir bulanan")


if not st.session_state.get("embed_mode", False):
    st.caption(
        "Ringkasan eksekutif untuk Owner & Manajer: kesiapan katalog/payroll serta "
        "analisis piutang toko, mutasi stok, dan tren kas bulanan."
    )

privacy_on = st.session_state.get("privacy_masking", True)
selected_kat = st.session_state.get("filter_kategori", "Semua")

df_master, src_master, miss_master = get_master_produk()
df_pay, src_pay, miss_pay = get_dataset("payroll")

# Section 1: Katalog & Payroll Readiness
with st.container(border=True):
    st.subheader("Kesiapan data katalog & penggajian")
    render_source_banner(src_master, miss_master, context="Katalog & payroll")

    df_cat = df_master if selected_kat == "Semua" else df_master[df_master["kategori"] == selected_kat]
    total_sku = len(df_cat)
    sub_kat_count = int(df_cat["sub_kategori"].nunique()) if total_sku else 0
    total_kotor = float(df_pay["jumlah_kotor"].sum()) if not df_pay.empty and "jumlah_kotor" in df_pay.columns else 0.0

    with st.container(horizontal=True):
        st.metric(
            "Total katalog SKU",
            f"{total_sku:,}".replace(",", "."),
            delta="Sheet PATUNG & SALIB" if selected_kat == "Semua" else f"Sheet {selected_kat}",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
        st.metric(
            "Kategori produk",
            f"{sub_kat_count:,}".replace(",", "."),
            delta="Judul tabel aktif",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
        st.metric(
            "Karyawan tercatat",
            f"{len(df_pay):,}".replace(",", "."),
            delta="Rekap payroll aktif",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
        st.metric(
            "Total payroll kotor",
            format_rupiah(total_kotor),
            delta="Periode 2 mingguan",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )

# Section 2: Main Quest Business Analytics (Piutang, Mutasi Stok, Kas Bulanan)
st.subheader("Indikator bisnis utama (Piutang, mutasi stok, & kas)")

tab_piutang, tab_mutasi, tab_kas = st.tabs(
    ["Piutang toko berisiko", "Mutasi stok & penjualan", "Tren kas bulanan"],
    on_change="rerun",
)

with tab_piutang:
    if tab_piutang.open:
        df_piutang, src_piu, miss_piu = get_dataset("piutang")
        _render_piutang_tab(df_piutang, src_piu, miss_piu, privacy_on)

with tab_mutasi:
    if tab_mutasi.open:
        df_mutasi, src_mut, miss_mut = get_dataset("mutasi_stok")
        _render_mutasi_tab(df_mutasi, src_mut, miss_mut, selected_kat)

with tab_kas:
    if tab_kas.open:
        df_kas, src_kas, miss_kas = get_dataset("kas_bulanan")
        _render_kas_tab(df_kas, src_kas, miss_kas)
