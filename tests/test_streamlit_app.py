"""Automated headless tests for the Maltajaya Streamlit dashboard using AppTest."""

from __future__ import annotations

import io
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from utils.operational_data import parse_uploaded_csv, parse_uploaded_workbook
from utils.privacy import mask_dataframe, mask_payroll_and_absensi

# Pengujian halaman tanpa backend; gerbang token diuji terpisah di TestOwnerAccess.
os.environ.setdefault("DS_ALLOW_ANONYMOUS", "1")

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
                    },
                    {
                        "bulan": "2026-11",
                        "pemasukan": 8000000,
                        "pengeluaran": 9000000,
                        "saldo_akhir": 2000000,
                    },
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

    def test_source_tab_parser_and_tmp_dup_exclusion(self) -> None:
        from utils.data import _enrich_master_produk
        from utils.sheet_parser import parse_source_tabs

        patung_rows = [
            ["PATUNG MARIA TANGAN TERBUKA"],
            ["No", "Kode", "Nama Barang", "Harga"],
            [1, "MTT001W20", "PT MARIA 20CM WARNA", 75000],
            [2, "TMP-PTG-001", "PT MARIA TANPA KODE", 50000],
            [3, "MTT001W20-DUP1", "PT MARIA DUPLIKAT", 75000],
        ]
        salib_rows = [
            ["SALIB DINDING KAYU"],
            ["No", "Kode", "Nama Barang", "Harga"],
            [1, "DK001H15", "SALIB KAYU 15CM HITAM", "25,500"],
        ]
        sheet1_rows = [
            ["10 OKT SD 23 OKT 26"],
            ["NO", "NAMA", 10],
            [None, None, "M", "L", "T", "P"],
            [1, "KARYAWAN UJI", 1, 0, 0, 0],
        ]
        sheet2_rows = [
            [None, None, "STUDIO MALTA"],
            [None, None, "JL. GANJURAN"],
            [],
            [],
            ["Nama :", "PELANGGAN UJI", None, "Ganjuran,", 44981],
            [None, "JAKARTA"],
            [],
            ["Banyak", "KODE", "NAMA BARANG", "HARGA", "JUMLAH (Rp)"],
            ["nya"],
            [1, "DK001H15", "SALIB KAYU 15CM HITAM", 25500, 25500],
        ]
        parsed = parse_source_tabs(patung_rows, salib_rows, sheet1_rows, sheet2_rows)
        master = _enrich_master_produk(parsed["master_produk"])
        self.assertEqual(set(master["kode"]), {"MTT001W20", "DK001H15"})
        self.assertEqual(int(master.loc[master["kode"] == "DK001H15", "harga_jual"].iloc[0]), 25500)
        self.assertEqual(len(parsed["absensi"]), 1)
        self.assertEqual(len(parsed["nota"]), 1)

    def test_apps_script_payload_parser_and_token_guard(self) -> None:
        from utils.gsheets_sync import parse_apps_script_payload

        with self.assertRaises(PermissionError):
            parse_apps_script_payload({"ok": False, "error": "Unauthorized"})

        payload = {
            "ok": True,
            "tabs": {
                "PATUNG": [
                    ["PATUNG MARIA"],
                    ["No", "Kode", "Nama Barang", "Harga"],
                    [1, "PM001W20", "PT MARIA 20CM WARNA", 75000],
                ],
                "SALIB": [
                    ["SALIB KAYU"],
                    ["No", "Kode", "Nama Barang", "Harga"],
                    [1, "SK001H15", "SALIB KAYU 15CM HITAM", 25500],
                ],
                "Sheet1": [],
                "Sheet2": [],
                "PIUTANG_CLEAN": [
                    ["nama_toko", "total_tagihan", "sisa_piutang", "hari_lewat_tempo", "status_piutang"],
                    ["Toko B", 500000, 200000, 5, "Lancar"],
                ],
            },
        }
        datasets = parse_apps_script_payload(payload)
        self.assertEqual(len(datasets["master_produk"]), 2)
        self.assertIn("piutang", datasets)
        self.assertEqual(len(datasets["piutang"]), 1)


class _FakeBackend(BaseHTTPRequestHandler):
    """Meniru GET /ds/datasets dan /ds/datasets/<key> dari backend Maltajaya."""

    def log_message(self, *args) -> None:  # noqa: D401 - senyapkan log server uji
        pass

    def do_GET(self) -> None:  # noqa: N802
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if token != "token-owner":
            body, status = {"success": False, "error": {"code": "FORBIDDEN", "message": "Dasbor data hanya untuk Owner & Manajer."}}, 403
        elif self.path.endswith("/ds/datasets/piutang"):
            rows = [{"toko_id": "C-1", "nama_toko": "Toko Uji", "kota": "Bantul", "total_tagihan": "500000", "total_bayar": "0",
                     "sisa_piutang": "500000", "hari_lewat_tempo": 75, "status_piutang": "Menunggak",
                     "skor_risiko_ai": 0.8, "kategori_risiko": "Tinggi", "jatuh_tempo": "2026-10-01", "tanggal_nota": "2026-09-01"}]
            body, status = {"success": True, "data": {"dataset": "piutang", "rows": rows}}, 200
        elif self.path.endswith("/ds/datasets/mutasi_stok"):
            rows = [{"bulan": "2026-11", "kategori": "PATUNG", "sub_kategori": "PATUNG MARIA",
                     "stok_masuk_qc": "20", "stok_keluar_nota": "15", "net_mutasi": "5",
                     "estimasi_nilai_penjualan": "750000"}]
            body, status = {"success": True, "data": {"dataset": "mutasi_stok", "rows": rows}}, 200
        elif "/ds/datasets/" in self.path:
            body, status = {"success": True, "data": {"rows": []}}, 200
        else:
            body, status = {"success": True, "data": ["piutang", "mutasi_stok", "kas_bulanan"]}, 200
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TestOwnerAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = HTTPServer(("127.0.0.1", 0), _FakeBackend)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.env = {"DS_API_BASE_URL": f"http://127.0.0.1:{cls.server.server_port}/api/v1", "DS_ALLOW_ANONYMOUS": ""}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def _run(self, token: str | None, page: str | None = None) -> AppTest:
        st.cache_data.clear()
        with mock.patch("utils.app_access.st.secrets", {}), mock.patch.dict(os.environ, self.env):
            at = AppTest.from_file(APP_PATH, default_timeout=30)
            if token:
                at.query_params["token"] = token
            at.run()
            if page:
                at.switch_page(page).run()
        return at

    def test_without_token_dashboard_is_locked(self) -> None:
        at = self._run(None)
        self.assertFalse(at.exception)
        self.assertIn("hanya untuk Owner & Manajer", " ".join(i.value for i in at.info))
        self.assertEqual(len(at.metric), 0)

    def test_non_owner_token_is_rejected(self) -> None:
        at = self._run("token-admin")
        self.assertFalse(at.exception)
        self.assertIn("Dasbor data hanya untuk Owner & Manajer.", " ".join(w.value for w in at.warning))
        self.assertEqual(len(at.metric), 0)

    def test_owner_token_reads_app_data_with_names_masked(self) -> None:
        at = self._run("token-owner", "app_pages/analisis_piutang.py")
        self.assertFalse(at.exception)
        self.assertGreater(len(at.metric), 0)
        shown = " ".join(str(df.value.to_csv()) for df in at.dataframe)
        self.assertNotIn("Toko Uji", shown)

    def test_owner_token_reads_mutasi_stok_and_backend_url_fallbacks(self) -> None:
        from utils.app_access import api_base_url

        at = self._run("token-owner", "app_pages/analisis_penjualan_stok.py")
        self.assertFalse(at.exception)
        self.assertGreater(len(at.metric), 0)

        with mock.patch("utils.app_access.st.secrets", {}), mock.patch.dict(
            os.environ, {"MALTAJAYA_API_URL": "https://api.example.com/api/v1/"}, clear=False
        ):
            os.environ.pop("DS_API_BASE_URL", None)
            self.assertEqual(api_base_url(), "https://api.example.com/api/v1")

    def test_anonymous_allowed_reads_local_secret_safely(self) -> None:
        from utils.app_access import anonymous_allowed

        with mock.patch.dict(os.environ, {"DS_ALLOW_ANONYMOUS": ""}, clear=False):
            with mock.patch("utils.app_access.st.secrets", {}):
                self.assertFalse(anonymous_allowed())
            with mock.patch("utils.app_access.st.secrets", {"backend": {"allow_anonymous": True}}):
                self.assertTrue(anonymous_allowed())

    def test_no_material_icons_remain_in_ui(self) -> None:
        ui_files = [
            ROOT / "streamlit_app.py",
            *(ROOT / "app_pages").glob("*.py"),
            *(ROOT / "utils").glob("*.py"),
        ]
        for path in ui_files:
            content = path.read_text(encoding="utf-8")
            self.assertNotIn(":material/", content, f"Icon still present in {path}")

    def test_data_dictionary_reflects_clean_schema_and_masking_policy(self) -> None:
        doc_text = (ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
        for obsolete in ("TMP-PTG", "TMP-SLB", "-DUP", "REVIEW_MISSING_KODE", "REVIEW_DUPLICATE_KODE"):
            self.assertNotIn(obsolete, doc_text)
        self.assertIn("Karyawan-XX", doc_text)
        self.assertIn("/api/v1/ds/datasets/:key", doc_text)


if __name__ == "__main__":
    unittest.main()
