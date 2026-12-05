"""
Kode resolver for the tiered "Paket B" strategy (UMKM Maltajaya product catalog).

Product code anatomy (mined from ~2.7k original codes):
    PREFIX + MODEL(1-3 digits) + [MID/VARIANT letters] + SIZE(cm) + [VARIANT letters]
Per prefix the variant abbreviation sits either BEFORE the size (e.g. MTT018BR12, patung)
or AFTER the size (e.g. DK010H15CL, salib: material + size + colour).

Tiered policy (only use a guessed code when the evidence is strong):
  * Missing kode  -> IMPUTED_FROM_SIBLING when ONE (prefix, model) sibling exists with the
                     same sub_kategori + name stem + size AND the variant abbreviation is
                     known with >= MIN_ABBR_SHARE and the code does not collide.
                     Otherwise a temporary TMP-* code + `kode_usulan` (suggestion) is kept.
  * Duplicate kode, same price, every variant known & distinct -> REASSIGNED_DUPLICATE
                     (the row whose code already matches its variant keeps its original).
                     Otherwise all rows get <kode>-DUPn (temporary) and are flagged.
  * Duplicate kode with different prices -> never guessed (always -DUPn + flagged).

kode_source: ORIGINAL | IMPUTED_FROM_SIBLING | REASSIGNED_DUPLICATE | TEMP_MISSING | TEMP_DUPLICATE
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

import pandas as pd

NOISE = {"PT", "SG", "SD", "SALIB", "GANTUNG", "DUDUK", "KAYU", "DINDING"}
SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)CM$")
CODE_RE = re.compile(r"^([A-Z]+?)(\d{1,3})(.*)$")
MIN_ABBR_SHARE = 0.6
MIN_PREFIX_SHARE = 0.8
TMP_PREFIX = {"PATUNG": "TMP-PTG", "SALIB": "TMP-SLB"}


def parse_name(nama: Any) -> tuple[str | None, str | None, str]:
    """-> (stem, size_str, variant). stem is None when no `<n>CM` token exists."""
    if nama is None or (isinstance(nama, float) and pd.isna(nama)):
        return None, None, ""
    toks = str(nama).upper().split()
    idx = next((i for i, t in enumerate(toks) if SIZE_RE.match(t)), None)
    if idx is None:
        return None, None, " ".join(toks)
    size = SIZE_RE.match(toks[idx]).group(1)  # type: ignore[union-attr]
    stem = " ".join(t for t in toks[:idx] if t not in NOISE)
    variant = " ".join(toks[idx + 1:])
    return stem, size, variant


def int_size(size: str | None) -> str | None:
    """Size usable inside a code (integers only)."""
    if size is None or "." in size:
        return None
    return size


def parse_code(kode: Any) -> tuple[str, str, str] | None:
    if kode is None or (isinstance(kode, float) and pd.isna(kode)):
        return None
    m = CODE_RE.match(str(kode))
    return (m.group(1), m.group(2), m.group(3)) if m else None


def split_rest(rest: str, sz: str) -> tuple[str, str] | None:
    m = re.search(r"(?<!\d)" + re.escape(sz) + r"(?!\d)", rest)
    if not m:
        return None
    return rest[: m.start()], rest[m.end():]


class KodeResolver:
    def __init__(self, df_work: pd.DataFrame):
        self.df = df_work.copy()
        self._prepare()
        self._mine_patterns()

    # ------------------------------------------------------------------ prepare
    def _prepare(self) -> None:
        df = self.df
        parsed = df["nama_barang"].map(parse_name)
        df["_stem"] = parsed.map(lambda t: t[0])
        df["_size"] = parsed.map(lambda t: t[1])
        df["_variant"] = parsed.map(lambda t: t[2])
        codes = df["kode_clean"].map(parse_code)
        df["_prefix"] = codes.map(lambda t: t[0] if t else None)
        df["_model"] = codes.map(lambda t: t[1] if t else None)
        df["_rest"] = codes.map(lambda t: t[2] if t else None)
        for col in ("_stem", "_size", "_variant", "_prefix", "_model", "_rest"):
            df[col] = df[col].astype(object).where(df[col].notna(), None)

        counts = df.loc[df["kode_clean"].notna(), "kode_clean"].value_counts()
        self.dup_codes = set(counts[counts > 1].index)
        self.used: set[str] = set(df.loc[df["kode_clean"].notna(), "kode_clean"])

    # --------------------------------------------------------------- mine rules
    def _mine_patterns(self) -> None:
        df = self.df
        base = df[df["kode_clean"].notna() & ~df["kode_clean"].isin(self.dup_codes) & df["_prefix"].notna()]
        entries = []
        style_cnt: dict[str, Counter] = defaultdict(Counter)
        for i, r in base.iterrows():
            sz = int_size(r["_size"])
            if sz is None:
                continue
            sp = split_rest(r["_rest"], sz)
            if sp is None:
                continue
            left, right = sp
            kind = "after" if right else ("before" if left else "none")
            style_cnt[r["_prefix"]][kind] += 1
            entries.append((i, r["_prefix"], r["_variant"], left, right))
        self.style = {p: ("AFTER" if c["after"] >= c["before"] else "BEFORE") for p, c in style_cnt.items()}

        self.abbr_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
        for _, prefix, variant, left, right in entries:
            if not variant:
                continue
            abbr = right if self.style[prefix] == "AFTER" else left
            if abbr:
                self.abbr_counts[(prefix, variant)][abbr] += 1

        # sibling index: (sub_kategori, stem, size) -> [(prefix, model, left)]
        self.siblings: dict[tuple[Any, ...], list[tuple[str, str, str]]] = defaultdict(list)
        for i, r in base.iterrows():
            sz = int_size(r["_size"])
            if sz is None or r["_stem"] is None:
                continue
            sp = split_rest(r["_rest"], sz)
            if sp is None:
                continue
            self.siblings[(r["sub_kategori"], r["_stem"], r["_size"])].append((r["_prefix"], r["_model"], sp[0]))

        # per-prefix model stats (for new-model suggestions) and sub_kategori dominant prefix
        self.max_model: dict[str, int] = defaultdict(int)
        self.model_width: dict[str, Counter] = defaultdict(Counter)
        for _, r in base.iterrows():
            self.max_model[r["_prefix"]] = max(self.max_model[r["_prefix"]], int(r["_model"]))
            self.model_width[r["_prefix"]][len(r["_model"])] += 1
        self.sub_prefix: dict[Any, str | None] = {}
        for sub, g in base.groupby("sub_kategori"):
            c = g["_prefix"].value_counts()
            self.sub_prefix[sub] = c.index[0] if c.iloc[0] / c.sum() >= MIN_PREFIX_SHARE else None

    # ------------------------------------------------------------------ helpers
    def abbr_for(self, prefix: str, variant: str) -> str | None:
        c = self.abbr_counts.get((prefix, variant))
        if not c:
            return None
        top, n = c.most_common(1)[0]
        return top if n / sum(c.values()) >= MIN_ABBR_SHARE else None

    def build_code(self, prefix: str, model: str, mid: str, size: str, abbr: str, tail: str = "") -> str:
        if self.style.get(prefix) == "AFTER":
            return f"{prefix}{model}{mid}{size}{abbr}"
        return f"{prefix}{model}{abbr}{size}{tail}"

    def candidate_for_duplicate_row(self, r: pd.Series) -> str | None:
        if r["_prefix"] is None or pd.isna(r["_prefix"]) or not r["_variant"]:
            return None
        sz = int_size(r["_size"])
        if sz is None:
            return None
        sp = split_rest(r["_rest"], sz)
        if sp is None:
            return None
        left, right = sp
        abbr = self.abbr_for(r["_prefix"], r["_variant"])
        if abbr is None:
            return None
        if self.style.get(r["_prefix"]) == "AFTER":
            return f"{r['_prefix']}{r['_model']}{left}{sz}{abbr}"
        return f"{r['_prefix']}{r['_model']}{abbr}{sz}{right}"

    # ------------------------------------------------------------------- resolve
    def resolve(self) -> pd.DataFrame:
        df = self.df
        n = len(df)
        kode = pd.Series([None] * n, index=df.index, dtype=object)
        source = pd.Series([None] * n, index=df.index, dtype=object)
        issue = pd.Series([None] * n, index=df.index, dtype=object)
        usulan = pd.Series([None] * n, index=df.index, dtype=object)
        dup_kind = pd.Series([None] * n, index=df.index, dtype=object)

        # 0) untouched originals
        orig_mask = df["kode_clean"].notna() & ~df["kode_clean"].isin(self.dup_codes)
        kode[orig_mask] = df.loc[orig_mask, "kode_clean"]
        source[orig_mask] = "ORIGINAL"

        # 1) duplicate groups
        for code in sorted(self.dup_codes):
            idxs = list(df.index[df["kode_clean"] == code])
            grp = df.loc[idxs]
            price_conflict = grp["harga_jual"].nunique(dropna=False) > 1
            kind = "CONFLICT_NAME_AND_PRICE" if price_conflict else (
                "DIFF_NAME_SAME_PRICE" if grp["nama_barang"].nunique(dropna=False) > 1 else "EXACT_DUPLICATE_CROSS_SHEET"
            )
            for i in idxs:
                dup_kind[i] = kind

            new_codes: dict[Any, str] = {}
            resolvable = not price_conflict
            if resolvable:
                for i in idxs:
                    nc = self.candidate_for_duplicate_row(df.loc[i])
                    if nc is None:
                        resolvable = False
                        break
                    new_codes[i] = nc
            if resolvable and len(set(new_codes.values())) != len(idxs):
                resolvable = False
            if resolvable and any(nc != code and nc in self.used for nc in new_codes.values()):
                resolvable = False

            if resolvable:
                for i, nc in new_codes.items():
                    kode[i] = nc
                    if nc == code:
                        source[i] = "ORIGINAL"
                        issue[i] = "DUP_VARIANT_RESOLVED_KEPT_ORIGINAL"
                    else:
                        source[i] = "REASSIGNED_DUPLICATE"
                        issue[i] = "DUP_VARIANT_REASSIGNED"
                        self.used.add(nc)
            else:
                for seq, i in enumerate(idxs, start=1):
                    kode[i] = f"{code}-DUP{seq}"
                    source[i] = "TEMP_DUPLICATE"
                    issue[i] = "DUP_PRICE_CONFLICT" if price_conflict else "DUP_NEEDS_REVIEW"

        # 2) missing kode
        miss_idx = list(df.index[df["kode_clean"].isna()])
        tmp_counter = {"PATUNG": 0, "SALIB": 0}
        new_model_alloc: dict[tuple[Any, ...], tuple[str, str]] = {}
        next_model = dict(self.max_model)

        def stub_new_model(r: pd.Series) -> str | None:
            """Suggest a brand-new model for a no-sibling item (max+1 per prefix)."""
            prefix = self.sub_prefix.get(r["sub_kategori"])
            if prefix is None or r["_stem"] is None:
                return None
            key = (r["sub_kategori"], r["_stem"], r["_size"])
            if key not in new_model_alloc:
                nxt = next_model.get(prefix, 0) + 1
                next_model[prefix] = nxt
                width = self.model_width[prefix].most_common(1)[0][0] if self.model_width.get(prefix) else 3
                new_model_alloc[key] = (prefix, str(nxt).zfill(width))
            prefix, model = new_model_alloc[key]
            sz = int_size(r["_size"])
            if self.style.get(prefix) == "BEFORE" and sz and r["_variant"]:
                abbr = self.abbr_for(prefix, r["_variant"])
                if abbr:
                    return f"{prefix}{model}{abbr}{sz}"
            return f"{prefix}{model}?"

        for i in miss_idx:
            r = df.loc[i]
            reason = None
            sib_pm: tuple[str, str] | None = None
            code_guess = None

            sz = int_size(r["_size"])
            if r["_stem"] is None or sz is None:
                reason = "MISSING_KODE_TEMP_NO_SIZE"
            else:
                sibs = self.siblings.get((r["sub_kategori"], r["_stem"], r["_size"]))
                if not sibs:
                    reason = "MISSING_KODE_TEMP_NO_SIBLING"
                else:
                    pm = {(p, m) for p, m, _ in sibs}
                    if len(pm) > 1:
                        reason = "MISSING_KODE_TEMP_AMBIGUOUS_MODEL"
                    else:
                        sib_pm = next(iter(pm))
                        prefix, model = sib_pm
                        mid = Counter(l for _, _, l in sibs).most_common(1)[0][0]
                        if not r["_variant"]:
                            reason = "MISSING_KODE_TEMP_NO_VARIANT"
                        else:
                            abbr = self.abbr_for(prefix, r["_variant"])
                            if abbr is None:
                                reason = "MISSING_KODE_TEMP_UNKNOWN_VARIANT"
                            else:
                                code_guess = self.build_code(prefix, model, mid, sz, abbr)
                                if code_guess in self.used:
                                    reason = "MISSING_KODE_TEMP_COLLISION"
                                    code_guess = None

            if code_guess:
                kode[i] = code_guess
                source[i] = "IMPUTED_FROM_SIBLING"
                issue[i] = "MISSING_KODE_IMPUTED_SIBLING"
                self.used.add(code_guess)
            else:
                tmp_counter[r["kategori"]] += 1
                kode[i] = f"{TMP_PREFIX[r['kategori']]}-{tmp_counter[r['kategori']]:03d}"
                source[i] = "TEMP_MISSING"
                issue[i] = reason
                if reason == "MISSING_KODE_TEMP_NO_SIBLING":
                    usulan[i] = stub_new_model(r)
                elif sib_pm is not None:
                    usulan[i] = f"{sib_pm[0]}{sib_pm[1]}?"

        out = df.copy()
        out["kode"] = kode
        out["kode_source"] = source
        out["kode_issue"] = issue
        out["kode_usulan"] = usulan
        out["dup_kind"] = dup_kind
        return out


def derive_status(row: pd.Series) -> str:
    harga_nan = pd.isna(row["harga_jual"])
    src = row["kode_source"]
    if src == "TEMP_MISSING":
        return "MISSING_KODE_AND_HARGA" if harga_nan else "MISSING_KODE_TMP"
    if src == "TEMP_DUPLICATE":
        return f"DUPLICATE_KODE_{row['dup_kind']}"
    if harga_nan:
        return "MISSING_HARGA"
    if src == "IMPUTED_FROM_SIBLING":
        return "IMPUTED_KODE_FROM_SIBLING"
    if src == "REASSIGNED_DUPLICATE":
        return "REASSIGNED_DUPLICATE_KODE"
    return "VALID"
