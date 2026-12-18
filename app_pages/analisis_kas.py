"""Pertanyaan bisnis 3: bagaimana tren kas bulanan (pemasukan, pengeluaran, saldo)?"""

import altair as alt
import streamlit as st

from utils.data import format_rupiah, render_source_banner
from utils.operational_data import get_dataset

if not st.session_state.get("embed_mode", False):
    st.caption("Pertanyaan bisnis 3 — bagaimana tren kas bulanan: pemasukan, pengeluaran, dan saldo?")

df, src, is_missing = get_dataset("kas_bulanan")
render_source_banner(src, is_missing, context="Kas bulanan")
if df.empty:
    st.stop()

df = df.sort_values("bulan").copy()
df["bulan"] = df["bulan"].astype(str)
if "arus_kas_bersih" not in df.columns:
    df["arus_kas_bersih"] = df["pemasukan"] - df["pengeluaran"]


@st.fragment
def _render_kas_explorer(df_in) -> None:
    bulan_opts = df_in["bulan"].tolist()
    view_df = df_in
    if len(bulan_opts) > 1:
        rng = st.select_slider("Rentang bulan", options=bulan_opts, value=(bulan_opts[0], bulan_opts[-1]))
        view_df = df_in[(df_in["bulan"] >= rng[0]) & (df_in["bulan"] <= rng[1])]

    if view_df.empty:
        st.info("Tidak ada data kas untuk rentang bulan yang dipilih.")
        return

    total_in = float(view_df["pemasukan"].sum())
    total_out = float(view_df["pengeluaran"].sum())
    rasio = (total_out / total_in * 100) if total_in else 0.0
    defisit = view_df[view_df["arus_kas_bersih"] < 0]
    with st.container(horizontal=True):
        st.metric("Saldo akhir terakhir", format_rupiah(float(view_df["saldo_akhir"].iloc[-1])), border=True)
        st.metric("Total pemasukan", format_rupiah(total_in), border=True)
        st.metric("Total pengeluaran", format_rupiah(total_out), f"{rasio:.0f}% dari pemasukan", delta_color="off", delta_arrow="off", border=True)
        st.metric("Bulan defisit", f"{len(defisit)} bulan", border=True)

    with st.container(border=True):
        st.subheader("Pemasukan, pengeluaran, dan saldo")
        long = view_df.melt("bulan", value_vars=["pemasukan", "pengeluaran"], var_name="jenis", value_name="nominal")
        long["jenis"] = long["jenis"].str.capitalize()
        bars = (
            alt.Chart(long)
            .mark_bar(cornerRadiusEnd=2)
            .encode(
                x=alt.X("bulan:O", title=None),
                xOffset="jenis:N",
                y=alt.Y("nominal:Q", title="Rp", axis=alt.Axis(format="~s")),
                color=alt.Color("jenis:N", title=None, scale=alt.Scale(domain=["Pemasukan", "Pengeluaran"], range=["#456a41", "#974330"]), legend=alt.Legend(orient="top")),
                tooltip=["bulan:O", "jenis:N", alt.Tooltip("nominal:Q", format=",.0f")],
            )
        )
        saldo = (
            alt.Chart(view_df)
            .mark_line(point=True, color="#0f2227")
            .encode(
                x="bulan:O",
                y=alt.Y("saldo_akhir:Q", title="Saldo akhir (Rp)", axis=alt.Axis(format="~s")),
                tooltip=["bulan:O", alt.Tooltip("saldo_akhir:Q", title="Saldo", format=",.0f")],
            )
        )
        st.altair_chart(
            alt.layer(bars, saldo).resolve_scale(y="independent").properties(height=320),
            alt="Batang pemasukan dan pengeluaran per bulan dengan garis saldo akhir",
        )

    with st.container(border=True):
        st.subheader("Temuan & rekomendasi")
        best = view_df.loc[view_df["arus_kas_bersih"].idxmax()]
        worst = view_df.loc[view_df["arus_kas_bersih"].idxmin()]
        lines = [
            f"- Pengeluaran menyerap **{rasio:.0f}%** dari pemasukan pada rentang ini.",
            f"- Arus kas terbaik di **{best['bulan']}** ({format_rupiah(best['arus_kas_bersih'])}), terburuk di **{worst['bulan']}** ({format_rupiah(worst['arus_kas_bersih'])}).",
        ]
        if not defisit.empty:
            lines.append(f"- Terjadi defisit pada **{', '.join(defisit['bulan'])}**: pengeluaran lebih besar dari pemasukan.")
        st.markdown(
            "\n".join(lines)
            + "\n\n**Rekomendasi:** siapkan cadangan kas sebelum bulan yang biasanya lemah; jadwalkan pembelian bahan dan "
            "pembayaran besar setelah bulan dengan pemasukan tinggi; percepat penagihan piutang (lihat halaman *Analisis piutang*) "
            "bila saldo mulai turun beberapa bulan berturut-turut."
        )


_render_kas_explorer(df)
