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
    "app_pages/handle_tmp.py",
    "app_pages/katalog_produk.py",
    "app_pages/kualitas_data.py",
    "app_pages/payroll_absensi.py",
    "app_pages/sumber_data_kamus.py",
]


class TestStreamlitDashboard(unittest.TestCase):
    def test_all_pages_render_in_default_mode(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=20).run()
        self.assertFalse(at.exception, f"Default page failed: {at.exception}")
        for page_path in ALL_PAGES:
            at.switch_page(page_path).run()
            self.assertFalse(at.exception, f"Page {page_path} failed: {at.exception}")

    def test_all_pages_render_in_synthetic_cloud_mode(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=20).run()
        at.sidebar.selectbox[0].select("Demo sintetis").run()
        self.assertFalse(at.exception, f"Synthetic mode switch failed: {at.exception}")

        # Executive overview must visibly warn that synthetic demo data is active
        warn_texts = " ".join(w.value for w in at.warning)
        self.assertIn("DATA SINTETIS DEMO", warn_texts)

        for page_path in ALL_PAGES:
            at.switch_page(page_path).run()
            self.assertFalse(
                at.exception,
                f"Page {page_path} failed in synthetic mode: {at.exception}",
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

        sample_piu = (ROOT / "sample_data" / "piutang_toko_sample.csv").read_bytes()
        df_ok, err_ok = parse_uploaded_csv(sample_piu, "piutang")
        self.assertIsNone(err_ok)
        self.assertIsNotNone(df_ok)
        self.assertGreater(len(df_ok), 0)

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.read_csv(ROOT / "sample_data" / "master_produk_sample.csv").to_excel(
                writer, sheet_name="MASTER_PRODUK_CLEAN", index=False
            )
            pd.read_csv(ROOT / "sample_data" / "payroll_rekap_sample.csv").to_excel(
                writer, sheet_name="PAYROLL_CLEAN", index=False
            )
        loaded, warns = parse_uploaded_workbook(buf.getvalue())
        self.assertEqual(warns, [])
        self.assertIn("master_produk", loaded)
        self.assertIn("payroll", loaded)


if __name__ == "__main__":
    unittest.main()
