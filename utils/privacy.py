"""Privacy masking helpers for sensitive UMKM operational data."""

from __future__ import annotations

import pandas as pd


def _build_alias_map(values: pd.Series, prefix: str) -> dict[str, str]:
    """Create deterministic aliases (e.g., Karyawan-01) for unique non-null strings."""
    uniques = sorted(
        {str(v).strip() for v in values.dropna().tolist() if str(v).strip()}
    )
    width = max(2, len(str(len(uniques))))
    return {val: f"{prefix}-{idx:0{width}d}" for idx, val in enumerate(uniques, start=1)}


def mask_dataframe(
    df: pd.DataFrame,
    enabled: bool,
    column_prefixes: dict[str, str],
) -> pd.DataFrame:
    """Return a copy of df with specified text columns replaced by deterministic aliases."""
    if not enabled or df.empty:
        return df
    out = df.copy()
    for col, prefix in column_prefixes.items():
        if col in out.columns:
            alias_map = _build_alias_map(out[col], prefix)
            out[col] = out[col].map(
                lambda v: alias_map.get(str(v).strip(), v) if pd.notna(v) else v
            )
    return out


def mask_payroll_and_absensi(
    df_payroll: pd.DataFrame,
    df_absensi: pd.DataFrame,
    enabled: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Mask employee names consistently across both payroll and attendance tables."""
    if not enabled:
        return df_payroll, df_absensi

    combined_names: list[str] = []
    if "nama_karyawan" in df_payroll.columns:
        combined_names.extend(df_payroll["nama_karyawan"].dropna().astype(str).tolist())
    if "nama_karyawan" in df_absensi.columns:
        combined_names.extend(df_absensi["nama_karyawan"].dropna().astype(str).tolist())

    uniques = sorted({n.strip() for n in combined_names if n.strip()})
    width = max(2, len(str(len(uniques))))
    alias_map = {name: f"Karyawan-{idx:0{width}d}" for idx, name in enumerate(uniques, start=1)}

    pay_out = df_payroll.copy()
    if "nama_karyawan" in pay_out.columns:
        pay_out["nama_karyawan"] = pay_out["nama_karyawan"].map(
            lambda v: alias_map.get(str(v).strip(), v) if pd.notna(v) else v
        )
    if "nama_raw" in pay_out.columns:
        pay_out["nama_raw"] = pay_out["nama_karyawan"]

    abs_out = df_absensi.copy()
    if "nama_karyawan" in abs_out.columns:
        abs_out["nama_karyawan"] = abs_out["nama_karyawan"].map(
            lambda v: alias_map.get(str(v).strip(), v) if pd.notna(v) else v
        )
    return pay_out, abs_out
