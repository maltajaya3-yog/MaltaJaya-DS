"""Automated headless tests for the Maltajaya Streamlit dashboard using AppTest."""

from __future__ import annotations

import io
import unittest
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from utils.operational_data import parse_uploaded_csv, parse_uploaded_workbook
from utils.privacy import mask_dataframe, mask_payroll_and_absensi

ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(ROOT / "streamlit_app.py")

ALL_PAGES = [
    "app_pages/ringkasan_eksekutif.py",
    "app_pages/analisis_piutang.py",
    "app_pages/analisis_penjualan_stok.py",
    "app_pages/analisis_kas.py",
    "app_pages/kategori_produk.py",
    "app_pages/katalog_produk.py",
    "app_pages/kualitas_data.py",
    "app_pages/payroll_absensi.py",
    "app_pages/sumber_data_kamus.py",
]


class TestStreamlitDashboard(unittest.TestCase):
    def test_all_pages_render_without_synthetic_data(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=20).run()
        self.assertFalse(at.exception, f"Default page failed: {at.exception}")
        self.assertEqual(len(at.sidebar.selectbox), 0)
        for page_path in ALL_PAGES:
            at.switch_page(page_path).run()
            self.assertFalse(at.exception, f"Page {page_path} failed: {at.exception}")

    def test_all_pages_render_with_uploaded_session_data(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=20)
        at.session_state["uploaded_datasets"] = {
            "master_produk": pd.DataFrame(
                [
                    {
                        "product_uid": "PRD-1",
                        "kode": "PM001W20",
                        "kode_source": "ORIGINAL",
                        "kategori": "PATUNG",
                        "sub_kategori": "PATUNG MARIA",
                        "nama_barang": "PATUNG MARIA 20CM WARNA",
                        "ukuran_cm": 20.0,
                        "harga_jual": 75000,
                    }
                ]
            ),
            "piutang": pd.DataFrame(
                [
                    {
                        "nama_toko": "Toko A",
                        "kota": "Yogyakarta",
                        "total_tagihan": 1000000,
                        "sisa_piutang": 500000,
                        "hari_lewat_tempo": 15,
                        "status_piutang": "Menunggak",
                        "jatuh_tempo": "2026-10-01",
                        "kategori_risiko": "Sedang",
                    }
                ]
            ),
            "mutasi_stok": pd.DataFrame(
                [
                    {
                        "bulan": "2026-10",
                        "kategori": "PATUNG",
                        "sub_kategori": "PATUNG MARIA",
                        "stok_masuk_qc": 50,
                        "stok_keluar_nota": 40,
                        "estimasi_nilai_penjualan": 3000000,
                    }
                ]
            ),
            "kas_bulanan": pd.DataFrame(
                [
                    {
                        "bulan": "2026-10",
                        "pemasukan": 10000000,
                        "pengeluaran": 7000000,
                        "saldo_akhir": 3000000,
                    }
                ]
            ),
        }
        at.run()
        for page_path in ALL_PAGES:
            at.switch_page(page_path).run()
            self.assertFalse(
                at.exception,
                f"Page {page_path} failed with uploaded datasets: {at.exception}",
            )

    def test_embed_mode_query_param(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=20)
        at.query_params["compact"] = "true"
        at.run()
        self.assertFalse(at.exception, f"Embed compact mode failed: {at.exception}")
        self.assertTrue(at.session_state["embed_mode"])

    def test_privacy_masking_hides_real_names_on_payroll_page(self) -> None:
        pay_local = ROOT / "data" / "processed" / "payroll_rekap_clean.csv"
        if not pay_local.exists():
            self.skipTest("Local payroll CSV not present")

        real_names = set(pd.read_csv(pay_local)["nama_karyawan"].dropna().astype(str).head(5))
        at = AppTest.from_file(APP_PATH, default_timeout=20).run()
        at.switch_page("app_pages/payroll_absensi.py").run()
        self.assertFalse(at.exception)
        self.assertTrue(at.session_state["privacy_masking"])

        displayed_pay = at.dataframe[0].value
        shown_names = set(displayed_pay["nama_karyawan"].astype(str))
        self.assertTrue(shown_names.isdisjoint(real_names))
        self.assertTrue(any(n.startswith("Karyawan-") for n in shown_names))

    def test_privacy_utilities_deterministic(self) -> None:
        df_p = pd.DataFrame({"nama_karyawan": ["BUDI", "ANI"], "nama_raw": ["budi", "ani"]})
        df_a = pd.DataFrame({"nama_karyawan": ["ANI", "BUDI"]})
        mp, ma = mask_payroll_and_absensi(df_p, df_a, enabled=True)
        self.assertEqual(mp.loc[mp["nama_raw"] == "Karyawan-01", "nama_karyawan"].iloc[0], "Karyawan-01")
        self.assertEqual(set(mp["nama_karyawan"]), set(ma["nama_karyawan"]))

        df_n = pd.DataFrame({"pelanggan": ["Suster X"], "kota": ["Bantul"]})
        mn = mask_dataframe(df_n, enabled=True, column_prefixes={"pelanggan": "Pelanggan", "kota": "Kota"})
        self.assertEqual(mn["pelanggan"].iloc[0], "Pelanggan-01")
        self.assertEqual(mn["kota"].iloc[0], "Kota-01")

    def test_upload_csv_validation_and_workbook_parser(self) -> None:
        bad_csv = b"col_a,col_b\n1,2\n"
        df_bad, err = parse_uploaded_csv(bad_csv, "piutang")
        self.assertIsNone(df_bad)
        self.assertIsNotNone(err)

        piu_csv = (
            b"nama_toko,total_tagihan,sisa_piutang,hari_lewat_tempo,status_piutang\n"
            b"Toko A,1000000,500000,10,Menunggak\n"
        )
        df_ok, err_ok = parse_uploaded_csv(piu_csv, "piutang")
        self.assertIsNone(err_ok)
        self.assertIsNotNone(df_ok)
        self.assertEqual(len(df_ok), 1)

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.DataFrame(
                [
                    {
                        "product_uid": "PRD-1",
                        "kode": "PM001W20",
                        "kode_source": "ORIGINAL",
                        "kategori": "PATUNG",
                        "sub_kategori": "PATUNG MARIA",
                        "nama_barang": "PATUNG MARIA 20CM WARNA",
                        "harga_jual": 75000,
                    }
                ]
            ).to_excel(writer, sheet_name="MASTER_PRODUK_CLEAN", index=False)
            pd.DataFrame(
                [
                    {
                        "periode": "10 OKT SD 23 OKT 26",
                        "blok_payroll": "BLOK_1",
                        "tipe_gaji": "HARIAN_KANTORAN",
                        "nama_karyawan": "KARYAWAN A",
                        "jumlah_kotor": 1000000,
                        "total_terima": 950000,
                    }
                ]
            ).to_excel(writer, sheet_name="PAYROLL_CLEAN", index=False)
        loaded, warns = parse_uploaded_workbook(buf.getvalue())
        self.assertEqual(warns, [])
        self.assertIn("master_produk", loaded)
        self.assertIn("payroll", loaded)


if __name__ == "__main__":
    unittest.main()
