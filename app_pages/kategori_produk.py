"""Category-level product analytics grouped by Excel table titles."""

import altair as alt
import streamlit as st

from utils.data import (
    format_rupiah,
    get_master_produk,
    render_source_banner,
    summarize_by_subkategori,
)

if not st.session_state.get("embed_mode", False):
    st.caption(
        "Ringkasan katalog produk berdasarkan judul tabel (sub-kategori) "
        "pada sheet PATUNG dan SALIB."
    )

df_all, source_label, is_missing = get_master_produk()
render_source_banner(source_label, is_missing, context="Katalog PATUNG & SALIB")
if df_all.empty:
    st.stop()

selected_kat = st.session_state.get("filter_kategori", "Semua")
df = df_all if selected_kat == "Semua" else df_all[df_all["kategori"] == selected_kat]

summary = summarize_by_subkategori(df)
total_produk = len(df)
median_harga = df["harga_jual"].median() if not df.empty else None
max_harga = df["harga_jual"].max() if not df.empty else None
min_cm = df["ukuran_cm"].min() if "ukuran_cm" in df.columns else None
max_cm = df["ukuran_cm"].max() if "ukuran_cm" in df.columns else None
rentang_cm = f"{min_cm:.0f}–{max_cm:.0f} cm" if min_cm is not None and max_cm is not None else "-"

with st.container(horizontal=True):
    st.metric(
        "Total produk",
        f"{total_produk:,}".replace(",", "."),
        delta="Katalog aktif",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Kategori tabel",
        f"{df['sub_kategori'].nunique()}",
        delta="Semua kategori" if selected_kat == "Semua" else selected_kat,
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Median harga jual",
        format_rupiah(median_harga),
        delta="Harga tengah katalog",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Rentang ukuran",
        rentang_cm,
        delta=f"Max {format_rupiah(max_harga)}",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

if summary.empty:
    st.warning("Tidak ada data produk untuk filter yang dipilih.")
    st.stop()

@st.fragment
def _render_count_chart(summary_in) -> None:
    with st.container(border=True):
        header_left, header_right = st.columns([3, 2], vertical_alignment="center")
        with header_left:
            st.subheader("Jumlah produk per kategori tabel")
            st.caption(
                "Menunjukkan distribusi jumlah produk pada setiap judul tabel di sheet PATUNG dan SALIB."
            )
        with header_right:
            sort_mode = st.segmented_control(
                "Urutkan grafik",
                options=["Total produk", "Median harga"],
                default="Total produk",
                label_visibility="collapsed",
            )

        sort_col = "median_harga" if sort_mode == "Median harga" else "total_produk"
        ordered_summary = summary_in.sort_values(sort_col, ascending=False)
        order_labels = ordered_summary["sub_kategori_label"].tolist()

        color_scale = alt.Scale(
            domain=["PATUNG", "SALIB"],
            range=["#456a41", "#cfa649"],
        )

        chart_counts = (
            alt.Chart(ordered_summary)
            .mark_bar(cornerRadiusEnd=3)
            .encode(
                y=alt.Y(
                    "sub_kategori_label:N",
                    sort=order_labels,
                    title=None,
                    axis=alt.Axis(labelLimit=260),
                ),
                x=alt.X("total_produk:Q", title="Jumlah produk"),
                color=alt.Color(
                    "kategori:N",
                    title="Sheet",
                    scale=color_scale,
                    legend=alt.Legend(orient="top"),
                ),
                tooltip=[
                    alt.Tooltip("kategori:N", title="Sheet"),
                    alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                    alt.Tooltip("total_produk:Q", title="Jumlah produk", format=","),
                    alt.Tooltip("median_harga:Q", title="Median harga", format=",.0f"),
                ],
            )
            .properties(height=max(320, len(order_labels) * 26))
        )
        st.altair_chart(
            chart_counts,
            alt="Grafik batang horizontal jumlah produk per judul tabel PATUNG dan SALIB",
        )


@st.fragment
def _render_metric_comparison(summary_in) -> None:
    with st.container(border=True):
        st.subheader("Perbandingan metrik per kategori")
        metric_choice = st.segmented_control(
            "Pilih metrik kategori",
            options=["Median harga", "Rentang ukuran (cm)"],
            default="Median harga",
            label_visibility="collapsed",
        )

        if metric_choice == "Median harga":
            price_sorted = summary_in.sort_values("median_harga", ascending=False)
            chart_price = (
                alt.Chart(price_sorted)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y(
                        "sub_kategori_label:N",
                        sort="-x",
                        title=None,
                        axis=alt.Axis(labelLimit=220),
                    ),
                    x=alt.X("median_harga:Q", title="Median harga jual (Rp)"),
                    color=alt.Color(
                        "kategori:N",
                        title="Sheet",
                        scale=alt.Scale(
                            domain=["PATUNG", "SALIB"],
                            range=["#456a41", "#cfa649"],
                        ),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=[
                        alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                        alt.Tooltip("min_harga:Q", title="Harga min", format=",.0f"),
                        alt.Tooltip("median_harga:Q", title="Median", format=",.0f"),
                        alt.Tooltip("max_harga:Q", title="Harga max", format=",.0f"),
                    ],
                )
                .properties(height=max(300, len(price_sorted) * 24))
            )
            st.altair_chart(
                chart_price,
                alt="Median harga jual produk per judul tabel dalam Rupiah",
            )
        else:
            size_df = summary_in.dropna(subset=["min_cm", "max_cm"]).sort_values(
                "max_cm", ascending=False
            )
            range_rule = (
                alt.Chart(size_df)
                .mark_rule(strokeWidth=4, color="#8C9388")
                .encode(
                    y=alt.Y(
                        "sub_kategori_label:N",
                        sort=size_df["sub_kategori_label"].tolist(),
                        title=None,
                        axis=alt.Axis(labelLimit=220),
                    ),
                    x=alt.X("min_cm:Q", title="Ukuran (cm)"),
                    x2="max_cm:Q",
                    tooltip=[
                        alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                        alt.Tooltip("min_cm:Q", title="Ukuran min (cm)"),
                        alt.Tooltip("max_cm:Q", title="Ukuran max (cm)"),
                    ],
                )
            )
            min_dots = (
                alt.Chart(size_df)
                .mark_circle(size=55, color="#456a41")
                .encode(
                    y=alt.Y("sub_kategori_label:N", sort=size_df["sub_kategori_label"].tolist()),
                    x="min_cm:Q",
                )
            )
            max_dots = (
                alt.Chart(size_df)
                .mark_circle(size=55, color="#974330")
                .encode(
                    y=alt.Y("sub_kategori_label:N", sort=size_df["sub_kategori_label"].tolist()),
                    x="max_cm:Q",
                )
            )
            st.altair_chart(
                (range_rule + min_dots + max_dots).properties(
                    height=max(300, len(size_df) * 24)
                ),
                alt="Rentang ukuran minimum hingga maksimum dalam sentimeter per judul tabel",
            )


@st.fragment
def _render_price_boxplot(df_in, order_labels: list[str]) -> None:
    with st.container(border=True):
        top_r1, top_r2 = st.columns([3, 1], vertical_alignment="center")
        with top_r1:
            st.subheader("Sebaran harga per kategori")
        with top_r2:
            use_log_box = st.toggle("Skala log", value=True, key="box_log_scale")

        price_points = df_in[["sub_kategori_label", "kategori", "harga_jual"]].dropna(subset=["harga_jual"])
        price_points = price_points[price_points["harga_jual"] > 0]
        box_chart = (
            alt.Chart(price_points)
            .mark_boxplot(extent="min-max", size=14)
            .encode(
                y=alt.Y(
                    "sub_kategori_label:N",
                    sort=order_labels,
                    title=None,
                    axis=alt.Axis(labelLimit=220),
                ),
                x=alt.X(
                    "harga_jual:Q",
                    title="Harga jual (Rp, skala log)" if use_log_box else "Harga jual (Rp)",
                    scale=alt.Scale(type="log" if use_log_box else "linear"),
                ),
                color=alt.Color(
                    "kategori:N",
                    title="Sheet",
                    scale=alt.Scale(
                        domain=["PATUNG", "SALIB"],
                        range=["#456a41", "#cfa649"],
                    ),
                    legend=alt.Legend(orient="top"),
                ),
            )
            .properties(height=max(300, len(order_labels) * 24))
        )
        st.altair_chart(
            box_chart,
            alt="Boxplot sebaran harga jual produk per judul tabel",
        )


_render_count_chart(summary)

col_left, col_right = st.columns(2)
with col_left:
    _render_metric_comparison(summary)
with col_right:
    _render_price_boxplot(df, summary["sub_kategori_label"].tolist())

with st.container(border=True):
    tbl_l, tbl_r = st.columns([3, 1], vertical_alignment="center")
    with tbl_l:
        st.subheader("Tabel ringkasan per kategori")
    display_summary = summary[
        [
            "kategori",
            "sub_kategori",
            "total_produk",
            "min_harga",
            "median_harga",
            "max_harga",
        ]
    ]
    with tbl_r:
        st.download_button(
            "Unduh ringkasan CSV",
            data=display_summary.to_csv(index=False).encode("utf-8"),
            file_name="ringkasan_kategori_produk.csv",
            mime="text/csv",
        )

    st.dataframe(
        display_summary,
        hide_index=True,
        alt="Ringkasan jumlah produk dan rentang harga per judul tabel",
        column_config={
            "kategori": st.column_config.TextColumn("Sheet", width="small"),
            "sub_kategori": st.column_config.TextColumn("Judul tabel (kategori)", width="large"),
            "total_produk": st.column_config.NumberColumn("Total", format="%,d"),
            "min_harga": st.column_config.NumberColumn("Harga min", format="Rp%,d"),
            "median_harga": st.column_config.NumberColumn("Median harga", format="Rp%,d"),
            "max_harga": st.column_config.NumberColumn("Harga max", format="Rp%,d"),
        },
    )
