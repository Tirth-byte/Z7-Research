"""Authoritative data serializer for the Z-7 Research terminal (5-factor engine).

Reads strictly from the existing Phase 1 engine, cached NSE OHLCV CSVs, and
configured parameters. Does NOT alter any strategy rule, factor formula,
weight, threshold, or risk limit.
"""

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from trading_engine.analytics import (
    compute_monthly_returns,
    run_buy_and_hold_benchmark,
    run_factor_ablation,
    summarize_result,
)
from trading_engine.backtester import BacktestResult, run_backtest
from trading_engine.config import BacktestConfig, FACTOR_NAMES
from trading_engine.data_loader import fetch_and_cache_universe
from trading_engine.factors import compute_atr


SYMBOL_METADATA: Dict[str, Dict[str, str]] = {
    "RELIANCE.NS": {
        "short": "RELIANCE",
        "name": "Reliance Industries Ltd",
        "sector": "Energy / Telecom / Retail",
        "exchange": "NSE",
    },
    "TCS.NS": {
        "short": "TCS",
        "name": "Tata Consultancy Services Ltd",
        "sector": "Information Technology",
        "exchange": "NSE",
    },
    "HDFCBANK.NS": {
        "short": "HDFCBANK",
        "name": "HDFC Bank Ltd",
        "sector": "Banking & Financials",
        "exchange": "NSE",
    },
    "INFY.NS": {
        "short": "INFY",
        "name": "Infosys Ltd",
        "sector": "Information Technology",
        "exchange": "NSE",
    },
    "ICICIBANK.NS": {
        "short": "ICICIBANK",
        "name": "ICICI Bank Ltd",
        "sector": "Banking & Financials",
        "exchange": "NSE",
    },
}


def _clean_float(val: Any, digits: int = 4) -> float | None:
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if not np.isfinite(f):
        return None
    return round(f, digits)


def build_symbol_series(df: pd.DataFrame, cfg: BacktestConfig) -> List[dict]:
    """Return full daily OHLCV + EMA(20/50/100) + ATR(14) + daily pct change."""
    close = df["Close"]
    ema_fast = close.ewm(
        span=cfg.factors.ema_fast, min_periods=cfg.factors.ema_fast, adjust=False
    ).mean()
    ema_mid = close.ewm(
        span=cfg.factors.ema_mid, min_periods=cfg.factors.ema_mid, adjust=False
    ).mean()
    ema_slow = close.ewm(
        span=cfg.factors.ema_slow, min_periods=cfg.factors.ema_slow, adjust=False
    ).mean()
    atr = compute_atr(df, window=cfg.factors.atr_window)
    pct_chg = close.pct_change() * 100.0

    rows: List[dict] = []
    for dt, row in df.iterrows():
        rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "open": _clean_float(row["Open"], 2),
                "high": _clean_float(row["High"], 2),
                "low": _clean_float(row["Low"], 2),
                "close": _clean_float(row["Close"], 2),
                "volume": int(round(float(row["Volume"]))),
                "pct_change": _clean_float(pct_chg.loc[dt], 2),
                "ema_fast": _clean_float(ema_fast.loc[dt], 2),
                "ema_mid": _clean_float(ema_mid.loc[dt], 2),
                "ema_slow": _clean_float(ema_slow.loc[dt], 2),
                "atr": _clean_float(atr.loc[dt], 2),
            }
        )
    return rows


def _serialize_decisions(decisions_df: pd.DataFrame) -> Dict[str, Dict[str, dict]]:
    """Index auditable decisions as decisions[date][symbol] for O(1) replay lookup."""
    indexed: Dict[str, Dict[str, dict]] = {}
    for _, row in decisions_df.iterrows():
        dt = str(row["date"])
        sym = str(row["symbol"])
        scores = {n: _clean_float(row[n], 4) for n in FACTOR_NAMES}
        contribs = {n: _clean_float(row[f"contrib_{n}"], 4) for n in FACTOR_NAMES}
        indexed.setdefault(dt, {})[sym] = {
            "decision": str(row["decision"]),
            "composite_score": _clean_float(row["composite_score"], 4),
            "scores": scores,
            "contributions": contribs,
            "reason": str(row["reason"]),
            "execution_note": str(row["execution_note"]),
        }
    return indexed


def _serialize_executions(result: BacktestResult) -> List[dict]:
    """Flatten closed trades + open entries into chronological execution rows."""
    execs: List[dict] = []

    if not result.trades.empty:
        for _, tr in result.trades.iterrows():
            execs.append(
                {
                    "symbol": str(tr["symbol"]),
                    "side": "BUY",
                    "signal_date": str(tr["signal_date"]),
                    "exec_date": str(tr["entry_date"]),
                    "shares": int(tr["shares"]),
                    "raw_price": _clean_float(tr["raw_entry_price"], 2),
                    "fill_price": _clean_float(tr["entry_fill_price"], 2),
                    "fees": _clean_float(tr["entry_fees"], 2),
                    "stop_price": _clean_float(tr["stop_price"], 2),
                    "pnl": None,
                    "return_pct": None,
                    "reason": str(tr["entry_reason"]),
                    "tag": "ENTRY",
                }
            )
            execs.append(
                {
                    "symbol": str(tr["symbol"]),
                    "side": "SELL",
                    "signal_date": str(tr["exit_signal_date"] or tr["exit_date"]),
                    "exec_date": str(tr["exit_date"]),
                    "shares": int(tr["shares"]),
                    "raw_price": _clean_float(tr["raw_exit_price"], 2),
                    "fill_price": _clean_float(tr["exit_fill_price"], 2),
                    "fees": _clean_float(tr["exit_fees"], 2),
                    "stop_price": _clean_float(tr["stop_price"], 2),
                    "pnl": _clean_float(tr["net_pnl"], 2),
                    "return_pct": _clean_float(tr["return_pct"], 2),
                    "reason": str(tr["exit_reason"]),
                    "tag": str(tr["exit_reason"]),
                }
            )

    for pos in result.open_positions:
        execs.append(
            {
                "symbol": pos.symbol,
                "side": "BUY",
                "signal_date": pos.signal_date.strftime("%Y-%m-%d"),
                "exec_date": pos.entry_date.strftime("%Y-%m-%d"),
                "shares": pos.shares,
                "raw_price": _clean_float(pos.raw_entry_price, 2),
                "fill_price": _clean_float(pos.entry_fill_price, 2),
                "fees": _clean_float(pos.entry_fees, 2),
                "stop_price": _clean_float(pos.stop_price, 2),
                "pnl": None,
                "return_pct": None,
                "reason": pos.entry_reason,
                "tag": "OPEN_ENTRY",
            }
        )

    execs.sort(key=lambda x: (x["exec_date"], x["symbol"], 0 if x["side"] == "BUY" else 1))
    return execs


def _serialize_equity_curve(
    strat_eq: pd.DataFrame, bench_eq: pd.DataFrame
) -> List[dict]:
    """Align strategy and buy-and-hold equity/drawdown series date-by-date."""
    bench_series = bench_eq["equity"].reindex(strat_eq.index).ffill()
    bench_peak = bench_series.cummax()
    bench_dd = (bench_peak - bench_series) / bench_peak.replace(0.0, np.nan) * 100.0

    rows: List[dict] = []
    for dt, row in strat_eq.iterrows():
        rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "strategy_equity": _clean_float(row["equity"], 2),
                "benchmark_equity": _clean_float(bench_series.loc[dt], 2),
                "strategy_drawdown_pct": _clean_float(float(row["drawdown"]) * 100.0, 2),
                "benchmark_drawdown_pct": _clean_float(bench_dd.loc[dt], 2),
                "cash": _clean_float(row["cash"], 2),
                "invested": _clean_float(row["positions_value"], 2),
                "num_positions": int(row["num_positions"]),
                "drawdown_halted": bool(row["drawdown_halted"]),
            }
        )
    return rows


def _enrich_trades(trades_df: pd.DataFrame, decisions_by_date: Dict[str, Dict[str, dict]]) -> List[dict]:
    """Attach exact entry-signal factor scores/contributions to each closed trade."""
    if trades_df.empty:
        return []
    out: List[dict] = []
    for idx, tr in trades_df.iterrows():
        sig_dt = str(tr["signal_date"])
        sym = str(tr["symbol"])
        entry_dec = decisions_by_date.get(sig_dt, {}).get(sym, {})
        exit_sig_dt = str(tr["exit_signal_date"]) if tr["exit_signal_date"] else ""
        exit_dec = decisions_by_date.get(exit_sig_dt, {}).get(sym, {}) if exit_sig_dt else {}

        out.append(
            {
                "id": int(idx) + 1,
                "symbol": sym,
                "signal_date": sig_dt,
                "entry_date": str(tr["entry_date"]),
                "exit_signal_date": exit_sig_dt,
                "exit_date": str(tr["exit_date"]),
                "holding_days": int(tr["holding_days"]),
                "shares": int(tr["shares"]),
                "raw_entry_price": _clean_float(tr["raw_entry_price"], 2),
                "entry_fill_price": _clean_float(tr["entry_fill_price"], 2),
                "stop_price": _clean_float(tr["stop_price"], 2),
                "raw_exit_price": _clean_float(tr["raw_exit_price"], 2),
                "exit_fill_price": _clean_float(tr["exit_fill_price"], 2),
                "entry_fees": _clean_float(tr["entry_fees"], 2),
                "exit_fees": _clean_float(tr["exit_fees"], 2),
                "total_fees": _clean_float(tr["total_fees"], 2),
                "total_slippage": _clean_float(tr["total_slippage"], 2),
                "net_pnl": _clean_float(tr["net_pnl"], 2),
                "return_pct": _clean_float(tr["return_pct"], 2),
                "exit_reason": str(tr["exit_reason"]),
                "entry_score": _clean_float(tr["entry_score"], 4),
                "entry_reason": str(tr["entry_reason"]),
                "entry_factor_scores": entry_dec.get("scores", {}),
                "entry_factor_contributions": entry_dec.get("contributions", {}),
                "exit_factor_reason": exit_dec.get("reason", ""),
            }
        )
    return out


class TerminalDataStore:
    """In-memory authoritative cache loaded once on server startup."""

    def __init__(self, data_dir: str = "data", reports_dir: str = "reports") -> None:
        self.cfg = BacktestConfig()
        self.data_dir = Path(data_dir)
        self.reports_dir = Path(reports_dir)

        # Never silently fetch from unofficial endpoints when cached data is absent.
        missing_csvs = [
            f"{sym.replace('.', '_')}.csv"
            for sym in self.cfg.universe
            if not (self.data_dir / f"{sym.replace('.', '_')}.csv").exists()
        ]
        if missing_csvs:
            raise FileNotFoundError(
                f"Required historical market-data CSVs are missing from '{self.data_dir}/': "
                f"{', '.join(missing_csvs)}.\n"
                "Z-7 Research does not redistribute raw NSE market data or substitute synthetic values.\n"
                "Setup steps:\n"
                "  1. Download daily EQ CSVs (Rs. 0) from https://www.nseindia.com/report-detail/eq_security\n"
                "     for RELIANCE, TCS, HDFCBANK, INFY, and ICICIBANK into data_raw_nse/\n"
                "  2. Run: python import_nse_data.py --download-date YYYY-MM-DD\n"
                "  3. Run: python run_backtest.py\n"
                "  4. Launch: python server.py"
            )

        self.ohlcv = fetch_and_cache_universe(
            symbols=self.cfg.universe,
            start=self.cfg.data_start,
            end=self.cfg.data_end,
            data_dir=data_dir,
            force_refresh=False,
        )

        meta_path = self.data_dir / "metadata.json"
        self.data_metadata = (
            json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        )

        self.symbol_series: Dict[str, List[dict]] = {
            sym: build_symbol_series(df, self.cfg) for sym, df in self.ohlcv.items()
        }

        # Run authoritative backtests using cached real OHLCV and unchanged config
        self.bundles: Dict[str, dict] = {}
        dev_ablation_df = run_factor_ablation(
            self.ohlcv, self.cfg, self.cfg.dev_start, self.cfg.dev_end
        )
        ablation_rows = dev_ablation_df.to_dict(orient="records")

        for split_key, label, start_dt, end_dt in [
            ("dev", "Development Split", self.cfg.dev_start, self.cfg.dev_end),
            ("test", "Final Unseen Test Split", self.cfg.test_start, self.cfg.test_end),
        ]:
            res = run_backtest(
                self.ohlcv,
                self.cfg,
                start_dt,
                end_dt,
                name=f"5-Factor ({label})",
            )
            metrics = summarize_result(res, self.cfg)
            bench = run_buy_and_hold_benchmark(self.ohlcv, self.cfg, start_dt, end_dt)
            monthly_df = compute_monthly_returns(
                res.equity_curve,
                self.cfg.risk.initial_capital,
                self.cfg.risk.monthly_profit_target_pct,
            )
            decisions_by_date = _serialize_decisions(res.decisions)
            bench_summary = {
                k: v for k, v in bench.items() if k not in ("monthly_returns", "equity_curve")
            }

            self.bundles[split_key] = {
                "split": split_key,
                "label": label,
                "start_date": start_dt,
                "end_date": end_dt,
                "dates": [s["date"] for s in res.daily_snapshots],
                "strategy": metrics,
                "benchmark": bench_summary,
                "equity_curve": _serialize_equity_curve(res.equity_curve, bench["equity_curve"]),
                "monthly_returns": monthly_df.to_dict(orient="records"),
                "daily_snapshots": res.daily_snapshots,
                "executions": _serialize_executions(res),
                "trades": _enrich_trades(res.trades, decisions_by_date),
                "decisions_by_date": decisions_by_date,
                # Ablation is strictly development-split analysis — always labeled accordingly.
                "ablation_dev": ablation_rows,
            }

    def get_config_payload(self) -> dict:
        return {
            "universe": [
                {"symbol": sym, **SYMBOL_METADATA[sym]} for sym in self.cfg.universe
            ],
            "factor_names": FACTOR_NAMES,
            "splits": {
                "dev": {
                    "label": "Development Split",
                    "start": self.cfg.dev_start,
                    "end": self.cfg.dev_end,
                    "role": "In-sample / research & factor ablation",
                },
                "test": {
                    "label": "Final Test Split",
                    "start": self.cfg.test_start,
                    "end": self.cfg.test_end,
                    "role": "Untouched out-of-sample evaluation (no tuning)",
                },
            },
            "data_range": {
                "start": self.cfg.data_start,
                "end": self.cfg.data_end,
            },
            "factors": asdict(self.cfg.factors),
            "decision": asdict(self.cfg.decision),
            "risk": asdict(self.cfg.risk),
            "costs": asdict(self.cfg.costs),
            "data_metadata": self.data_metadata,
        }
