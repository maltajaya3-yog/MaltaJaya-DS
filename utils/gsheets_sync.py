"""Live read-only Google Sheets sync via Google Apps Script Web App (+ optional Service Account)."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

import pandas as pd
import streamlit as st

from utils.sheet_parser import parse_source_tabs

DEFAULT_SPREADSHEET_ID = "1sKt0rW7wyH3pF-RwwQPtazH7jJvXDSsSG5OFLCZ5pJo"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
OPTIONAL_BUSINESS_TABS = {
    "piutang": "PIUTANG_CLEAN",
    "mutasi_stok": "MUTASI_STOK_CLEAN",
    "kas_bulanan": "KAS_BULANAN_CLEAN",
}


def _coerce_service_account(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    try:
        d = dict(raw)
        return d if d.get("client_email") and d.get("private_key") else None
    except TypeError:
        return None


def get_gsheets_config() -> tuple[str, str | None, str | None, dict[str, Any] | None]:
    """Return (spreadsheet_id, webapp_url, api_token, service_account_dict) safely."""
    spreadsheet_id = os.environ.get("GSHEETS_SPREADSHEET_ID", DEFAULT_SPREADSHEET_ID)
    webapp_url = os.environ.get("GSHEETS_WEBAPP_URL") or None
    api_token = os.environ.get("GSHEETS_API_TOKEN") or None
    sa_dict: dict[str, Any] | None = None

    try:
        secrets = st.secrets
        if "gsheets" in secrets:
            g_sec = secrets["gsheets"]
            if "spreadsheet_id" in g_sec and str(g_sec["spreadsheet_id"]).strip():
                spreadsheet_id = str(g_sec["spreadsheet_id"]).strip()
            if "webapp_url" in g_sec and str(g_sec["webapp_url"]).strip():
                webapp_url = str(g_sec["webapp_url"]).strip()
            if "api_token" in g_sec and str(g_sec["api_token"]).strip():
                api_token = str(g_sec["api_token"]).strip()
            sa_dict = (
                _coerce_service_account(g_sec.get("service_account"))
                or _coerce_service_account(g_sec.get("service_account_json"))
                or _coerce_service_account(g_sec)
            )
        if sa_dict is None and "gcp_service_account" in secrets:
            sa_dict = _coerce_service_account(secrets["gcp_service_account"])
    except Exception:
        pass

    return spreadsheet_id, webapp_url, api_token, sa_dict


def is_gsheets_configured() -> bool:
    """Return True when Apps Script Web App (+ token) or Service Account credentials are configured."""
    _, webapp_url, api_token, sa_dict = get_gsheets_config()
    return bool((webapp_url and api_token) or sa_dict is not None)


def _rows_to_dataframe(rows: list[list[Any]]) -> pd.DataFrame:
    if not rows or len(rows) < 2:
        return pd.DataFrame()
    headers = [str(h).strip() for h in rows[0]]
    width = len(headers)
    normalized = [
        (r + [None] * (width - len(r)))[:width]
        for r in rows[1:]
        if any(cell is not None and str(cell).strip() != "" for cell in r)
    ]
    if not normalized:
        return pd.DataFrame(columns=headers)
    return pd.DataFrame(normalized, columns=headers)


def parse_apps_script_payload(payload: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Convert JSON payload from Google Apps Script into dashboard DataFrames."""
    if not isinstance(payload, dict):
        raise ValueError("Respons Apps Script tidak valid (bukan JSON object).")
    if not payload.get("ok"):
        raise PermissionError(payload.get("error") or "Akses Apps Script ditolak.")

    tabs = payload.get("tabs") or {}
    datasets = parse_source_tabs(
        tabs.get("PATUNG") or [],
        tabs.get("SALIB") or [],
        tabs.get("Sheet1") or [],
        tabs.get("Sheet2") or [],
    )
    for key, sheet_name in OPTIONAL_BUSINESS_TABS.items():
        if sheet_name in tabs:
            df_opt = _rows_to_dataframe(tabs[sheet_name] or [])
            if not df_opt.empty:
                datasets[key] = df_opt
    return datasets


@st.cache_data(ttl="5m", max_entries=4, show_spinner=False, refresh_mode="background")
def _fetch_via_apps_script_cached(
    webapp_url: str,
    api_token: str,
    sync_nonce: int,
) -> dict[str, pd.DataFrame]:
    """Fetch 4 source tabs from the token-protected Google Apps Script endpoint (5m background-refresh TTL)."""
    _ = sync_nonce
    req = urllib.request.Request(
        webapp_url,
        data=json.dumps({"token": api_token}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw_bytes = resp.read()
    payload = json.loads(raw_bytes.decode("utf-8"))
    return parse_apps_script_payload(payload)


@st.cache_data(ttl="5m", max_entries=4, show_spinner=False, refresh_mode="background")
def _fetch_via_service_account_cached(
    spreadsheet_id: str,
    sa_json: str,
    sync_nonce: int,
) -> dict[str, pd.DataFrame]:
    """Optional Service Account batch reader when GCP key creation is permitted."""
    _ = sync_nonce
    import gspread
    from google.oauth2.service_account import Credentials

    sa_info = json.loads(sa_json)
    creds = Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    client = gspread.authorize(creds)
    spreadsheet = client.open_by_key(spreadsheet_id)

    ranges = ["PATUNG!A1:D", "SALIB!A1:D", "Sheet1!A1:BT200", "Sheet2!A1:E300"]
    existing_titles = {ws.title for ws in spreadsheet.worksheets()}
    optional_keys: list[tuple[str, str]] = []
    for key, sheet_name in OPTIONAL_BUSINESS_TABS.items():
        if sheet_name in existing_titles:
            ranges.append(f"'{sheet_name}'!A1:Z")
            optional_keys.append((key, sheet_name))

    batch = spreadsheet.values_batch_get(
        ranges=ranges,
        params={"valueRenderOption": "UNFORMATTED_VALUE"},
    )
    value_ranges = batch.get("valueRanges", [])

    def _vals(idx: int) -> list[list[Any]]:
        return value_ranges[idx].get("values", []) if idx < len(value_ranges) else []

    datasets = parse_source_tabs(_vals(0), _vals(1), _vals(2), _vals(3))
    for offset, (key, _) in enumerate(optional_keys, start=4):
        df_opt = _rows_to_dataframe(_vals(offset))
        if not df_opt.empty:
            datasets[key] = df_opt

    return datasets


def get_live_gsheets_datasets() -> tuple[dict[str, pd.DataFrame], str | None]:
    """Return (datasets_dict, error_message_or_None) from Google Sheets if configured."""
    spreadsheet_id, webapp_url, api_token, sa_dict = get_gsheets_config()
    nonce = int(st.session_state.get("gsheets_sync_nonce", 0))

    if webapp_url and api_token:
        try:
            return _fetch_via_apps_script_cached(webapp_url, api_token, nonce), None
        except Exception as exc:
            return {}, str(exc)

    if sa_dict is not None:
        try:
            return _fetch_via_service_account_cached(
                spreadsheet_id,
                json.dumps(sa_dict, sort_keys=True),
                nonce,
            ), None
        except Exception as exc:
            return {}, str(exc)

    return {}, None


def trigger_gsheets_sync() -> None:
    """Force immediate refresh from Google Sheets on next rerun."""
    st.session_state["gsheets_sync_nonce"] = int(st.session_state.get("gsheets_sync_nonce", 0)) + 1
    _fetch_via_apps_script_cached.clear()
    _fetch_via_service_account_cached.clear()
