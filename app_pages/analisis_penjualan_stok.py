"""Pertanyaan bisnis 2: bagaimana pola penjualan dan mutasi stok per jenis patung/salib?"""

import altair as alt
import streamlit as st

from utils.data import format_rupiah, render_source_banner
from utils.operational_data import get_dataset

if not st.session_state.get("embed_mode", False):
    st.caption("Pertanyaan bisnis 2 — bagaimana pola penjualan dan mutasi stok per jenis patung/salib?")

df, src, is_missing = get_dataset("mutasi_stok")
render_source_banner(src, is_missing, context="Mutasi stok & penjualan")
if df.empty:
    st.stop()

if "net_mutasi" not in df.columns:
    df["net_mutasi"] = df["stok_masuk_qc"] - df["stok_keluar_nota"]
kat_global = st.session_state.get("filter_kategori", "Semua")
if kat_global != "Semua":
    df = df[df["kategori"] == kat_global]

bulan_opts = sorted(df["bulan"].dropna().astype(str).unique().tolist())


@st.fragment
def _render_mutasi_explorer(df_in, bulan_list: list[str]) -> None:
    with st.container(horizontal=True):
        sub_opts = sorted(df_in["sub_kategori"].dropna().unique().tolist())
        sel_sub = st.multiselect("Jenis produk", sub_opts, placeholder="Semua jenis")
        if len(bulan_list) > 1:
            rng = st.select_slider("Rentang bulan", options=bulan_list, value=(bulan_list[0], bulan_list[-1]))
        else:
            rng = (bulan_list[0], bulan_list[0]) if bulan_list else ("", "")

    f = df_in[(df_in["bulan"].astype(str) >= rng[0]) & (df_in["bulan"].astype(str) <= rng[1])]
    if sel_sub:
        f = f[f["sub_kategori"].isin(sel_sub)]
    if f.empty:
        st.info("Tidak ada data untuk filter yang dipilih.")
        return

    masuk = int(f["stok_masuk_qc"].sum())
    keluar = int(f["stok_keluar_nota"].sum())
    nilai = float(f["estimasi_nilai_penjualan"].sum()) if "estimasi_nilai_penjualan" in f.columns else 0.0
    with st.container(horizontal=True):
        st.metric("Unit terjual (nota)", f"{keluar:,}".replace(",", "."), border=True)
        st.metric("Unit masuk dari QC", f"{masuk:,}".replace(",", "."), border=True)
        st.metric("Selisih stok", f"{masuk - keluar:+,}".replace(",", "."), "positif = stok bertambah", delta_color="off", delta_arrow="off", border=True)
        st.metric("Estimasi nilai penjualan", format_rupiah(nilai), border=True)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.subheader("Tren unit terjual per bulan")
            line = (
                alt.Chart(f)
                .mark_line(point=True)
                .encode(
                    x=alt.X("bulan:O", title=None),
                    y=alt.Y("sum(stok_keluar_nota):Q", title="Unit terjual"),
                    color=alt.Color("sub_kategori:N", title="Jenis", legend=alt.Legend(orient="bottom", columns=2)),
                    tooltip=["bulan:O", "sub_kategori:N", alt.Tooltip("sum(stok_keluar_nota):Q", title="Terjual")],
                )
                .properties(height=300)
            )
            st.altair_chart(line, alt="Tren unit terjual per bulan untuk tiap jenis produk")
    with c2:
        with st.container(border=True):
            st.subheader("Produksi vs penjualan per jenis")
            per = f.groupby("sub_kategori", as_index=False)[["stok_masuk_qc", "stok_keluar_nota"]].sum()
            long = per.melt("sub_kategori", var_name="arus", value_name="unit")
            long["arus"] = long["arus"].map({"stok_masuk_qc": "Masuk (lolos QC)", "stok_keluar_nota": "Keluar (nota)"})
            bars = (
                alt.Chart(long)
                .mark_bar(cornerRadiusEnd=2)
                .encode(
                    y=alt.Y("sub_kategori:N", title=None, sort="-x", axis=alt.Axis(labelLimit=220)),
                    x=alt.X("unit:Q", title="Unit"),
                    yOffset="arus:N",
                    color=alt.Color("arus:N", title=None, scale=alt.Scale(range=["#456a41", "#cfa649"]), legend=alt.Legend(orient="top")),
                    tooltip=["sub_kategori:N", "arus:N", "unit:Q"],
                )
                .properties(height=300)
            )
            st.altair_chart(bars, alt="Perbandingan unit masuk dari QC dan unit keluar lewat nota per jenis produk")

    per["selisih"] = per["stok_masuk_qc"] - per["stok_keluar_nota"]
    per = per.sort_values("stok_keluar_nota", ascending=False)
    with st.container(border=True):
        st.subheader("Temuan & rekomendasi")
        terlaris = per.iloc[0]
        kurang = per[per["selisih"] < 0].sort_values("selisih")
        lebih = per[per["selisih"] > 0].sort_values("selisih", ascending=False)
        lines = [
            f"- **{terlaris['sub_kategori']}** paling laku dengan **{int(terlaris['stok_keluar_nota'])} unit** terjual pada rentang ini.",
        ]
        if not kurang.empty:
            nama = ", ".join(kurang["sub_kategori"].head(3))
            lines.append(f"- Penjualan melebihi produksi pada: **{nama}**. Stok jenis ini terus terkuras dan berisiko kosong saat ada pesanan.")
        if not lebih.empty:
            nama = ", ".join(lebih["sub_kategori"].head(3))
            lines.append(f"- Produksi melebihi penjualan pada: **{nama}**. Stok jenis ini menumpuk di gudang.")
        st.markdown(
            "\n".join(lines)
            + "\n\n**Rekomendasi:** naikkan target produksi untuk jenis yang stoknya terkuras, terutama menjelang bulan ramai; "
            "kurangi atau tunda produksi jenis yang menumpuk dan tawarkan ke toko rekanan lebih dulu."
        )


_render_mutasi_explorer(df, bulan_opts)
