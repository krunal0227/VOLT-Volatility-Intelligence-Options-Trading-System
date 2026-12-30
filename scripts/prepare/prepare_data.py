#!/usr/bin/env python3
"""VOLT project data-preparation pipeline.

Reads immutable raw source datasets from:
    - data/optionsdx/spx_eod_*.txt
    - data/fred/DGS1MO.csv
    - data/fred/SP500.csv
    - data/cboe/VIX_History.csv

Writes cleaned Parquet outputs and a JSON quality report to:
    - data/processed/optionsdx/optionsdx_spx_eod_2010_2023.parquet
    - data/processed/fred/dgs1mo_clean.parquet
    - data/processed/fred/sp500_clean.parquet
    - data/processed/cboe/vix_clean.parquet
    - data/processed/merged/daily_market_reference.parquet
    - data/processed/quality_reports/data_quality_report.json

Important guarantees:
    - Raw source files are opened strictly read-only and are never modified,
      renamed, moved, deleted, overwritten, or decompressed.
    - All outputs are written to temporary files first and atomically replaced,
      making the pipeline safe to rerun and idempotent.
    - Missing values are preserved (never fabricated or forward-filled).
    - OptionsDX files are streamed one file at a time into Parquet to keep
      memory usage bounded.

Unit conventions:
    - DGS1MO `risk_free_rate_pct`: annualized percentage points (e.g. 5.60 = 5.60%).
    - DGS1MO / merged `risk_free_rate`: annualized decimal (e.g. 0.0560 = 5.60%).
    - OptionsDX `C_IV` / `P_IV`: implied volatility as reported by OptionsDX (decimal,
      e.g. 0.20 ≈ 20%). Left unmodified.
    - OptionsDX `STRIKE_DISTANCE_PCT`: ratio as reported by OptionsDX (e.g. 0.10 ≈ 10%).
      Left unmodified.
    - VIX `vix_open`, `vix_high`, `vix_low`, `vix_close`: index points representing
      annualized implied volatility in percentage points (e.g. 20.0 = 20%).

Known data-coverage note:
    - FRED SP500 (`data/fred/SP500.csv`) only starts in late 2016 (2016-12-30)
      because FRED only redistributes a rolling 10-year window of S&P Dow Jones
      Indices historical closes. Therefore SP500 does NOT cover 2010–2015 (or most
      of 2016). Do not treat missing `sp500_close` values before 2016-12-30 as
      errors; use `optionsdx_underlying_last` when full 2010–2023 coverage is needed.

Entry point:
    python scripts/prepare/prepare_data.py
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Project paths & constants
# ---------------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
DATA_DIR = SCRIPT_PATH.parents[2] / "data"
PROJECT_ROOT = DATA_DIR.parent

RAW_OPTIONSDX_DIR = DATA_DIR / "optionsdx"
RAW_DGS1MO_PATH = DATA_DIR / "fred" / "DGS1MO.csv"
RAW_SP500_PATH = DATA_DIR / "fred" / "SP500.csv"
RAW_VIX_PATH = DATA_DIR / "cboe" / "VIX_History.csv"

PROCESSED_DIR = DATA_DIR / "processed"
OUT_OPTIONSDX_DIR = PROCESSED_DIR / "optionsdx"
OUT_FRED_DIR = PROCESSED_DIR / "fred"
OUT_CBOE_DIR = PROCESSED_DIR / "cboe"
OUT_MERGED_DIR = PROCESSED_DIR / "merged"
OUT_QUALITY_DIR = PROCESSED_DIR / "quality_reports"

OUT_OPTIONSDX_PARQUET = OUT_OPTIONSDX_DIR / "optionsdx_spx_eod_2010_2023.parquet"
OUT_DGS1MO_PARQUET = OUT_FRED_DIR / "dgs1mo_clean.parquet"
OUT_SP500_PARQUET = OUT_FRED_DIR / "sp500_clean.parquet"
OUT_VIX_PARQUET = OUT_CBOE_DIR / "vix_clean.parquet"
OUT_MERGED_PARQUET = OUT_MERGED_DIR / "daily_market_reference.parquet"
OUT_QUALITY_REPORT = OUT_QUALITY_DIR / "data_quality_report.json"

TARGET_START_DATE = date(2010, 1, 1)
TARGET_END_DATE = date(2023, 12, 31)
TARGET_START_TS = pd.Timestamp(TARGET_START_DATE)
TARGET_END_TS = pd.Timestamp(TARGET_END_DATE)

OPTIONSDX_PATTERN = "spx_eod_*.txt"
OPTIONSDX_FILENAME_RE = re.compile(r"^spx_eod_(\d{4})(\d{2})\.txt$")

REQUIRED_OPTIONSDX_COLUMNS: List[str] = [
    "QUOTE_UNIXTIME",
    "QUOTE_READTIME",
    "QUOTE_DATE",
    "QUOTE_TIME_HOURS",
    "UNDERLYING_LAST",
    "EXPIRE_DATE",
    "EXPIRE_UNIX",
    "DTE",
    "C_DELTA",
    "C_GAMMA",
    "C_VEGA",
    "C_THETA",
    "C_RHO",
    "C_IV",
    "C_VOLUME",
    "C_LAST",
    "C_SIZE",
    "C_BID",
    "C_ASK",
    "STRIKE",
    "P_BID",
    "P_ASK",
    "P_SIZE",
    "P_LAST",
    "P_DELTA",
    "P_GAMMA",
    "P_VEGA",
    "P_THETA",
    "P_RHO",
    "P_IV",
    "P_VOLUME",
    "STRIKE_DISTANCE",
    "STRIKE_DISTANCE_PCT",
]

OPTIONSDX_INT_COLUMNS = ["QUOTE_UNIXTIME", "EXPIRE_UNIX"]
OPTIONSDX_STRING_COLUMNS = ["C_SIZE", "P_SIZE"]
OPTIONSDX_FLOAT_COLUMNS = [
    "QUOTE_TIME_HOURS",
    "UNDERLYING_LAST",
    "DTE",
    "C_DELTA",
    "C_GAMMA",
    "C_VEGA",
    "C_THETA",
    "C_RHO",
    "C_IV",
    "C_VOLUME",
    "C_LAST",
    "C_BID",
    "C_ASK",
    "STRIKE",
    "P_BID",
    "P_ASK",
    "P_LAST",
    "P_DELTA",
    "P_GAMMA",
    "P_VEGA",
    "P_THETA",
    "P_RHO",
    "P_IV",
    "P_VOLUME",
    "STRIKE_DISTANCE",
    "STRIKE_DISTANCE_PCT",
]

OPTIONSDX_ARROW_SCHEMA = pa.schema(
    [
        pa.field("QUOTE_UNIXTIME", pa.int64()),
        pa.field("QUOTE_READTIME", pa.timestamp("us")),
        pa.field("QUOTE_DATE", pa.date32()),
        pa.field("QUOTE_TIME_HOURS", pa.float64()),
        pa.field("UNDERLYING_LAST", pa.float64()),
        pa.field("EXPIRE_DATE", pa.date32()),
        pa.field("EXPIRE_UNIX", pa.int64()),
        pa.field("DTE", pa.float64()),
        pa.field("C_DELTA", pa.float64()),
        pa.field("C_GAMMA", pa.float64()),
        pa.field("C_VEGA", pa.float64()),
        pa.field("C_THETA", pa.float64()),
        pa.field("C_RHO", pa.float64()),
        pa.field("C_IV", pa.float64()),
        pa.field("C_VOLUME", pa.float64()),
        pa.field("C_LAST", pa.float64()),
        pa.field("C_SIZE", pa.string()),
        pa.field("C_BID", pa.float64()),
        pa.field("C_ASK", pa.float64()),
        pa.field("STRIKE", pa.float64()),
        pa.field("P_BID", pa.float64()),
        pa.field("P_ASK", pa.float64()),
        pa.field("P_SIZE", pa.string()),
        pa.field("P_LAST", pa.float64()),
        pa.field("P_DELTA", pa.float64()),
        pa.field("P_GAMMA", pa.float64()),
        pa.field("P_VEGA", pa.float64()),
        pa.field("P_THETA", pa.float64()),
        pa.field("P_RHO", pa.float64()),
        pa.field("P_IV", pa.float64()),
        pa.field("P_VOLUME", pa.float64()),
        pa.field("STRIKE_DISTANCE", pa.float64()),
        pa.field("STRIKE_DISTANCE_PCT", pa.float64()),
        pa.field("source_file", pa.string()),
        pa.field("source_year", pa.int16()),
        pa.field("source_month", pa.int8()),
    ]
)

DGS1MO_ARROW_SCHEMA = pa.schema(
    [
        pa.field("date", pa.date32()),
        pa.field("risk_free_rate_pct", pa.float64()),
        pa.field("risk_free_rate", pa.float64()),
    ]
)

SP500_ARROW_SCHEMA = pa.schema(
    [
        pa.field("date", pa.date32()),
        pa.field("sp500_close", pa.float64()),
    ]
)

VIX_ARROW_SCHEMA = pa.schema(
    [
        pa.field("date", pa.date32()),
        pa.field("vix_open", pa.float64()),
        pa.field("vix_high", pa.float64()),
        pa.field("vix_low", pa.float64()),
        pa.field("vix_close", pa.float64()),
    ]
)

MERGED_ARROW_SCHEMA = pa.schema(
    [
        pa.field("date", pa.date32()),
        pa.field("optionsdx_underlying_last", pa.float64()),
        pa.field("sp500_close", pa.float64()),
        pa.field("vix_close", pa.float64()),
        pa.field("risk_free_rate", pa.float64()),
        pa.field("risk_free_rate_pct", pa.float64()),
    ]
)

LOGGER = logging.getLogger("volt.prepare_data")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def ensure_output_directories() -> None:
    for directory in (
        OUT_OPTIONSDX_DIR,
        OUT_FRED_DIR,
        OUT_CBOE_DIR,
        OUT_MERGED_DIR,
        OUT_QUALITY_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    LOGGER.info("Verified output directory structure under %s", PROCESSED_DIR)


def rel_path(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def temp_path_for(target: Path) -> Path:
    return target.with_name(f".{target.name}.tmp.{os.getpid()}")


def clean_column_name(col: str) -> str:
    """Remove square brackets and surrounding whitespace from a header column."""
    return col.strip().strip("[]").strip()


def parse_source_year_month(path: Path) -> Tuple[Optional[int], Optional[int]]:
    match = OPTIONSDX_FILENAME_RE.match(path.name)
    if not match:
        LOGGER.warning("Filename does not match spx_eod_YYYYMM.txt pattern: %s", path.name)
        return None, None
    return int(match.group(1)), int(match.group(2))


def to_pyarrow_date_array(series: pd.Series) -> pa.Array:
    """Convert a pandas datetime64 or date Series to a pyarrow date32 array."""
    dt = pd.to_datetime(series, errors="coerce")
    return pa.array(dt.dt.date.tolist(), type=pa.date32())


def write_table_atomic(table: pa.Table, target: Path, compression: str = "snappy") -> int:
    """Atomically write a PyArrow table to Parquet and return file size in bytes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path_for(target)
    try:
        pq.write_table(table, tmp, compression=compression)
        tmp.replace(target)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return target.stat().st_size


def write_json_atomic(payload: Dict[str, Any], target: Path) -> int:
    """Atomically write a JSON document and return file size in bytes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path_for(target)
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=False)
            fh.write("\n")
        tmp.replace(target)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return target.stat().st_size


def iso_or_none(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, pd.Timestamp):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val)


def strip_and_nullify_strings(series: pd.Series) -> pd.Series:
    """Strip surrounding whitespace from object/string series and convert blanks to NA."""
    cleaned = series.astype("string").str.strip()
    return cleaned.replace("", pd.NA)


def parse_numeric_with_coercion_count(series: pd.Series) -> Tuple[pd.Series, int]:
    """Parse a raw string column to float64, counting non-blank invalid tokens."""
    stripped = strip_and_nullify_strings(series)
    parsed = pd.to_numeric(stripped, errors="coerce")
    coerced_invalid = int((stripped.notna() & parsed.isna()).sum())
    return parsed.astype("float64"), coerced_invalid


def parse_nullable_int_with_coercion_count(series: pd.Series) -> Tuple[pd.Series, int]:
    """Parse a raw string column to nullable Int64, counting non-blank invalid tokens."""
    stripped = strip_and_nullify_strings(series)
    parsed_float = pd.to_numeric(stripped, errors="coerce")
    coerced_invalid = int((stripped.notna() & parsed_float.isna()).sum())
    # Detect non-integer floats if any exist and coerce them to NA.
    non_int_mask = parsed_float.notna() & (np.floor(parsed_float) != parsed_float)
    coerced_non_int = int(non_int_mask.sum())
    if coerced_non_int:
        parsed_float = parsed_float.mask(non_int_mask, np.nan)
    return parsed_float.astype("Int64"), coerced_invalid + coerced_non_int


def df_to_optionsdx_arrow_table(df: pd.DataFrame) -> pa.Table:
    """Convert a cleaned OptionsDX pandas DataFrame to a strictly typed Arrow table."""
    arrays: List[pa.Array] = []
    for field in OPTIONSDX_ARROW_SCHEMA:
        name = field.name
        col = df[name]
        if pa.types.is_date32(field.type):
            arrays.append(to_pyarrow_date_array(col))
        elif pa.types.is_timestamp(field.type):
            dt = pd.to_datetime(col, errors="coerce")
            # Drop tz info if accidentally present and cast to microsecond timestamp.
            if getattr(dt.dt, "tz", None) is not None:
                dt = dt.dt.tz_convert(None)
            arrays.append(pa.array(dt.astype("datetime64[us]"), type=field.type))
        elif pa.types.is_integer(field.type):
            arrays.append(pa.array(col.to_list(), type=field.type))
        elif pa.types.is_floating(field.type):
            arrays.append(pa.array(col.to_numpy(dtype="float64", na_value=np.nan), type=field.type, from_pandas=True))
        elif pa.types.is_string(field.type):
            arrays.append(pa.array(col.astype("object").where(col.notna(), None).tolist(), type=field.type))
        else:
            raise TypeError(f"Unsupported schema field type for {name}: {field.type}")
    return pa.Table.from_arrays(arrays, schema=OPTIONSDX_ARROW_SCHEMA)


# ---------------------------------------------------------------------------
# Stage 1: OptionsDX
# ---------------------------------------------------------------------------


def process_optionsdx() -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Read, clean, validate, and stream all OptionsDX raw files into Parquet."""
    if not RAW_OPTIONSDX_DIR.exists():
        raise FileNotFoundError(f"OptionsDX raw directory not found: {RAW_OPTIONSDX_DIR}")

    files = sorted(RAW_OPTIONSDX_DIR.glob(OPTIONSDX_PATTERN))
    if not files:
        raise FileNotFoundError(
            f"No OptionsDX files matching {OPTIONSDX_PATTERN!r} found in {RAW_OPTIONSDX_DIR}"
        )

    LOGGER.info("Discovered %d OptionsDX files in %s", len(files), rel_path(RAW_OPTIONSDX_DIR))

    rows_read_per_file: Dict[str, int] = {}
    row_counts_by_ym: Dict[str, int] = defaultdict(int)
    row_counts_by_year: Dict[str, int] = defaultdict(int)
    missing_counts: Counter = Counter()
    coercion_counts: Counter = Counter()

    raw_column_names_seen: List[str] = []
    min_quote_date: Optional[date] = None
    max_quote_date: Optional[date] = None
    min_expire_date: Optional[date] = None
    max_expire_date: Optional[date] = None

    quote_date_to_files: Dict[date, List[str]] = defaultdict(list)
    daily_underlying: Dict[date, Tuple[float, int]] = {}  # date -> (underlying_last, n_distinct_non_null)
    daily_underlying_multi_value_days: List[Dict[str, Any]] = []

    total_rows = 0
    total_exact_duplicates_within_file = 0
    total_duplicate_contract_keys_within_file = 0
    exact_duplicates_by_file: Dict[str, int] = {}

    out_of_range_quote_date_count = 0
    out_of_range_quote_date_by_file: Dict[str, int] = {}
    expire_before_quote_count = 0
    expire_before_quote_by_file: Dict[str, int] = {}

    bid_ask_counts: Counter = Counter()
    bid_ask_by_file: Dict[str, Dict[str, int]] = {}
    strike_non_positive_count = 0
    strike_non_positive_by_file: Dict[str, int] = {}

    # Track cross-file exact duplicates after the streaming pass if any date overlaps.
    cross_file_exact_duplicates = 0

    tmp_parquet = temp_path_for(OUT_OPTIONSDX_PARQUET)
    writer: Optional[pq.ParquetWriter] = None

    try:
        writer = pq.ParquetWriter(tmp_parquet, OPTIONSDX_ARROW_SCHEMA, compression="snappy")

        for idx, file_path in enumerate(files, start=1):
            source_file = file_path.name
            source_year, source_month = parse_source_year_month(file_path)

            # Read everything as raw strings first so invalid tokens are never
            # silently guessed and C_SIZE / P_SIZE stay exact strings.
            df = pd.read_csv(
                file_path,
                dtype=str,
                keep_default_na=False,
                skipinitialspace=True,
                low_memory=False,
            )

            raw_cols = list(df.columns)
            if not raw_column_names_seen:
                raw_column_names_seen = raw_cols
            elif raw_cols != raw_column_names_seen:
                LOGGER.warning(
                    "Header layout differs from first file in %s", source_file
                )

            df.columns = [clean_column_name(c) for c in df.columns]

            missing_required = [c for c in REQUIRED_OPTIONSDX_COLUMNS if c not in df.columns]
            if missing_required:
                raise ValueError(
                    f"Missing required columns in {source_file}: {missing_required}"
                )

            # Preserve only the expected raw columns in canonical order.
            df = df[REQUIRED_OPTIONSDX_COLUMNS].copy()
            n_rows = len(df)
            rows_read_per_file[source_file] = n_rows
            total_rows += n_rows

            if source_year is not None and source_month is not None:
                row_counts_by_ym[f"{source_year:04d}-{source_month:02d}"] += n_rows
                row_counts_by_year[f"{source_year:04d}"] += n_rows

            # Parse integer columns (nullable Int64).
            for col in OPTIONSDX_INT_COLUMNS:
                df[col], n_bad = parse_nullable_int_with_coercion_count(df[col])
                if n_bad:
                    coercion_counts[col] += n_bad

            # Parse datetime/date columns.
            readtime_raw = strip_and_nullify_strings(df["QUOTE_READTIME"])
            readtime_parsed = pd.to_datetime(readtime_raw, errors="coerce")
            bad_rt = int((readtime_raw.notna() & readtime_parsed.isna()).sum())
            if bad_rt:
                coercion_counts["QUOTE_READTIME"] += bad_rt
            df["QUOTE_READTIME"] = readtime_parsed

            qdate_raw = strip_and_nullify_strings(df["QUOTE_DATE"])
            qdate_parsed = pd.to_datetime(qdate_raw, format="%Y-%m-%d", errors="coerce")
            bad_qd = int((qdate_raw.notna() & qdate_parsed.isna()).sum())
            if bad_qd:
                coercion_counts["QUOTE_DATE"] += bad_qd
            df["QUOTE_DATE"] = qdate_parsed

            edate_raw = strip_and_nullify_strings(df["EXPIRE_DATE"])
            edate_parsed = pd.to_datetime(edate_raw, format="%Y-%m-%d", errors="coerce")
            bad_ed = int((edate_raw.notna() & edate_parsed.isna()).sum())
            if bad_ed:
                coercion_counts["EXPIRE_DATE"] += bad_ed
            df["EXPIRE_DATE"] = edate_parsed

            # Parse float columns.
            for col in OPTIONSDX_FLOAT_COLUMNS:
                df[col], n_bad = parse_numeric_with_coercion_count(df[col])
                if n_bad:
                    coercion_counts[col] += n_bad

            # Keep C_SIZE and P_SIZE as cleaned strings (blanks -> NA).
            for col in OPTIONSDX_STRING_COLUMNS:
                df[col] = strip_and_nullify_strings(df[col])

            # Add lineage columns.
            df["source_file"] = source_file
            df["source_year"] = pd.Series(
                [source_year] * n_rows, dtype="Int16"
            )
            df["source_month"] = pd.Series(
                [source_month] * n_rows, dtype="Int8"
            )

            # Update date ranges & overlap tracking.
            valid_qd = df["QUOTE_DATE"].dropna()
            if not valid_qd.empty:
                f_min_qd = valid_qd.min().date()
                f_max_qd = valid_qd.max().date()
                min_quote_date = f_min_qd if min_quote_date is None else min(min_quote_date, f_min_qd)
                max_quote_date = f_max_qd if max_quote_date is None else max(max_quote_date, f_max_qd)

                for d_ts in valid_qd.unique():
                    d = pd.Timestamp(d_ts).date()
                    quote_date_to_files[d].append(source_file)

                # Daily UNDERLYING_LAST aggregation (non-null values per QUOTE_DATE).
                grouped = df.groupby(df["QUOTE_DATE"].dt.date, sort=True)["UNDERLYING_LAST"]
                for d, grp in grouped:
                    non_null = grp.dropna()
                    if non_null.empty:
                        continue
                    distinct_vals = non_null.unique()
                    n_distinct = len(distinct_vals)
                    chosen = float(non_null.iloc[-1])
                    if n_distinct > 1:
                        daily_underlying_multi_value_days.append(
                            {
                                "date": d.isoformat(),
                                "source_file": source_file,
                                "n_distinct": int(n_distinct),
                                "min": float(non_null.min()),
                                "max": float(non_null.max()),
                                "chosen_last": chosen,
                            }
                        )
                    daily_underlying[d] = (chosen, n_distinct)

            valid_ed = df["EXPIRE_DATE"].dropna()
            if not valid_ed.empty:
                f_min_ed = valid_ed.min().date()
                f_max_ed = valid_ed.max().date()
                min_expire_date = f_min_ed if min_expire_date is None else min(min_expire_date, f_min_ed)
                max_expire_date = f_max_ed if max_expire_date is None else max(max_expire_date, f_max_ed)

            # Missing-value counts across all output columns.
            na_series = df.isna().sum()
            for col_name, cnt in na_series.items():
                if cnt:
                    missing_counts[col_name] += int(cnt)

            # Validation: QUOTE_DATE within [2010-01-01, 2023-12-31].
            oor_mask = df["QUOTE_DATE"].notna() & (
                (df["QUOTE_DATE"] < TARGET_START_TS) | (df["QUOTE_DATE"] > TARGET_END_TS)
            )
            n_oor = int(oor_mask.sum())
            if n_oor:
                out_of_range_quote_date_count += n_oor
                out_of_range_quote_date_by_file[source_file] = n_oor

            # Validation: EXPIRE_DATE >= QUOTE_DATE.
            ebq_mask = (
                df["EXPIRE_DATE"].notna()
                & df["QUOTE_DATE"].notna()
                & (df["EXPIRE_DATE"] < df["QUOTE_DATE"])
            )
            n_ebq = int(ebq_mask.sum())
            if n_ebq:
                expire_before_quote_count += n_ebq
                expire_before_quote_by_file[source_file] = n_ebq

            # Validation: bid/ask non-negative and bid <= ask.
            file_ba: Dict[str, int] = {}
            c_bid_neg = int((df["C_BID"].notna() & (df["C_BID"] < 0)).sum())
            c_ask_neg = int((df["C_ASK"].notna() & (df["C_ASK"] < 0)).sum())
            p_bid_neg = int((df["P_BID"].notna() & (df["P_BID"] < 0)).sum())
            p_ask_neg = int((df["P_ASK"].notna() & (df["P_ASK"] < 0)).sum())
            c_crossed = int(
                (df["C_BID"].notna() & df["C_ASK"].notna() & (df["C_BID"] > df["C_ASK"])).sum()
            )
            p_crossed = int(
                (df["P_BID"].notna() & df["P_ASK"].notna() & (df["P_BID"] > df["P_ASK"])).sum()
            )
            for key, val in (
                ("c_bid_negative", c_bid_neg),
                ("c_ask_negative", c_ask_neg),
                ("p_bid_negative", p_bid_neg),
                ("p_ask_negative", p_ask_neg),
                ("c_bid_gt_c_ask", c_crossed),
                ("p_bid_gt_p_ask", p_crossed),
            ):
                if val:
                    bid_ask_counts[key] += val
                    file_ba[key] = val
            if file_ba:
                bid_ask_by_file[source_file] = file_ba

            # Validation: STRIKE > 0 where present.
            n_strike_bad = int((df["STRIKE"].notna() & (df["STRIKE"] <= 0)).sum())
            if n_strike_bad:
                strike_non_positive_count += n_strike_bad
                strike_non_positive_by_file[source_file] = n_strike_bad

            # Duplicate counts within file (on raw 33 columns, excluding source_*).
            n_dup_exact = int(df.duplicated(subset=REQUIRED_OPTIONSDX_COLUMNS, keep="first").sum())
            if n_dup_exact:
                total_exact_duplicates_within_file += n_dup_exact
                exact_duplicates_by_file[source_file] = n_dup_exact

            n_dup_key = int(
                df.duplicated(subset=["QUOTE_DATE", "EXPIRE_DATE", "STRIKE"], keep="first").sum()
            )
            total_duplicate_contract_keys_within_file += n_dup_key

            # Convert to strictly typed Arrow table and append to output Parquet.
            table = df_to_optionsdx_arrow_table(df)
            writer.write_table(table)

            if idx == 1 or idx % 24 == 0 or idx == len(files):
                LOGGER.info(
                    "OptionsDX progress: %d/%d files processed (%s cumulative rows)",
                    idx,
                    len(files),
                    f"{total_rows:,}",
                )

        writer.close()
        writer = None
        tmp_parquet.replace(OUT_OPTIONSDX_PARQUET)
    except Exception:
        if writer is not None:
            writer.close()
        if tmp_parquet.exists():
            tmp_parquet.unlink()
        raise

    out_size = OUT_OPTIONSDX_PARQUET.stat().st_size

    # Summarize date overlaps across files.
    overlapping_dates = {
        d.isoformat(): sorted(f_list)
        for d, f_list in sorted(quote_date_to_files.items())
        if len(f_list) > 1
    }

    # If any dates span multiple files, compute exact cross-file duplicate rows accurately.
    if overlapping_dates:
        ov_date_objs = [date.fromisoformat(d_str) for d_str in overlapping_dates.keys()]
        ov_table = pq.read_table(
            OUT_OPTIONSDX_PARQUET,
            columns=REQUIRED_OPTIONSDX_COLUMNS + ["source_file"],
            filters=[("QUOTE_DATE", "in", ov_date_objs)],
        )
        ov_df = ov_table.to_pandas()
        ov_df["_row_hash"] = pd.util.hash_pandas_object(
            ov_df[REQUIRED_OPTIONSDX_COLUMNS], index=False
        )
        hash_to_files = ov_df.groupby("_row_hash")["source_file"].nunique()
        dup_hashes = set(hash_to_files[hash_to_files > 1].index)
        if dup_hashes:
            sub = ov_df.loc[ov_df["_row_hash"].isin(dup_hashes)]
            # Count extra occurrences beyond the first source file for each duplicated row.
            cross_file_exact_duplicates = int(
                (sub.drop_duplicates(subset=["_row_hash", "source_file"]).shape[0]) - len(dup_hashes)
            )

    # Log notable validation findings clearly.
    LOGGER.info(
        "OptionsDX complete: %d files, %s rows -> %s (%.2f MB)",
        len(files),
        f"{total_rows:,}",
        rel_path(OUT_OPTIONSDX_PARQUET),
        out_size / (1024 * 1024),
    )
    LOGGER.info(
        "OptionsDX validation summary | out_of_range_dates=%d | expire_before_quote=%d | "
        "invalid_bid_ask_total=%d | strike_non_positive=%d | dup_exact_within_file=%d | "
        "dup_contract_keys_within_file=%d | overlapping_dates=%d",
        out_of_range_quote_date_count,
        expire_before_quote_count,
        sum(bid_ask_counts.values()),
        strike_non_positive_count,
        total_exact_duplicates_within_file,
        total_duplicate_contract_keys_within_file,
        len(overlapping_dates),
    )
    if out_of_range_quote_date_count:
        LOGGER.warning("Found %d OptionsDX rows outside %s..%s", out_of_range_quote_date_count, TARGET_START_DATE, TARGET_END_DATE)
    if expire_before_quote_count:
        LOGGER.warning("Found %d OptionsDX rows with EXPIRE_DATE < QUOTE_DATE", expire_before_quote_count)
    if sum(bid_ask_counts.values()):
        LOGGER.warning("OptionsDX bid/ask anomalies detected: %s", dict(bid_ask_counts))
    if strike_non_positive_count:
        LOGGER.warning("Found %d OptionsDX rows with STRIKE <= 0", strike_non_positive_count)
    if total_exact_duplicates_within_file:
        LOGGER.warning("Found %d exact duplicate rows within OptionsDX files", total_exact_duplicates_within_file)
    if overlapping_dates:
        LOGGER.warning("OptionsDX files overlap on %d quote dates", len(overlapping_dates))
    if coercion_counts:
        LOGGER.warning("OptionsDX non-numeric/invalid values coerced to missing: %s", dict(coercion_counts))
    if daily_underlying_multi_value_days:
        LOGGER.warning(
            "OptionsDX had %d dates with multiple distinct UNDERLYING_LAST values (used last non-null value)",
            len(daily_underlying_multi_value_days),
        )

    # Build daily OptionsDX DataFrame for merging.
    daily_rows = [
        {"date": d, "optionsdx_underlying_last": val_tuple[0]}
        for d, val_tuple in sorted(daily_underlying.items())
    ]
    daily_df = pd.DataFrame(daily_rows, columns=["date", "optionsdx_underlying_last"])

    output_columns = [field.name for field in OPTIONSDX_ARROW_SCHEMA]
    missing_counts_ordered = {col: int(missing_counts.get(col, 0)) for col in output_columns}

    report_section: Dict[str, Any] = {
        "files_discovered": [f.name for f in files],
        "file_count": len(files),
        "rows_read_per_file": rows_read_per_file,
        "total_rows": total_rows,
        "unique_quote_dates": len(quote_date_to_files),
        "date_range": {
            "quote_date_min": iso_or_none(min_quote_date),
            "quote_date_max": iso_or_none(max_quote_date),
            "expire_date_min": iso_or_none(min_expire_date),
            "expire_date_max": iso_or_none(max_expire_date),
            "expected_start": TARGET_START_DATE.isoformat(),
            "expected_end": TARGET_END_DATE.isoformat(),
            "out_of_range_quote_date_count": out_of_range_quote_date_count,
            "out_of_range_quote_date_by_file": out_of_range_quote_date_by_file,
        },
        "raw_column_names": raw_column_names_seen,
        "column_names": output_columns,
        "missing_value_counts": missing_counts_ordered,
        "non_numeric_or_invalid_coerced_to_missing": dict(sorted(coercion_counts.items())),
        "duplicate_counts": {
            "exact_duplicate_rows_within_file": total_exact_duplicates_within_file,
            "exact_duplicate_rows_by_file": exact_duplicates_by_file,
            "cross_file_exact_duplicates_on_overlapping_dates": cross_file_exact_duplicates,
            "duplicate_quote_expire_strike_keys_within_file": total_duplicate_contract_keys_within_file,
            "note": (
                "Duplicate rows are counted and NOT silently dropped. "
                "duplicate_quote_expire_strike_keys_within_file is informational because "
                "OptionsDX EOD files can contain duplicate rows or multiple records per strike."
            ),
        },
        "validation_counts": {
            "expire_before_quote_count": expire_before_quote_count,
            "expire_before_quote_by_file": expire_before_quote_by_file,
            "invalid_bid_ask_counts": {
                "c_bid_negative": int(bid_ask_counts.get("c_bid_negative", 0)),
                "c_ask_negative": int(bid_ask_counts.get("c_ask_negative", 0)),
                "p_bid_negative": int(bid_ask_counts.get("p_bid_negative", 0)),
                "p_ask_negative": int(bid_ask_counts.get("p_ask_negative", 0)),
                "c_bid_gt_c_ask": int(bid_ask_counts.get("c_bid_gt_c_ask", 0)),
                "p_bid_gt_p_ask": int(bid_ask_counts.get("p_bid_gt_p_ask", 0)),
                "total": int(sum(bid_ask_counts.values())),
                "by_file": bid_ask_by_file,
            },
            "invalid_strike_counts": {
                "strike_non_positive": strike_non_positive_count,
                "strike_missing": int(missing_counts.get("STRIKE", 0)),
                "by_file": strike_non_positive_by_file,
            },
        },
        "daily_underlying_aggregation": {
            "method": "last non-null UNDERLYING_LAST per QUOTE_DATE (in file order)",
            "dates_with_multiple_distinct_values_count": len(daily_underlying_multi_value_days),
            "dates_with_multiple_distinct_values_sample": daily_underlying_multi_value_days[:25],
        },
        "row_counts_by_source_year_month": dict(sorted(row_counts_by_ym.items())),
        "row_counts_by_source_year": dict(sorted(row_counts_by_year.items())),
        "date_overlap": {
            "has_overlap": bool(overlapping_dates),
            "overlapping_date_count": len(overlapping_dates),
            "overlapping_dates": overlapping_dates,
        },
        "output_path": rel_path(OUT_OPTIONSDX_PARQUET),
        "output_size_bytes": out_size,
    }
    return report_section, daily_df


# ---------------------------------------------------------------------------
# Stage 2: FRED DGS1MO
# ---------------------------------------------------------------------------


def process_dgs1mo() -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Read, normalize, validate, and save FRED DGS1MO Treasury yield data."""
    if not RAW_DGS1MO_PATH.exists():
        raise FileNotFoundError(f"DGS1MO raw file not found: {RAW_DGS1MO_PATH}")

    raw_df = pd.read_csv(RAW_DGS1MO_PATH, dtype=str, keep_default_na=False)
    expected_cols = ["observation_date", "DGS1MO"]
    missing_cols = [c for c in expected_cols if c not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns in {RAW_DGS1MO_PATH.name}: {missing_cols}")

    raw_rows = len(raw_df)
    date_series = pd.to_datetime(strip_and_nullify_strings(raw_df["observation_date"]), errors="coerce")
    bad_dates = int((strip_and_nullify_strings(raw_df["observation_date"]).notna() & date_series.isna()).sum())

    rate_pct, bad_rate = parse_numeric_with_coercion_count(raw_df["DGS1MO"])
    rate_decimal = rate_pct / 100.0

    df = pd.DataFrame(
        {
            "date": date_series,
            "risk_free_rate_pct": rate_pct,
            "risk_free_rate": rate_decimal,
        }
    ).sort_values("date", kind="mergesort").reset_index(drop=True)

    dup_dates = int(df["date"].duplicated(keep="first").sum())
    dup_rows = int(df.duplicated(keep="first").sum())

    table = pa.Table.from_arrays(
        [
            to_pyarrow_date_array(df["date"]),
            pa.array(df["risk_free_rate_pct"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
            pa.array(df["risk_free_rate"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
        ],
        schema=DGS1MO_ARROW_SCHEMA,
    )
    out_size = write_table_atomic(table, OUT_DGS1MO_PARQUET)

    valid_non_null = df.loc[df["risk_free_rate"].notna(), "date"]
    LOGGER.info(
        "DGS1MO complete: %d rows (%d missing rate, %d dup dates) -> %s",
        len(df),
        int(df["risk_free_rate"].isna().sum()),
        dup_dates,
        rel_path(OUT_DGS1MO_PARQUET),
    )
    if bad_dates or bad_rate:
        LOGGER.warning("DGS1MO coerced values: bad_dates=%d, bad_rate=%d", bad_dates, bad_rate)

    df_for_merge = df.copy()
    df_for_merge["date"] = df_for_merge["date"].dt.date

    report_section: Dict[str, Any] = {
        "input_file": rel_path(RAW_DGS1MO_PATH),
        "rows_read": raw_rows,
        "rows_written": len(df),
        "date_range": {
            "min": iso_or_none(df["date"].min()),
            "max": iso_or_none(df["date"].max()),
            "first_non_null_value_date": iso_or_none(valid_non_null.min() if not valid_non_null.empty else None),
            "last_non_null_value_date": iso_or_none(valid_non_null.max() if not valid_non_null.empty else None),
        },
        "column_names": [field.name for field in DGS1MO_ARROW_SCHEMA],
        "missing_value_counts": {col: int(df[col].isna().sum()) for col in df.columns},
        "non_numeric_or_invalid_coerced_to_missing": {
            "date": bad_dates,
            "risk_free_rate_pct": bad_rate,
        },
        "duplicate_counts": {
            "duplicate_dates": dup_dates,
            "exact_duplicate_rows": dup_rows,
        },
        "value_summary": {
            "risk_free_rate_pct_min": float(df["risk_free_rate_pct"].min()) if df["risk_free_rate_pct"].notna().any() else None,
            "risk_free_rate_pct_max": float(df["risk_free_rate_pct"].max()) if df["risk_free_rate_pct"].notna().any() else None,
            "risk_free_rate_decimal_min": float(df["risk_free_rate"].min()) if df["risk_free_rate"].notna().any() else None,
            "risk_free_rate_decimal_max": float(df["risk_free_rate"].max()) if df["risk_free_rate"].notna().any() else None,
        },
        "units": {
            "risk_free_rate_pct": "annualized percentage points (e.g., 5.60 means 5.60%)",
            "risk_free_rate": "annualized decimal (risk_free_rate_pct / 100.0; e.g., 0.0560 means 5.60%)",
        },
        "output_path": rel_path(OUT_DGS1MO_PARQUET),
        "output_size_bytes": out_size,
    }
    return report_section, df_for_merge


# ---------------------------------------------------------------------------
# Stage 3: FRED SP500
# ---------------------------------------------------------------------------


def process_sp500() -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Read, normalize, validate, and save FRED SP500 closing index data."""
    if not RAW_SP500_PATH.exists():
        raise FileNotFoundError(f"SP500 raw file not found: {RAW_SP500_PATH}")

    raw_df = pd.read_csv(RAW_SP500_PATH, dtype=str, keep_default_na=False)
    expected_cols = ["observation_date", "SP500"]
    missing_cols = [c for c in expected_cols if c not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns in {RAW_SP500_PATH.name}: {missing_cols}")

    raw_rows = len(raw_df)
    date_series = pd.to_datetime(strip_and_nullify_strings(raw_df["observation_date"]), errors="coerce")
    bad_dates = int((strip_and_nullify_strings(raw_df["observation_date"]).notna() & date_series.isna()).sum())

    sp500_close, bad_close = parse_numeric_with_coercion_count(raw_df["SP500"])

    df = pd.DataFrame(
        {
            "date": date_series,
            "sp500_close": sp500_close,
        }
    ).sort_values("date", kind="mergesort").reset_index(drop=True)

    dup_dates = int(df["date"].duplicated(keep="first").sum())
    dup_rows = int(df.duplicated(keep="first").sum())

    table = pa.Table.from_arrays(
        [
            to_pyarrow_date_array(df["date"]),
            pa.array(df["sp500_close"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
        ],
        schema=SP500_ARROW_SCHEMA,
    )
    out_size = write_table_atomic(table, OUT_SP500_PARQUET)

    valid_non_null = df.loc[df["sp500_close"].notna(), "date"]
    min_d = iso_or_none(df["date"].min())
    max_d = iso_or_none(df["date"].max())
    LOGGER.info(
        "SP500 complete: %d rows (%s to %s, %d missing close, %d dup dates) -> %s",
        len(df),
        min_d,
        max_d,
        int(df["sp500_close"].isna().sum()),
        dup_dates,
        rel_path(OUT_SP500_PARQUET),
    )
    LOGGER.info(
        "Note: FRED SP500 covers %s to %s only; it does NOT cover 2010–2015 (or most of 2016).",
        min_d,
        max_d,
    )
    if bad_dates or bad_close:
        LOGGER.warning("SP500 coerced values: bad_dates=%d, bad_close=%d", bad_dates, bad_close)

    df_for_merge = df.copy()
    df_for_merge["date"] = df_for_merge["date"].dt.date

    report_section: Dict[str, Any] = {
        "input_file": rel_path(RAW_SP500_PATH),
        "rows_read": raw_rows,
        "rows_written": len(df),
        "date_range": {
            "min": min_d,
            "max": max_d,
            "first_non_null_value_date": iso_or_none(valid_non_null.min() if not valid_non_null.empty else None),
            "last_non_null_value_date": iso_or_none(valid_non_null.max() if not valid_non_null.empty else None),
        },
        "coverage_note": (
            f"FRED SP500 begins on {min_d} and ends on {max_d}. It does NOT cover "
            "2010-01-01 through 2016-12-29 (including all of 2010–2015). Missing values "
            "are intentionally preserved and never fabricated."
        ),
        "column_names": [field.name for field in SP500_ARROW_SCHEMA],
        "missing_value_counts": {col: int(df[col].isna().sum()) for col in df.columns},
        "non_numeric_or_invalid_coerced_to_missing": {
            "date": bad_dates,
            "sp500_close": bad_close,
        },
        "duplicate_counts": {
            "duplicate_dates": dup_dates,
            "exact_duplicate_rows": dup_rows,
        },
        "output_path": rel_path(OUT_SP500_PARQUET),
        "output_size_bytes": out_size,
    }
    return report_section, df_for_merge


# ---------------------------------------------------------------------------
# Stage 4: Cboe VIX
# ---------------------------------------------------------------------------


def process_vix() -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Read, normalize, filter (2010–2023), validate, and save Cboe VIX data."""
    if not RAW_VIX_PATH.exists():
        raise FileNotFoundError(f"VIX raw file not found: {RAW_VIX_PATH}")

    raw_df = pd.read_csv(RAW_VIX_PATH, dtype=str, keep_default_na=False)
    expected_cols = ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]
    missing_cols = [c for c in expected_cols if c not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns in {RAW_VIX_PATH.name}: {missing_cols}")

    raw_rows = len(raw_df)
    date_raw = strip_and_nullify_strings(raw_df["DATE"])
    # Cboe VIX_History.csv uses MM/DD/YYYY; fall back to general parsing if needed.
    date_series = pd.to_datetime(date_raw, format="%m/%d/%Y", errors="coerce")
    fallback_mask = date_raw.notna() & date_series.isna()
    if fallback_mask.any():
        date_series.loc[fallback_mask] = pd.to_datetime(date_raw.loc[fallback_mask], errors="coerce")
    bad_dates = int((date_raw.notna() & date_series.isna()).sum())

    parsed_cols: Dict[str, pd.Series] = {}
    bad_numeric: Dict[str, int] = {}
    for raw_name, clean_name in (
        ("OPEN", "vix_open"),
        ("HIGH", "vix_high"),
        ("LOW", "vix_low"),
        ("CLOSE", "vix_close"),
    ):
        s, n_bad = parse_numeric_with_coercion_count(raw_df[raw_name])
        parsed_cols[clean_name] = s
        bad_numeric[clean_name] = n_bad

    full_df = pd.DataFrame(
        {
            "date": date_series,
            "vix_open": parsed_cols["vix_open"],
            "vix_high": parsed_cols["vix_high"],
            "vix_low": parsed_cols["vix_low"],
            "vix_close": parsed_cols["vix_close"],
        }
    )

    raw_min_date = iso_or_none(full_df["date"].min())
    raw_max_date = iso_or_none(full_df["date"].max())

    # Filter strictly to 2010-01-01 through 2023-12-31 inclusive.
    mask = (full_df["date"] >= TARGET_START_TS) & (full_df["date"] <= TARGET_END_TS)
    df = full_df.loc[mask].sort_values("date", kind="mergesort").reset_index(drop=True)

    dup_dates = int(df["date"].duplicated(keep="first").sum())
    dup_rows = int(df.duplicated(keep="first").sum())

    table = pa.Table.from_arrays(
        [
            to_pyarrow_date_array(df["date"]),
            pa.array(df["vix_open"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
            pa.array(df["vix_high"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
            pa.array(df["vix_low"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
            pa.array(df["vix_close"].to_numpy(dtype="float64", na_value=np.nan), type=pa.float64(), from_pandas=True),
        ],
        schema=VIX_ARROW_SCHEMA,
    )
    out_size = write_table_atomic(table, OUT_VIX_PARQUET)

    LOGGER.info(
        "VIX complete: %d raw rows (%s to %s) -> filtered to %d rows (%s to %s, %d dup dates) -> %s",
        raw_rows,
        raw_min_date,
        raw_max_date,
        len(df),
        iso_or_none(df["date"].min()),
        iso_or_none(df["date"].max()),
        dup_dates,
        rel_path(OUT_VIX_PARQUET),
    )
    if bad_dates or any(bad_numeric.values()):
        LOGGER.warning("VIX coerced values: bad_dates=%d, bad_numeric=%s", bad_dates, bad_numeric)

    df_for_merge = df[["date", "vix_close"]].copy()
    df_for_merge["date"] = df_for_merge["date"].dt.date

    report_section: Dict[str, Any] = {
        "input_file": rel_path(RAW_VIX_PATH),
        "rows_read": raw_rows,
        "rows_written": len(df),
        "rows_filtered_out": raw_rows - len(df),
        "date_range_raw": {
            "min": raw_min_date,
            "max": raw_max_date,
        },
        "date_range": {
            "min": iso_or_none(df["date"].min()),
            "max": iso_or_none(df["date"].max()),
            "filter_start": TARGET_START_DATE.isoformat(),
            "filter_end": TARGET_END_DATE.isoformat(),
        },
        "column_names": [field.name for field in VIX_ARROW_SCHEMA],
        "missing_value_counts": {col: int(df[col].isna().sum()) for col in df.columns},
        "non_numeric_or_invalid_coerced_to_missing": {
            "date": bad_dates,
            **bad_numeric,
        },
        "duplicate_counts": {
            "duplicate_dates": dup_dates,
            "exact_duplicate_rows": dup_rows,
        },
        "units": {
            "vix_open_high_low_close": "index points (annualized implied volatility in percentage points; e.g., 20.0 = 20%)"
        },
        "output_path": rel_path(OUT_VIX_PARQUET),
        "output_size_bytes": out_size,
    }
    return report_section, df_for_merge


# ---------------------------------------------------------------------------
# Stage 5: Merged Daily Reference Dataset
# ---------------------------------------------------------------------------


def build_daily_merged_reference(
    optionsdx_daily: pd.DataFrame,
    dgs1mo_daily: pd.DataFrame,
    sp500_daily: pd.DataFrame,
    vix_daily: pd.DataFrame,
) -> Dict[str, Any]:
    """Create a union-of-dates daily reference table across all four datasets."""
    # Ensure one row per calendar date in each input before outer-joining.
    for label, df in (
        ("optionsdx_daily", optionsdx_daily),
        ("dgs1mo_daily", dgs1mo_daily),
        ("sp500_daily", sp500_daily),
        ("vix_daily", vix_daily),
    ):
        dup_cnt = int(df["date"].duplicated().sum())
        if dup_cnt:
            raise ValueError(f"Cannot safely merge {label}: found {dup_cnt} duplicate calendar dates")

    merged = (
        optionsdx_daily
        .merge(sp500_daily, on="date", how="outer")
        .merge(vix_daily, on="date", how="outer")
        .merge(dgs1mo_daily[["date", "risk_free_rate", "risk_free_rate_pct"]], on="date", how="outer")
        .sort_values("date", kind="mergesort")
        .reset_index(drop=True)
    )

    merged = merged[
        [
            "date",
            "optionsdx_underlying_last",
            "sp500_close",
            "vix_close",
            "risk_free_rate",
            "risk_free_rate_pct",
        ]
    ]

    dup_dates = int(merged["date"].duplicated().sum())

    table = pa.Table.from_arrays(
        [
            pa.array(merged["date"].tolist(), type=pa.date32()),
            pa.array(
                merged["optionsdx_underlying_last"].to_numpy(dtype="float64", na_value=np.nan),
                type=pa.float64(),
                from_pandas=True,
            ),
            pa.array(
                merged["sp500_close"].to_numpy(dtype="float64", na_value=np.nan),
                type=pa.float64(),
                from_pandas=True,
            ),
            pa.array(
                merged["vix_close"].to_numpy(dtype="float64", na_value=np.nan),
                type=pa.float64(),
                from_pandas=True,
            ),
            pa.array(
                merged["risk_free_rate"].to_numpy(dtype="float64", na_value=np.nan),
                type=pa.float64(),
                from_pandas=True,
            ),
            pa.array(
                merged["risk_free_rate_pct"].to_numpy(dtype="float64", na_value=np.nan),
                type=pa.float64(),
                from_pandas=True,
            ),
        ],
        schema=MERGED_ARROW_SCHEMA,
    )
    out_size = write_table_atomic(table, OUT_MERGED_PARQUET)

    LOGGER.info(
        "Merged daily reference complete: %d dates (%s to %s, %d dup dates) -> %s",
        len(merged),
        iso_or_none(merged["date"].min()),
        iso_or_none(merged["date"].max()),
        dup_dates,
        rel_path(OUT_MERGED_PARQUET),
    )

    # Check alignment on dates where both optionsdx_underlying_last and sp500_close exist.
    both_mask = merged["optionsdx_underlying_last"].notna() & merged["sp500_close"].notna()
    abs_diff = (merged.loc[both_mask, "optionsdx_underlying_last"] - merged.loc[both_mask, "sp500_close"]).abs()

    return {
        "join_strategy": "full outer join (union of calendar dates) across OptionsDX, DGS1MO, SP500, and filtered VIX (2010–2023)",
        "total_rows": len(merged),
        "date_range": {
            "min": iso_or_none(merged["date"].min()),
            "max": iso_or_none(merged["date"].max()),
        },
        "column_names": [field.name for field in MERGED_ARROW_SCHEMA],
        "missing_value_counts": {col: int(merged[col].isna().sum()) for col in merged.columns},
        "duplicate_counts": {
            "duplicate_dates": dup_dates,
        },
        "optionsdx_vs_sp500_comparison": {
            "overlap_non_null_days": int(both_mask.sum()),
            "median_abs_diff": float(abs_diff.median()) if not abs_diff.empty else None,
            "max_abs_diff": float(abs_diff.max()) if not abs_diff.empty else None,
        },
        "output_path": rel_path(OUT_MERGED_PARQUET),
        "output_size_bytes": out_size,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="VOLT data-preparation pipeline (immutable raw inputs -> cleaned Parquet + quality report)."
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG-level logging.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    configure_logging(verbose=args.verbose)

    t0 = time.perf_counter()
    LOGGER.info("Starting VOLT data-preparation pipeline")
    LOGGER.info("Project root: %s", PROJECT_ROOT)

    ensure_output_directories()

    optionsdx_report, optionsdx_daily = process_optionsdx()
    dgs1mo_report, dgs1mo_daily = process_dgs1mo()
    sp500_report, sp500_daily = process_sp500()
    vix_report, vix_daily = process_vix()
    merged_report = build_daily_merged_reference(
        optionsdx_daily=optionsdx_daily,
        dgs1mo_daily=dgs1mo_daily,
        sp500_daily=sp500_daily,
        vix_daily=vix_daily,
    )

    elapsed_s = round(time.perf_counter() - t0, 2)

    final_output_paths = {
        "optionsdx_parquet": rel_path(OUT_OPTIONSDX_PARQUET),
        "dgs1mo_parquet": rel_path(OUT_DGS1MO_PARQUET),
        "sp500_parquet": rel_path(OUT_SP500_PARQUET),
        "vix_parquet": rel_path(OUT_VIX_PARQUET),
        "daily_merged_reference_parquet": rel_path(OUT_MERGED_PARQUET),
        "data_quality_report_json": rel_path(OUT_QUALITY_REPORT),
    }

    report: Dict[str, Any] = {
        "pipeline": "VOLT data-preparation pipeline",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": elapsed_s,
        "environment": {
            "python_version": sys.version.split()[0],
            "pandas_version": pd.__version__,
            "pyarrow_version": pa.__version__,
        },
        "files_discovered": {
            "optionsdx": optionsdx_report["files_discovered"],
            "fred": [rel_path(RAW_DGS1MO_PATH), rel_path(RAW_SP500_PATH)],
            "cboe": [rel_path(RAW_VIX_PATH)],
        },
        "rows_read_per_file": {
            "optionsdx": optionsdx_report["rows_read_per_file"],
            "DGS1MO.csv": dgs1mo_report["rows_read"],
            "SP500.csv": sp500_report["rows_read"],
            "VIX_History.csv": vix_report["rows_read"],
        },
        "total_rows": {
            "optionsdx": optionsdx_report["total_rows"],
            "dgs1mo": dgs1mo_report["rows_written"],
            "sp500": sp500_report["rows_written"],
            "vix_raw": vix_report["rows_read"],
            "vix_filtered_2010_2023": vix_report["rows_written"],
            "daily_merged_reference": merged_report["total_rows"],
        },
        "date_ranges": {
            "optionsdx_quote_date": {
                "min": optionsdx_report["date_range"]["quote_date_min"],
                "max": optionsdx_report["date_range"]["quote_date_max"],
            },
            "optionsdx_expire_date": {
                "min": optionsdx_report["date_range"]["expire_date_min"],
                "max": optionsdx_report["date_range"]["expire_date_max"],
            },
            "dgs1mo": dgs1mo_report["date_range"],
            "sp500": sp500_report["date_range"],
            "vix_raw": vix_report["date_range_raw"],
            "vix_filtered_2010_2023": vix_report["date_range"],
            "daily_merged_reference": merged_report["date_range"],
        },
        "sp500_available_date_range": {
            "min": sp500_report["date_range"]["min"],
            "max": sp500_report["date_range"]["max"],
            "first_non_null_value_date": sp500_report["date_range"]["first_non_null_value_date"],
            "last_non_null_value_date": sp500_report["date_range"]["last_non_null_value_date"],
            "note": sp500_report["coverage_note"],
        },
        "column_names": {
            "optionsdx": optionsdx_report["column_names"],
            "dgs1mo": dgs1mo_report["column_names"],
            "sp500": sp500_report["column_names"],
            "vix": vix_report["column_names"],
            "daily_merged_reference": merged_report["column_names"],
        },
        "missing_value_counts": {
            "optionsdx": optionsdx_report["missing_value_counts"],
            "dgs1mo": dgs1mo_report["missing_value_counts"],
            "sp500": sp500_report["missing_value_counts"],
            "vix": vix_report["missing_value_counts"],
            "daily_merged_reference": merged_report["missing_value_counts"],
        },
        "duplicate_counts": {
            "optionsdx": optionsdx_report["duplicate_counts"],
            "dgs1mo": dgs1mo_report["duplicate_counts"],
            "sp500": sp500_report["duplicate_counts"],
            "vix": vix_report["duplicate_counts"],
            "daily_merged_reference": merged_report["duplicate_counts"],
        },
        "invalid_bid_ask_counts": optionsdx_report["validation_counts"]["invalid_bid_ask_counts"],
        "invalid_strike_counts": optionsdx_report["validation_counts"]["invalid_strike_counts"],
        "row_counts_by_source_year_month": optionsdx_report["row_counts_by_source_year_month"],
        "optionsdx_date_overlap": optionsdx_report["date_overlap"],
        "units": {
            "risk_free_rate_pct": "percentage points (annualized; e.g., 5.60 = 5.60%)",
            "risk_free_rate": "decimal (annualized; e.g., 0.0560 = 5.60%)",
            "vix_open_high_low_close": "index points / annualized implied volatility in percentage points (e.g., 20.0 = 20%)",
            "optionsdx_C_IV_P_IV": "decimal implied volatility as published by OptionsDX (e.g., 0.20 ≈ 20%)",
            "optionsdx_STRIKE_DISTANCE_PCT": "ratio as published by OptionsDX (e.g., 0.10 ≈ 10%)",
        },
        "datasets": {
            "optionsdx": optionsdx_report,
            "dgs1mo": dgs1mo_report,
            "sp500": sp500_report,
            "vix": vix_report,
            "daily_merged_reference": merged_report,
        },
        "final_output_paths": final_output_paths,
    }

    report_size = write_json_atomic(report, OUT_QUALITY_REPORT)
    LOGGER.info(
        "Quality report written -> %s (%.1f KB)",
        rel_path(OUT_QUALITY_REPORT),
        report_size / 1024,
    )
    LOGGER.info("Pipeline completed successfully in %.2f seconds.", elapsed_s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
