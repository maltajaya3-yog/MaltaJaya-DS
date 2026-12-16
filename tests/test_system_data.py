"""Tes mode data sistem (?token=...) dengan backend tiruan."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from utils import system_data
from utils.system_data import SystemDataError, rows_to_frame

ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(ROOT / "streamlit_app.py")

FAKE_ROWS = {
    "piutang": [
        {"toko_id": "T-01", "nama_toko": "Toko Sinar", "kota": "Bantul", "tanggal_nota": "2026-09-01",
         "jatuh_tempo": "2026-10-31", "total_tagihan": 5_000_000, "total_bayar": 1_000_000, "sisa_piutang": 4_000_000,
         "hari_lewat_tempo": 45, "status_piutang": "Menunggak", "skor_risiko_ai": 0.7, "kategori_risiko": "Tinggi"},
        {"toko_id": "T-02", "nama_toko": "Toko Terang", "kota": "Sleman", "tanggal_nota": None, "jatuh_tempo": None,
         "total_tagihan": 900_000, "total_bayar": 900_000, "sisa_piutang": 0, "hari_lewat_tempo": 0,
         "status_piutang": "Lunas", "skor_risiko_ai": None, "kategori_risiko": None},
    ],
    "mutasi_stok": [
        {"bulan": "2026-11", "kategori": "PATUNG", "sub_kategori": "PATUNG MARIA", "stok_masuk_qc": 20,
         "stok_keluar_nota": 30, "net_mutasi": -10, "estimasi_nilai_penjualan": 900_000},
        {"bulan": "2026-12", "kategori": "SALIB", "sub_kategori": "SALIB GANTUNG", "stok_masuk_qc": 15,
         "stok_keluar_nota": 5, "net_mutasi": 10, "estimasi_nilai_penjualan": 250_000},
    ],
    "kas_bulanan": [
        {"bulan": "2026-11", "pemasukan": 2_000_000, "pengeluaran": 2_500_000, "arus_kas_bersih": -500_000, "saldo_akhir": 1_500_000},
        {"bulan": "2026-12", "pemasukan": 3_000_000, "pengeluaran": 1_000_000, "arus_kas_bersih": 2_000_000, "saldo_akhir": 3_500_000},
    ],
    "master_produk": [
        {"product_uid": "u1", "kode": "PM-01", "kode_raw": "PM-01", "kode_source": "ORIGINAL", "kode_issue": "",
         "kode_usulan": "", "kategori": "PATUNG", "sub_kategori": "PATUNG MARIA", "nama_barang": "PATUNG MARIA 30",
         "nama_barang_raw": "Patung Maria 30", "ukuran_cm": 30, "harga_jual": 150_000, "stok": 4,
         "status_data": "VALID", "spelling_fixes": "", "source_sheet": "SISTEM", "source_row": None},
    ],
    "payroll": [],
}

MAIN_PAGES = [
    "app_pages/ringkasan_eksekutif.py",
    "app_pages/analisis_piutang.py",
    "app_pages/analisis_penjualan_stok.py",
    "app_pages/analisis_kas.py",
]


def fake_fetch(_base_url: str, _token: str, key: str) -> list[dict]:
    return FAKE_ROWS[key]


def failing_fetch(_base_url: str, _token: str, _key: str) -> list[dict]:
    raise SystemDataError("Token dasbor tidak sah atau sudah kedaluwarsa.")


class TestSystemData(unittest.TestCase):
    def _app(self) -> AppTest:
        at = AppTest.from_file(APP_PATH, default_timeout=20)
        at.query_params["compact"] = "true"
        at.query_params["token"] = "tes"
        return at

    def test_pages_render_with_system_data(self) -> None:
        with mock.patch.object(system_data, "_fetch_rows", fake_fetch):
            at = self._app().run()
            for page_path in MAIN_PAGES:
                at.switch_page(page_path).run()
                self.assertFalse(at.exception, f"Page {page_path} failed: {at.exception}")
                self.assertFalse(at.warning, f"{page_path} masih menampilkan banner data sintetis")
            self.assertFalse(at.session_state["privacy_masking"], "Mode sistem harus menampilkan nama asli")

    def test_backend_error_stops_page_instead_of_showing_demo_data(self) -> None:
        with mock.patch.object(system_data, "_fetch_rows", failing_fetch):
            at = self._app()
            at.run()
            at.switch_page("app_pages/analisis_piutang.py").run()
            self.assertFalse(at.exception)
            self.assertIn("Data sistem tidak dapat dimuat", " ".join(e.value for e in at.error))
            self.assertFalse(at.warning, "Data sintetis tidak boleh tampil saat mode sistem gagal")

    def test_empty_dataset_keeps_columns(self) -> None:
        df = rows_to_frame("payroll", [])
        self.assertIn("jumlah_kotor", df.columns)
        self.assertTrue(df.empty)


if __name__ == "__main__":
    unittest.main()
