"""Pertanyaan bisnis 1: toko mana yang piutangnya besar dan sudah lewat jatuh tempo?"""

import altair as alt
import pandas as pd
import streamlit as st

from utils.data import format_rupiah, render_source_banner
from utils.operational_data import get_dataset
from utils.privacy import mask_dataframe

UMUR_ORDER = ["Belum jatuh tempo", "1–30 hari", "31–60 hari", "> 60 hari"]
UMUR_COLOR = ["#456a41", "#cfa649", "#c0703a", "#974330"]


def umur_bucket(hari: float) -> str:
    if pd.isna(hari) or hari <= 0:
        return UMUR_ORDER[0]
    if hari <= 30:
        return UMUR_ORDER[1]
    if hari <= 60:
        return UMUR_ORDER[2]
    return UMUR_ORDER[3]


if not st.session_state.get("embed_mode", False):
    st.caption("Pertanyaan bisnis 1 — toko mana yang piutangnya besar dan sudah lewat jatuh tempo?")

df_raw, src, is_missing = get_dataset("piutang")
render_source_banner(src, is_missing, context="Piutang per toko")
if df_raw.empty:
    st.stop()
df = mask_dataframe(
    df_raw, st.session_state.get("privacy_masking", True), {"nama_toko": "Toko", "kota": "Kota"}
)
df["umur_piutang"] = df["hari_lewat_tempo"].map(umur_bucket)


@st.fragment
def _render_piutang_explorer(df_in: pd.DataFrame) -> None:
    with st.container(horizontal=True):
        kota_opts = sorted(df_in["kota"].dropna().unique().tolist()) if "kota" in df_in.columns else []
        sel_kota = st.multiselect("Kota", kota_opts, placeholder="Semua kota")
        sel_umur = st.pills("Umur piutang", UMUR_ORDER, selection_mode="multi")
        min_sisa = st.number_input("Sisa piutang minimal (Rp)", min_value=0, step=1_000_000, value=0)

    f = df_in[df_in["sisa_piutang"] > 0]
    if sel_kota:
        f = f[f["kota"].isin(sel_kota)]
    if sel_umur:
        f = f[f["umur_piutang"].isin(sel_umur)]
    f = f[f["sisa_piutang"] >= min_sisa]

    total = float(f["sisa_piutang"].sum())
    lewat = f[f["hari_lewat_tempo"] > 0]
    lewat_60 = f[f["hari_lewat_tempo"] > 60]
    porsi_lewat = (float(lewat["sisa_piutang"].sum()) / total * 100) if total else 0.0

    with st.container(horizontal=True):
        st.metric("Toko dengan sisa piutang", f"{len(f)}", border=True)
        st.metric("Total sisa piutang", format_rupiah(total), border=True)
        st.metric("Sudah lewat jatuh tempo", format_rupiah(float(lewat["sisa_piutang"].sum())), f"{porsi_lewat:.0f}% dari total", delta_color="off", delta_arrow="off", border=True)
        st.metric("Lewat > 60 hari", f"{len(lewat_60)} toko", format_rupiah(float(lewat_60["sisa_piutang"].sum())), delta_color="off", delta_arrow="off", border=True)

    if f.empty:
        st.info("Tidak ada piutang untuk filter yang dipilih.")
        return

    c1, c2 = st.columns([3, 2])
    with c1:
        with st.container(border=True):
            st.subheader("Peta risiko: besar piutang vs lama terlambat")
            scatter = (
                alt.Chart(f)
                .mark_circle(opacity=0.85, stroke="white", strokeWidth=0.6)
                .encode(
                    x=alt.X("hari_lewat_tempo:Q", title="Hari lewat jatuh tempo"),
                    y=alt.Y("sisa_piutang:Q", title="Sisa piutang (Rp)", axis=alt.Axis(format="~s")),
                    size=alt.Size("total_tagihan:Q", legend=None, scale=alt.Scale(range=[40, 600])),
                    color=alt.Color("umur_piutang:N", title="Umur", scale=alt.Scale(domain=UMUR_ORDER, range=UMUR_COLOR), legend=alt.Legend(orient="top")),
                    tooltip=[
                        alt.Tooltip("nama_toko:N", title="Toko"),
                        alt.Tooltip("kota:N", title="Kota"),
                        alt.Tooltip("sisa_piutang:Q", title="Sisa", format=",.0f"),
                        alt.Tooltip("hari_lewat_tempo:Q", title="Lewat (hari)"),
                    ],
                )
                .properties(height=300)
            )
            st.altair_chart(scatter, alt="Sebaran toko berdasarkan sisa piutang dan hari lewat jatuh tempo")
    with c2:
        with st.container(border=True):
            st.subheader("Umur piutang")
            aging = (
                f.groupby("umur_piutang", as_index=False)
                .agg(sisa=("sisa_piutang", "sum"), toko=("nama_toko", "count"))
            )
            bar = (
                alt.Chart(aging)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y("umur_piutang:N", sort=UMUR_ORDER, title=None),
                    x=alt.X("sisa:Q", title="Sisa piutang (Rp)", axis=alt.Axis(format="~s")),
                    color=alt.Color("umur_piutang:N", scale=alt.Scale(domain=UMUR_ORDER, range=UMUR_COLOR), legend=None),
                    tooltip=[alt.Tooltip("umur_piutang:N", title="Umur"), alt.Tooltip("toko:Q", title="Toko"), alt.Tooltip("sisa:Q", title="Sisa", format=",.0f")],
                )
                .properties(height=300)
            )
            st.altair_chart(bar, alt="Total sisa piutang per kelompok umur")

    with st.container(border=True):
        st.subheader("Prioritas penagihan")
        st.caption("Diurutkan dari yang paling lama lewat jatuh tempo, lalu sisa piutang terbesar.")
        cols = [c for c in ["nama_toko", "kota", "jatuh_tempo", "hari_lewat_tempo", "sisa_piutang", "umur_piutang", "kategori_risiko"] if c in f.columns]
        st.dataframe(
            f.sort_values(["hari_lewat_tempo", "sisa_piutang"], ascending=False)[cols],
            hide_index=True,
            column_config={
                "nama_toko": "Toko",
                "kota": "Kota",
                "jatuh_tempo": "Jatuh tempo",
                "hari_lewat_tempo": st.column_config.NumberColumn("Lewat (hari)"),
                "sisa_piutang": st.column_config.NumberColumn("Sisa piutang", format="localized"),
                "umur_piutang": "Umur",
                "kategori_risiko": "Risiko AI",
            },
        )

    with st.container(border=True):
        st.subheader("Temuan & rekomendasi")
        top = f.sort_values("sisa_piutang", ascending=False)
        top3_share = float(top.head(3)["sisa_piutang"].sum()) / total * 100
        st.markdown(
            f"- **{porsi_lewat:.0f}%** dari sisa piutang ({format_rupiah(float(lewat['sisa_piutang'].sum()))}) sudah lewat jatuh tempo. "
            "Semakin besar porsi ini, semakin banyak modal kerja yang tertahan di toko.\n"
            f"- **3 toko terbesar** menyumbang **{top3_share:.0f}%** dari seluruh sisa piutang, jadi penagihan ke beberapa toko saja sudah berdampak besar pada kas.\n"
            f"- **{len(lewat_60)} toko** terlambat lebih dari 60 hari. Kelompok ini paling berisiko menjadi piutang macet.\n\n"
            "**Rekomendasi:** tagih dulu toko pada kelompok *> 60 hari* dan *31–60 hari* sesuai urutan tabel prioritas; "
            "tahan penjualan tempo baru untuk toko yang masih punya tunggakan > 60 hari sampai ada pembayaran; "
            "kirim pengingat ke toko *1–30 hari* sebelum terlambat semakin lama."
        )


_render_piutang_explorer(df)
