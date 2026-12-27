"""Real NSE daily OHLCV loader with local CSV caching and strict validation.

Fetches historical daily bars directly from Yahoo Finance's public v8 chart
JSON endpoint using Python's standard library (zero extra runtime dependencies),
adjusts Open/High/Low/Close consistently by the split/dividend factor
(adjclose / close), and caches each symbol locally as CSV for reproducible,
offline-capable backtests.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


def _sanitize_symbol(symbol: str) -> str:
    return symbol.replace(".", "_").replace("^", "_")


def _download_yahoo_chart_ohlcv(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Download adjusted daily OHLCV for an NSE ticker via Yahoo v8 chart API."""
    period1 = int(pd.Timestamp(start, tz="UTC").timestamp())
    period2 = int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)).timestamp())

    query = urlencode(
        {
            "period1": period1,
            "period2": period2,
            "interval": "1d",
            "events": "div,splits",
        }
    )
    url = f"{YAHOO_CHART_URL.format(symbol=symbol)}?{query}"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})

    with urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    chart = payload.get("chart", {})
    if chart.get("error"):
        raise ValueError(f"Yahoo Finance error for {symbol}: {chart['error']}")

    results = chart.get("result") or []
    if not results:
        raise ValueError(f"No data returned from Yahoo Finance for {symbol}")

    item = results[0]
    timestamps = item.get("timestamp") or []
    quote = (item.get("indicators", {}).get("quote") or [{}])[0]
    adjclose_list = (item.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose")

    if not timestamps:
        raise ValueError(f"Empty timestamp series returned for {symbol}")

    # Convert timestamps to IST calendar date (NSE trading session date)
    dates = (
        pd.to_datetime(timestamps, unit="s", utc=True)
        .tz_convert("Asia/Kolkata")
        .normalize()
        .tz_localize(None)
    )

    df = pd.DataFrame(
        {
            "Open": pd.to_numeric(quote.get("open"), errors="coerce"),
            "High": pd.to_numeric(quote.get("high"), errors="coerce"),
            "Low": pd.to_numeric(quote.get("low"), errors="coerce"),
            "Close": pd.to_numeric(quote.get("close"), errors="coerce"),
            "Volume": pd.to_numeric(quote.get("volume"), errors="coerce"),
        },
        index=dates,
    )
    df.index.name = "Date"

    # Consistently adjust OHLC by (adjclose / close) to remove artificial split/div jumps
    if adjclose_list is not None and len(adjclose_list) == len(df):
        adjclose = pd.Series(
            pd.to_numeric(adjclose_list, errors="coerce"), index=df.index, dtype=float
        )
        factor = np.where((df["Close"] > 0) & adjclose.notna(), adjclose / df["Close"], np.nan)
        factor_s = pd.Series(factor, index=df.index, dtype=float)
        for col in ("Open", "High", "Low", "Close"):
            df[col] = df[col] * factor_s

    return df


def validate_ohlcv(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Validate, clean, and sort OHLCV data without inventing missing bars."""
    if df is None or df.empty:
        raise ValueError(f"Empty OHLCV dataframe for {symbol}")

    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"{symbol}: missing required columns {missing}")

    clean = df[REQUIRED_COLUMNS].copy()
    clean.index = pd.to_datetime(clean.index)
    if clean.index.tz is not None:
        clean.index = clean.index.tz_convert(None)
    clean.index = clean.index.normalize()
    clean.index.name = "Date"

    # Sort ascending and drop duplicate dates (keep last official bar)
    clean = clean.sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]

    # Cast to float and drop rows with missing OHLCV values (never fabricate)
    for col in REQUIRED_COLUMNS:
        clean[col] = pd.to_numeric(clean[col], errors="coerce")
    clean = clean.dropna(subset=REQUIRED_COLUMNS)

    # Remove structurally invalid bars (non-positive prices or inverted high/low)
    valid_mask = (
        (clean["Open"] > 0)
        & (clean["High"] > 0)
        & (clean["Low"] > 0)
        & (clean["Close"] > 0)
        & (clean["Volume"] >= 0)
        & (clean["High"] >= clean["Low"])
        & (clean["High"] >= clean[["Open", "Close"]].max(axis=1) - 1e-6)
        & (clean["Low"] <= clean[["Open", "Close"]].min(axis=1) + 1e-6)
    )
    clean = clean[valid_mask]

    if clean.empty:
        raise ValueError(f"{symbol}: no valid OHLCV rows remained after validation")

    return clean


def fetch_and_cache_universe(
    symbols: List[str],
    start: str,
    end: str,
    data_dir: str = "data",
    force_refresh: bool = False,
) -> Dict[str, pd.DataFrame]:
    """Load real NSE daily OHLCV from local CSV cache or Yahoo Finance API."""
    out_dir = Path(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "metadata.json"

    metadata: dict = {
        "source": "Yahoo Finance v8 chart API (split/dividend adjusted OHLC)",
        "market": "NSE India (equities, .NS)",
        "requested_start": start,
        "requested_end": end,
        "symbols": {},
    }
    if meta_path.exists() and not force_refresh:
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass

    data: Dict[str, pd.DataFrame] = {}
    updated_meta = False

    for symbol in symbols:
        csv_path = out_dir / f"{_sanitize_symbol(symbol)}.csv"
        if csv_path.exists() and not force_refresh:
            raw = pd.read_csv(csv_path, index_col="Date", parse_dates=True)
            df = validate_ohlcv(raw, symbol)
            data[symbol] = df
            continue

        raw = _download_yahoo_chart_ohlcv(symbol, start=start, end=end)
        df = validate_ohlcv(raw, symbol)
        df.to_csv(csv_path)
        data[symbol] = df

        metadata.setdefault("symbols", {})[symbol] = {
            "csv_file": csv_path.name,
            "rows": int(len(df)),
            "first_date": df.index[0].strftime("%Y-%m-%d"),
            "last_date": df.index[-1].strftime("%Y-%m-%d"),
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        updated_meta = True

    if updated_meta or not meta_path.exists():
        meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return data


def load_cached_symbol(csv_path: str | Path, symbol: Optional[str] = None) -> pd.DataFrame:
    """Load and validate a single cached OHLCV CSV file."""
    path = Path(csv_path)
    raw = pd.read_csv(path, index_col="Date", parse_dates=True)
    return validate_ohlcv(raw, symbol or path.stem)
