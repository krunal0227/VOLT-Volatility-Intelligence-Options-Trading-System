#!/usr/bin/env python3
"""VOLT research module: valid SPX option quote filtering & daily ATM straddle selection.

Input (read-only, never modified):
    data/processed/optionsdx/optionsdx_spx_eod_2010_2023.parquet

Outputs (all under data/processed/straddles/):
    - atm_straddle_quotes.parquet       (cleaned, selected daily ATM straddles)
    - atm_straddle_quotes_preview.csv   (first 1,000 rows for quick inspection)
    - straddle_quote_quality.json       (filter audit, counts, ranges, tie-breaks)

Notes:
    - Streams the 15.5M-row input Parquet in batches to keep memory usage bounded.
    - Uses deterministic sorting and atomic temp-file replacement so reruns are
      safe and produce identical outputs.
    - Crossed quotes (BID > ASK), locked/zero-width quotes (ASK == BID), negative
      quotes, missing quotes, non-positive strikes/underlyings, and DTE <= 0 are
      excluded.
    - For each (QUOTE_DATE, EXPIRE_DATE), selects the strike with the smallest
      absolute percentage distance from UNDERLYING_LAST; ties (rounded to 1e-12
      to avoid IEEE-754 artifacts) are broken by smallest straddle_spread, then
      smallest STRIKE, QUOTE_READTIME, and source_file for full determinism.

Entry point:
    python scripts/prepare/prepare_straddle_quotes.py
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Paths & constants
# ---------------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
DATA_DIR = SCRIPT_PATH.parents[2] / "data"
PROJECT_ROOT = DATA_DIR.parent

INPUT_PARQUET = DATA_DIR / "processed" / "optionsdx" / "optionsdx_spx_eod_2010_2023.parquet"

OUT_DIR = DATA_DIR / "processed" / "straddles"
OUT_PARQUET = OUT_DIR / "atm_straddle_quotes.parquet"
OUT_PREVIEW_CSV = OUT_DIR / "atm_straddle_quotes_preview.csv"
OUT_QUALITY_JSON = OUT_DIR / "straddle_quote_quality.json"

PREVIEW_ROWS = 1000
BATCH_SIZE = 500_000
TIE_ROUND_DECIMALS = 12

INPUT_COLUMNS: List[str] = [
    "QUOTE_DATE",
    "QUOTE_READTIME",
    "UNDERLYING_LAST",
    "EXPIRE_DATE",
    "DTE",
    "STRIKE",
    "C_BID",
    "C_ASK",
    "P_BID",
    "P_ASK",
    "C_IV",
    "P_IV",
    "C_DELTA",
    "P_DELTA",
    "source_file",
]

OUTPUT_COLUMNS: List[str] = [
    "QUOTE_DATE",
    "QUOTE_READTIME",
    "UNDERLYING_LAST",
    "EXPIRE_DATE",
    "DTE",
    "STRIKE",
    "strike_distance_pct",
    "C_BID",
    "C_ASK",
    "P_BID",
    "P_ASK",
    "call_mid",
    "put_mid",
    "straddle_mid",
    "straddle_spread",
    "C_IV",
    "P_IV",
    "C_DELTA",
    "P_DELTA",
    "source_file",
    "quote_year",
    "quote_month",
]

OUTPUT_ARROW_SCHEMA = pa.schema(
    [
        pa.field("QUOTE_DATE", pa.date32()),
        pa.field("QUOTE_READTIME", pa.timestamp("us")),
        pa.field("UNDERLYING_LAST", pa.float64()),
        pa.field("EXPIRE_DATE", pa.date32()),
        pa.field("DTE", pa.float64()),
        pa.field("STRIKE", pa.float64()),
        pa.field("strike_distance_pct", pa.float64()),
        pa.field("C_BID", pa.float64()),
        pa.field("C_ASK", pa.float64()),
        pa.field("P_BID", pa.float64()),
        pa.field("P_ASK", pa.float64()),
        pa.field("call_mid", pa.float64()),
        pa.field("put_mid", pa.float64()),
        pa.field("straddle_mid", pa.float64()),
        pa.field("straddle_spread", pa.float64()),
        pa.field("C_IV", pa.float64()),
        pa.field("P_IV", pa.float64()),
        pa.field("C_DELTA", pa.float64()),
        pa.field("P_DELTA", pa.float64()),
        pa.field("source_file", pa.string()),
        pa.field("quote_year", pa.int16()),
        pa.field("quote_month", pa.int8()),
    ]
)

LOGGER = logging.getLogger("volt.prepare_straddle_quotes")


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


def rel_path(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def temp_path_for(target: Path) -> Path:
    return target.with_name(f".{target.name}.tmp.{os.getpid()}")


def iso_or_none(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, pd.Timestamp):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return str(val)


def write_parquet_atomic(df: pd.DataFrame, target: Path, compression: str = "snappy") -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    arrays: List[pa.Array] = []
    for field in OUTPUT_ARROW_SCHEMA:
        col = df[field.name]
        if pa.types.is_date32(field.type):
            dt = pd.to_datetime(col, errors="coerce")
            arrays.append(pa.array(dt.dt.date.tolist(), type=pa.date32()))
        elif pa.types.is_timestamp(field.type):
            dt = pd.to_datetime(col, errors="coerce")
            arrays.append(pa.array(dt.astype("datetime64[us]"), type=field.type))
        elif pa.types.is_integer(field.type):
            arrays.append(pa.array(col.to_numpy(dtype=field.type.to_pandas_dtype()), type=field.type))
        elif pa.types.is_floating(field.type):
            arrays.append(
                pa.array(
                    col.to_numpy(dtype="float64", na_value=np.nan),
                    type=field.type,
                    from_pandas=True,
                )
            )
        elif pa.types.is_string(field.type):
            arrays.append(
                pa.array(col.astype("object").where(col.notna(), None).tolist(), type=field.type)
            )
        else:
            raise TypeError(f"Unsupported field type for {field.name}: {field.type}")

    table = pa.Table.from_arrays(arrays, schema=OUTPUT_ARROW_SCHEMA)
    tmp = temp_path_for(target)
    try:
        pq.write_table(table, tmp, compression=compression)
        tmp.replace(target)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return target.stat().st_size


def write_csv_atomic(df: pd.DataFrame, target: Path) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path_for(target)
    try:
        df.to_csv(tmp, index=False)
        tmp.replace(target)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return target.stat().st_size


def write_json_atomic(payload: Dict[str, Any], target: Path) -> int:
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


# ---------------------------------------------------------------------------
# Core pipeline
# ---------------------------------------------------------------------------


def run_pipeline() -> Dict[str, Any]:
    t0 = time.perf_counter()

    if not INPUT_PARQUET.exists():
        raise FileNotFoundError(f"Input Parquet file not found: {INPUT_PARQUET}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    pf = pq.ParquetFile(INPUT_PARQUET)
    available_cols = set(pf.schema_arrow.names)
    missing_cols = [c for c in INPUT_COLUMNS if c not in available_cols]
    if missing_cols:
        raise ValueError(f"Missing required columns in input Parquet: {missing_cols}")

    LOGGER.info(
        "Opened %s (%s rows, %d row groups)",
        rel_path(INPUT_PARQUET),
        f"{pf.metadata.num_rows:,}",
        pf.num_row_groups,
    )

    input_rows = 0
    valid_rows = 0

    # Independent (marginal) failure counts across ALL input rows.
    marginal_failures: Counter = Counter()
    # Sequential (waterfall) removal counts applying filters in listed order.
    sequential_removed: Counter = Counter()
    # Detailed crossed-quote tracking (both marginal and sequential).
    crossed_marginal: Counter = Counter()
    crossed_sequential_total = 0

    # Candidate rows tied for minimum strike distance per (QUOTE_DATE, EXPIRE_DATE).
    candidate_frames: List[pd.DataFrame] = []

    filter_names = [
        "C_BID >= 0",
        "C_ASK >= 0",
        "P_BID >= 0",
        "P_ASK >= 0",
        "C_BID <= C_ASK",
        "P_BID <= P_ASK",
        "C_ASK > C_BID",
        "P_ASK > P_BID",
        "STRIKE > 0",
        "UNDERLYING_LAST > 0",
        "DTE > 0",
    ]

    for batch_idx, batch in enumerate(pf.iter_batches(batch_size=BATCH_SIZE, columns=INPUT_COLUMNS), start=1):
        df = batch.to_pandas()
        n = len(df)
        input_rows += n

        c_bid = df["C_BID"].to_numpy(dtype="float64", na_value=np.nan)
        c_ask = df["C_ASK"].to_numpy(dtype="float64", na_value=np.nan)
        p_bid = df["P_BID"].to_numpy(dtype="float64", na_value=np.nan)
        p_ask = df["P_ASK"].to_numpy(dtype="float64", na_value=np.nan)
        strike = df["STRIKE"].to_numpy(dtype="float64", na_value=np.nan)
        underlying = df["UNDERLYING_LAST"].to_numpy(dtype="float64", na_value=np.nan)
        dte = df["DTE"].to_numpy(dtype="float64", na_value=np.nan)

        # Suppress RuntimeWarning for comparisons involving NaN (NaN yields False as desired).
        with np.errstate(invalid="ignore"):
            conds = {
                "C_BID >= 0": c_bid >= 0.0,
                "C_ASK >= 0": c_ask >= 0.0,
                "P_BID >= 0": p_bid >= 0.0,
                "P_ASK >= 0": p_ask >= 0.0,
                "C_BID <= C_ASK": c_bid <= c_ask,
                "P_BID <= P_ASK": p_bid <= p_ask,
                "C_ASK > C_BID": c_ask > c_bid,
                "P_ASK > P_BID": p_ask > p_bid,
                "STRIKE > 0": strike > 0.0,
                "UNDERLYING_LAST > 0": underlying > 0.0,
                "DTE > 0": dte > 0.0,
            }

            c_crossed = c_bid > c_ask
            p_crossed = p_bid > p_ask
            any_crossed = c_crossed | p_crossed
            crossed_marginal["c_bid_gt_c_ask"] += int(c_crossed.sum())
            crossed_marginal["p_bid_gt_p_ask"] += int(p_crossed.sum())
            crossed_marginal["any_crossed"] += int(any_crossed.sum())

        # Count independent failures & sequential removals.
        running = np.ones(n, dtype=bool)
        for name in filter_names:
            mask = conds[name]
            marginal_failures[name] += int((~mask).sum())
            new_running = running & mask
            removed_here = int((running & ~mask).sum())
            sequential_removed[name] += removed_here
            if name in ("C_BID <= C_ASK", "P_BID <= P_ASK"):
                if name == "C_BID <= C_ASK":
                    crossed_sequential_total += int((running & c_crossed).sum())
                else:
                    crossed_sequential_total += int((running & p_crossed).sum())
            running = new_running

        valid_df = df.loc[running].copy()
        n_valid = len(valid_df)
        if n_valid == 0:
            continue
        valid_rows += n_valid

        # Compute pricing and distance columns.
        valid_df["call_mid"] = (valid_df["C_BID"] + valid_df["C_ASK"]) / 2.0
        valid_df["put_mid"] = (valid_df["P_BID"] + valid_df["P_ASK"]) / 2.0
        valid_df["straddle_mid"] = valid_df["call_mid"] + valid_df["put_mid"]
        valid_df["straddle_spread"] = (valid_df["C_ASK"] - valid_df["C_BID"]) + (
            valid_df["P_ASK"] - valid_df["P_BID"]
        )
        valid_df["strike_distance_pct"] = (
            (valid_df["STRIKE"] - valid_df["UNDERLYING_LAST"]).abs() / valid_df["UNDERLYING_LAST"]
        )
        valid_df["_dist_key"] = np.round(valid_df["strike_distance_pct"].to_numpy(), TIE_ROUND_DECIMALS)

        # Retain only rows tied for the minimum rounded strike distance per (QUOTE_DATE, EXPIRE_DATE).
        min_dist_per_group = valid_df.groupby(["QUOTE_DATE", "EXPIRE_DATE"], sort=False)["_dist_key"].transform("min")
        tied_min = valid_df.loc[valid_df["_dist_key"] == min_dist_per_group]
        candidate_frames.append(tied_min)

        if batch_idx == 1 or batch_idx % 8 == 0:
            LOGGER.info(
                "Batch %d processed (%s input rows, %s valid rows)",
                batch_idx,
                f"{input_rows:,}",
                f"{valid_rows:,}",
            )

    if not candidate_frames:
        raise RuntimeError("No valid option rows remained after filtering.")

    LOGGER.info(
        "Filtering complete: %s input rows -> %s valid rows (%s removed)",
        f"{input_rows:,}",
        f"{valid_rows:,}",
        f"{input_rows - valid_rows:,}",
    )

    candidates = pd.concat(candidate_frames, ignore_index=True)
    del candidate_frames

    # Exact global minimum distance per (QUOTE_DATE, EXPIRE_DATE) in case a group spanned batches.
    global_min_dist = candidates.groupby(["QUOTE_DATE", "EXPIRE_DATE"], sort=False)["_dist_key"].transform("min")
    candidates = candidates.loc[candidates["_dist_key"] == global_min_dist].copy()

    # Measure tie-break statistics before selecting one row per (QUOTE_DATE, EXPIRE_DATE).
    group_sizes_dist = candidates.groupby(["QUOTE_DATE", "EXPIRE_DATE"], sort=False).size()
    ties_on_distance = int((group_sizes_dist > 1).sum())

    min_spread_per_group = candidates.groupby(["QUOTE_DATE", "EXPIRE_DATE"], sort=False)["straddle_spread"].transform("min")
    ties_after_spread_df = candidates.loc[candidates["straddle_spread"] == min_spread_per_group]
    group_sizes_spread = ties_after_spread_df.groupby(["QUOTE_DATE", "EXPIRE_DATE"], sort=False).size()
    ties_on_distance_and_spread = int((group_sizes_spread > 1).sum())

    # Deterministic selection:
    #   1) smallest rounded strike_distance_pct
    #   2) smallest straddle_spread
    #   3) smallest STRIKE, QUOTE_READTIME, source_file (final deterministic tie-break)
    selected = (
        candidates
        .sort_values(
            by=["QUOTE_DATE", "EXPIRE_DATE", "_dist_key", "straddle_spread", "STRIKE", "QUOTE_READTIME", "source_file"],
            ascending=[True, True, True, True, True, True, True],
            kind="mergesort",
        )
        .drop_duplicates(subset=["QUOTE_DATE", "EXPIRE_DATE"], keep="first")
        .drop(columns=["_dist_key"])
        .reset_index(drop=True)
    )

    # Derive quote_year and quote_month.
    qdt = pd.to_datetime(selected["QUOTE_DATE"])
    selected["quote_year"] = qdt.dt.year.astype("int16")
    selected["quote_month"] = qdt.dt.month.astype("int8")

    # Enforce canonical column order.
    selected = selected[OUTPUT_COLUMNS].copy()

    # Sanity check uniqueness of (QUOTE_DATE, EXPIRE_DATE).
    dup_pairs = int(selected.duplicated(subset=["QUOTE_DATE", "EXPIRE_DATE"]).sum())
    if dup_pairs:
        raise AssertionError(f"Expected unique (QUOTE_DATE, EXPIRE_DATE), found {dup_pairs} duplicates")

    # Write outputs atomically.
    parquet_bytes = write_parquet_atomic(selected, OUT_PARQUET)
    preview_df = selected.head(PREVIEW_ROWS).copy()
    preview_bytes = write_csv_atomic(preview_df, OUT_PREVIEW_CSV)

    # Build quality metrics.
    dte_le_5_count = int((selected["DTE"] <= 5).sum())
    spread_le_0_count = int((selected["straddle_spread"] <= 0).sum())
    unique_quote_dates = int(selected["QUOTE_DATE"].nunique())
    unique_expiries = int(selected["EXPIRE_DATE"].nunique())

    rows_by_year = {
        str(year): int(count)
        for year, count in selected.groupby("quote_year", sort=True).size().items()
    }

    missing_counts = {col: int(selected[col].isna().sum()) for col in OUTPUT_COLUMNS}

    elapsed_s = round(time.perf_counter() - t0, 2)

    report: Dict[str, Any] = {
        "module": "VOLT daily ATM straddle quote preparation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": elapsed_s,
        "environment": {
            "python_version": sys.version.split()[0],
            "pandas_version": pd.__version__,
            "pyarrow_version": pa.__version__,
        },
        "input_file": rel_path(INPUT_PARQUET),
        "input_row_count": input_rows,
        "valid_row_count": valid_rows,
        "total_rows_removed": input_rows - valid_rows,
        "valid_row_share_pct": round(100.0 * valid_rows / input_rows, 4) if input_rows else 0.0,
        "rows_removed_by_filter_sequential": {name: int(sequential_removed[name]) for name in filter_names},
        "rows_failing_each_filter_independent": {name: int(marginal_failures[name]) for name in filter_names},
        "crossed_quotes_removed": {
            "any_crossed_marginal": int(crossed_marginal["any_crossed"]),
            "c_bid_gt_c_ask_marginal": int(crossed_marginal["c_bid_gt_c_ask"]),
            "p_bid_gt_p_ask_marginal": int(crossed_marginal["p_bid_gt_p_ask"]),
            "removed_during_sequential_filter": crossed_sequential_total,
            "note": (
                "Marginal counts reflect all input rows with BID > ASK (including rows that may also "
                "fail another check such as missing/negative quotes). Sequential count reflects rows "
                "eliminated specifically at the C_BID <= C_ASK and P_BID <= P_ASK steps."
            ),
        },
        "selected_straddle_count": len(selected),
        "tie_break_statistics": {
            "rounding_decimals_for_distance_ties": TIE_ROUND_DECIMALS,
            "groups_tied_on_min_strike_distance": ties_on_distance,
            "groups_tied_on_distance_and_spread": ties_on_distance_and_spread,
        },
        "date_range": {
            "min": iso_or_none(selected["QUOTE_DATE"].min()),
            "max": iso_or_none(selected["QUOTE_DATE"].max()),
        },
        "expiry_range": {
            "min": iso_or_none(selected["EXPIRE_DATE"].min()),
            "max": iso_or_none(selected["EXPIRE_DATE"].max()),
        },
        "unique_quote_dates": unique_quote_dates,
        "unique_expiries": unique_expiries,
        "selected_rows_dte_le_5": dte_le_5_count,
        "selected_rows_straddle_spread_le_0": spread_le_0_count,
        "duplicate_quote_date_expire_date_pairs": dup_pairs,
        "summary_statistics": {
            "DTE": {
                "min": float(selected["DTE"].min()),
                "median": float(selected["DTE"].median()),
                "max": float(selected["DTE"].max()),
            },
            "strike_distance_pct": {
                "min": float(selected["strike_distance_pct"].min()),
                "median": float(selected["strike_distance_pct"].median()),
                "p95": float(selected["strike_distance_pct"].quantile(0.95)),
                "max": float(selected["strike_distance_pct"].max()),
            },
            "straddle_mid": {
                "min": float(selected["straddle_mid"].min()),
                "median": float(selected["straddle_mid"].median()),
                "max": float(selected["straddle_mid"].max()),
            },
            "straddle_spread": {
                "min": float(selected["straddle_spread"].min()),
                "median": float(selected["straddle_spread"].median()),
                "max": float(selected["straddle_spread"].max()),
            },
        },
        "selected_rows_by_quote_year": rows_by_year,
        "output_columns": OUTPUT_COLUMNS,
        "missing_value_counts": missing_counts,
        "outputs": {
            "parquet": {
                "path": rel_path(OUT_PARQUET),
                "size_bytes": parquet_bytes,
                "rows": len(selected),
            },
            "preview_csv": {
                "path": rel_path(OUT_PREVIEW_CSV),
                "size_bytes": preview_bytes,
                "rows": len(preview_df),
            },
            "quality_report_json": {
                "path": rel_path(OUT_QUALITY_JSON),
            },
        },
    }

    report_bytes = write_json_atomic(report, OUT_QUALITY_JSON)
    report["outputs"]["quality_report_json"]["size_bytes"] = report_bytes

    LOGGER.info(
        "Selected %s ATM straddles (%d quote dates, %d expiries) -> %s (%.2f MB)",
        f"{len(selected):,}",
        unique_quote_dates,
        unique_expiries,
        rel_path(OUT_PARQUET),
        parquet_bytes / (1024 * 1024),
    )
    LOGGER.info(
        "Preview CSV (%d rows) -> %s | Quality report -> %s",
        len(preview_df),
        rel_path(OUT_PREVIEW_CSV),
        rel_path(OUT_QUALITY_JSON),
    )
    LOGGER.info(
        "Checks | crossed_marginal=%d | dte_le_5=%d | straddle_spread_le_0=%d | distance_ties=%d",
        crossed_marginal["any_crossed"],
        dte_le_5_count,
        spread_le_0_count,
        ties_on_distance,
    )
    LOGGER.info("Completed in %.2f seconds.", elapsed_s)
    return report


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Filter valid SPX option quotes and select daily ATM straddles."
    )
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    configure_logging(verbose=args.verbose)
    LOGGER.info("Starting VOLT ATM straddle quote preparation")
    run_pipeline()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
