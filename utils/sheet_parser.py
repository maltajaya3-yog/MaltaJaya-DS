"""Pure-Python parsers converting raw 2D grid rows from PATUNG, SALIB, Sheet1, and Sheet2 into clean DataFrames."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

SPELLING_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[,.;:\-]+$"), ""),
    (re.compile(r"\bEVORY\b", re.IGNORECASE), "IVORY"),
    (re.compile(r"\bLORDES\b", re.IGNORECASE), "LOURDES"),
    (re.compile(r"\bPERJUAMUAN\b", re.IGNORECASE), "PERJAMUAN"),
    (re.compile(r"\b(?:CREM|KREAM|KREM)\b", re.IGNORECASE), "CREAM"),
    (re.compile(r"\bBENEDIT'?S?\b|\bBENEDICTS\b", re.IGNORECASE), "BENEDICT'S"),
    (re.compile(r"(\d+),(\d+)\s*(CM|CN|M)\b", re.IGNORECASE), r"\1.\2\3"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*CN\b", re.IGNORECASE), r"\1CM"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*M\b", re.IGNORECASE), r"\1CM"),
    (re.compile(r"(\d+(?:\.\d+)?)\s*CM([A-Z])", re.IGNORECASE), r"\1CM \2"),
    (re.compile(r"(\d+(?:\.\d+)?)\s+CM\b", re.IGNORECASE), r"\1CM"),
    (re.compile(r"\bPT\.\s*", re.IGNORECASE), "PT "),
]


def _cell(row: list[Any], idx: int) -> Any:
    return row[idx] if idx < len(row) else None


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s != "" else None


def _normalize_kode(val: Any) -> str | None:
    s = _clean_str(val)
    if s is None:
        return None
    return re.sub(r"\s+", "", s).upper()


def _normalize_nama(val: Any) -> str | None:
    if val is None:
        return None
    s = re.sub(r"\s+", " ", str(val).strip()).upper()
    for pattern, repl in SPELLING_RULES:
        s = pattern.sub(repl, s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if s != "" else None


def _extract_ukuran_cm(nama_clean: str | None) -> float | None:
    if not nama_clean:
        return None
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*CM\b", nama_clean, re.IGNORECASE)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


def _parse_number(val: Any) -> float | None:
    """Parse raw int/float or Indonesian/US formatted numeric strings (e.g., '31,500' or '-')."""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if s in ("", "-", "—"):
        return None
    s_clean = re.sub(r"^(?:Rp\.?\s*)", "", s, flags=re.IGNORECASE).replace(" ", "")
    # Handle thousands commas such as "31,500" or "1,390,000"
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s_clean):
        s_clean = s_clean.replace(",", "")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", s_clean):
        s_clean = s_clean.replace(".", "").replace(",", ".")
    else:
        s_clean = s_clean.replace(",", "")
    try:
        return float(s_clean)
    except ValueError:
        return None


def _parse_harga(val: Any) -> int | None:
    num = _parse_number(val)
    return int(round(num)) if num is not None else None


def _num_or_zero(val: Any) -> float:
    num = _parse_number(val)
    return num if num is not None else 0.0


def _excel_serial_to_iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, (int, float)) or re.fullmatch(r"\d+(?:\.\d+)?", str(val).strip()):
        try:
            dt = datetime(1899, 12, 30) + timedelta(days=float(val))
            return dt.strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            pass
    s = str(val).strip()
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})T", s)
    if iso_match:
        return iso_match.group(1)
    return s or None


def _col_letter(col_1based: int) -> str:
    res = ""
    n = col_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _extract_period_year_month(periode: str) -> tuple[int, int]:
    year_match = re.search(r"\b(\d{2,4})\b\s*$", periode)
    year = 2026
    if year_match:
        y = int(year_match.group(1))
        year = 2000 + y if y < 100 else y
    month_map = {
        "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MEI": 5, "MAY": 5, "JUN": 6,
        "JUL": 7, "AGU": 8, "AUG": 8, "OKT": 10, "OCT": 10, "SEP": 9, "NOV": 11, "DES": 12, "DEC": 12,
    }
    month = 10
    upper_p = periode.upper()
    for abbr, num in month_map.items():
        if re.search(rf"\b{abbr}\b", upper_p):
            month = num
            break
    return year, month


def parse_catalog_rows(rows: list[list[Any]], kategori: str) -> pd.DataFrame:
    """Parse PATUNG or SALIB 2D rows into normalized clean catalog records (excluding TMP/DUP)."""
    records: list[dict[str, Any]] = []
    current_sub = f"UMUM {kategori}"
    banner_set_for_table = False
    seen_exact: set[tuple[Any, ...]] = set()

    for idx, row in enumerate(rows):
        r_num = idx + 1
        sa = _clean_str(_cell(row, 0))
        sb = _clean_str(_cell(row, 1))
        sc = _clean_str(_cell(row, 2))
        sd = _clean_str(_cell(row, 3))

        if sa is None and sb is None and sc is None and sd is None:
            continue

        # Repeated table header row
        if sa and sb and sa.lower() == "no" and sb.lower() == "kode":
            if kategori == "PATUNG" and not banner_set_for_table and idx + 1 < len(rows):
                next_name = _clean_str(_cell(rows[idx + 1], 2)) or ""
                if "PIETA" in next_name.upper():
                    current_sub = "PATUNG PIETA"
            banner_set_for_table = False
            continue

        # Standard banner row (value only in col A)
        if sa is not None and sb is None and sc is None and sd is None:
            current_sub = re.sub(r"\s+", " ", sa).upper()
            banner_set_for_table = True
            continue

        # Special unmerged banner row in PATUNG: col C = 'PERLENGKAPAN NATAL'
        if (
            kategori == "PATUNG"
            and sa is None
            and sb is None
            and sc
            and sc.upper() == "PERLENGKAPAN NATAL"
            and sd is None
        ):
            current_sub = "PERLENGKAPAN NATAL"
            banner_set_for_table = True
            continue

        kode_clean = _normalize_kode(sb)
        nama_clean = _normalize_nama(sc)
        if not kode_clean or kode_clean.startswith("TMP-") or "-DUP" in kode_clean:
            continue

        harga = _parse_harga(sd)
        ukuran_cm = _extract_ukuran_cm(nama_clean)
        dedup_key = (kategori, current_sub, kode_clean, nama_clean, harga)
        if dedup_key in seen_exact:
            continue
        seen_exact.add(dedup_key)

        uid_hash = hashlib.sha1(f"{kategori}:{r_num}:{kode_clean}".encode()).hexdigest()[:10].upper()
        records.append(
            {
                "product_uid": f"{kategori[:3]}-{uid_hash}",
                "kode": kode_clean,
                "kode_source": "ORIGINAL",
                "kategori": kategori,
                "sub_kategori": current_sub,
                "nama_barang": nama_clean or "",
                "ukuran_cm": ukuran_cm,
                "harga_jual": harga,
                "source_row": r_num,
            }
        )

    cols = [
        "product_uid",
        "kode",
        "kode_source",
        "kategori",
        "sub_kategori",
        "nama_barang",
        "ukuran_cm",
        "harga_jual",
        "source_row",
    ]
    return pd.DataFrame(records, columns=cols)


def build_harga_ukuran_review(df_master: pd.DataFrame) -> pd.DataFrame:
    """Compute price, duplicate-name, and size-mismatch findings dynamically from clean catalog."""
    findings: list[dict[str, Any]] = []
    if df_master.empty:
        return pd.DataFrame(columns=["issue_type", "kategori", "kode", "nama_barang", "harga_jual", "detail", "source_row"])

    for _, row in df_master.iterrows():
        harga = row.get("harga_jual")
        kode = str(row.get("kode") or "")
        nama = str(row.get("nama_barang") or "")
        kat = str(row.get("kategori") or "")
        src_row = row.get("source_row")

        if pd.isna(harga) or harga is None or float(harga) <= 0:
            findings.append(
                {
                    "issue_type": "MISSING_HARGA",
                    "kategori": kat,
                    "kode": kode,
                    "nama_barang": nama,
                    "harga_jual": None,
                    "detail": "Harga jual kosong atau <= 0",
                    "source_row": src_row,
                }
            )
        elif int(round(float(harga))) % 500 != 0:
            findings.append(
                {
                    "issue_type": "OUTLIER_HARGA_NON_500",
                    "kategori": kat,
                    "kode": kode,
                    "nama_barang": nama,
                    "harga_jual": int(round(float(harga))),
                    "detail": f"Harga Rp{int(round(float(harga))):,} tidak kelipatan 500".replace(",", "."),
                    "source_row": src_row,
                }
            )

        ukuran_nama = row.get("ukuran_cm")
        m_kode = re.search(r"(\d+(?:\.\d+)?)[A-Z]*$", kode)
        if pd.notna(ukuran_nama) and m_kode:
            try:
                num_kode = float(m_kode.group(1))
                if abs(num_kode - float(ukuran_nama)) > 0.5 and 3 <= num_kode <= 300:
                    findings.append(
                        {
                            "issue_type": "SIZE_MISMATCH_KODE_VS_NAMA",
                            "kategori": kat,
                            "kode": kode,
                            "nama_barang": nama,
                            "harga_jual": int(round(float(harga))) if pd.notna(harga) else None,
                            "detail": f"Angka kode ({num_kode:g}) berbeda dengan ukuran nama ({float(ukuran_nama):g} cm)",
                            "source_row": src_row,
                        }
                    )
            except ValueError:
                pass

    name_counts = df_master["nama_barang"].value_counts()
    dup_names = set(name_counts[name_counts > 1].index)
    for nama in sorted(dup_names):
        sub = df_master[df_master["nama_barang"] == nama]
        for _, row in sub.iterrows():
            findings.append(
                {
                    "issue_type": "DUPLICATE_NAMA_BARANG",
                    "kategori": str(row.get("kategori") or ""),
                    "kode": str(row.get("kode") or ""),
                    "nama_barang": str(nama),
                    "harga_jual": int(round(float(row["harga_jual"]))) if pd.notna(row.get("harga_jual")) else None,
                    "detail": f"Nama barang identik muncul {len(sub)}x pada kode berbeda",
                    "source_row": row.get("source_row"),
                }
            )

    cols = ["issue_type", "kategori", "kode", "nama_barang", "harga_jual", "detail", "source_row"]
    return pd.DataFrame(findings, columns=cols)


def parse_sheet1_rows(rows: list[list[Any]]) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    """Parse Sheet1 2D grid into (df_absensi, df_payroll, sheet1_errors)."""
    if not rows:
        return pd.DataFrame(), pd.DataFrame(), []

    periode = _clean_str(_cell(rows[0], 0)) or "10 OKT SD 23 OKT 26"
    year, month = _extract_period_year_month(periode)

    row2 = rows[1] if len(rows) > 1 else []
    row3 = rows[2] if len(rows) > 2 else []
    day_cols: list[tuple[int, int, str]] = []
    for c_idx in range(2, min(52, len(row2))):
        day_lbl = _cell(row2, c_idx)
        if day_lbl is not None and re.fullmatch(r"\d+(?:\.0+)?", str(day_lbl).strip()):
            day_num = int(float(str(day_lbl).strip()))
            sub = _clean_str(_cell(row3, c_idx))
            day_cols.append((day_num, c_idx, "STANDARD_4COL" if sub == "M" else "SINGLE_COL_LIBUR"))

    absensi_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for idx in range(3, min(40, len(rows))):
        row = rows[idx]
        no_val = _clean_str(_cell(row, 0))
        nama_raw = _clean_str(_cell(row, 1))
        if not nama_raw or (no_val is None and idx >= 26):
            continue
        if nama_raw.upper() in ("NAMA", "TOTAL"):
            continue
        if no_val is not None and not re.fullmatch(r"\d+(?:\.0+)?", no_val):
            break

        nama = re.sub(r"\s+", " ", nama_raw).upper()
        for day_num, col_idx, kind in day_cols:
            tgl_str = f"{year:04d}-{month:02d}-{day_num:02d}"
            if kind == "STANDARD_4COL":
                m_val = _parse_number(_cell(row, col_idx))
                l_val = _parse_number(_cell(row, col_idx + 1))
                t_val = _parse_number(_cell(row, col_idx + 2))
                p_val = _parse_number(_cell(row, col_idx + 3))
                note = None
                if m_val is not None and m_val > 1.0:
                    note = f"Anomali masuk={m_val:g} (>1 dalam sehari)"
                    errors.append(
                        {
                            "source_sheet": "Sheet1",
                            "cell_ref": f"{_col_letter(col_idx + 1)}{idx + 1}",
                            "issue_type": "ANOMALI_MASUK_LEBIH_DARI_1",
                            "nama_karyawan": nama,
                            "nilai": str(m_val),
                            "formula": None,
                            "detail": f"Tanggal {tgl_str} kolom Masuk (M) bernilai {m_val:g} (>1 hari pada satu tanggal)",
                        }
                    )
            else:
                m_val = _parse_number(_cell(row, col_idx))
                l_val, t_val, p_val = None, None, None
                note = "Hari Minggu (1 kolom absensi)"
                if m_val is not None:
                    note = f"Hari Minggu terisi nilai={m_val:g}"
                    errors.append(
                        {
                            "source_sheet": "Sheet1",
                            "cell_ref": f"{_col_letter(col_idx + 1)}{idx + 1}",
                            "issue_type": "ANOMALI_ABSENSI_MINGGU",
                            "nama_karyawan": nama,
                            "nilai": str(m_val),
                            "formula": None,
                            "detail": f"Kolom tanggal {day_num} tidak memiliki subkolom M/L/T/P namun terisi {m_val:g}",
                        }
                    )

            absensi_rows.append(
                {
                    "periode": periode,
                    "tanggal": tgl_str,
                    "nama_karyawan": nama,
                    "masuk": m_val if m_val is not None else 0.0,
                    "lembur_jam": l_val if l_val is not None else 0.0,
                    "telat_menit": t_val if t_val is not None else 0.0,
                    "prima": p_val if p_val is not None else 0.0,
                    "catatan": note,
                    "source_row": idx + 1,
                }
            )

    payroll_rows: list[dict[str, Any]] = []
    # Find Blok 2 header dynamically (TERIMA / ANGSURAN)
    blok2_start = 45
    blok1_end = 37
    for idx in range(3, len(rows)):
        row = rows[idx]
        col_bh = (_clean_str(_cell(row, 59)) or "").upper()
        col_bo = (_clean_str(_cell(row, 66)) or "").upper()
        col_bp = (_clean_str(_cell(row, 67)) or "").upper()
        if "TOTAL PAYROLL" in col_bo and idx < 45:
            blok1_end = idx
        if "BON" in col_bp and "ANGSURAN" in (_clean_str(_cell(row, 68)) or "").upper():
            blok2_start = idx + 1
            break

    # Blok 1
    for idx in range(3, min(blok1_end, len(rows))):
        row = rows[idx]
        nama_raw = _clean_str(_cell(row, 59))
        if not nama_raw or nama_raw in ("0", "NAMA"):
            continue
        nama_clean = re.sub(r"\s+", " ", nama_raw).upper()
        if "TOTAL" in nama_clean or "SUBTOTAL" in nama_clean:
            break
        tipe_gaji = "HARIAN_KANTORAN" if idx <= 25 else "BORONGAN_KHUSUS_BLOK1"
        jumlah = _num_or_zero(_cell(row, 66))
        total = _num_or_zero(_cell(row, 71))
        payroll_rows.append(
            {
                "periode": periode,
                "blok_payroll": "BLOK_1",
                "tipe_gaji": tipe_gaji,
                "nama_karyawan": nama_clean,
                "nama_raw": nama_raw,
                "tarif_harian_atau_borongan": round(_num_or_zero(_cell(row, 60)), 2),
                "tarif_lembur_perjam": round(_num_or_zero(_cell(row, 61)), 2),
                "tarif_premi_kerajinan": round(_num_or_zero(_cell(row, 62)), 2),
                "hari_masuk": _num_or_zero(_cell(row, 63)),
                "jam_lembur": _num_or_zero(_cell(row, 64)),
                "hari_kerajinan": _num_or_zero(_cell(row, 65)),
                "jumlah_kotor": round(jumlah, 2),
                "pot_bon": round(_num_or_zero(_cell(row, 67)), 2),
                "pot_sebrak_angsuran": round(_num_or_zero(_cell(row, 68)), 2),
                "pot_dansos": round(_num_or_zero(_cell(row, 69)), 2),
                "pot_telat": round(_num_or_zero(_cell(row, 70)), 2),
                "total_terima": round(total, 2),
                "total_terima_bulat": int(round(total)),
                "source_row": idx + 1,
            }
        )

    # Blok 2
    for idx in range(blok2_start, len(rows)):
        row = rows[idx]
        nama_raw = _clean_str(_cell(row, 59))
        col_bo = (_clean_str(_cell(row, 66)) or "").upper()
        if "SUBTOTAL" in col_bo or "GRAND TOTAL" in col_bo:
            break
        if not nama_raw or nama_raw == "0":
            continue
        nama_clean = re.sub(r"\s+", " ", nama_raw).upper()
        if any(k in nama_clean for k in ("CEK TOTAL", "SUBTOTAL", "GRAND TOTAL")):
            break
        tipe_gaji = "PRODO" if nama_clean.startswith("PRODO") else "BORONGAN"
        jumlah = _num_or_zero(_cell(row, 66))
        total = _num_or_zero(_cell(row, 71))
        payroll_rows.append(
            {
                "periode": periode,
                "blok_payroll": "BLOK_2",
                "tipe_gaji": tipe_gaji,
                "nama_karyawan": nama_clean,
                "nama_raw": nama_raw,
                "tarif_harian_atau_borongan": round(_num_or_zero(_cell(row, 60)), 2),
                "tarif_lembur_perjam": 0.0,
                "tarif_premi_kerajinan": 0.0,
                "hari_masuk": 0.0,
                "jam_lembur": 0.0,
                "hari_kerajinan": 0.0,
                "jumlah_kotor": round(jumlah, 2),
                "pot_bon": round(_num_or_zero(_cell(row, 67)), 2),
                "pot_sebrak_angsuran": round(_num_or_zero(_cell(row, 68)), 2),
                "pot_dansos": 0.0,
                "pot_telat": 0.0,
                "total_terima": round(total, 2),
                "total_terima_bulat": int(round(total)),
                "source_row": idx + 1,
            }
        )

    # Scan Sheet1 grid for #REF! / formula errors and negative numbers
    for idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            if isinstance(val, str) and val.startswith("#"):
                errors.append(
                    {
                        "source_sheet": "Sheet1",
                        "cell_ref": f"{_col_letter(c_idx + 1)}{idx + 1}",
                        "issue_type": "FORMULA_ERROR",
                        "nama_karyawan": None,
                        "nilai": val,
                        "formula": None,
                        "detail": f"Error formula ({val}) pada sel {_col_letter(c_idx + 1)}{idx + 1}",
                    }
                )
            elif isinstance(val, (int, float)) and not isinstance(val, bool) and val < 0:
                errors.append(
                    {
                        "source_sheet": "Sheet1",
                        "cell_ref": f"{_col_letter(c_idx + 1)}{idx + 1}",
                        "issue_type": "NILAI_NEGATIF",
                        "nama_karyawan": None,
                        "nilai": f"{val:.2f}",
                        "formula": None,
                        "detail": "Nilai nominal gaji/selisih negatif pada blok slip gaji",
                    }
                )

    return pd.DataFrame(absensi_rows), pd.DataFrame(payroll_rows), errors


def parse_sheet2_rows(
    rows: list[list[Any]], df_master: pd.DataFrame
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Parse Sheet2 invoice blocks dynamically into (df_nota, sheet2_errors)."""
    catalog_names = set(df_master["nama_barang"].dropna()) if not df_master.empty else set()
    nota_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    # Discover invoice blocks starting at "Nama :"
    info_indices = [
        idx for idx, r in enumerate(rows)
        if (_clean_str(_cell(r, 0)) or "").lower().startswith("nama")
    ]

    for block_num, info_idx in enumerate(info_indices, start=1):
        nota_id = f"NOTA-{block_num:03d}"
        info_row = rows[info_idx]
        next_info_idx = info_indices[block_num] if block_num < len(info_indices) else len(rows)

        pelanggan = _clean_str(_cell(info_row, 1))
        kota = _clean_str(_cell(rows[info_idx + 1], 1)) if info_idx + 1 < len(rows) else None
        tgl_iso = _excel_serial_to_iso(_cell(info_row, 4))

        # Check header row right above info_idx for address typo
        if info_idx > 0:
            addr = _clean_str(_cell(rows[info_idx - 1], 2))
            if addr and "YPGYAKARTA" in addr.upper():
                errors.append(
                    {
                        "source_sheet": "Sheet2",
                        "cell_ref": f"C{info_idx}",
                        "issue_type": "TYPO_HEADER_NOTA",
                        "nama_karyawan": None,
                        "nilai": addr,
                        "formula": None,
                        "detail": "Typo alamat header nota: 'YPGYAKARTA'",
                    }
                )

        # Locate "Banyak" table header inside this block
        start_idx = info_idx + 5
        for j in range(info_idx + 1, min(info_idx + 7, next_info_idx)):
            if (_clean_str(_cell(rows[j], 0)) or "").lower() == "banyak":
                # Skip optional "nya" subheader row
                sub_a = (_clean_str(_cell(rows[j + 1], 0)) or "").lower() if j + 1 < len(rows) else ""
                start_idx = j + 2 if sub_a == "nya" else j + 1
                break

        for r_idx in range(start_idx, next_info_idx):
            row = rows[r_idx]
            a_str = (_clean_str(_cell(row, 0)) or "").upper()
            c_str = (_clean_str(_cell(row, 2)) or "").upper()
            if "STUDIO MALTA" in c_str or a_str.startswith("TOTAL"):
                break

            qty_num = _parse_number(_cell(row, 0))
            kode_raw = _clean_str(_cell(row, 1))
            nama_raw = _clean_str(_cell(row, 2))
            harga_num = _parse_harga(_cell(row, 3))
            jumlah_excel = _parse_harga(_cell(row, 4)) or 0

            if qty_num is None and kode_raw is None and nama_raw is None and harga_num is None:
                continue
            if nama_raw is None and qty_num is None:
                continue

            qty = int(round(qty_num)) if qty_num is not None else 0
            harga = harga_num or 0
            jumlah_recalc = qty * harga
            nama_clean = _normalize_nama(nama_raw)

            issues: list[str] = []
            if nama_clean and "KOLEKTER" in nama_clean:
                nama_clean = nama_clean.replace("KOLEKTER", "KOLEKTE")
                issues.append("Typo KOLEKTER->KOLEKTE")
            if kode_raw is None:
                issues.append("Missing KODE")
            if catalog_names and nama_clean not in catalog_names:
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
                    "source_row": r_idx + 1,
                }
            )
            if issues:
                errors.append(
                    {
                        "source_sheet": "Sheet2",
                        "cell_ref": f"B{r_idx + 1}:E{r_idx + 1}",
                        "issue_type": "ISSUE_ITEM_NOTA",
                        "nama_karyawan": pelanggan,
                        "nilai": f"{nama_raw} (Rp{harga:,})",
                        "formula": None,
                        "detail": "; ".join(issues),
                    }
                )

    return pd.DataFrame(nota_rows), errors


def parse_source_tabs(
    patung_rows: list[list[Any]],
    salib_rows: list[list[Any]],
    sheet1_rows: list[list[Any]],
    sheet2_rows: list[list[Any]],
) -> dict[str, pd.DataFrame]:
    """Parse the 4 live operational source tabs into all dashboard datasets."""
    df_patung = parse_catalog_rows(patung_rows, "PATUNG")
    df_salib = parse_catalog_rows(salib_rows, "SALIB")
    df_master = pd.concat([df_patung, df_salib], ignore_index=True)

    df_hu = build_harga_ukuran_review(df_master)
    df_absensi, df_payroll, s1_errors = parse_sheet1_rows(sheet1_rows)
    df_nota, s2_errors = parse_sheet2_rows(sheet2_rows, df_master)
    df_pn = pd.DataFrame(
        s1_errors + s2_errors,
        columns=["source_sheet", "cell_ref", "issue_type", "nama_karyawan", "nilai", "formula", "detail"],
    )

    datasets: dict[str, pd.DataFrame] = {}
    if not df_master.empty:
        datasets["master_produk"] = df_master
    if not df_absensi.empty:
        datasets["absensi"] = df_absensi
    if not df_payroll.empty:
        datasets["payroll"] = df_payroll
    if not df_nota.empty:
        datasets["nota"] = df_nota
    if not df_hu.empty:
        datasets["review_harga_ukuran"] = df_hu
    if not df_pn.empty:
        datasets["review_payroll_nota"] = df_pn
    return datasets
