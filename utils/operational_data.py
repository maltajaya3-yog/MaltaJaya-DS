"""Operational dataset loaders (payroll, attendance, nota, review, piutang, mutasi, kas) and upload parsers."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from utils.data import (
    PROCESSED_DIR,
    REVIEW_DIR,
    ROOT_DIR,
    SAMPLE_DIR,
    read_csv_file,
    use_synthetic_mode,
)
from utils.system_data import SYSTEM_SOURCE_LABEL, get_system_dataset

DOCS_DICTIONARY_PATH = ROOT_DIR / "docs" / "data_dictionary.md"

DATASET_SPECS: dict[str, dict[str, Any]] = {
    "master_produk": {
        "label": "Master produk (PATUNG & SALIB)",
        "local": PROCESSED_DIR / "master_produk_clean.csv",
        "sample": SAMPLE_DIR / "master_produk_sample.csv",
        "sheet": "MASTER_PRODUK_CLEAN",
        "required_cols": {"product_uid", "kode", "kode_source", "kategori", "sub_kategori", "nama_barang", "harga_jual"},
    },
    "review_missing_kode": {
        "label": "Review kode kosong / TMP",
        "local": REVIEW_DIR / "review_missing_kode.csv",
        "sample": SAMPLE_DIR / "review_missing_kode_sample.csv",
        "sheet": "REVIEW_MISSING_KODE",
        "required_cols": {"product_uid", "kode_hasil", "kode_source", "kode_issue", "kategori", "sub_kategori", "nama_barang"},
    },
    "review_duplicate_kode": {
        "label": "Review duplikat kode (-DUP*)",
        "local": REVIEW_DIR / "review_duplicate_kode.csv",
        "sample": SAMPLE_DIR / "review_duplicate_kode_sample.csv",
        "sheet": "REVIEW_DUPLICATE_KODE",
        "required_cols": {"conflict_type", "kode_asli", "kode_hasil", "kode_source", "kategori", "nama_barang"},
    },
    "review_harga_ukuran": {
        "label": "Review harga & ukuran",
        "local": REVIEW_DIR / "review_harga_dan_ukuran.csv",
        "sample": SAMPLE_DIR / "review_harga_ukuran_sample.csv",
        "sheet": "REVIEW_HARGA_UKURAN",
        "required_cols": {"issue_type", "kategori", "kode", "nama_barang", "detail"},
    },
    "review_payroll_nota": {
        "label": "Review payroll & nota",
        "local": REVIEW_DIR / "review_payroll_dan_nota.csv",
        "sample": SAMPLE_DIR / "review_payroll_nota_sample.csv",
        "sheet": "REVIEW_PAYROLL_NOTA",
        "required_cols": {"source_sheet", "cell_ref", "issue_type", "detail"},
    },
    "payroll": {
        "label": "Rekap payroll karyawan",
        "local": PROCESSED_DIR / "payroll_rekap_clean.csv",
        "sample": SAMPLE_DIR / "payroll_rekap_sample.csv",
        "sheet": "PAYROLL_CLEAN",
        "required_cols": {"periode", "blok_payroll", "tipe_gaji", "nama_karyawan", "jumlah_kotor", "total_terima"},
    },
    "absensi": {
        "label": "Absensi harian karyawan",
        "local": PROCESSED_DIR / "absensi_karyawan_clean.csv",
        "sample": SAMPLE_DIR / "absensi_karyawan_sample.csv",
        "sheet": "ABSENSI_CLEAN",
        "required_cols": {"periode", "tanggal", "nama_karyawan", "masuk", "lembur_jam", "telat_menit"},
    },
    "nota": {
        "label": "Contoh nota penjualan",
        "local": PROCESSED_DIR / "nota_sample_clean.csv",
        "sample": SAMPLE_DIR / "nota_sample.csv",
        "sheet": "NOTA_SAMPLE_CLEAN",
        "required_cols": {"nota_id", "tanggal", "pelanggan", "qty", "nama_barang_clean", "harga_satuan"},
    },
    "piutang": {
        "label": "Piutang per toko (Main Quest)",
        "local": PROCESSED_DIR / "piutang_toko_clean.csv",
        "sample": SAMPLE_DIR / "piutang_toko_sample.csv",
        "sheet": "PIUTANG_CLEAN",
        "required_cols": {"nama_toko", "total_tagihan", "sisa_piutang", "hari_lewat_tempo", "status_piutang"},
    },
    "mutasi_stok": {
        "label": "Mutasi stok & penjualan (Main Quest)",
        "local": PROCESSED_DIR / "mutasi_stok_clean.csv",
        "sample": SAMPLE_DIR / "mutasi_stok_sample.csv",
        "sheet": "MUTASI_STOK_CLEAN",
        "required_cols": {"bulan", "kategori", "sub_kategori", "stok_masuk_qc", "stok_keluar_nota"},
    },
    "kas_bulanan": {
        "label": "Kas bulanan (Main Quest)",
        "local": PROCESSED_DIR / "kas_bulanan_clean.csv",
        "sample": SAMPLE_DIR / "kas_bulanan_sample.csv",
        "sheet": "KAS_BULANAN_CLEAN",
        "required_cols": {"bulan", "pemasukan", "pengeluaran", "saldo_akhir"},
    },
}


def get_dataset(key: str) -> tuple[pd.DataFrame, str, bool]:
    """Load any dataset key using priority: uploaded session -> system API -> local disk -> synthetic sample."""
    spec = DATASET_SPECS[key]
    uploaded = st.session_state.get("uploaded_datasets", {})
    if key in uploaded:
        return uploaded[key].copy(), "Unggahan sesi", False

    system_df = get_system_dataset(key)
    if system_df is not None:
        return system_df, SYSTEM_SOURCE_LABEL, False

    local_path: Path = spec["local"]
    if not use_synthetic_mode() and local_path.exists():
        return read_csv_file(local_path), "Data lokal", False

    return read_csv_file(spec["sample"]), "Data sintetis demo", True


def validate_columns(df: pd.DataFrame, key: str) -> list[str]:
    """Return missing required column names for the given dataset key."""
    req = DATASET_SPECS[key]["required_cols"]
    return sorted(req - set(df.columns))


def parse_uploaded_workbook(file_bytes: bytes) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Extract known clean/review sheets from an uploaded KENAN Processed.xlsx workbook."""
    loaded: dict[str, pd.DataFrame] = {}
    warnings: list[str] = []
    xl = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
    sheet_names = set(xl.sheet_names)

    for key, spec in DATASET_SPECS.items():
        sheet = spec["sheet"]
        if sheet in sheet_names:
            df = xl.parse(sheet)
            missing = validate_columns(df, key)
            if missing:
                warnings.append(f"Sheet `{sheet}` dilewati karena kolom wajib kurang: {', '.join(missing)}")
            else:
                loaded[key] = df

    if "WRANGLING_SUMMARY" in sheet_names:
        loaded["wrangling_summary"] = xl.parse("WRANGLING_SUMMARY")

    return loaded, warnings


def parse_uploaded_csv(file_bytes: bytes, key: str) -> tuple[pd.DataFrame | None, str | None]:
    """Parse and validate a single uploaded CSV file for a target dataset key."""
    try:
        df = pd.read_csv(io.BytesIO(file_bytes))
    except Exception as exc:
        return None, f"Gagal membaca CSV: {exc}"

    missing = validate_columns(df, key)
    if missing:
        return None, f"Kolom wajib belum lengkap untuk `{DATASET_SPECS[key]['label']}`: {', '.join(missing)}"
    return df, None


@st.cache_data(ttl="15m", max_entries=2)
def load_data_dictionary_markdown() -> str:
    """Load docs/data_dictionary.md if available in the workspace."""
    if DOCS_DICTIONARY_PATH.exists():
        return DOCS_DICTIONARY_PATH.read_text(encoding="utf-8")
    return "File `docs/data_dictionary.md` belum tersedia di lingkungan ini."
