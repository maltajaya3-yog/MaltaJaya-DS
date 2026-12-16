"""Shared catalog data loaders, 3-tier source adapter, and override helpers."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

from utils.system_data import SYSTEM_SOURCE_LABEL, get_system_dataset

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
REVIEW_DIR = ROOT_DIR / "data" / "review"
SAMPLE_DIR = ROOT_DIR / "sample_data"

MASTER_PRODUK_PATH = PROCESSED_DIR / "master_produk_clean.csv"
REVIEW_MISSING_PATH = REVIEW_DIR / "review_missing_kode.csv"
REVIEW_DUP_PATH = REVIEW_DIR / "review_duplicate_kode.csv"
OVERRIDES_PATH = REVIEW_DIR / "kode_overrides.csv"

SAMPLE_MASTER_PATH = SAMPLE_DIR / "master_produk_sample.csv"
SAMPLE_MISSING_PATH = SAMPLE_DIR / "review_missing_kode_sample.csv"

STATUS_LABEL_MAP = {
    "ORIGINAL": "Terverifikasi",
    "IMPUTED_FROM_SIBLING": "Terverifikasi",
    "REASSIGNED_DUPLICATE": "Terverifikasi",
    "MANUAL_OVERRIDE": "Override manual",
    "TEMP_MISSING": "Kode sementara (TMP)",
    "TEMP_DUPLICATE": "Duplikat (-DUP)",
}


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


def has_local_wrangled_data() -> bool:
    """Return True when local wrangled CSV deliverables exist on disk."""
    return MASTER_PRODUK_PATH.exists()


def use_synthetic_mode() -> bool:
    """Return True when the user selected synthetic demo mode or local data is absent."""
    mode = st.session_state.get("data_source_mode", "Otomatis")
    if mode == "Demo sintetis":
        return True
    if mode == "Data lokal":
        return not has_local_wrangled_data()
    return not has_local_wrangled_data()


def render_source_banner(source_label: str, is_synthetic: bool, context: str = "") -> None:
    """Display a clear, non-misleading indicator of the active data source."""
    suffix = f" — {context}" if context else ""
    if is_synthetic:
        st.warning(
            f"**[DATA SINTETIS DEMO]** Bagian ini menampilkan data contoh sintetis{suffix}, "
            "bukan data operasional nyata UMKM Maltajaya. Unggah file operasional pada halaman "
            "**Sumber data & kamus** untuk memakai data sesi privat.",
            icon=":material/science:",
        )
    elif source_label == SYSTEM_SOURCE_LABEL:
        st.badge(f"Sumber: {source_label} (langsung dari database){suffix}", icon=":material/verified:", color="green")
    else:
        st.badge(f"Sumber: {source_label}{suffix}", icon=":material/database:", color="blue")


@st.cache_data(ttl="15m", max_entries=10)
def _read_csv_cached(path_str: str, mtime: float) -> pd.DataFrame:
    """Read a CSV file with mtime-keyed caching so updates invalidate cleanly."""
    _ = mtime
    return pd.read_csv(path_str)


def read_csv_file(path: Path) -> pd.DataFrame:
    """Load a CSV file from disk using mtime-aware caching."""
    return _read_csv_cached(str(path), path.stat().st_mtime).copy()


def load_kode_overrides() -> pd.DataFrame:
    """Load saved manual code overrides from session state or disk."""
    cols = ["product_uid", "kode_tmp", "kode_final", "catatan"]
    session_ov = st.session_state.get("session_kode_overrides")
    if isinstance(session_ov, pd.DataFrame):
        out = session_ov.copy()
        for col in cols:
            if col not in out.columns:
                out[col] = ""
        return out[cols].fillna("")

    if not OVERRIDES_PATH.exists():
        return pd.DataFrame(columns=cols)
    df = pd.read_csv(OVERRIDES_PATH, dtype=str).fillna("")
    for col in cols:
        if col not in df.columns:
            df[col] = ""
    return df[cols]


def save_kode_overrides(df_overrides: pd.DataFrame, persist_to_disk: bool = True) -> Path | None:
    """Persist validated manual code overrides to session state and optionally disk."""
    clean = df_overrides[df_overrides["kode_final"].fillna("").str.strip() != ""].copy()
    clean["kode_final"] = clean["kode_final"].str.strip().str.upper()
    clean["catatan"] = clean["catatan"].fillna("")
    st.session_state["session_kode_overrides"] = clean.reset_index(drop=True)

    if persist_to_disk and has_local_wrangled_data() and not use_synthetic_mode():
        OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
        clean.to_csv(OVERRIDES_PATH, index=False)
        return OVERRIDES_PATH
    return None


def _enrich_master_produk(df: pd.DataFrame, apply_overrides: bool = True) -> pd.DataFrame:
    """Normalize display columns and optionally overlay manual TMP overrides."""
    out = df.copy()
    if apply_overrides:
        ov = load_kode_overrides()
        if not ov.empty and "product_uid" in out.columns:
            ov_map = dict(zip(ov["product_uid"], ov["kode_final"]))
            mask = out["product_uid"].isin(ov_map) & (out["kode_source"] == "TEMP_MISSING")
            if mask.any():
                out.loc[mask, "kode"] = out.loc[mask, "product_uid"].map(ov_map)
                out.loc[mask, "kode_source"] = "MANUAL_OVERRIDE"
                out.loc[mask, "status_data"] = "MANUAL_OVERRIDE_KODE"

    out["status_kode"] = out["kode_source"].map(STATUS_LABEL_MAP).fillna("Lainnya")
    out["sub_kategori_label"] = out["sub_kategori"].map(short_subkategori)
    out["is_tmp"] = out["kode_source"] == "TEMP_MISSING"
    out["is_dup"] = out["kode_source"] == "TEMP_DUPLICATE"
    out["is_override"] = out["kode_source"] == "MANUAL_OVERRIDE"
    return out


def get_master_produk() -> tuple[pd.DataFrame, str, bool]:
    """Return (df, source_label, is_synthetic) following 3-tier source priority."""
    uploaded = st.session_state.get("uploaded_datasets", {})
    if "master_produk" in uploaded:
        return _enrich_master_produk(uploaded["master_produk"]), "Unggahan sesi", False

    system_df = get_system_dataset("master_produk")
    if system_df is not None:
        return _enrich_master_produk(system_df, apply_overrides=False), SYSTEM_SOURCE_LABEL, False

    if not use_synthetic_mode() and MASTER_PRODUK_PATH.exists():
        return _enrich_master_produk(read_csv_file(MASTER_PRODUK_PATH)), "Data lokal", False

    return _enrich_master_produk(read_csv_file(SAMPLE_MASTER_PATH)), "Data sintetis demo", True


def get_tmp_missing() -> tuple[pd.DataFrame, str, bool]:
    """Return (df_tmp, source_label, is_synthetic) for TEMP_MISSING items."""
    uploaded = st.session_state.get("uploaded_datasets", {})
    if "review_missing_kode" in uploaded:
        raw = uploaded["review_missing_kode"].copy()
        source_label, is_syn = "Unggahan sesi", False
    elif not use_synthetic_mode() and REVIEW_MISSING_PATH.exists():
        raw = read_csv_file(REVIEW_MISSING_PATH)
        source_label, is_syn = "Data lokal", False
    else:
        raw = read_csv_file(SAMPLE_MISSING_PATH)
        source_label, is_syn = "Data sintetis demo", True

    tmp = raw[raw["kode_source"] == "TEMP_MISSING"].copy()
    tmp["sub_kategori_label"] = tmp["sub_kategori"].map(short_subkategori)
    return tmp, source_label, is_syn


def summarize_by_subkategori(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate product count, code completeness, price, and size by table title."""
    if df.empty:
        return pd.DataFrame()
    grouped = (
        df.groupby(["kategori", "sub_kategori", "sub_kategori_label"], as_index=False)
        .agg(
            total_produk=("product_uid", "count"),
            terverifikasi=(
                "status_kode",
                lambda s: int(s.isin(["Terverifikasi", "Override manual"]).sum()),
            ),
            kode_tmp=("is_tmp", "sum"),
            kode_dup=("is_dup", "sum"),
            min_harga=("harga_jual", "min"),
            median_harga=("harga_jual", "median"),
            max_harga=("harga_jual", "max"),
            min_cm=("ukuran_cm", "min"),
            max_cm=("ukuran_cm", "max"),
        )
        .sort_values("total_produk", ascending=False)
    )
    grouped["kode_tmp"] = grouped["kode_tmp"].astype(int)
    grouped["kode_dup"] = grouped["kode_dup"].astype(int)
    grouped["pct_terverifikasi"] = (
        grouped["terverifikasi"] / grouped["total_produk"] * 100
    ).round(1)
    return grouped
