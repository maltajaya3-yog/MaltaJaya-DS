"""Akses dasbor khusus Owner & Manajer, memakai token dasbor dari aplikasi web Maltajaya.

Alurnya mengikuti backend (modules/ds): aplikasi web meminta token lewat POST /analytics/ds-token
(hanya Owner & Manajer, berlaku 1 jam), lalu membuka dasbor dengan `?token=...`. Dasbor memeriksa token
ke GET /ds/datasets dan mengambil data operasional dari GET /ds/datasets/<key>. Streamlit tidak menyimpan
kredensial database apa pun.

Konfigurasi (Secrets Streamlit atau variabel lingkungan):
- `[backend] api_url = "https://.../api/v1"`  atau  `DS_API_BASE_URL`
- `DS_ALLOW_ANONYMOUS=1` hanya untuk pengembangan lokal & pengujian otomatis. Jangan dipasang di cloud.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

import pandas as pd
import streamlit as st

# Dataset operasional yang dibaca dari backend. Katalog & payroll tetap dari sumber tim DS (Google Sheets).
API_DATASETS = ("piutang", "mutasi_stok", "kas_bulanan")
SOURCE_LABEL = "Aplikasi Maltajaya (data langsung)"
TEXT_COLUMNS = {"toko_id", "nama_toko", "kota", "bulan", "kategori", "sub_kategori", "status_piutang",
                "kategori_risiko", "tanggal_nota", "jatuh_tempo"}
APP_HINT = "Buka dasbor ini dari menu **Analisis data** di aplikasi Maltajaya dengan akun Owner & Manajer."


class AccessError(Exception):
    pass


def api_base_url() -> str:
    try:
        url = st.secrets.get("backend", {}).get("api_url", "") or st.secrets.get("MALTAJAYA_API_URL", "")
    except Exception:  # Tidak ada secrets.toml saat dijalankan lokal.
        url = ""
    return (url or os.environ.get("DS_API_BASE_URL", "") or os.environ.get("MALTAJAYA_API_URL", "")).rstrip("/")


def anonymous_allowed() -> bool:
    if os.environ.get("DS_ALLOW_ANONYMOUS", "").lower() in ("1", "true", "yes"):
        return True
    try:
        # Hanya untuk pengembangan lokal di .streamlit/secrets.toml; JANGAN dipasang di Streamlit Cloud.
        val = st.secrets.get("backend", {}).get("allow_anonymous", False)
    except Exception:
        return False
    return str(val).lower() in ("1", "true", "yes") if isinstance(val, str) else bool(val)


def _get(path: str, token: str) -> dict:
    req = urllib.request.Request(
        f"{api_base_url()}{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "maltajaya-ds"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        try:
            raw_err = exc.read()
            message = json.loads(raw_err).get("error", {}).get("message", "") if raw_err else ""
        except Exception:
            message = ""
        finally:
            exc.close()
        if exc.code in (401, 403):
            raise AccessError(message or "Akses dasbor ditolak.") from None
        raise


@st.cache_data(ttl=300, show_spinner=False)
def _check_token(token: str, base: str) -> None:
    _get("/ds/datasets", token)


def require_owner_access() -> None:
    """Hentikan aplikasi bila pengunjung tidak membawa token Owner & Manajer yang sah."""
    token = st.query_params.get("token")
    if token:
        st.session_state["ds_token"] = token
    token = st.session_state.get("ds_token")

    if anonymous_allowed() and not token:
        return
    if not api_base_url():
        st.error("Dasbor belum dihubungkan ke backend aplikasi (`[backend] api_url` di Secrets).")
        st.stop()
    if not token:
        st.info(f"Dasbor ini hanya untuk Owner & Manajer. {APP_HINT}")
        st.stop()
    try:
        _check_token(token, api_base_url())
    except AccessError as exc:
        st.session_state.pop("ds_token", None)
        st.warning(f"{exc} {APP_HINT}")
        st.stop()
    except Exception as exc:  # Backend tidur/putus.
        st.error(f"Backend aplikasi belum bisa dihubungi ({type(exc).__name__}). Coba muat ulang sebentar lagi.")
        st.stop()


@st.cache_data(ttl=300, show_spinner="Membaca data dari aplikasi Maltajaya…")
def _fetch(key: str, token: str, base: str) -> pd.DataFrame:
    rows = _get(f"/ds/datasets/{key}", token).get("data", {}).get("rows", [])
    df = pd.DataFrame(rows)
    # PostgreSQL BIGINT dikirim sebagai string JSON; ubah kolom angka kembali menjadi numerik.
    for col in df.columns:
        if col not in TEXT_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_from_app(key: str) -> pd.DataFrame | None:
    """Dataset dari backend untuk sesi yang sudah lolos pemeriksaan token, atau None."""
    token = st.session_state.get("ds_token")
    if key not in API_DATASETS or not token or not api_base_url():
        return None
    try:
        df = _fetch(key, token, api_base_url())
    except AccessError:
        st.warning(f"Sesi dasbor sudah kedaluwarsa. {APP_HINT}")
        return None
    except Exception as exc:
        st.warning(f"Data aplikasi belum bisa dibaca ({type(exc).__name__}). Coba muat ulang sebentar lagi.")
        return None
    return None if df.empty else df
