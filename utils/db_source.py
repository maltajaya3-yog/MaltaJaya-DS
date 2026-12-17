"""Baca data operasional langsung dari database aplikasi Maltajaya (PostgreSQL/Neon), hanya-baca.

Dipakai untuk tiga pertanyaan bisnis (piutang toko, mutasi stok & penjualan, kas bulanan) agar dasbor
online menampilkan data nyata tanpa menyimpan file data di repositori publik.

Koneksi diambil dari Secrets Streamlit (`[database] url = "postgresql://..."`) atau variabel lingkungan
`DS_DATABASE_URL`. Gunakan akun database **hanya-baca** (lihat README bagian "Sumber data dari database").
Nama toko tidak pernah dibaca dari database: dasbor publik hanya memakai kode pelanggan.
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

TODAY_SQL = "(NOW() AT TIME ZONE 'Asia/Jakarta')::date"

# Saldo per toko mengikuti view v_customer_receivable_balances dan logika umur piutang di backend
# (nota tempo yang masih bersisa; hari lewat tempo dihitung dari jatuh tempo tertua yang belum lunas).
PIUTANG_SQL = f"""
WITH paid AS (
    SELECT invoice_id, SUM(credit) AS amount
      FROM receivable_entries WHERE entry_type = 'pembayaran' AND invoice_id IS NOT NULL
     GROUP BY invoice_id
), open_tempo AS (
    SELECT i.customer_id, i.due_date, GREATEST(0, i.total_amount - COALESCE(p.amount, 0)) AS outstanding
      FROM sales_invoices i LEFT JOIN paid p ON p.invoice_id = i.id
     WHERE i.status = 'confirmed' AND i.payment_type = 'tempo'
), aging AS (
    SELECT customer_id, MIN(due_date) FILTER (WHERE outstanding > 0) AS jatuh_tempo
      FROM open_tempo GROUP BY customer_id
), latest_risk AS (
    SELECT DISTINCT ON (customer_id) customer_id, risk_score, risk_label
      FROM ai_risk_predictions ORDER BY customer_id, created_at DESC
)
SELECT v.customer_code AS toko_id,
       v.customer_code AS nama_toko,
       v.city AS kota,
       v.total_debit AS total_tagihan,
       v.total_credit AS total_bayar,
       v.current_balance AS sisa_piutang,
       a.jatuh_tempo,
       GREATEST(0, {TODAY_SQL} - a.jatuh_tempo) AS hari_lewat_tempo,
       r.risk_score AS skor_risiko_ai,
       INITCAP(r.risk_label) AS kategori_risiko
  FROM v_customer_receivable_balances v
  LEFT JOIN aging a ON a.customer_id = v.customer_id
  LEFT JOIN latest_risk r ON r.customer_id = v.customer_id
 WHERE v.total_entries > 0
"""

MUTASI_SQL = """
WITH stok AS (
    SELECT TO_CHAR(m.created_at AT TIME ZONE 'Asia/Jakarta', 'YYYY-MM') AS bulan, m.product_id,
           SUM(m.qty_change) FILTER (WHERE m.movement_type = 'qc_in') AS masuk,
           SUM(-m.qty_change) FILTER (WHERE m.movement_type = 'invoice_out') AS keluar,
           SUM(m.qty_change) FILTER (WHERE m.movement_type = 'invoice_void_in') AS batal
      FROM stock_movements m
     WHERE m.movement_type IN ('qc_in', 'invoice_out', 'invoice_void_in')
     GROUP BY 1, 2
), nilai AS (
    SELECT TO_CHAR(i.invoice_date, 'YYYY-MM') AS bulan, ii.product_id, SUM(ii.line_total) AS nilai
      FROM invoice_items ii JOIN sales_invoices i ON i.id = ii.invoice_id
     WHERE i.status = 'confirmed'
     GROUP BY 1, 2
)
SELECT COALESCE(s.bulan, n.bulan) AS bulan,
       UPPER(p.main_category) AS kategori,
       UPPER(COALESCE(NULLIF(BTRIM(p.sub_category), ''), p.main_category)) AS sub_kategori,
       SUM(COALESCE(s.masuk, 0))::int AS stok_masuk_qc,
       SUM(COALESCE(s.keluar, 0) - COALESCE(s.batal, 0))::int AS stok_keluar_nota,
       SUM(COALESCE(n.nilai, 0))::bigint AS estimasi_nilai_penjualan
  FROM stok s
  FULL JOIN nilai n ON n.bulan = s.bulan AND n.product_id = s.product_id
  JOIN products p ON p.id = COALESCE(s.product_id, n.product_id)
 GROUP BY 1, 2, 3
 ORDER BY 1, 2, 3
"""

KAS_SQL = """
SELECT month_key AS bulan, total_in AS pemasukan, total_out AS pengeluaran, net_cashflow AS arus_kas_bersih
  FROM v_monthly_cash_summary ORDER BY month_key
"""

QUERIES = {"piutang": PIUTANG_SQL, "mutasi_stok": MUTASI_SQL, "kas_bulanan": KAS_SQL}
SOURCE_LABEL = "Database aplikasi (hanya-baca)"


def database_url() -> str:
    try:
        url = st.secrets.get("database", {}).get("url", "")
    except Exception:  # Tidak ada secrets.toml saat dijalankan lokal.
        url = ""
    return url or os.environ.get("DS_DATABASE_URL", "")


def _finish(key: str, df: pd.DataFrame) -> pd.DataFrame:
    if key == "piutang" and not df.empty:
        for col in ("total_tagihan", "total_bayar", "sisa_piutang", "hari_lewat_tempo"):
            df[col] = pd.to_numeric(df[col]).fillna(0)
        df["skor_risiko_ai"] = pd.to_numeric(df["skor_risiko_ai"])
        df["status_piutang"] = "Tempo Berjalan"
        df.loc[df["sisa_piutang"] <= 0, "status_piutang"] = "Lunas"
        df.loc[(df["sisa_piutang"] > 0) & (df["hari_lewat_tempo"] > 0), "status_piutang"] = "Menunggak"
        df.loc[df["sisa_piutang"] <= 0, "hari_lewat_tempo"] = 0
    if key == "mutasi_stok" and not df.empty:
        df["net_mutasi"] = df["stok_masuk_qc"] - df["stok_keluar_nota"]
    if key == "kas_bulanan" and not df.empty:
        for col in ("pemasukan", "pengeluaran", "arus_kas_bersih"):
            df[col] = pd.to_numeric(df[col])
        # Saldo akhir = akumulasi arus kas sejak transaksi pertama tercatat di aplikasi.
        df["saldo_akhir"] = df["arus_kas_bersih"].cumsum()
    return df


@st.cache_data(ttl=300, show_spinner="Membaca data dari database aplikasi…")
def _load(key: str, url: str) -> pd.DataFrame:
    import psycopg

    with psycopg.connect(url, connect_timeout=15, options="-c default_transaction_read_only=on") as conn:
        cur = conn.execute(QUERIES[key])
        cols = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    return _finish(key, df)


def load_from_database(key: str) -> pd.DataFrame | None:
    """DataFrame dari database, atau None bila database tidak dikonfigurasi/gagal/kosong untuk key ini."""
    url = database_url()
    if key not in QUERIES or not url:
        return None
    try:
        df = _load(key, url)
    except Exception as exc:  # Database tidur/putus: dasbor tetap jalan memakai sumber berikutnya.
        st.warning(f"Database aplikasi belum bisa dibaca ({type(exc).__name__}). Coba muat ulang sebentar lagi.", icon=":material/cloud_off:")
        return None
    return None if df.empty else df
