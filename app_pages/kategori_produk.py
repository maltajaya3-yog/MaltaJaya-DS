"""Category-level product & TMP code analytics grouped by Excel table titles."""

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
total_tmp = int(df["is_tmp"].sum())
total_dup = int(df["is_dup"].sum())
total_valid = total_produk - total_tmp - total_dup
pct_valid = (total_valid / total_produk * 100) if total_produk else 0.0
median_harga = df["harga_jual"].median() if not df.empty else None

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
        "Kode terverifikasi",
        f"{total_valid:,}".replace(",", "."),
        delta=f"{pct_valid:.1f}% dari total",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )
    st.metric(
        "Kode sementara (TMP)",
        f"{total_tmp:,}".replace(",", "."),
        delta=f"{total_dup} duplikat (-DUP)",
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

if summary.empty:
    st.warning("Tidak ada data produk untuk filter yang dipilih.")
    st.stop()

with st.container(border=True):
    header_left, header_right = st.columns([3, 2], vertical_alignment="center")
    with header_left:
        st.subheader("Jumlah produk per kategori tabel")
        st.caption(
            "Menunjukkan proporsi kode terverifikasi, kode sementara (TMP), "
            "dan duplikat (-DUP) di setiap judul tabel."
        )
    with header_right:
        sort_mode = st.segmented_control(
            "Urutkan grafik",
            options=["Total produk", "Kode TMP terbanyak"],
            default="Total produk",
            label_visibility="collapsed",
        )

    sort_col = "kode_tmp" if sort_mode == "Kode TMP terbanyak" else "total_produk"
    order_labels = summary.sort_values(sort_col, ascending=False)[
        "sub_kategori_label"
    ].tolist()

    status_counts = (
        df.groupby(["sub_kategori_label", "sub_kategori", "kategori", "status_kode"])
        .size()
        .reset_index(name="jumlah")
    )

    color_scale = alt.Scale(
        domain=[
            "Terverifikasi",
            "Kode sementara (TMP)",
            "Duplikat (-DUP)",
        ],
        range=["#456a41", "#c0703a", "#cfa649"],
    )

    chart_counts = (
        alt.Chart(status_counts)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            y=alt.Y(
                "sub_kategori_label:N",
                sort=order_labels,
                title=None,
                axis=alt.Axis(labelLimit=260),
            ),
            x=alt.X("jumlah:Q", title="Jumlah produk"),
            color=alt.Color(
                "status_kode:N",
                title="Status kode",
                scale=color_scale,
                legend=alt.Legend(orient="top"),
            ),
            tooltip=[
                alt.Tooltip("kategori:N", title="Sheet"),
                alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                alt.Tooltip("status_kode:N", title="Status kode"),
                alt.Tooltip("jumlah:Q", title="Jumlah produk", format=","),
            ],
        )
        .properties(height=max(320, len(order_labels) * 26))
    )
    st.altair_chart(
        chart_counts,
        alt="Grafik batang horizontal jumlah produk dan status kode per judul tabel PATUNG dan SALIB",
    )

col_left, col_right = st.columns(2)

with col_left:
    with st.container(border=True):
        st.subheader("Perbandingan metrik per kategori")
        metric_choice = st.segmented_control(
            "Pilih metrik kategori",
            options=["Kode TMP-*", "Median harga", "Rentang ukuran (cm)"],
            default="Kode TMP-*",
            label_visibility="collapsed",
        )

        if metric_choice == "Kode TMP-*":
            tmp_summary = summary[summary["kode_tmp"] > 0].sort_values(
                "kode_tmp", ascending=False
            )
            if tmp_summary.empty:
                st.info("Tidak ada kode TMP-* pada filter yang dipilih.")
            else:
                chart_tmp = (
                    alt.Chart(tmp_summary)
                    .mark_bar(cornerRadiusEnd=3)
                    .encode(
                        y=alt.Y(
                            "sub_kategori_label:N",
                            sort="-x",
                            title=None,
                            axis=alt.Axis(labelLimit=220),
                        ),
                        x=alt.X("kode_tmp:Q", title="Jumlah kode TMP-*"),
                        color=alt.Color(
                            "kategori:N",
                            title="Sheet",
                            scale=alt.Scale(
                                domain=["PATUNG", "SALIB"],
                                range=["#456a41", "#c0703a"],
                            ),
                            legend=alt.Legend(orient="top"),
                        ),
                        tooltip=[
                            alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                            alt.Tooltip("kode_tmp:Q", title="Jumlah TMP-*"),
                            alt.Tooltip("total_produk:Q", title="Total produk"),
                        ],
                    )
                    .properties(height=max(260, len(tmp_summary) * 26))
                )
                st.altair_chart(
                    chart_tmp,
                    alt="Jumlah produk berkode TMP per judul tabel",
                )
        elif metric_choice == "Median harga":
            price_sorted = summary.sort_values("median_harga", ascending=False)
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
            size_df = summary.dropna(subset=["min_cm", "max_cm"]).sort_values(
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

with col_right:
    with st.container(border=True):
        top_r1, top_r2 = st.columns([3, 1], vertical_alignment="center")
        with top_r1:
            st.subheader("Sebaran harga per kategori")
        with top_r2:
            use_log_box = st.toggle("Skala log", value=True, key="box_log_scale")

        price_points = df.dropna(subset=["harga_jual"]).copy()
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

with st.container(border=True):
    tbl_l, tbl_r = st.columns([3, 1], vertical_alignment="center")
    with tbl_l:
        st.subheader("Tabel ringkasan per kategori")
    display_summary = summary[
        [
            "kategori",
            "sub_kategori",
            "total_produk",
            "pct_terverifikasi",
            "kode_tmp",
            "kode_dup",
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
            icon=":material/download:",
        )

    st.dataframe(
        display_summary,
        hide_index=True,
        alt="Ringkasan jumlah produk, kelengkapan kode, dan rentang harga per judul tabel",
        column_config={
            "kategori": st.column_config.TextColumn("Sheet", width="small"),
            "sub_kategori": st.column_config.TextColumn("Judul tabel (kategori)", width="large"),
            "total_produk": st.column_config.NumberColumn("Total", format="%,d"),
            "pct_terverifikasi": st.column_config.ProgressColumn(
                "Kode valid",
                min_value=0,
                max_value=100,
                format="%.1f%%",
            ),
            "kode_tmp": st.column_config.NumberColumn("TMP-*", format="%,d"),
            "kode_dup": st.column_config.NumberColumn("-DUP*", format="%,d"),
            "min_harga": st.column_config.NumberColumn("Harga min", format="Rp%,d"),
            "median_harga": st.column_config.NumberColumn("Median harga", format="Rp%,d"),
            "max_harga": st.column_config.NumberColumn("Harga max", format="Rp%,d"),
        },
    )
