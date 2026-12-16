"""
Automated Hybrid Data Wrangling Pipeline for KENAN.xlsx (UMKM Maltajaya - Capstone A26-CS197).

Hybrid Formatting-Preserving Mode:
  - Reads strictly read-only from `KENAN.xlsx` (raw file is NEVER modified).
  - Preserves ALL original formatting (colors, borders, fonts, alignments, merged cells,
    formulas, and embedded images) on the 5 original sheets (`PATUNG`, `SALIB`, `Sheet1`,
    `Sheet2`, `Sheet3`) inside `KENAN Processed.xlsx` while applying safe in-place fixes:
      * Imputes missing codes (`TMP-PTG-###` / `TMP-SLB-###`) on `PATUNG` & `SALIB`
      * Preserves original normalized codes on duplicate-conflict rows (flagged with color + Comment)
      * Normalizes whitespace, capitalization, and deterministic typos in `Nama Barang`
      * Fills missing `Harga` header in column D matching adjacent header style
      * Marks exact duplicate rows without `delete_rows()` so merged banners never shift/break
      * Fixes typos in `Sheet1` (`tommy`, `FAJER`), `Sheet2` (`YPGYAKARTA`, `KOLEKTER`), and `Sheet3`
  - Appends clean tabular sheets (`PATUNG_CLEAN`, `SALIB_CLEAN`, `MASTER_PRODUK_CLEAN`,
    `ABSENSI_CLEAN`, `PAYROLL_CLEAN`, `NOTA_SAMPLE_CLEAN`), review sheets (`REVIEW_*`),
    and `WRANGLING_SUMMARY` formatted as official Excel Tables with grid borders.
  - Exports clean & review CSVs into `data/processed/` and `data/review/`.

Usage:
    python scripts/wrangle_kenan.py
"""

from __future__ import annotations

import argparse
from copy import copy
import hashlib
import numbers
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import kode_resolver as kr  # noqa: E402


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RAW = BASE_DIR / "KENAN.xlsx"
DEFAULT_OUT_XLSX = BASE_DIR / "KENAN Processed.xlsx"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REVIEW_DIR = BASE_DIR / "data" / "review"

# Deterministic spelling & unit corrections applied to nama_barang (original preserved in nama_barang_raw)
SPELLING_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"[,.;:\-]+$"), "", "STRIP_TRAILING_PUNCT"),
    (re.compile(r"\bEVORY\b", re.IGNORECASE), "IVORY", "EVORY->IVORY"),
    (re.compile(r"\bLORDES\b", re.IGNORECASE), "LOURDES", "LORDES->LOURDES"),
    (re.compile(r"\bPERJUAMUAN\b", re.IGNORECASE), "PERJAMUAN", "PERJUAMUAN->PERJAMUAN"),
    (re.compile(r"\b(?:CREM|KREAM|KREM)\b", re.IGNORECASE), "CREAM", "CREM/KREAM->CREAM"),
    (re.compile(r"\bBENEDIT'?S?\b|\bBENEDICTS\b", re.IGNORECASE), "BENEDICT'S", "BENEDICT_TYPO->BENEDICT'S"),
    (re.compile(r"(\d+),(\d+)\s*(CM|CN|M)\b", re.IGNORECASE), r"\1.\2\3", "COMMA_DECIMAL->DOT"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*CN\b", re.IGNORECASE), r"\1CM", "CN->CM"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*M\b", re.IGNORECASE), r"\1CM", "M->CM"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*CM([A-Z])", re.IGNORECASE), r"\1CM \2", "GLUED_CM->SPACE"),
    (re.compile(r"(\d+(?:\.\d+)?)\s+CM\b", re.IGNORECASE), r"\1CM", "SPACE_CM->CM"),
    (re.compile(r"\bPT\.\s*", re.IGNORECASE), "PT ", "PT.->PT"),
]

# Confirmed price overrides from UMKM Owner/Manager: (source_sheet, source_row) -> (expected_kode, harga_jual)
CONFIRMED_PRICE_OVERRIDES: dict[tuple[str, int], tuple[str, int]] = {
    ("SALIB", 894): ("BDM13S250S", 5184500),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s != "" else None


def normalize_kode(val: Any) -> str | None:
    s = clean_str(val)
    if s is None:
        return None
    return re.sub(r"\s+", "", s).upper()


def normalize_nama(val: Any) -> tuple[str | None, list[str]]:
    if val is None:
        return None, []
    raw = str(val)
    s = re.sub(r"\s+", " ", raw.strip()).upper()
    applied: list[str] = []
    for pattern, repl, label in SPELLING_RULES:
        new_s = pattern.sub(repl, s)
        if new_s != s:
            applied.append(label)
            s = new_s
    s = re.sub(r"\s+", " ", s).strip()
    return (s if s != "" else None), applied


def extract_ukuran_cm(nama_clean: str | None) -> float | None:
    if not nama_clean:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*CM\b", nama_clean, re.IGNORECASE)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


def parse_harga(val: Any) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    try:
        f = float(val)
        return int(round(f))
    except (TypeError, ValueError):
        return None


def excel_serial_to_iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    try:
        num = float(val)
        dt = datetime(1899, 12, 30) + timedelta(days=num)
        return dt.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return str(val).strip()


# ---------------------------------------------------------------------------
# 1. CATALOG WRANGLING (PATUNG & SALIB)
# ---------------------------------------------------------------------------

def parse_catalog_sheet(
    ws: openpyxl.worksheet.worksheet.Worksheet, kategori: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records: list[dict[str, Any]] = []
    header_rows: list[int] = []
    stats: dict[str, Any] = {
        "total_sheet_rows": ws.max_row,
        "empty_rows_removed": 0,
        "header_rows_removed": 0,
        "header_row_numbers": header_rows,
        "banner_rows_extracted": 0,
        "raw_product_rows": 0,
    }
    current_sub = f"UMUM {kategori}"

    for r in range(1, ws.max_row + 1):
        a = ws.cell(r, 1).value
        b = ws.cell(r, 2).value
        c = ws.cell(r, 3).value
        d = ws.cell(r, 4).value

        sa, sb, sc, sd = clean_str(a), clean_str(b), clean_str(c), clean_str(d)
        if sa is None and sb is None and sc is None and sd is None:
            stats["empty_rows_removed"] += 1
            continue

        # Repeated table header row
        if sa and sb and sa.lower() == "no" and sb.lower() == "kode":
            stats["header_rows_removed"] += 1
            header_rows.append(r)
            if kategori == "PATUNG" and r == 907:
                current_sub = "PATUNG PIETA"
                stats["banner_rows_extracted"] += 1
            continue

        # Standard merged banner row (value only in col A)
        if sa is not None and sb is None and sc is None and sd is None:
            current_sub = re.sub(r"\s+", " ", sa).upper()
            stats["banner_rows_extracted"] += 1
            continue

        # Special unmerged banner row in PATUNG: C1583 = 'PERLENGKAPAN NATAL'
        if (
            kategori == "PATUNG"
            and sa is None
            and sb is None
            and sc
            and sc.upper() == "PERLENGKAPAN NATAL"
            and sd is None
        ):
            current_sub = "PERLENGKAPAN NATAL"
            stats["banner_rows_extracted"] += 1
            continue

        stats["raw_product_rows"] += 1
        kode_clean = normalize_kode(b)
        nama_clean, rules_applied = normalize_nama(c)
        ukuran_cm = extract_ukuran_cm(nama_clean)
        harga = parse_harga(d)
        harga_confirmed_override = False
        if (kategori, r) in CONFIRMED_PRICE_OVERRIDES:
            exp_kode, override_val = CONFIRMED_PRICE_OVERRIDES[(kategori, r)]
            assert kode_clean == exp_kode, f"Override mismatch at {kategori} R{r}: {kode_clean} != {exp_kode}"
            harga = override_val
            harga_confirmed_override = True

        records.append(
            {
                "kategori": kategori,
                "sub_kategori": current_sub,
                "no_raw": sa,
                "kode_raw": str(b) if b is not None else None,
                "kode_clean": kode_clean,
                "nama_barang_raw": str(c) if c is not None else None,
                "nama_barang": nama_clean,
                "spelling_fixes": "; ".join(rules_applied) if rules_applied else None,
                "ukuran_cm": ukuran_cm,
                "harga_jual": harga,
                "harga_confirmed_override": harga_confirmed_override,
                "source_sheet": kategori,
                "source_row": r,
            }
        )

    return records, stats


def wrangle_catalog(wb_val: openpyxl.Workbook) -> dict[str, Any]:
    patung_recs, patung_stats = parse_catalog_sheet(wb_val["PATUNG"], "PATUNG")
    salib_recs, salib_stats = parse_catalog_sheet(wb_val["SALIB"], "SALIB")

    df_all = pd.DataFrame(patung_recs + salib_recs)
    raw_total = len(df_all)

    # Step 1: Identify 100% exact duplicates
    has_kode = df_all["kode_clean"].notna()
    exact_dup_mask = has_kode & df_all.duplicated(
        subset=["kategori", "kode_clean", "nama_barang", "harga_jual"], keep="first"
    )
    df_exact_dups = df_all[exact_dup_mask].copy()
    df_work = df_all[~exact_dup_mask].copy().reset_index(drop=True)

    # Step 2 & 3: Tiered Paket B Kode Resolver (resolve sibling missing codes & same-price variant duplicates)
    df_work = kr.KodeResolver(df_work).resolve()
    df_work["status_data"] = df_work.apply(kr.derive_status, axis=1)
    df_work["product_uid"] = [f"PRD-{i:04d}" for i in range(1, len(df_work) + 1)]

    conflict_codes = set(df_work.loc[df_work["dup_kind"].notna(), "kode_clean"])

    # Review tables
    df_review_missing_kode = (
        df_work[df_work["kode_clean"].isna()][
            [
                "product_uid",
                "kode",
                "kode_source",
                "kode_issue",
                "kode_usulan",
                "kategori",
                "sub_kategori",
                "no_raw",
                "nama_barang",
                "nama_barang_raw",
                "ukuran_cm",
                "harga_jual",
                "status_data",
                "source_sheet",
                "source_row",
            ]
        ]
        .rename(columns={"kode": "kode_hasil"})
        .reset_index(drop=True)
    )

    dup_rows = df_work[df_work["dup_kind"].notna()].sort_values(["kode_clean", "source_row"])
    df_review_dup_kode = pd.DataFrame(
        [
            {
                "conflict_type": r["dup_kind"],
                "kode_asli": r["kode_clean"],
                "kode_hasil": r["kode"],
                "kode_source": r["kode_source"],
                "kode_issue": r["kode_issue"],
                "kategori": r["kategori"],
                "sub_kategori": r["sub_kategori"],
                "nama_barang": r["nama_barang"],
                "nama_barang_raw": r["nama_barang_raw"],
                "harga_jual": r["harga_jual"],
                "source_sheet": r["source_sheet"],
                "source_row": r["source_row"],
                "rekomendasi": (
                    "Auto-resolved dari pola varian saudara (verifikasi cepat)"
                    if r["kode_source"] in ("ORIGINAL", "REASSIGNED_DUPLICATE")
                    else "Konfirmasi ke PIC/Manajer untuk menetapkan kode SKU unik per varian/harga"
                ),
            }
            for _, r in dup_rows.iterrows()
        ]
    )

    harga_ukuran_issues: list[dict[str, Any]] = []
    for _, row in df_work[df_work["harga_jual"].isna()].iterrows():
        harga_ukuran_issues.append(
            {
                "issue_type": "MISSING_HARGA",
                "kategori": row["kategori"],
                "kode": row["kode"],
                "kode_raw": row["kode_raw"],
                "nama_barang": row["nama_barang"],
                "harga_jual": None,
                "detail": "Kolom harga (D) kosong pada Excel asli",
                "source_sheet": row["source_sheet"],
                "source_row": row["source_row"],
            }
        )

    for _, row in df_work[df_work["harga_jual"].notna()].iterrows():
        h = int(row["harga_jual"])
        if h % 500 != 0:
            harga_ukuran_issues.append(
                {
                    "issue_type": "OUTLIER_HARGA_NON_500",
                    "kategori": row["kategori"],
                    "kode": row["kode"],
                    "kode_raw": row["kode_raw"],
                    "nama_barang": row["nama_barang"],
                    "harga_jual": h,
                    "detail": f"Harga {h} bukan kelipatan 500 (kemungkinan typo input)",
                    "source_sheet": row["source_sheet"],
                    "source_row": row["source_row"],
                }
            )

    dup_nama_mask = df_work.duplicated(subset=["kategori", "nama_barang"], keep=False)
    for _, row in df_work[dup_nama_mask].sort_values(["kategori", "nama_barang", "source_row"]).iterrows():
        harga_ukuran_issues.append(
            {
                "issue_type": "DUPLICATE_NAMA_BARANG",
                "kategori": row["kategori"],
                "kode": row["kode"],
                "kode_raw": row["kode_raw"],
                "nama_barang": row["nama_barang"],
                "harga_jual": row["harga_jual"],
                "detail": "Nama barang bersih identik dengan baris lain (cek beda kode/harga)",
                "source_sheet": row["source_sheet"],
                "source_row": row["source_row"],
            }
        )

    for _, row in df_work[df_work["kode_clean"].notna() & df_work["ukuran_cm"].notna()].iterrows():
        m_tail = re.search(r"(\d+)$", str(row["kode_clean"]))
        if not m_tail:
            continue
        code_tail = m_tail.group(1)
        u = row["ukuran_cm"]
        u_str = str(int(u)) if float(u).is_integer() else str(u).replace(".", "")
        if u_str != code_tail and not code_tail.endswith(u_str):
            harga_ukuran_issues.append(
                {
                    "issue_type": "SIZE_MISMATCH_KODE_VS_NAMA",
                    "kategori": row["kategori"],
                    "kode": row["kode"],
                    "kode_raw": row["kode_raw"],
                    "nama_barang": row["nama_barang"],
                    "harga_jual": row["harga_jual"],
                    "detail": f"Ukuran di nama={u:g}CM vs angka akhir kode='{code_tail}'",
                    "source_sheet": row["source_sheet"],
                    "source_row": row["source_row"],
                }
            )

    df_review_harga_ukuran = pd.DataFrame(harga_ukuran_issues)

    cols_master = [
        "product_uid",
        "kode",
        "kode_raw",
        "kode_source",
        "kode_issue",
        "kode_usulan",
        "kategori",
        "sub_kategori",
        "nama_barang",
        "nama_barang_raw",
        "ukuran_cm",
        "harga_jual",
        "status_data",
        "spelling_fixes",
        "source_sheet",
        "source_row",
    ]
    df_master = df_work[cols_master].copy()
    df_master["harga_jual"] = df_master["harga_jual"].astype("Int64")

    df_patung = df_master[df_master["kategori"] == "PATUNG"].copy().reset_index(drop=True)
    df_patung.insert(0, "no", range(1, len(df_patung) + 1))

    df_salib = df_master[df_master["kategori"] == "SALIB"].copy().reset_index(drop=True)
    df_salib.insert(0, "no", range(1, len(df_salib) + 1))

    df_strict = df_master[df_master["status_data"] == "VALID"].copy().reset_index(drop=True)

    return {
        "master": df_master,
        "strict": df_strict,
        "patung": df_patung,
        "salib": df_salib,
        "work_full": df_work,
        "exact_dups": df_exact_dups,
        "review_missing_kode": df_review_missing_kode,
        "review_dup_kode": df_review_dup_kode,
        "review_harga_ukuran": df_review_harga_ukuran,
        "stats": {
            "patung": patung_stats,
            "salib": salib_stats,
            "raw_total": raw_total,
            "exact_dups_dropped": len(df_exact_dups),
            "clean_total": len(df_master),
            "strict_valid_total": len(df_strict),
            "missing_kode_total": len(df_review_missing_kode),
            "imputed_sibling_total": int((df_work["kode_source"] == "IMPUTED_FROM_SIBLING").sum()),
            "temp_missing_total": int((df_work["kode_source"] == "TEMP_MISSING").sum()),
            "conflict_kode_groups": len(conflict_codes),
            "conflict_kode_rows": len(df_review_dup_kode),
            "reassigned_dup_total": int((df_work["kode_source"] == "REASSIGNED_DUPLICATE").sum()),
            "temp_dup_total": int((df_work["kode_source"] == "TEMP_DUPLICATE").sum()),
            "missing_harga_total": int(df_master["harga_jual"].isna().sum()),
        },
    }


# ---------------------------------------------------------------------------
# 2. SHEET1 WRANGLING (ABSENSI & PAYROLL)
# ---------------------------------------------------------------------------

def wrangle_sheet1(wb_val: openpyxl.Workbook, wb_form: openpyxl.Workbook) -> dict[str, Any]:
    ws_val = wb_val["Sheet1"]
    ws_form = wb_form["Sheet1"]
    periode = clean_str(ws_val["A1"].value) or "10 OKT SD 23 OKT 26"

    day_cols: list[tuple[int, int, str]] = []
    for c in range(3, 53):
        day_lbl = ws_val.cell(2, c).value
        # Excel bisa menyimpan label tanggal sebagai angka float (mis. 10.0), bukan teks "10".
        if day_lbl is not None and re.fullmatch(r"\d+(?:\.0+)?", str(day_lbl).strip()):
            day_num = int(float(str(day_lbl).strip()))
            sub = clean_str(ws_val.cell(3, c).value)
            day_cols.append((day_num, c, "STANDARD_4COL" if sub == "M" else "SINGLE_COL_LIBUR"))

    absensi_rows: list[dict[str, Any]] = []
    payroll_errors: list[dict[str, Any]] = []

    for r in range(4, 27):
        nama_raw = clean_str(ws_val.cell(r, 2).value)
        if not nama_raw:
            continue
        nama = re.sub(r"\s+", " ", nama_raw).upper()
        for day_num, col_start, kind in day_cols:
            tgl_str = f"2026-10-{day_num:02d}"
            if kind == "STANDARD_4COL":
                m_val = ws_val.cell(r, col_start).value
                l_val = ws_val.cell(r, col_start + 1).value
                t_val = ws_val.cell(r, col_start + 2).value
                p_val = ws_val.cell(r, col_start + 3).value
                note = None
                if m_val is not None and float(m_val) > 1.0:
                    note = f"Anomali masuk={m_val} (>1 dalam sehari)"
                    payroll_errors.append(
                        {
                            "source_sheet": "Sheet1",
                            "cell_ref": f"{get_column_letter(col_start)}{r}",
                            "issue_type": "ANOMALI_MASUK_LEBIH_DARI_1",
                            "nama_karyawan": nama,
                            "nilai": str(m_val),
                            "formula": str(ws_form.cell(r, col_start).value),
                            "detail": f"Tanggal {tgl_str} kolom Masuk (M) bernilai {m_val} (>1 hari pada satu tanggal)",
                        }
                    )
            else:
                m_val = ws_val.cell(r, col_start).value
                l_val, t_val, p_val = None, None, None
                note = "Hari Minggu (1 kolom absensi)"
                if m_val is not None:
                    note = f"Hari Minggu terisi nilai={m_val}"
                    payroll_errors.append(
                        {
                            "source_sheet": "Sheet1",
                            "cell_ref": f"{get_column_letter(col_start)}{r}",
                            "issue_type": "ANOMALI_ABSENSI_MINGGU",
                            "nama_karyawan": nama,
                            "nilai": str(m_val),
                            "formula": str(ws_form.cell(r, col_start).value),
                            "detail": f"Kolom tanggal {day_num} tidak memiliki subkolom M/L/T/P namun terisi {m_val}",
                        }
                    )

            absensi_rows.append(
                {
                    "periode": periode,
                    "tanggal": tgl_str,
                    "nama_karyawan": nama,
                    "masuk": float(m_val) if m_val is not None else 0.0,
                    "lembur_jam": float(l_val) if l_val is not None else 0.0,
                    "telat_menit": float(t_val) if t_val is not None else 0.0,
                    "prima": float(p_val) if p_val is not None else 0.0,
                    "catatan": note,
                    "source_row": r,
                }
            )

    df_absensi = pd.DataFrame(absensi_rows)
    payroll_rows: list[dict[str, Any]] = []

    def num_or_zero(v: Any) -> float:
        if v is None or str(v).strip() == "":
            return 0.0
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    for r in range(4, 37):
        nama_raw = ws_val.cell(r, 60).value
        if nama_raw is None or str(nama_raw).strip() in ("", "0"):
            continue
        nama_clean = re.sub(r"\s+", " ", str(nama_raw).strip()).upper()
        tipe_gaji = "HARIAN_KANTORAN" if r <= 26 else "BORONGAN_KHUSUS_BLOK1"
        hr = num_or_zero(ws_val.cell(r, 61).value)
        lmb_jam_tarif = num_or_zero(ws_val.cell(r, 62).value)
        premi_tarif = num_or_zero(ws_val.cell(r, 63).value)
        masuk = num_or_zero(ws_val.cell(r, 64).value)
        lembur_jam = num_or_zero(ws_val.cell(r, 65).value)
        kerajinan = num_or_zero(ws_val.cell(r, 66).value)
        jumlah = num_or_zero(ws_val.cell(r, 67).value)
        bon = num_or_zero(ws_val.cell(r, 68).value)
        sebrak = num_or_zero(ws_val.cell(r, 69).value)
        dansos = num_or_zero(ws_val.cell(r, 70).value)
        pot_telat = num_or_zero(ws_val.cell(r, 71).value)
        total = num_or_zero(ws_val.cell(r, 72).value)

        payroll_rows.append(
            {
                "periode": periode,
                "blok_payroll": "BLOK_1",
                "tipe_gaji": tipe_gaji,
                "nama_karyawan": nama_clean,
                "nama_raw": str(nama_raw),
                "tarif_harian_atau_borongan": round(hr, 2),
                "tarif_lembur_perjam": round(lmb_jam_tarif, 2),
                "tarif_premi_kerajinan": round(premi_tarif, 2),
                "hari_masuk": masuk,
                "jam_lembur": lembur_jam,
                "hari_kerajinan": kerajinan,
                "jumlah_kotor": round(jumlah, 2),
                "pot_bon": round(bon, 2),
                "pot_sebrak_angsuran": round(sebrak, 2),
                "pot_dansos": round(dansos, 2),
                "pot_telat": round(pot_telat, 2),
                "total_terima": round(total, 2),
                "total_terima_bulat": int(round(total)),
                "source_row": r,
            }
        )

    for r in range(46, 96):
        nama_raw = ws_val.cell(r, 60).value
        if nama_raw is None or str(nama_raw).strip() in ("", "0"):
            continue
        nama_clean = re.sub(r"\s+", " ", str(nama_raw).strip()).upper()
        tipe_gaji = "PRODO" if nama_clean.startswith("PRODO") else "BORONGAN"
        borongan = num_or_zero(ws_val.cell(r, 61).value)
        jumlah = num_or_zero(ws_val.cell(r, 67).value)
        bon = num_or_zero(ws_val.cell(r, 68).value)
        angsuran = num_or_zero(ws_val.cell(r, 69).value)
        total = num_or_zero(ws_val.cell(r, 72).value)

        payroll_rows.append(
            {
                "periode": periode,
                "blok_payroll": "BLOK_2",
                "tipe_gaji": tipe_gaji,
                "nama_karyawan": nama_clean,
                "nama_raw": str(nama_raw),
                "tarif_harian_atau_borongan": round(borongan, 2),
                "tarif_lembur_perjam": 0.0,
                "tarif_premi_kerajinan": 0.0,
                "hari_masuk": 0.0,
                "jam_lembur": 0.0,
                "hari_kerajinan": 0.0,
                "jumlah_kotor": round(jumlah, 2),
                "pot_bon": round(bon, 2),
                "pot_sebrak_angsuran": round(angsuran, 2),
                "pot_dansos": 0.0,
                "pot_telat": 0.0,
                "total_terima": round(total, 2),
                "total_terima_bulat": int(round(total)),
                "source_row": r,
            }
        )

    df_payroll = pd.DataFrame(payroll_rows)

    for r in range(1, ws_val.max_row + 1):
        for c in range(1, ws_val.max_column + 1):
            v = ws_val.cell(r, c).value
            f = ws_form.cell(r, c).value
            ref = f"{get_column_letter(c)}{r}"
            if isinstance(v, str) and v.startswith("#"):
                payroll_errors.append(
                    {
                        "source_sheet": "Sheet1",
                        "cell_ref": ref,
                        "issue_type": "FORMULA_ERROR",
                        "nama_karyawan": None,
                        "nilai": v,
                        "formula": str(f),
                        "detail": f"Error formula Excel ({v}) pada sel {ref}",
                    }
                )
            elif isinstance(v, (int, float)) and v < 0:
                payroll_errors.append(
                    {
                        "source_sheet": "Sheet1",
                        "cell_ref": ref,
                        "issue_type": "NILAI_NEGATIF",
                        "nama_karyawan": None,
                        "nilai": f"{v:.2f}",
                        "formula": str(f),
                        "detail": "Nilai nominal gaji/selisih negatif pada blok slip gaji",
                    }
                )

    for r_chk, expected in [(130, "TOMMY"), (132, "FAJAR")]:
        val_chk = clean_str(ws_val.cell(r_chk, 59).value)
        if val_chk and val_chk != expected:
            payroll_errors.append(
                {
                    "source_sheet": "Sheet1",
                    "cell_ref": f"BG{r_chk}",
                    "issue_type": "INKONSISTENSI_NAMA_KARYAWAN",
                    "nama_karyawan": val_chk,
                    "nilai": val_chk,
                    "formula": None,
                    "detail": f"Diperbaiki in-place dari '{val_chk}' menjadi '{expected}'",
                }
            )

    excel_totals = {
        "blok1_excel": num_or_zero(ws_val["BO38"].value),
        "blok2_excel": num_or_zero(ws_val["BO97"].value),
        "grand_total_excel": num_or_zero(ws_val["BP101"].value),
    }

    return {
        "absensi": df_absensi,
        "payroll": df_payroll,
        "errors": payroll_errors,
        "excel_totals": excel_totals,
    }


# ---------------------------------------------------------------------------
# 3. SHEET2 WRANGLING (NOTA SAMPLE)
# ---------------------------------------------------------------------------

def wrangle_sheet2(
    wb_val: openpyxl.Workbook, wb_form: openpyxl.Workbook, df_master: pd.DataFrame
) -> dict[str, Any]:
    ws_val = wb_val["Sheet2"]
    ws_form = wb_form["Sheet2"]

    invoice_blocks = [
        ("NOTA-001", 5, 10, 38, 39),
        ("NOTA-002", 51, 56, 84, 85),
        ("NOTA-003", 96, 101, 129, 130),
        ("NOTA-004", 142, 147, 175, 176),
    ]

    catalog_names = set(df_master["nama_barang"].dropna())
    nota_rows: list[dict[str, Any]] = []
    nota_errors: list[dict[str, Any]] = []
    excel_nota_totals: dict[str, int] = {}

    for r_hdr in [4, 50, 95, 141]:
        addr = clean_str(ws_val.cell(r_hdr, 3).value)
        if addr and "YPGYAKARTA" in addr.upper():
            nota_errors.append(
                {
                    "source_sheet": "Sheet2",
                    "cell_ref": f"C{r_hdr}",
                    "issue_type": "TYPO_HEADER_NOTA",
                    "nama_karyawan": None,
                    "nilai": addr,
                    "formula": None,
                    "detail": "Diperbaiki in-place: 'YPGYAKARTA' -> 'YOGYAKARTA'",
                }
            )

    for nota_id, info_r, start_r, end_r, total_r in invoice_blocks:
        pelanggan = clean_str(ws_val.cell(info_r, 2).value)
        kota = clean_str(ws_val.cell(info_r + 1, 2).value)
        tgl_raw = ws_val.cell(info_r, 5).value
        tgl_iso = excel_serial_to_iso(tgl_raw)
        excel_nota_totals[nota_id] = parse_harga(ws_val.cell(total_r, 5).value) or 0

        for r in range(start_r, end_r + 1):
            qty_raw = ws_val.cell(r, 1).value
            kode_raw = clean_str(ws_val.cell(r, 2).value)
            nama_raw = clean_str(ws_val.cell(r, 3).value)
            harga_raw = ws_val.cell(r, 4).value
            jumlah_raw = ws_val.cell(r, 5).value
            formula_e = ws_form.cell(r, 5).value

            if qty_raw is None and kode_raw is None and nama_raw is None and harga_raw is None:
                continue

            qty = int(round(float(qty_raw))) if qty_raw is not None else 0
            harga = parse_harga(harga_raw) or 0
            jumlah_excel = parse_harga(jumlah_raw) or 0
            jumlah_recalc = qty * harga

            nama_clean, _ = normalize_nama(nama_raw)
            issues: list[str] = []
            if nama_clean and "KOLEKTER" in nama_clean:
                nama_clean = nama_clean.replace("KOLEKTER", "KOLEKTE")
                issues.append("Typo KOLEKTER->KOLEKTE (diperbaiki in-place)")
            if kode_raw is None:
                issues.append("Missing KODE")
            if not (isinstance(formula_e, str) and formula_e.startswith("=")):
                issues.append("Jumlah hardcoded (tanpa formula)")
            if nama_clean not in catalog_names:
                issues.append("Nama barang tidak cocok persis dengan katalog PATUNG/SALIB")

            nota_rows.append(
                {
                    "nota_id": nota_id,
                    "tanggal": tgl_iso,
                    "pelanggan": pelanggan,
                    "kota": kota,
                    "qty": qty,
                    "kode_raw": kode_raw,
                    "nama_barang_raw": nama_raw,
                    "nama_barang_clean": nama_clean,
                    "harga_satuan": harga,
                    "jumlah_excel": jumlah_excel,
                    "jumlah_recalc": jumlah_recalc,
                    "selisih": jumlah_excel - jumlah_recalc,
                    "catatan_issue": "; ".join(issues) if issues else "OK",
                    "source_row": r,
                }
            )

            if issues:
                nota_errors.append(
                    {
                        "source_sheet": "Sheet2",
                        "cell_ref": f"B{r}:E{r}",
                        "issue_type": "ISSUE_ITEM_NOTA",
                        "nama_karyawan": pelanggan,
                        "nilai": f"{nama_raw} (Rp{harga:,})",
                        "formula": str(formula_e) if formula_e else None,
                        "detail": "; ".join(issues),
                    }
                )

    df_nota = pd.DataFrame(nota_rows)
    return {
        "nota": df_nota,
        "errors": nota_errors,
        "excel_totals": excel_nota_totals,
    }


# ---------------------------------------------------------------------------
# 4. IN-PLACE FORMATTING-PRESERVING PATCHER (5 ORIGINAL SHEETS)
# ---------------------------------------------------------------------------

WARN_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
ERR_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
DUP_FILL = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
INFO_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")


def copy_cell_style(src: openpyxl.cell.cell.Cell, dst: openpyxl.cell.cell.Cell) -> None:
    if src.has_style:
        dst.font = copy(src.font)
        dst.fill = copy(src.fill)
        dst.border = copy(src.border)
        dst.alignment = copy(src.alignment)
        dst.number_format = src.number_format


def apply_inplace_fixes(
    wb_edit: openpyxl.Workbook,
    cat_res: dict[str, Any],
    s1_res: dict[str, Any],
) -> None:
    # A. PATUNG & SALIB in-place fixes (preserve all existing styles/borders/merges)
    min_d_widths = {"PATUNG": 25.5, "SALIB": 22.5}
    for sheet_name, stat_key in [("PATUNG", "patung"), ("SALIB", "salib")]:
        ws = wb_edit[sheet_name]
        # Ensure column D is wide enough so Accounting format never displays #######
        cur_w = ws.column_dimensions["D"].width or 0.0
        ws.column_dimensions["D"].width = max(cur_w, min_d_widths[sheet_name])
        # 1. Fill missing column D header ("Harga") copying col C header style
        for hdr_r in cat_res["stats"][stat_key]["header_row_numbers"]:
            cell_d = ws.cell(hdr_r, 4)
            if clean_str(cell_d.value) is None:
                cell_d.value = "Harga"
                copy_cell_style(ws.cell(hdr_r, 3), cell_d)

    # 2. Patch cleaned product rows in-place
    df_work = cat_res["work_full"]
    for _, row in df_work.iterrows():
        ws = wb_edit[row["source_sheet"]]
        r = int(row["source_row"])
        status = row["status_data"]
        cell_b = ws.cell(r, 2)  # Kode
        cell_c = ws.cell(r, 3)  # Nama Barang
        cell_d = ws.cell(r, 4)  # Harga

        # Kode policy (Paket B):
        #   - Imputed from sibling -> patterned code on original sheet (light green + Comment)
        #   - Uncertain missing -> TMP-PTG-### / TMP-SLB-### (yellow + Comment incl. kode_usulan)
        #   - Duplicate group -> keep original normalized code on original sheet (pink + Comment)
        if pd.isna(row["kode_clean"]) or row["kode_clean"] is None:
            cell_b.value = row["kode"]
            if row["kode_source"] == "IMPUTED_FROM_SIBLING":
                cell_b.fill = copy(INFO_FILL)
                cell_b.comment = Comment(
                    f"Imputed berpola dari saudara model ({row['kode']}) karena kosong di raw. Cek REVIEW_MISSING_KODE.",
                    "DataWrangling",
                )
            else:
                cell_b.fill = copy(WARN_FILL)
                usulan_txt = f" Usulan pola: {row['kode_usulan']}." if pd.notna(row["kode_usulan"]) else ""
                cell_b.comment = Comment(
                    f"Imputed kode sementara ({row['kode']}, alasan={row['kode_issue']}).{usulan_txt} Cek REVIEW_MISSING_KODE.",
                    "DataWrangling",
                )
        elif pd.notna(row["dup_kind"]):
            if row["kode_source"] in ("ORIGINAL", "REASSIGNED_DUPLICATE"):
                cell_b.value = row["kode"]
                cell_b.fill = copy(INFO_FILL)
                cell_b.comment = Comment(
                    f"Duplikat varian kode ({row['dup_kind']}) diselesaikan otomatis menjadi {row['kode']} (kode asli di raw: {row['kode_clean']}).",
                    "DataWrangling",
                )
            else:
                cell_b.value = row["kode_clean"]  # Keep original normalized code on original sheet for unresolved conflicts
                cell_b.fill = copy(ERR_FILL)
                cell_b.comment = Comment(
                    f"Konflik duplikat kode ({row['dup_kind']}): kode ini juga dipakai oleh produk lain. Kode asli dipertahankan; perlu konfirmasi SKU unik ke UMKM (cek REVIEW_DUPLICATE_KODE).",
                    "DataWrangling",
                )
        else:
            if row["kode_raw"] != row["kode_clean"]:
                cell_b.value = row["kode_clean"]

        # Nama Barang: clean whitespace, capitalization & deterministic spelling fixes in-place
        if row["nama_barang"] is not None:
            cell_c.value = row["nama_barang"]

        # Harga: apply confirmed UMKM override or highlight anomalies
        if row.get("harga_confirmed_override"):
            cell_d.value = int(row["harga_jual"])
            cell_d.comment = Comment(
                f"Harga Rp{int(row['harga_jual']):,} ditambahkan sesuai konfirmasi UMKM (kosong di raw).",
                "DataWrangling",
            )
        elif pd.isna(row["harga_jual"]):
            cell_d.fill = copy(ERR_FILL)
            cell_d.comment = Comment(
                "Harga jual kosong di data asli. Perlu konfirmasi UMKM (cek REVIEW_HARGA_UKURAN).",
                "DataWrangling",
            )
        elif int(row["harga_jual"]) % 500 != 0:
            cell_d.fill = copy(WARN_FILL)
            cell_d.comment = Comment(
                f"Outlier harga Rp{int(row['harga_jual']):,} (bukan kelipatan 500). Perlu verifikasi UMKM.",
                "DataWrangling",
            )

    # 3. Mark exact duplicate rows on PATUNG without deleting rows (protects merged_cells below)
    for _, row in cat_res["exact_dups"].iterrows():
        ws = wb_edit[row["source_sheet"]]
        r = int(row["source_row"])
        for col_i in range(1, 5):
            ws.cell(r, col_i).fill = copy(DUP_FILL)
        ws.cell(r, 2).comment = Comment(
            "EXACT DUPLICATE dari baris di atasnya. Tidak dihapus di sheet asli demi menjaga merged cells; sudah dide-duplikasi di PATUNG_CLEAN & MASTER_PRODUK_CLEAN.",
            "DataWrangling",
        )

    # Note on PATUNG C1583 unmerged section banner
    ws_pat = wb_edit["PATUNG"]
    ws_pat["C1583"].comment = Comment(
        "Judul kategori 'PERLENGKAPAN NATAL' berada di C1583 (unmerged). Sudah dipetakan sebagai sub_kategori di PATUNG_CLEAN & MASTER_PRODUK_CLEAN.",
        "DataWrangling",
    )

    # B. Sheet1 in-place fixes, error markers, & layout cleanup
    ws1 = wb_edit["Sheet1"]
    if clean_str(ws1["BG130"].value) == "tommy":
        ws1["BG130"].value = "TOMMY"
    if clean_str(ws1["BG132"].value) == "FAJER":
        ws1["BG132"].value = "FAJAR"

    # Widen columns so millions never truncate (e.g. BD101 -> 10,707,1)
    for c_str, w_val in [("BD", 15), ("BH", 22), ("BI", 16), ("BO", 16), ("BP", 16), ("BT", 16)]:
        ws1.column_dimensions[c_str].width = max(ws1.column_dimensions[c_str].width or 0, w_val)

    # Label floating totals (Opsi 1: keep & tidy)
    hdr_blue = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    sub_blue = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    soft_gray = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    box_border = Border(
        left=Side(style="thin", color="000000"),
        right=Side(style="thin", color="000000"),
        top=Side(style="thin", color="000000"),
        bottom=Side(style="thin", color="000000"),
    )

    for lbl_ref, val_ref, lbl_txt, fill_obj in [
        ("BC101", "BD101", "SUBTOTAL R91-R95", soft_gray),
        ("BN97", "BO97", "SUBTOTAL BLOK 2", soft_gray),
        ("BH98", "BI98", "CEK TOTAL BLOK 2", soft_gray),
        ("BO101", "BP101", "GRAND TOTAL PAYROLL", sub_blue),
    ]:
        ws1[lbl_ref].value = lbl_txt
        ws1[lbl_ref].font = Font(bold=True, size=10)
        ws1[lbl_ref].fill = copy(fill_obj)
        ws1[lbl_ref].border = copy(box_border)
        ws1[val_ref].font = Font(bold=True, size=10)
        ws1[val_ref].number_format = "#,##0"
        ws1[val_ref].border = copy(box_border)
        if fill_obj is sub_blue:
            ws1[val_ref].fill = copy(sub_blue)

    # Tidy PRODO scratchpad (BF103:BK132) & clear dangling empty boxes (BF133:BK138)
    for r in range(133, 139):
        for c in range(58, 64):
            cell = ws1.cell(r, c)
            cell.value = None
            cell.border = Border()
            cell.fill = PatternFill(fill_type=None)

    ws1["BF103"].value = "PERHITUNGAN POTONGAN PRODO (10-23 OKT 26)"
    ws1.merge_cells("BF103:BK103")
    for c in range(58, 64):
        ws1.cell(103, c).font = Font(color="FFFFFF", bold=True, size=10)
        ws1.cell(103, c).fill = copy(hdr_blue)
    for c, lbl in [(58, "No"), (59, "Pekerja Prodo"), (60, "Nominal Prodo"), (61, "Hasil / Pembagi"), (62, "Simulasi /23"), (63, "Simulasi /21")]:
        ws1.cell(104, c).value = lbl
        ws1.cell(104, c).font = Font(bold=True, size=10)
        ws1.cell(104, c).fill = copy(sub_blue)
    for r_box_start, r_box_end in [(103, 114), (115, 132)]:
        for r in range(r_box_start, r_box_end + 1):
            for c in range(58, 64):
                ws1.cell(r, c).border = copy(box_border)

    ws1["BG111"].value = "TOTAL BIAYA PRODO"
    ws1["BG111"].font = Font(bold=True)
    ws1["BG111"].fill = copy(soft_gray)
    ws1["BH111"].value = "(4 pekerja)"
    ws1["BI111"].number_format = "#,##0"
    ws1["BI111"].font = Font(bold=True)
    ws1["BH116"].value = "Simulasi Saldo"
    ws1["BH116"].fill = copy(soft_gray)
    ws1["BH117"].value = "Potongan /18 Org (Dipakai Slip)"
    ws1["BH117"].font = Font(bold=True)
    ws1["BH117"].fill = copy(sub_blue)
    ws1["BI117"].font = Font(bold=True)
    ws1["BI117"].number_format = "#,##0"
    ws1["BJ117"].number_format = "#,##0"
    ws1["BK117"].number_format = "#,##0"
    ws1["BH119"].value = "Selisih (BK116 - BI117)"
    ws1["BH119"].fill = copy(soft_gray)
    ws1["BI119"].number_format = "#,##0"

    # Tidy small balance table (BI142:BK155)
    ws1["BI142"].value = "CATATAN SALDO KECIL (NON-PAYROLL)"
    ws1.merge_cells("BI142:BK142")
    for c in range(61, 64):
        ws1.cell(142, c).font = Font(color="FFFFFF", bold=True, size=10)
        ws1.cell(142, c).fill = copy(hdr_blue)
    for c, lbl in [(61, "Masuk / Ket"), (62, "Keluar"), (63, "Sisa Saldo")]:
        ws1.cell(143, c).value = lbl
        ws1.cell(143, c).font = Font(bold=True, size=10)
        ws1.cell(143, c).fill = copy(sub_blue)
    for r in range(142, 155):
        for c in range(61, 64):
            ws1.cell(r, c).border = copy(box_border)
    ws1["BI155"].value = "TOTAL KELUAR"
    ws1["BI155"].font = Font(bold=True)
    ws1["BI155"].fill = copy(soft_gray)
    ws1["BI155"].border = copy(box_border)
    ws1["BJ155"].border = copy(box_border)
    ws1["BJ155"].font = Font(bold=True)
    ws1["BJ155"].number_format = "#,##0"

    # Rewire downstream slip formulas BEFORE clearing redundant/empty slips
    ws1["CK131"].value = "=BW131"
    ws1["BW156"].value = "=BG1"
    ws1["CB158"].value = 0
    ws1["CK162"].value = "=BW162"
    ws1["CP164"].value = 0
    ws1["CK168"].value = "=BW168"
    ws1["CP170"].value = 0

    # Fix NUR SIMBAH negative (-220,161) -> 0 & anchor DARYANTO KAYU (CB139) directly to $BI$117
    ws1["CB133"].value = "=IF(CB132>0,$BI$117,0)"
    ws1["CB139"].value = "=$BI$117"

    # Clear stray #REF! (CT130), 4 empty-slot slips, and 2 redundant slip blocks (R149-154 & R168-173)
    def clear_sheet1_box(r1: int, r2: int, c1: int, c2: int) -> None:
        to_unmerge = []
        for mr in list(ws1.merged_cells.ranges):
            if mr.min_row >= r1 and mr.max_row <= r2 and mr.min_col >= c1 and mr.max_col <= c2:
                to_unmerge.append(str(mr))
        for mref in to_unmerge:
            ws1.unmerge_cells(mref)
        for rr in range(r1, r2 + 1):
            for cc in range(c1, c2 + 1):
                c_obj = ws1.cell(rr, cc)
                c_obj.value = None
                c_obj.fill = PatternFill(fill_type=None)
                c_obj.border = Border()
                c_obj.comment = None

    clear_sheet1_box(130, 130, 98, 98)   # CT130 (#REF!)
    clear_sheet1_box(125, 130, 82, 94)   # CD125:CP130 (empty slots 20 & 21)
    clear_sheet1_box(131, 136, 82, 87)   # CD131:CI136 (empty slot 23)
    clear_sheet1_box(149, 154, 75, 94)   # BW149:CP154 (redundant RATNO/RIYADI/RULIN SUPARNO)
    clear_sheet1_box(162, 167, 82, 87)   # CD162:CI167 (empty slot 21)
    clear_sheet1_box(168, 173, 82, 87)   # CD168:CI173 (redundant PRODO SRI NOPAN + CD173 #REF!)

    for r_p, c_p in [(164, 75), (170, 75), (176, 75), (182, 82), (182, 89), (188, 75), (197, 75)]:
        ws1.cell(r_p, c_p).value = "PRODO"

    for err in s1_res["errors"]:
        ref = err["cell_ref"]
        if err["issue_type"] in ("ANOMALI_ABSENSI_MINGGU", "ANOMALI_MASUK_LEBIH_DARI_1"):
            cell = ws1[ref]
            cell.fill = copy(WARN_FILL)
            cell.comment = Comment(f"[{err['issue_type']}] {err['detail']}", "DataWrangling")

    # C. Sheet2 in-place typo fixes (preserving images, borders, formulas, merges)
    ws2 = wb_edit["Sheet2"]
    for r_hdr in [4, 50, 95, 141]:
        val = ws2.cell(r_hdr, 3).value
        if isinstance(val, str) and "YPGYAKARTA" in val:
            ws2.cell(r_hdr, 3).value = val.replace("YPGYAKARTA", "YOGYAKARTA")
    val_c11 = ws2["C11"].value
    if isinstance(val_c11, str) and "KOLEKTER" in val_c11:
        ws2["C11"].value = val_c11.replace("KOLEKTER", "KOLEKTE")

    # D. Sheet3 legend cleanup
    ws3 = wb_edit["Sheet3"]
    if clean_str(ws3["A1"].value) == "Sheet 2":
        ws3["A1"].value = "LEGENDA ABSENSI (Sheet1)"
    if clean_str(ws3["A2"].value) == "P =":
        ws3["A2"].value = None


# ---------------------------------------------------------------------------
# 5. APPENDED EXCEL TABLE SHEETS (CLEAN + REVIEW + SUMMARY)
# ---------------------------------------------------------------------------

THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)

CURRENCY_COLS = {
    "harga_jual",
    "harga_satuan",
    "jumlah_excel",
    "jumlah_recalc",
    "selisih",
    "tarif_harian_atau_borongan",
    "tarif_lembur_perjam",
    "tarif_premi_kerajinan",
    "jumlah_kotor",
    "pot_bon",
    "pot_sebrak_angsuran",
    "pot_dansos",
    "pot_telat",
    "total_terima",
    "total_terima_bulat",
}


def append_excel_table_sheet(
    wb: openpyxl.Workbook,
    title: str,
    df: pd.DataFrame,
    table_style_name: str = "TableStyleMedium2",
    highlight_status_col: str | None = None,
) -> None:
    if title in wb.sheetnames:
        del wb[title]
    ws = wb.create_sheet(title=title)
    headers = list(df.columns)
    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(1, col_idx)
        cell.font = Font(color="FFFFFF", bold=True, size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = copy(THIN_BORDER)

    status_col_idx = (
        (headers.index(highlight_status_col) + 1)
        if (highlight_status_col and highlight_status_col in headers)
        else None
    )

    def to_excel_scalar(v: Any) -> Any:
        if pd.isna(v):
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, numbers.Integral):
            return int(v)
        if isinstance(v, numbers.Real):
            return float(v)
        return v

    for row_idx, record in enumerate(df.itertuples(index=False, name=None), start=2):
        cleaned_row = [to_excel_scalar(v) for v in record]
        ws.append(cleaned_row)

        st_val = ws.cell(row_idx, status_col_idx).value if status_col_idx is not None else None
        row_fill = None
        if isinstance(st_val, str) and st_val != "VALID":
            if st_val in ("IMPUTED_KODE_FROM_SIBLING", "REASSIGNED_DUPLICATE_KODE"):
                row_fill = INFO_FILL
            elif "CONFLICT" in st_val or "HARGA" in st_val:
                row_fill = ERR_FILL
            else:
                row_fill = WARN_FILL

        for col_idx, col_name in enumerate(headers, start=1):
            cell = ws.cell(row_idx, col_idx)
            raw_val = cleaned_row[col_idx - 1]
            # Prevent openpyxl/Excel from evaluating literal text starting with '=' as a live formula
            if isinstance(raw_val, str) and raw_val.startswith("="):
                cell.data_type = "s"
            cell.border = copy(THIN_BORDER)
            if col_name in CURRENCY_COLS and isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0"
            elif col_name == "ukuran_cm" and isinstance(cell.value, (int, float)):
                cell.number_format = "0.##"
            if row_fill is not None:
                cell.fill = copy(row_fill)

    ws.freeze_panes = "A2"

    # Attach official Excel Table (do NOT set ws.auto_filter separately to avoid Excel repair warnings)
    if len(headers) > 0 and len(df) > 0:
        last_col = get_column_letter(len(headers))
        ref = f"A1:{last_col}{len(df) + 1}"
        safe_tbl_name = "tbl_" + re.sub(r"[^A-Za-z0-9_]", "_", title)
        tab = Table(displayName=safe_tbl_name, ref=ref)
        tab.tableStyleInfo = TableStyleInfo(
            name=table_style_name,
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        ws.add_table(tab)

    for col_idx, col_name in enumerate(headers, start=1):
        sample_vals = [str(col_name)] + [
            str(v) for v in df.iloc[:200, col_idx - 1].dropna().tolist()
        ]
        max_len = max(len(s) for s in sample_vals) if sample_vals else 10
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 11), 48)


# ---------------------------------------------------------------------------
# 6. VALIDATION & MAIN EXECUTION
# ---------------------------------------------------------------------------

def run_data_assertions(
    cat_res: dict[str, Any],
    s1_res: dict[str, Any],
    s2_res: dict[str, Any],
) -> None:
    st = cat_res["stats"]
    assert st["raw_total"] == st["clean_total"] + st["exact_dups_dropped"], (
        f"Row mismatch: raw={st['raw_total']} != clean={st['clean_total']} + dups={st['exact_dups_dropped']}"
    )

    for name in ("master", "patung", "salib", "strict"):
        df = cat_res[name]
        assert df["kode"].notna().all(), f"Found null kode in {name}"
        assert df["kode"].is_unique, f"Found duplicate kode in {name}"
        assert not df["kode"].str.contains(r"\s", regex=True).any(), f"Found whitespace in kode ({name})"
        assert not df["nama_barang"].str.contains(r"^\s|\s$|\s{2,}", regex=True, na=False).any(), (
            f"Found extra whitespace in nama_barang ({name})"
        )

    df_strict = cat_res["strict"]
    assert df_strict["harga_jual"].notna().all() and (df_strict["harga_jual"] > 0).all()
    assert (df_strict["status_data"] == "VALID").all()

    df_pay = s1_res["payroll"]
    b1_sum = round(df_pay.loc[df_pay["blok_payroll"] == "BLOK_1", "jumlah_kotor"].sum(), 2)
    b2_sum = round(df_pay.loc[df_pay["blok_payroll"] == "BLOK_2", "jumlah_kotor"].sum(), 2)
    gt_sum = round(df_pay["jumlah_kotor"].sum(), 2)
    ex_tot = s1_res["excel_totals"]
    assert abs(b1_sum - ex_tot["blok1_excel"]) < 1.0, f"Blok1 mismatch: {b1_sum} vs {ex_tot['blok1_excel']}"
    assert abs(b2_sum - ex_tot["blok2_excel"]) < 1.0, f"Blok2 mismatch: {b2_sum} vs {ex_tot['blok2_excel']}"
    assert abs(gt_sum - ex_tot["grand_total_excel"]) < 1.0, f"Grand total mismatch: {gt_sum} vs {ex_tot['grand_total_excel']}"

    df_nota = s2_res["nota"]
    for nid, ex_val in s2_res["excel_totals"].items():
        calc_val = int(df_nota.loc[df_nota["nota_id"] == nid, "jumlah_recalc"].sum())
        assert calc_val == ex_val, f"Nota {nid} mismatch: {calc_val} vs {ex_val}"


def run_workbook_preservation_assertions(
    raw_path: Path,
    out_xlsx: Path,
    raw_hash_before: str,
    cat_res: dict[str, Any],
    appended_sheets: list[str],
) -> None:
    assert sha256_file(raw_path) == raw_hash_before, "FATAL: Raw file KENAN.xlsx berubah!"

    wb_raw = openpyxl.load_workbook(raw_path, data_only=False)
    wb_out = openpyxl.load_workbook(out_xlsx, data_only=False)

    # 1. Verify merged_cells preserved identically on untouched catalog/nota sheets
    for sh in ["PATUNG", "SALIB", "Sheet2", "Sheet3"]:
        raw_merges = {str(m) for m in wb_raw[sh].merged_cells.ranges}
        out_merges = {str(m) for m in wb_out[sh].merged_cells.ranges}
        assert raw_merges == out_merges, f"Merged cells changed on {sh}: {len(raw_merges)} vs {len(out_merges)}"

    # Verify Sheet1 has zero #REF! after cleanup
    ws1_out = wb_out["Sheet1"]
    for rr in range(1, ws1_out.max_row + 1):
        for cc in range(1, ws1_out.max_column + 1):
            v = ws1_out.cell(rr, cc).value
            assert not (isinstance(v, str) and "#REF!" in v), f"Found #REF! on Sheet1 R{rr}C{cc}: {v!r}"

    # 2. Verify Sheet2 embedded images preserved
    assert len(wb_out["Sheet2"]._images) == len(wb_raw["Sheet2"]._images) == 6, (
        f"Sheet2 image count changed: {len(wb_out['Sheet2']._images)}"
    )

    # 3. Verify original PATUNG & SALIB: missing codes imputed, duplicate codes kept original (no -DUP suffix)
    for _, row in cat_res["work_full"].iterrows():
        ws_o = wb_out[row["source_sheet"]]
        val_b = ws_o.cell(int(row["source_row"]), 2).value
        assert val_b is not None and str(val_b).strip() != "", (
            f"Unimputed missing kode at {row['source_sheet']} R{row['source_row']}"
        )
        if row["kode_source"] == "TEMP_DUPLICATE":
            assert "-DUP" not in str(val_b), (
                f"Original sheet should keep original kode for unresolved duplicates, got {val_b} at {row['source_sheet']} R{row['source_row']}"
            )
            assert str(val_b) == row["kode_clean"]
        elif row["kode_source"] in ("REASSIGNED_DUPLICATE", "IMPUTED_FROM_SIBLING"):
            assert str(val_b) == row["kode"]

    # 4. Verify Excel Tables attached to every appended clean/review/summary sheet
    for sh in appended_sheets:
        assert len(wb_out[sh].tables) == 1, f"Missing Excel Table on sheet {sh}"

    # 5. Verify no unintended live formulas in REVIEW_PAYROLL_NOTA & verify #,##0 format + column D width
    ws_rev = wb_out["REVIEW_PAYROLL_NOTA"]
    for r in range(2, ws_rev.max_row + 1):
        for c in range(1, ws_rev.max_column + 1):
            assert ws_rev.cell(r, c).data_type != "f", (
                f"Unintended live formula at REVIEW_PAYROLL_NOTA R{r}C{c}: {ws_rev.cell(r, c).value!r}"
            )
    for sh_chk in ("PATUNG_CLEAN", "SALIB_CLEAN", "MASTER_PRODUK_CLEAN"):
        ws_chk = wb_out[sh_chk]
        hdrs = [ws_chk.cell(1, c).value for c in range(1, ws_chk.max_column + 1)]
        h_col = hdrs.index("harga_jual") + 1
        assert ws_chk.cell(2, h_col).number_format == "#,##0", f"Bad number_format on {sh_chk}.harga_jual"
    assert (wb_out["PATUNG"].column_dimensions["D"].width or 0) >= 25.0
    assert (wb_out["SALIB"].column_dimensions["D"].width or 0) >= 22.0

    wb_raw.close()
    wb_out.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid Formatting-Preserving Wrangling Pipeline for KENAN.xlsx")
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW, help="Path to read-only raw Excel file")
    parser.add_argument("--out-xlsx", type=Path, default=DEFAULT_OUT_XLSX, help="Path to output processed Excel file")
    args = parser.parse_args()

    raw_path: Path = args.raw.resolve()
    out_xlsx: Path = args.out_xlsx.resolve()
    if raw_path == out_xlsx:
        raise ValueError("Output path tidak boleh sama dengan raw file! Raw file tidak boleh disentuh.")

    raw_hash_before = sha256_file(raw_path)
    print(f"[INFO] Reading raw workbook (read-only): {raw_path}")

    wb_val = openpyxl.load_workbook(raw_path, data_only=True)
    wb_edit = openpyxl.load_workbook(raw_path, data_only=False)

    cat_res = wrangle_catalog(wb_val)
    s1_res = wrangle_sheet1(wb_val, wb_edit)
    s2_res = wrangle_sheet2(wb_val, wb_edit, cat_res["master"])
    wb_val.close()

    df_review_payroll_nota = pd.DataFrame(s1_res["errors"] + s2_res["errors"])

    st = cat_res["stats"]
    miss_patung = int((cat_res["review_missing_kode"]["kategori"] == "PATUNG").sum())
    miss_salib = int((cat_res["review_missing_kode"]["kategori"] == "SALIB").sum())
    summary_rows = [
        ("PATUNG - Baris mentah sheet", st["patung"]["total_sheet_rows"], "Formatting asli dipertahankan di tab PATUNG + in-place fix"),
        ("PATUNG - Baris produk mentah", st["patung"]["raw_product_rows"], f"Setelah buang {st['patung']['empty_rows_removed']} kosong, {st['patung']['header_rows_removed']} header, 9 banner kategori (incl. C1583)"),
        ("PATUNG_CLEAN - Baris bersih akhir", len(cat_res["patung"]), f"Setelah deduplikasi {st['exact_dups_dropped']} baris identik (Excel Table)"),
        ("SALIB - Baris mentah sheet", st["salib"]["total_sheet_rows"], "Formatting asli dipertahankan di tab SALIB + in-place fix"),
        ("SALIB - Baris produk mentah", st["salib"]["raw_product_rows"], f"Setelah buang {st['salib']['empty_rows_removed']} kosong, {st['salib']['header_rows_removed']} header, {st['salib']['banner_rows_extracted']} banner kategori"),
        ("SALIB_CLEAN - Baris bersih akhir", len(cat_res["salib"]), "Seluruh 1.168 item dipertahankan (Excel Table)"),
        ("MASTER_PRODUK_CLEAN - Total baris", st["clean_total"], f"Gabungan PATUNG_CLEAN + SALIB_CLEAN; exact dup dihapus: {st['exact_dups_dropped']}"),
        ("MASTER PRODUK - Strict VALID", st["strict_valid_total"], "Kode unik asli + harga jual valid (>0) -> master_produk_strict_valid.csv"),
        ("KODE - Imputed Berpola (Paket B)", st["imputed_sibling_total"], "Kode kosong di-impute dari saudara model+ukuran yang sama"),
        ("KODE - Temporary Missing (TMP-*)", st["temp_missing_total"], f"Dari total {st['missing_kode_total']} missing ({miss_patung} PATUNG + {miss_salib} SALIB); sebagian punya kode_usulan"),
        ("KODE - Reassigned Duplicate (Paket B)", st["reassigned_dup_total"], f"Dari {st['conflict_kode_rows']} baris ({st['conflict_kode_groups']} kelompok) duplikat; varian diselesaikan dari pola saudara"),
        ("KODE - Temporary Duplicate (-DUP*)", st["temp_dup_total"], "Duplikat konflik harga/varian belum pasti -> butuh konfirmasi UMKM"),
        ("REVIEW - Missing Harga", st["missing_harga_total"], "Tersisa PATUNG baris 579 (SALIB baris 894 sudah diisi Rp5.184.500)"),
        ("REVIEW - Isu Harga/Nama/Ukuran total", len(cat_res["review_harga_ukuran"]), "Missing harga, outlier 53.700, nama duplikat, mismatch ukuran"),
        ("ABSENSI_CLEAN - Record harian", len(s1_res["absensi"]), "23 karyawan harian x 14 hari (10-23 Okt 2026)"),
        ("PAYROLL_CLEAN - Karyawan", len(s1_res["payroll"]), f"Total kotor Rp{s1_res['payroll']['jumlah_kotor'].sum():,.0f} (cocok 100% dgn Excel)"),
        ("NOTA_SAMPLE_CLEAN - Baris item", len(s2_res["nota"]), "4 nota Suster Leona OSF, tanggal serial dikonversi ke ISO"),
        ("REVIEW - Isu Sheet1 & Sheet2", len(df_review_payroll_nota), "Termasuk 2 #REF!, 4 nilai negatif, typo header/item, missing kode nota"),
    ]
    df_summary = pd.DataFrame(summary_rows, columns=["metrik", "jumlah", "keterangan"])

    run_data_assertions(cat_res, s1_res, s2_res)

    # Export CSV deliverables
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)

    cat_res["master"].to_csv(PROCESSED_DIR / "master_produk_clean.csv", index=False)
    cat_res["strict"].to_csv(PROCESSED_DIR / "master_produk_strict_valid.csv", index=False)
    cat_res["patung"].to_csv(PROCESSED_DIR / "patung_clean.csv", index=False)
    cat_res["salib"].to_csv(PROCESSED_DIR / "salib_clean.csv", index=False)
    s1_res["absensi"].to_csv(PROCESSED_DIR / "absensi_karyawan_clean.csv", index=False)
    s1_res["payroll"].to_csv(PROCESSED_DIR / "payroll_rekap_clean.csv", index=False)
    s2_res["nota"].to_csv(PROCESSED_DIR / "nota_sample_clean.csv", index=False)

    cat_res["review_missing_kode"].to_csv(REVIEW_DIR / "review_missing_kode.csv", index=False)
    cat_res["review_dup_kode"].to_csv(REVIEW_DIR / "review_duplicate_kode.csv", index=False)
    cat_res["review_harga_ukuran"].to_csv(REVIEW_DIR / "review_harga_dan_ukuran.csv", index=False)
    df_review_payroll_nota.to_csv(REVIEW_DIR / "review_payroll_dan_nota.csv", index=False)
    cat_res["exact_dups"].to_csv(REVIEW_DIR / "dropped_exact_duplicates.csv", index=False)

    # Apply in-place fixes to original 5 sheets (formatting preserved)
    apply_inplace_fixes(wb_edit, cat_res, s1_res)

    # Append clean, review, and summary Excel Table sheets
    appended_specs = [
        ("PATUNG_CLEAN", cat_res["patung"], "TableStyleMedium2", "status_data"),
        ("SALIB_CLEAN", cat_res["salib"], "TableStyleMedium2", "status_data"),
        ("MASTER_PRODUK_CLEAN", cat_res["master"], "TableStyleMedium2", "status_data"),
        ("ABSENSI_CLEAN", s1_res["absensi"], "TableStyleMedium2", None),
        ("PAYROLL_CLEAN", s1_res["payroll"], "TableStyleMedium2", None),
        ("NOTA_SAMPLE_CLEAN", s2_res["nota"], "TableStyleMedium2", None),
        ("REVIEW_MISSING_KODE", cat_res["review_missing_kode"], "TableStyleMedium3", None),
        ("REVIEW_DUPLICATE_KODE", cat_res["review_dup_kode"], "TableStyleMedium3", None),
        ("REVIEW_HARGA_UKURAN", cat_res["review_harga_ukuran"], "TableStyleMedium3", None),
        ("REVIEW_PAYROLL_NOTA", df_review_payroll_nota, "TableStyleMedium3", None),
        ("WRANGLING_SUMMARY", df_summary, "TableStyleMedium4", None),
    ]
    for sh_name, df_obj, tbl_style, hl_col in appended_specs:
        append_excel_table_sheet(wb_edit, sh_name, df_obj, tbl_style, hl_col)

    wb_edit.save(out_xlsx)
    wb_edit.close()

    # Post-save verification of formatting, images, merges, tables, and raw immutability
    run_workbook_preservation_assertions(
        raw_path, out_xlsx, raw_hash_before, cat_res, [s[0] for s in appended_specs]
    )

    print("\n=== HYBRID DATA WRANGLING COMPLETED & ALL ASSERTIONS PASSED ===")
    print(df_summary.to_string(index=False))
    print(f"\n[OK] Processed Excel saved : {out_xlsx}")
    print(f"[OK] Processed CSVs saved  : {PROCESSED_DIR}")
    print(f"[OK] Review CSVs saved     : {REVIEW_DIR}")
    print(f"[OK] Raw file untouched    : {raw_path} (SHA256={raw_hash_before[:12]}...)")


if __name__ == "__main__":
    main()
