"""Operational HR payroll, daily attendance, and sample sales invoice dashboard with privacy masking."""

import altair as alt
import pandas as pd
import streamlit as st

from utils.data import format_rupiah, render_source_banner
from utils.operational_data import get_dataset
from utils.privacy import mask_dataframe, mask_payroll_and_absensi

if not st.session_state.get("embed_mode", False):
    st.caption(
        "Analisis rekap penggajian 2 mingguan, kehadiran harian karyawan, dan studi kasus nota penjualan."
    )

privacy_on = st.session_state.get("privacy_masking", True)

df_pay_raw, src_pay, miss_pay = get_dataset("payroll")
df_abs_raw, src_abs, miss_abs = get_dataset("absensi")
df_nota_raw, src_nota, miss_nota = get_dataset("nota")

render_source_banner(src_pay, miss_pay, context="Payroll, absensi, & nota")
if df_pay_raw.empty and df_abs_raw.empty and df_nota_raw.empty:
    st.stop()

if privacy_on:
    st.badge(
        "Mode Privasi aktif — nama karyawan, pelanggan, & kota disamarkan",
        color="green",
    )

pot_cols = [c for c in ("pot_bon", "pot_sebrak_angsuran", "pot_dansos", "pot_lain", "pot_telat") if c in df_pay_raw.columns]
total_kotor = float(df_pay_raw["jumlah_kotor"].sum()) if "jumlah_kotor" in df_pay_raw.columns else 0.0
total_pot = float(df_pay_raw[pot_cols].fillna(0).sum().sum()) if pot_cols else 0.0
total_bersih = float(df_pay_raw["total_terima"].sum()) if "total_terima" in df_pay_raw.columns else 0.0
total_lembur = float(df_abs_raw["lembur_jam"].fillna(0).sum()) if "lembur_jam" in df_abs_raw.columns else 0.0

with st.container(horizontal=True):
    st.metric(
        "Total karyawan",
        f"{len(df_pay_raw):,}".replace(",", "."),
        delta="Blok 1 & Blok 2",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Total gaji kotor",
        format_rupiah(total_kotor),
        delta="Sebelum potongan",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Total potongan",
        format_rupiah(total_pot),
        delta="Kasbon & telat",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Total gaji bersih",
        format_rupiah(total_bersih),
        delta="Siap dibayarkan",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Total jam lembur",
        f"{total_lembur:.1f} jam",
        delta="Periode berjalan",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

tab_pay, tab_abs, tab_nota = st.tabs(
    ["Rekap payroll", "Absensi harian", "Studi kasus nota"],
    on_change="rerun",
)


@st.fragment
def _render_payroll_tab(df_pay: pd.DataFrame) -> None:
    if df_pay.empty:
        render_source_banner(src_pay, miss_pay, context="Rekap payroll")
        return
    f_p1, f_p2 = st.columns(2)
    with f_p1:
        blok_opts = sorted(df_pay["blok_payroll"].dropna().unique().tolist())
        sel_blok = st.pills("Blok payroll", options=blok_opts, selection_mode="multi")
    with f_p2:
        tipe_opts = sorted(df_pay["tipe_gaji"].dropna().unique().tolist())
        sel_tipe = st.multiselect("Tipe gaji", options=tipe_opts, placeholder="Semua tipe gaji")

    pay_filt = df_pay
    if sel_blok:
        pay_filt = pay_filt[pay_filt["blok_payroll"].isin(sel_blok)]
    if sel_tipe:
        pay_filt = pay_filt[pay_filt["tipe_gaji"].isin(sel_tipe)]

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        with st.container(border=True):
            st.subheader("Beban gaji kotor per tipe gaji")
            by_tipe = (
                pay_filt.groupby(["blok_payroll", "tipe_gaji"], as_index=False)
                .agg(
                    karyawan=("nama_karyawan", "count"),
                    jumlah_kotor=("jumlah_kotor", "sum"),
                )
                .sort_values("jumlah_kotor", ascending=False)
            )
            chart_tipe = (
                alt.Chart(by_tipe)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y("tipe_gaji:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200)),
                    x=alt.X("jumlah_kotor:Q", title="Jumlah kotor (Rp)"),
                    color=alt.Color(
                        "blok_payroll:N",
                        title="Blok",
                        scale=alt.Scale(domain=["BLOK_1", "BLOK_2"], range=["#456a41", "#cfa649"]),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=[
                        alt.Tooltip("blok_payroll:N", title="Blok"),
                        alt.Tooltip("tipe_gaji:N", title="Tipe gaji"),
                        alt.Tooltip("karyawan:Q", title="Karyawan"),
                        alt.Tooltip("jumlah_kotor:Q", title="Total kotor", format=",.0f"),
                    ],
                )
                .properties(height=250)
            )
            st.altair_chart(chart_tipe, alt="Beban gaji kotor berdasarkan tipe gaji dan blok payroll")

    with col_p2:
        with st.container(border=True):
            st.subheader("Komposisi potongan gaji")
            if pot_cols:
                pot_label_map = {
                    "pot_bon": "Kasbon",
                    "pot_sebrak_angsuran": "Sebrak / Angsuran",
                    "pot_dansos": "Dana Sosial",
                    "pot_lain": "Potongan Lain",
                    "pot_telat": "Keterlambatan",
                }
                pot_df = pd.DataFrame(
                    [
                        {
                            "komponen": pot_label_map.get(col, col),
                            "nominal": float(pay_filt[col].fillna(0).sum()),
                        }
                        for col in pot_cols
                    ]
                )
                chart_pot = (
                    alt.Chart(pot_df)
                    .mark_bar(cornerRadiusEnd=3, color="#974330")
                    .encode(
                        y=alt.Y("komponen:N", sort="-x", title=None),
                        x=alt.X("nominal:Q", title="Total potongan (Rp)"),
                        tooltip=[
                            alt.Tooltip("komponen:N", title="Komponen"),
                            alt.Tooltip("nominal:Q", title="Nominal", format=",.0f"),
                        ],
                    )
                    .properties(height=250)
                )
                st.altair_chart(chart_pot, alt="Komposisi potongan gaji berdasarkan komponen")

    with st.container(border=True):
        st.subheader(f"Daftar rekap payroll ({len(pay_filt)} karyawan)")
        show_cols = [
            c
            for c in [
                "blok_payroll",
                "tipe_gaji",
                "nama_karyawan",
                "hari_masuk",
                "jam_lembur",
                "jumlah_kotor",
                "pot_bon",
                "pot_sebrak_angsuran",
                "pot_dansos",
                "pot_lain",
                "pot_telat",
                "total_terima_bulat",
            ]
            if c in pay_filt.columns
        ]
        st.dataframe(
            pay_filt[show_cols].sort_values("jumlah_kotor", ascending=False),
            hide_index=True,
            alt="Tabel rekap payroll karyawan sesuai filter",
            column_config={
                "blok_payroll": st.column_config.TextColumn("Blok payroll"),
                "tipe_gaji": st.column_config.TextColumn("Tipe gaji"),
                "nama_karyawan": st.column_config.TextColumn("Nama karyawan"),
                "hari_masuk": st.column_config.NumberColumn("Hari masuk", format="%.1f"),
                "jam_lembur": st.column_config.NumberColumn("Jam lembur", format="%.1f"),
                "jumlah_kotor": st.column_config.NumberColumn("Gaji kotor", format="Rp%,d"),
                "pot_bon": st.column_config.NumberColumn("Kasbon", format="Rp%,d"),
                "pot_sebrak_angsuran": st.column_config.NumberColumn("Sebrak", format="Rp%,d"),
                "pot_dansos": st.column_config.NumberColumn("Dansos", format="Rp%,d"),
                "pot_lain": st.column_config.NumberColumn("Pot. lain", format="Rp%,d"),
                "pot_telat": st.column_config.NumberColumn("Telat", format="Rp%,d"),
                "total_terima_bulat": st.column_config.NumberColumn("Terima bersih", format="Rp%,d"),
            },
        )


@st.fragment
def _render_absensi_tab(df_abs: pd.DataFrame) -> None:
    if df_abs.empty:
        render_source_banner(src_abs, miss_abs, context="Absensi harian")
        return
    daily = (
        df_abs.groupby("tanggal", as_index=False)
        .agg(
            total_masuk=("masuk", "sum"),
            total_lembur=("lembur_jam", "sum"),
            total_telat=("telat_menit", "sum"),
        )
        .sort_values("tanggal")
    )
    col_a1, col_a2 = st.columns(2)
    with col_a1:
        with st.container(border=True):
            st.subheader("Tren kehadiran harian")
            chart_hadir = (
                alt.Chart(daily)
                .mark_bar(cornerRadiusEnd=2, color="#456a41")
                .encode(
                    x=alt.X("tanggal:N", title="Tanggal"),
                    y=alt.Y("total_masuk:Q", title="Total hadir"),
                    tooltip=["tanggal", "total_masuk", "total_lembur"],
                )
                .properties(height=270)
            )
            st.altair_chart(chart_hadir, alt="Grafik batang total kehadiran harian karyawan")

    with col_a2:
        with st.container(border=True):
            st.subheader("Lembur (jam) & telat (menit) harian")
            abs_metric = st.segmented_control(
                "Pilih metrik absensi",
                options=["Jam lembur", "Menit telat"],
                default="Jam lembur",
                label_visibility="collapsed",
            )
            y_col = "total_lembur" if abs_metric == "Jam lembur" else "total_telat"
            bar_color = "#456a41" if abs_metric == "Jam lembur" else "#974330"
            chart_lt = (
                alt.Chart(daily)
                .mark_line(point=True, strokeWidth=2.5, color=bar_color)
                .encode(
                    x=alt.X("tanggal:N", title="Tanggal"),
                    y=alt.Y(f"{y_col}:Q", title=abs_metric),
                    tooltip=["tanggal", y_col],
                )
                .properties(height=230)
            )
            st.altair_chart(chart_lt, alt=f"Tren harian {abs_metric.lower()}")

    anomalies = df_abs[df_abs["masuk"] > 1.0]
    if not anomalies.empty:
        with st.container(border=True):
            st.subheader("Sorotan anomali absensi (`masuk > 1`)")
            st.dataframe(
                anomalies[["tanggal", "nama_karyawan", "masuk", "lembur_jam", "catatan"]],
                hide_index=True,
                alt="Baris anomali absensi dengan nilai kehadiran lebih dari 1 hari",
            )


with tab_pay:
    if tab_pay.open:
        df_pay_masked, _ = mask_payroll_and_absensi(df_pay_raw, df_abs_raw, privacy_on)
        _render_payroll_tab(df_pay_masked)

with tab_abs:
    if tab_abs.open:
        _, df_abs_masked = mask_payroll_and_absensi(df_pay_raw, df_abs_raw, privacy_on)
        _render_absensi_tab(df_abs_masked)

with tab_nota:
    if tab_nota.open:
        if df_nota_raw.empty:
            render_source_banner(src_nota, miss_nota, context="Contoh nota")
        else:
            df_nota = mask_dataframe(
                df_nota_raw,
                privacy_on,
                {"pelanggan": "Pelanggan", "kota": "Kota"},
            )
            with st.container(border=True):
                st.subheader("Studi kasus contoh nota penjualan")
                st.caption(
                    "Menunjukkan kondisi nota mentah di mana kolom kode SKU masih kosong (`kode_raw` NULL), "
                    "menegaskan urgensi integrasi katalog SKU pada fitur cetak nota A4 di aplikasi web."
                )
                st.dataframe(
                    df_nota,
                    hide_index=True,
                    alt="Tabel contoh nota penjualan hasil ekstraksi",
                    column_config={
                        "nota_id": st.column_config.TextColumn("ID nota"),
                        "tanggal": st.column_config.TextColumn("Tanggal"),
                        "pelanggan": st.column_config.TextColumn("Pelanggan"),
                        "kota": st.column_config.TextColumn("Kota"),
                        "qty": st.column_config.NumberColumn("Qty", format="%d"),
                        "kode_raw": st.column_config.TextColumn("Kode di nota"),
                        "nama_barang_raw": None,
                        "nama_barang_clean": st.column_config.TextColumn("Nama barang"),
                        "harga_satuan": st.column_config.NumberColumn("Harga satuan", format="Rp%,d"),
                        "jumlah_excel": st.column_config.NumberColumn("Jumlah Excel", format="Rp%,d"),
                        "jumlah_recalc": st.column_config.NumberColumn("Hitung ulang", format="Rp%,d"),
                        "selisih": st.column_config.NumberColumn("Selisih", format="Rp%,d"),
                        "catatan_issue": st.column_config.TextColumn("Catatan audit"),
                        "source_row": None,
                    },
                )
