"""Authorized offline importer for official NSE India eq_security CSV downloads.

Z-7 Research does NOT scrape NSE India or bypass access/bot controls.
Download CSV files manually in a browser (₹0, no registration) from:
    https://www.nseindia.com/report-detail/eq_security

For each symbol (series: EQ), save the CSV into data_raw_nse/ with the symbol
in the filename (e.g., RELIANCE.csv or Quote-Equity-RELIANCE-EQ-01-01-2022-to-26-12-2026.csv),
then run:
    python import_nse_data.py

To regenerate reports after importing:
    python run_backtest.py
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from trading_engine.config import DEFAULT_UNIVERSE
from trading_engine.data_loader import validate_ohlcv


SOURCE_URL = "https://www.nseindia.com/report-detail/eq_security"
SPLIT_GAP_THRESHOLD = 0.20  # Flag overnight moves > 20% as possible corporate actions

# Verified NSE 1:1 bonus issues (ex-date, price divisor, volume multiplier).
# Pre-ex-date OHLC is divided by price_divisor and Volume multiplied by price_divisor
# so technical indicators, stops, and returns do not experience fake -50% cliffs.
VERIFIED_CORPORATE_ACTIONS: Dict[str, List[dict]] = {
    "RELIANCE.NS": [
        {
            "ex_date": "2024-10-28",
            "type": "1:1 Bonus Issue",
            "price_divisor": 2.0,
            "volume_multiplier": 2.0,
        }
    ],
    "HDFCBANK.NS": [
        {
            "ex_date": "2025-08-26",
            "type": "1:1 Bonus Issue",
            "price_divisor": 2.0,
            "volume_multiplier": 2.0,
        }
    ],
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_numeric_col(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.strip(),
        errors="coerce",
    )


def _match_symbol_file(raw_dir: Path, symbol: str) -> Path | None:
    short = symbol.replace(".NS", "").upper()
    candidates = sorted(raw_dir.glob("*.csv"))
    for p in candidates:
        name_u = p.name.upper()
        if f"-{short}-" in name_u or name_u == f"{short}.CSV" or name_u.startswith(f"{short}_"):
            return p
    return None


def parse_nse_eq_csv(csv_path: Path, symbol: str) -> Tuple[pd.DataFrame, List[dict]]:
    """Parse an official NSE eq_security CSV into validated OHLCV + gap warnings."""
    raw = pd.read_csv(csv_path, encoding="utf-8-sig")
    raw.columns = [str(c).strip().upper() for c in raw.columns]

    # Map common NSE eq_security / Bhavcopy column variants
    col_map = {
        "DATE": ["DATE", "CH_TIMESTAMP", "TRADDT"],
        "SERIES": ["SERIES", "CH_SERIES", "SCTYSRS"],
        "PREV_CLOSE": ["PREV CLOSE", "PREV. CLOSE", "CH_PREVIOUS_CLS_PRICE"],
        "OPEN": ["OPEN PRICE", "OPEN", "CH_OPENING_PRICE", "OPNPRIC"],
        "HIGH": ["HIGH PRICE", "HIGH", "CH_TRADE_HIGH_PRICE", "HGHPRIC"],
        "LOW": ["LOW PRICE", "LOW", "CH_TRADE_LOW_PRICE", "LWPRIC"],
        "CLOSE": ["CLOSE PRICE", "CLOSE", "CH_CLOSING_PRICE", "CLSPRIC"],
        "VOLUME": ["TOTAL TRADED QUANTITY", "VOLUME", "CH_TOT_TRADED_QTY", "TTLTRADGVOL"],
    }

    resolved: Dict[str, str] = {}
    for canonical, aliases in col_map.items():
        for alias in aliases:
            if alias in raw.columns:
                resolved[canonical] = alias
                break

    required = ["DATE", "OPEN", "HIGH", "LOW", "CLOSE", "VOLUME"]
    missing = [k for k in required if k not in resolved]
    if missing:
        raise ValueError(f"{csv_path.name}: missing required NSE columns {missing}. Found: {list(raw.columns)}")

    df = raw.copy()
    if "SERIES" in resolved:
        series_col = resolved["SERIES"]
        df = df[df[series_col].astype(str).str.strip().str.upper() == "EQ"]

    out = pd.DataFrame(
        {
            "Open": _parse_numeric_col(df[resolved["OPEN"]]),
            "High": _parse_numeric_col(df[resolved["HIGH"]]),
            "Low": _parse_numeric_col(df[resolved["LOW"]]),
            "Close": _parse_numeric_col(df[resolved["CLOSE"]]),
            "Volume": _parse_numeric_col(df[resolved["VOLUME"]]),
        }
    )
    out.index = pd.to_datetime(
        df[resolved["DATE"]].astype(str).str.strip(),
        format="mixed",
        dayfirst=True,
    )
    out.index.name = "Date"

    clean = validate_ohlcv(out, symbol)

    # Apply explicitly verified corporate action adjustments before ex-date
    applied_actions: List[dict] = []
    for action in VERIFIED_CORPORATE_ACTIONS.get(symbol, []):
        ex_ts = pd.Timestamp(action["ex_date"])
        mask = clean.index < ex_ts
        if mask.any():
            for col in ("Open", "High", "Low", "Close"):
                clean.loc[mask, col] = clean.loc[mask, col] / float(action["price_divisor"])
            clean.loc[mask, "Volume"] = clean.loc[mask, "Volume"] * float(action["volume_multiplier"])
            applied_actions.append({**action, "bars_adjusted": int(mask.sum())})

    # Detect any remaining large overnight gaps (possible unadjusted corporate actions)
    prev_close = clean["Close"].shift(1)
    overnight_ret = (clean["Open"] / prev_close) - 1.0
    flagged = overnight_ret[overnight_ret.abs() >= SPLIT_GAP_THRESHOLD].dropna()
    warnings = [
        {
            "date": dt.strftime("%Y-%m-%d"),
            "prev_close": round(float(prev_close.loc[dt]), 2),
            "open": round(float(clean.at[dt, "Open"]), 2),
            "overnight_gap_pct": round(float(val * 100.0), 2),
        }
        for dt, val in flagged.items()
    ]
    return clean, warnings, applied_actions


def main() -> None:
    parser = argparse.ArgumentParser(description="Import manually downloaded official NSE CSVs")
    parser.add_argument("--raw-dir", default="data_raw_nse", help="Directory containing NSE CSVs")
    parser.add_argument("--out-dir", default="data", help="Output normalized cache directory")
    parser.add_argument("--download-date", default="", help="Optional YYYY-MM-DD date downloaded from NSE")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    out_dir = Path(args.out_dir)

    if not raw_dir.exists():
        raise SystemExit(
            f"Directory '{raw_dir}' does not exist.\n"
            f"Download official EQ CSVs (₹0) from {SOURCE_URL} into '{raw_dir}/' and re-run."
        )

    matched: Dict[str, Path] = {}
    missing_syms: List[str] = []
    for sym in DEFAULT_UNIVERSE:
        p = _match_symbol_file(raw_dir, sym)
        if p is None:
            missing_syms.append(sym)
        else:
            matched[sym] = p

    if missing_syms:
        raise SystemExit(
            f"Missing official NSE CSV files in '{raw_dir}/' for: {', '.join(missing_syms)}\n"
            f"Download each symbol (series EQ) from {SOURCE_URL} and re-run."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "source": "National Stock Exchange of India (official eq_security manual CSV download)",
        "source_url": SOURCE_URL,
        "market": "NSE India (equities, EQ series)",
        "cost": "INR 0 (free manual download; verify NSE redistribution terms before public sharing)",
        "download_date": args.download_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "symbols": {},
    }

    print(f"Importing {len(matched)} official NSE CSV files from '{raw_dir}/'...")
    for sym, src_path in matched.items():
        clean, warnings, applied_actions = parse_nse_eq_csv(src_path, sym)
        out_name = f"{sym.replace('.', '_')}.csv"
        clean.to_csv(out_dir / out_name)

        metadata["symbols"][sym] = {
            "csv_file": out_name,
            "source_file": src_path.name,
            "source_sha256": _sha256_file(src_path),
            "rows": int(len(clean)),
            "first_date": clean.index[0].strftime("%Y-%m-%d"),
            "last_date": clean.index[-1].strftime("%Y-%m-%d"),
            "corporate_actions_applied": applied_actions,
            "unadjusted_gaps_ge_20pct": warnings,
            "imported_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        print(
            f"  {sym:<12} {len(clean):>5} bars  ({clean.index[0].date()} to {clean.index[-1].date()})  "
            f"adj={len(applied_actions)}  remaining_gaps>=20%={len(warnings)}"
        )
        for act in applied_actions:
            print(f"    APPLIED {act['type']} ex {act['ex_date']} ({act['bars_adjusted']} bars, price/{act['price_divisor']}, vol*{act['volume_multiplier']})")
        for w in warnings:
            print(f"    WARNING corporate action check: {w['date']} prev_close={w['prev_close']} open={w['open']} ({w['overnight_gap_pct']:+.2f}%)")

    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"\nSaved normalized CSVs and provenance metadata to '{out_dir}/'.")
    print("Note: If corporate action gaps are flagged above, verify split/bonus adjustment before comparing returns.")
    print("Next steps:\n  python run_backtest.py\n  pytest")


if __name__ == "__main__":
    main()
