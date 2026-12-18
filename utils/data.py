"""Shared catalog data loaders for local wrangled outputs and session uploads."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
REVIEW_DIR = ROOT_DIR / "data" / "review"

MASTER_PRODUK_PATH = PROCESSED_DIR / "master_produk_clean.csv"

MASTER_REQUIRED_COLS = [
    "product_uid",
    "kode",
    "kode_source",
    "kategori",
    "sub_kategori",
    "nama_barang",
    "ukuran_cm",
    "harga_jual",
]


def short_subkategori(name: str) -> str:
    """Strip long parenthetical color notes so chart axis labels stay readable."""
    cleaned = re.sub(r"\s*\([^)]*\)", "", str(name)).strip()
    return re.sub(r"\s{2,}", " ", cleaned)


def format_rupiah(value: float | int | None) -> str:
    """Format a numeric amount as Indonesian Rupiah without decimals."""
    if value is None or pd.isna(value):
        return "-"
    sign = "-" if value < 0 else ""
    return f"{sign}Rp{abs(int(round(value))):,}".replace(",", ".")


def render_source_banner(
    source_label: str,
    is_missing: bool,
    context: str = "",
    show_upload_cta: bool = True,
) -> None:
    """Display the active real data source or prompt to upload real data."""
    suffix = f" — {context}" if context else ""
    if is_missing:
        st.info(
            f"Data real untuk **{context or 'modul ini'}** belum dimuat. "
            "Unggah file CSV terkait (atau workbook `KENAN Processed.xlsx` yang memuat sheet acuan) "
            "pada halaman **Sumber data & kamus**.",
        )
        if show_upload_cta and not st.session_state.get("embed_mode", False):
            btn_key = f"cta_upload_{re.sub(r'[^a-z0-9]+', '_', context.lower()).strip('_') or 'default'}"
            if st.button(
                "Buka Sumber data & kamus",
                key=btn_key,
            ):
                st.switch_page("app_pages/sumber_data_kamus.py")
    else:
        st.badge(f"Sumber: {source_label}{suffix}", color="green")


@st.cache_data(ttl="15m", max_entries=10)
def _read_csv_cached(path_str: str, mtime: float) -> pd.DataFrame:
    """Read a CSV file with mtime-keyed caching so updates invalidate cleanly."""
    _ = mtime
    return pd.read_csv(path_str)


def read_csv_file(path: Path) -> pd.DataFrame:
    """Load a CSV file from disk using mtime-aware caching."""
    return _read_csv_cached(str(path), path.stat().st_mtime).copy()


@st.cache_data(ttl="10m", max_entries=8, show_spinner=False)
def _enrich_master_produk(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize display columns and keep only verified catalog rows without TMP or DUP."""
    out = df.copy()
    for col in MASTER_REQUIRED_COLS:
        if col not in out.columns:
            out[col] = pd.Series(dtype=object)
    if not out.empty:
        kode_str = out["kode"].fillna("").astype(str).str.upper()
        src_str = out["kode_source"].fillna("").astype(str).str.upper()
        is_unresolved = (
            src_str.isin(["TEMP_MISSING", "TEMP_DUPLICATE"])
            | kode_str.str.startswith("TMP-")
            | kode_str.str.contains("-DUP", regex=False)
        )
        out = out.loc[~is_unresolved].copy()
    out["sub_kategori_label"] = out["sub_kategori"].map(short_subkategori)
    return out


def get_master_produk() -> tuple[pd.DataFrame, str, bool]:
    """Return (df, source_label, is_missing) using session upload -> live Google Sheets -> local CSV."""
    uploaded = st.session_state.get("uploaded_datasets", {})
    if "master_produk" in uploaded:
        return _enrich_master_produk(uploaded["master_produk"]), "Unggahan sesi", False

    from utils.gsheets_sync import get_live_gsheets_datasets

    live_ds, _ = get_live_gsheets_datasets()
    if "master_produk" in live_ds:
        return _enrich_master_produk(live_ds["master_produk"]), "Google Sheets (live)", False

    if MASTER_PRODUK_PATH.exists():
        return _enrich_master_produk(read_csv_file(MASTER_PRODUK_PATH)), "Data lokal", False

    return _enrich_master_produk(pd.DataFrame(columns=MASTER_REQUIRED_COLS)), "Belum dimuat", True


@st.cache_data(ttl="10m", max_entries=8, show_spinner=False)
def summarize_by_subkategori(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate clean product count, price, and size by table title."""
    if df.empty:
        return pd.DataFrame()
    return (
        df.groupby(["kategori", "sub_kategori", "sub_kategori_label"], as_index=False)
        .agg(
            total_produk=("product_uid", "count"),
            min_harga=("harga_jual", "min"),
            median_harga=("harga_jual", "median"),
            max_harga=("harga_jual", "max"),
            min_cm=("ukuran_cm", "min"),
            max_cm=("ukuran_cm", "max"),
        )
        .sort_values("total_produk", ascending=False)
    )
