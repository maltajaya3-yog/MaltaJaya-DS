"""Sumber data sistem: dataset langsung dari database MaltaJaya-Backend.

Saat dasbor disematkan di aplikasi web, frontend menambahkan ``?token=...`` ke URL iframe.
Token itu diterbitkan backend (``POST /analytics/ds-token``) khusus untuk Owner & Manajer,
berumur pendek, dan hanya bisa membaca ``GET /ds/datasets/:key``. Tanpa token, dasbor tetap
memakai sumber lama (unggahan sesi, data lokal, atau data sintetis).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

import pandas as pd
import streamlit as st

SYSTEM_SOURCE_LABEL = "Data sistem Maltajaya"
TOKEN_STATE_KEY = "system_token"

# Kolom tiap dataset dari backend (src/modules/ds/ds.service.js). Dipakai juga agar DataFrame
# kosong tetap punya kolom yang dibutuhkan halaman.
SYSTEM_COLUMNS: dict[str, list[str]] = {
    "piutang": [
        "toko_id", "nama_toko", "kota", "tanggal_nota", "jatuh_tempo", "total_tagihan", "total_bayar",
        "sisa_piutang", "hari_lewat_tempo", "status_piutang", "skor_risiko_ai", "kategori_risiko",
    ],
    "mutasi_stok": [
        "bulan", "kategori", "sub_kategori", "stok_masuk_qc", "stok_keluar_nota", "net_mutasi",
        "estimasi_nilai_penjualan",
    ],
    "kas_bulanan": ["bulan", "pemasukan", "pengeluaran", "arus_kas_bersih", "saldo_akhir"],
    "master_produk": [
        "product_uid", "kode", "kode_raw", "kode_source", "kode_issue", "kode_usulan", "kategori",
        "sub_kategori", "nama_barang", "nama_barang_raw", "ukuran_cm", "harga_jual", "stok", "status_data",
        "spelling_fixes", "source_sheet", "source_row",
    ],
    "payroll": [
        "periode", "blok_payroll", "tipe_gaji", "nama_karyawan", "nama_raw", "tarif_harian_atau_borongan",
        "tarif_lembur_perjam", "tarif_premi_kerajinan", "hari_masuk", "jam_lembur", "hari_kerajinan",
        "jumlah_kotor", "pot_bon", "pot_lain", "pot_telat", "total_terima", "total_terima_bulat",
    ],
}

NUMERIC_COLUMNS = {
    "total_tagihan", "total_bayar", "sisa_piutang", "hari_lewat_tempo", "skor_risiko_ai",
    "stok_masuk_qc", "stok_keluar_nota", "net_mutasi", "estimasi_nilai_penjualan",
    "pemasukan", "pengeluaran", "arus_kas_bersih", "saldo_akhir",
    "ukuran_cm", "harga_jual", "stok",
    "tarif_harian_atau_borongan", "tarif_lembur_perjam", "tarif_premi_kerajinan", "hari_masuk", "jam_lembur",
    "hari_kerajinan", "jumlah_kotor", "pot_bon", "pot_lain", "pot_telat", "total_terima", "total_terima_bulat",
}


class SystemDataError(RuntimeError):
    """Backend tidak bisa dihubungi atau menolak token."""


def api_base_url() -> str:
    return os.environ.get("MALTAJAYA_API_URL", "http://localhost:5000/api/v1").rstrip("/")


def capture_token_from_url() -> None:
    """Simpan ``?token=`` dari URL ke session agar tetap terpakai saat halaman dijalankan ulang."""
    token = str(st.query_params.get("token", "")).strip()
    if token:
        st.session_state[TOKEN_STATE_KEY] = token


def system_token() -> str:
    return st.session_state.get(TOKEN_STATE_KEY, "")


def is_system_mode() -> bool:
    return bool(system_token())


@st.cache_data(ttl=60, show_spinner=False, max_entries=20)
def _fetch_rows(base_url: str, token: str, key: str) -> list[dict]:
    req = urllib.request.Request(f"{base_url}/ds/datasets/{key}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            body = json.load(res)
    except urllib.error.HTTPError as exc:
        try:
            message = json.load(exc)["error"]["message"]
        except Exception:
            message = f"HTTP {exc.code}"
        raise SystemDataError(message) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SystemDataError(f"Server sistem tidak dapat dihubungi ({base_url}).") from exc
    return body["data"]["rows"]


def rows_to_frame(key: str, rows: list[dict]) -> pd.DataFrame:
    """Ubah baris JSON backend jadi DataFrame dengan kolom & tipe yang diharapkan halaman."""
    df = pd.DataFrame(rows, columns=SYSTEM_COLUMNS[key])
    for col in df.columns.intersection(list(NUMERIC_COLUMNS)):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if key == "mutasi_stok" or key == "kas_bulanan":
        df["bulan"] = df["bulan"].astype(str)
    return df


def get_system_dataset(key: str) -> pd.DataFrame | None:
    """Dataset dari sistem bila mode sistem aktif dan dataset tersedia; selain itu ``None``.

    Bila mode sistem aktif tetapi backend gagal, halaman dihentikan dengan pesan galat. Data
    sintetis sengaja tidak ditampilkan sebagai gantinya agar Owner tidak salah membaca angka.
    """
    if key not in SYSTEM_COLUMNS or not is_system_mode():
        return None
    try:
        rows = _fetch_rows(api_base_url(), system_token(), key)
    except SystemDataError as exc:
        st.error(
            f"**Data sistem tidak dapat dimuat.** {exc} Muat ulang halaman di aplikasi Maltajaya.",
            icon=":material/cloud_off:",
        )
        st.stop()
    return rows_to_frame(key, rows)
