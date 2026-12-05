"""Full product catalog explorer with size vs price chart and table."""

import altair as alt
import streamlit as st

from utils.data import get_master_produk, render_source_banner

if not st.session_state.get("embed_mode", False):
    st.caption(
        "Telusuri seluruh produk berdasarkan kategori tabel, status kode, ukuran, dan harga jual."
    )

df_all, source_label, is_synthetic = get_master_produk()
render_source_banner(source_label, is_synthetic, context="Katalog produk")

selected_kat = st.session_state.get("filter_kategori", "Semua")
df = df_all if selected_kat == "Semua" else df_all[df_all["kategori"] == selected_kat]

f1, f2, f3 = st.columns([2, 2, 2])
with f1:
    sub_selected = st.multiselect(
        "Kategori tabel",
        options=sorted(df["sub_kategori"].unique().tolist()),
        placeholder="Semua kategori tabel",
    )
with f2:
    status_selected = st.pills(
        "Status kode",
        options=[
            "Terverifikasi",
            "Override manual",
            "Kode sementara (TMP)",
            "Duplikat (-DUP)",
        ],
        selection_mode="multi",
    )
with f3:
    query = st.text_input(
        "Cari kode atau nama barang",
        type="search",
        placeholder="Contoh: MTT, FATIMA, JATI 30CM...",
    )

filtered = df.copy()
if sub_selected:
    filtered = filtered[filtered["sub_kategori"].isin(sub_selected)]
if status_selected:
    filtered = filtered[filtered["status_kode"].isin(status_selected)]
if query.strip():
    q = query.strip().upper()
    filtered = filtered[
        filtered["kode"].astype(str).str.upper().str.contains(q, regex=False)
        | filtered["nama_barang"].astype(str).str.upper().str.contains(q, regex=False)
    ]

with st.container(border=True):
    chart_top_l, chart_top_r = st.columns([3, 1], vertical_alignment="center")
    with chart_top_l:
        st.subheader("Hubungan ukuran (cm) dan harga jual")
    with chart_top_r:
        use_log = st.toggle("Skala harga logaritmik", value=True)

    scatter_df = filtered.dropna(subset=["ukuran_cm", "harga_jual"])
    scatter_df = scatter_df[scatter_df["harga_jual"] > 0]
    if scatter_df.empty:
        st.info("Tidak ada produk dengan ukuran dan harga valid untuk ditampilkan.")
    else:
        y_scale = alt.Scale(type="log") if use_log else alt.Scale(type="linear")
        scatter = (
            alt.Chart(scatter_df)
            .mark_circle(size=55, opacity=0.7)
            .encode(
                x=alt.X("ukuran_cm:Q", title="Ukuran (cm)"),
                y=alt.Y("harga_jual:Q", title="Harga jual (Rp)", scale=y_scale),
                color=alt.Color(
                    "status_kode:N",
                    title="Status kode",
                    scale=alt.Scale(
                        domain=[
                            "Terverifikasi",
                            "Override manual",
                            "Kode sementara (TMP)",
                            "Duplikat (-DUP)",
                        ],
                        range=["#0078D4", "#107C10", "#D83B01", "#FFB900"],
                    ),
                    legend=alt.Legend(orient="top"),
                ),
                tooltip=[
                    alt.Tooltip("kode:N", title="Kode"),
                    alt.Tooltip("nama_barang:N", title="Nama barang"),
                    alt.Tooltip("sub_kategori:N", title="Kategori tabel"),
                    alt.Tooltip("ukuran_cm:Q", title="Ukuran (cm)"),
                    alt.Tooltip("harga_jual:Q", title="Harga jual", format=",.0f"),
                    alt.Tooltip("status_kode:N", title="Status"),
                ],
            )
            .properties(height=360)
        )
        st.altair_chart(
            scatter,
            alt="Scatter plot ukuran dalam cm dibanding harga jual produk",
        )

with st.container(border=True):
    st.subheader(f"Daftar produk ({len(filtered):,} item)".replace(",", "."))
    cols = [
        "product_uid",
        "kode",
        "status_kode",
        "kategori",
        "sub_kategori",
        "nama_barang",
        "ukuran_cm",
        "harga_jual",
    ]
    st.dataframe(
        filtered[cols],
        hide_index=True,
        alt="Daftar produk katalog sesuai filter aktif",
        column_config={
            "product_uid": st.column_config.TextColumn("UID", width="small"),
            "kode": st.column_config.TextColumn("Kode SKU"),
            "status_kode": st.column_config.TextColumn("Status"),
            "kategori": st.column_config.TextColumn("Sheet", width="small"),
            "sub_kategori": st.column_config.TextColumn("Kategori tabel"),
            "nama_barang": st.column_config.TextColumn("Nama barang", width="large"),
            "ukuran_cm": st.column_config.NumberColumn("Cm", format="%.1f"),
            "harga_jual": st.column_config.NumberColumn("Harga jual", format="Rp%,d"),
        },
    )
