"""Interactive overlay resolver and audit view for products with temporary TMP-* codes."""

import altair as alt
import streamlit as st

from utils.data import (
    get_master_produk,
    get_tmp_missing,
    load_kode_overrides,
    render_source_banner,
    save_kode_overrides,
)

ISSUE_LABELS = {
    "MISSING_KODE_TEMP_NO_SIBLING": "Belum ada saudara (model baru)",
    "MISSING_KODE_TEMP_UNKNOWN_VARIANT": "Varian belum terpetakan",
    "MISSING_KODE_TEMP_COLLISION": "Bentrok kode dengan item lain",
    "MISSING_KODE_TEMP_NO_SIZE": "Nama tidak mencantumkan ukuran",
    "MISSING_KODE_TEMP_AMBIGUOUS_MODEL": "Model saudara lebih dari satu",
}

if not st.session_state.get("embed_mode", False):
    st.caption(
        "Audit & meja kerja overlay kode SKU untuk produk berawalan TMP-*. "
        "Override yang disimpan langsung terefleksi di grafik kategori tanpa mengubah `scripts/`."
    )

df_master, _, _ = get_master_produk()
df_tmp, source_label, is_synthetic = get_tmp_missing()
render_source_banner(source_label, is_synthetic, context="Audit kode TMP-*")

df_overrides = load_kode_overrides()

selected_kat = st.session_state.get("filter_kategori", "Semua")
if selected_kat != "Semua":
    df_tmp = df_tmp[df_tmp["kategori"] == selected_kat].copy()

df_tmp["alasan_tmp"] = df_tmp["kode_issue"].map(ISSUE_LABELS).fillna(df_tmp["kode_issue"])

override_map = df_overrides.set_index("product_uid").to_dict("index") if not df_overrides.empty else {}
df_tmp["kode_final"] = df_tmp["product_uid"].map(
    lambda uid: override_map.get(uid, {}).get("kode_final", "")
)
df_tmp["catatan"] = df_tmp["product_uid"].map(
    lambda uid: override_map.get(uid, {}).get("catatan", "")
)

sudah_diisi = int((df_tmp["kode_final"].str.strip() != "").sum())
usulan_utuh_mask = df_tmp["kode_usulan"].notna() & ~df_tmp["kode_usulan"].astype(str).str.endswith("?")
usulan_utuh = int(usulan_utuh_mask.sum())

with st.container(horizontal=True):
    st.metric("Total item TMP-*", len(df_tmp), border=True)
    st.metric("Sudah punya override", sudah_diisi, border=True)
    st.metric("Belum ditangani", len(df_tmp) - sudah_diisi, border=True)
    st.metric("Usulan kode sudah utuh", usulan_utuh, border=True)

col_chart, col_ref = st.columns([3, 2])

with col_chart:
    with st.container(border=True):
        st.subheader("Sebaran kode TMP-* per kategori tabel")
        if df_tmp.empty:
            st.info("Tidak ada item TMP-* untuk kategori ini.")
        else:
            agg = (
                df_tmp.groupby(["sub_kategori_label", "sub_kategori", "alasan_tmp"])
                .size()
                .reset_index(name="jumlah")
            )
            chart = (
                alt.Chart(agg)
                .mark_bar(cornerRadiusEnd=3)
                .encode(
                    y=alt.Y(
                        "sub_kategori_label:N",
                        sort="-x",
                        title=None,
                        axis=alt.Axis(labelLimit=220),
                    ),
                    x=alt.X("jumlah:Q", title="Jumlah kode TMP-*"),
                    color=alt.Color(
                        "alasan_tmp:N",
                        title="Penyebab",
                        legend=alt.Legend(orient="top", columns=2),
                    ),
                    tooltip=[
                        alt.Tooltip("sub_kategori:N", title="Judul tabel"),
                        alt.Tooltip("alasan_tmp:N", title="Penyebab"),
                        alt.Tooltip("jumlah:Q", title="Jumlah"),
                    ],
                )
                .properties(height=max(260, agg["sub_kategori_label"].nunique() * 26))
            )
            st.altair_chart(
                chart,
                alt="Grafik jumlah kode TMP per judul tabel dan penyebabnya",
            )

with col_ref:
    with st.container(border=True):
        st.subheader("Referensi kode saudara")
        sub_options = sorted(df_tmp["sub_kategori"].unique().tolist())
        if sub_options:
            ref_sub = st.selectbox(
                "Pilih kategori tabel untuk melihat pola kode asli",
                options=sub_options,
            )
            ref_rows = df_master[
                (df_master["sub_kategori"] == ref_sub)
                & (df_master["status_kode"] == "Terverifikasi")
            ][["kode", "nama_barang", "ukuran_cm", "harga_jual"]].head(15)
            st.caption(f"Contoh kode terverifikasi pada {ref_sub}:")
            st.dataframe(
                ref_rows,
                hide_index=True,
                height=250,
                alt="Contoh kode produk terverifikasi pada kategori tabel yang dipilih",
                column_config={
                    "kode": st.column_config.TextColumn("Kode"),
                    "nama_barang": st.column_config.TextColumn("Nama barang"),
                    "ukuran_cm": st.column_config.NumberColumn("Cm"),
                    "harga_jual": st.column_config.NumberColumn("Harga", format="Rp%,d"),
                },
            )

with st.container(border=True):
    st.subheader("Meja kerja penetapan kode TMP-*")
    filter_col1, filter_col2, filter_col3 = st.columns(3)
    with filter_col1:
        sub_filter = st.multiselect(
            "Filter kategori tabel",
            options=sorted(df_tmp["sub_kategori"].unique().tolist()),
            placeholder="Semua kategori tabel",
        )
    with filter_col2:
        issue_filter = st.multiselect(
            "Filter penyebab",
            options=sorted(df_tmp["alasan_tmp"].unique().tolist()),
            placeholder="Semua penyebab",
        )
    with filter_col3:
        only_unresolved = st.toggle("Hanya tampilkan yang belum diisi", value=False)

    work = df_tmp.copy()
    if sub_filter:
        work = work[work["sub_kategori"].isin(sub_filter)]
    if issue_filter:
        work = work[work["alasan_tmp"].isin(issue_filter)]
    if only_unresolved:
        work = work[work["kode_final"].str.strip() == ""]

    with st.container(horizontal=True):
        if st.button(
            "Isi otomatis dari usulan utuh",
            icon=":material/auto_fix_high:",
            help="Mengisi kode_final dari kode_usulan yang tidak diakhiri tanda '?'.",
        ):
            fill_mask = (work["kode_final"].str.strip() == "") & (
                work["kode_usulan"].notna()
                & ~work["kode_usulan"].astype(str).str.endswith("?")
            )
            work.loc[fill_mask, "kode_final"] = work.loc[fill_mask, "kode_usulan"].astype(str)
            merged = df_tmp.set_index("product_uid")[["kode_hasil", "kode_final", "catatan"]].rename(
                columns={"kode_hasil": "kode_tmp"}
            )
            merged.update(work.set_index("product_uid")[["kode_final", "catatan"]])
            save_kode_overrides(merged.reset_index())
            st.session_state.pop("tmp_editor", None)
            st.toast(f"{int(fill_mask.sum())} kode usulan utuh diisikan.", icon=":material/check_circle:")
            st.rerun()

    edit_cols = [
        "product_uid",
        "kode_hasil",
        "sub_kategori",
        "nama_barang",
        "harga_jual",
        "alasan_tmp",
        "kode_usulan",
        "kode_final",
        "catatan",
    ]
    edited = st.data_editor(
        work[edit_cols],
        hide_index=True,
        key="tmp_editor",
        disabled=[
            "product_uid",
            "kode_hasil",
            "sub_kategori",
            "nama_barang",
            "harga_jual",
            "alasan_tmp",
            "kode_usulan",
        ],
        column_config={
            "product_uid": st.column_config.TextColumn("UID", width="small"),
            "kode_hasil": st.column_config.TextColumn("Kode TMP", width="small"),
            "sub_kategori": st.column_config.TextColumn("Kategori tabel", width="medium"),
            "nama_barang": st.column_config.TextColumn("Nama barang", width="large"),
            "harga_jual": st.column_config.NumberColumn("Harga", format="Rp%,d"),
            "alasan_tmp": st.column_config.TextColumn("Penyebab"),
            "kode_usulan": st.column_config.TextColumn("Usulan"),
            "kode_final": st.column_config.TextColumn("Kode final (isi di sini)"),
            "catatan": st.column_config.TextColumn("Catatan PIC"),
        },
    )

    existing_codes = set(
        df_master.loc[~df_master["is_tmp"] & ~df_master["is_override"], "kode"]
        .astype(str)
        .str.upper()
    )
    entered = edited[edited["kode_final"].fillna("").str.strip() != ""].copy()
    entered["kode_norm"] = entered["kode_final"].str.strip().str.upper()

    dup_internal = entered[entered["kode_norm"].duplicated(keep=False)]["kode_norm"].unique().tolist()
    dup_existing = entered[entered["kode_norm"].isin(existing_codes)]["kode_norm"].unique().tolist()
    has_spaces = entered[entered["kode_norm"].str.contains(r"\s", regex=True)]["kode_norm"].tolist()

    if dup_internal:
        st.error(f"Terdapat kode baru yang ganda di tabel: {', '.join(dup_internal)}")
    if dup_existing:
        st.error(f"Kode baru bentrok dengan kode existing: {', '.join(dup_existing)}")
    if has_spaces:
        st.warning(f"Kode SKU sebaiknya tanpa spasi: {', '.join(has_spaces)}")

    with st.container(horizontal=True):
        can_save = not (dup_internal or dup_existing)
        if st.button(
            "Simpan override",
            type="primary",
            icon=":material/save:",
            disabled=not can_save,
        ):
            base = df_tmp.set_index("product_uid")[["kode_hasil", "kode_final", "catatan"]].rename(
                columns={"kode_hasil": "kode_tmp"}
            )
            upd = edited.set_index("product_uid")[["kode_final", "catatan"]].fillna("")
            base.update(upd)
            saved_path = save_kode_overrides(base.reset_index())
            if saved_path:
                st.success(f"Override tersimpan ke sesi dan {saved_path.name}.")
            else:
                st.success("Override tersimpan pada sesi aktif (mode demo/cloud).")

        export_df = entered[["product_uid", "kode_hasil", "kode_norm", "catatan"]].rename(
            columns={"kode_hasil": "kode_tmp", "kode_norm": "kode_final"}
        )
        st.download_button(
            "Unduh CSV override",
            data=export_df.to_csv(index=False).encode("utf-8"),
            file_name="kode_overrides.csv",
            mime="text/csv",
            icon=":material/download:",
        )
