"""Performance analytics, monthly reports, benchmark, and factor ablation."""

from dataclasses import replace
import math
from typing import Dict, List

import numpy as np
import pandas as pd

from trading_engine.backtester import BacktestResult, run_backtest
from trading_engine.config import BacktestConfig, FACTOR_NAMES
from trading_engine.costs import calculate_fill, estimate_buy_unit_cost


def compute_monthly_returns(
    equity_curve: pd.DataFrame,
    initial_capital: float,
    monthly_target_pct: float,
) -> pd.DataFrame:
    """Compute calendar-month returns, PnL, and target achievement."""
    eq = equity_curve["equity"].copy()
    eq.index = pd.to_datetime(eq.index)
    month_ends = eq.resample("ME").last().dropna()

    rows: List[dict] = []
    prev_equity = initial_capital
    for dt, end_equity in month_ends.items():
        pnl = float(end_equity - prev_equity)
        ret = pnl / prev_equity if prev_equity > 0 else 0.0
        rows.append(
            {
                "month": dt.strftime("%Y-%m"),
                "start_equity": round(prev_equity, 2),
                "end_equity": round(float(end_equity), 2),
                "monthly_pnl": round(pnl, 2),
                "return_pct": round(ret * 100.0, 2),
                "target_pct": round(monthly_target_pct * 100.0, 2),
                "target_hit": bool(ret >= monthly_target_pct),
            }
        )
        prev_equity = float(end_equity)

    return pd.DataFrame(rows)


def compute_max_drawdown_pct(equity_series: pd.Series) -> float:
    """Return peak-to-trough max drawdown as a positive percentage (e.g. 8.5 for 8.5%)."""
    if equity_series.empty:
        return 0.0
    peaks = equity_series.cummax()
    dd = (peaks - equity_series) / peaks.replace(0.0, np.nan)
    return float(dd.max() * 100.0)


def compute_sharpe_ratio(equity_series: pd.Series, risk_free_annual: float = 0.06) -> float:
    """Annualized Sharpe ratio (default Rf = 6% India T-bill proxy)."""
    rets = equity_series.pct_change().dropna()
    if len(rets) < 2:
        return 0.0
    std = float(rets.std(ddof=1))
    if std <= 1e-12:
        return 0.0
    daily_rf = risk_free_annual / 252.0
    return float(((rets.mean() - daily_rf) / std) * np.sqrt(252.0))


def summarize_result(result: BacktestResult, config: BacktestConfig) -> dict:
    """Compute a standardized metrics dictionary for reporting and comparison."""
    eq = result.equity_curve["equity"]
    net_profit = result.final_equity - result.initial_capital
    total_return_pct = (net_profit / result.initial_capital) * 100.0
    max_dd_pct = compute_max_drawdown_pct(eq)
    sharpe = compute_sharpe_ratio(eq)

    monthly_df = compute_monthly_returns(
        result.equity_curve,
        result.initial_capital,
        config.risk.monthly_profit_target_pct,
    )
    months_total = int(len(monthly_df))
    months_hit = int(monthly_df["target_hit"].sum()) if months_total > 0 else 0
    target_hit_rate = (months_hit / months_total * 100.0) if months_total > 0 else 0.0

    trades = result.trades
    num_trades = int(len(trades))
    if num_trades > 0:
        wins = int((trades["net_pnl"] > 0).sum())
        win_rate_pct = (wins / num_trades) * 100.0
        gross_wins = float(trades.loc[trades["net_pnl"] > 0, "net_pnl"].sum())
        gross_losses = abs(float(trades.loc[trades["net_pnl"] <= 0, "net_pnl"].sum()))
        profit_factor = (gross_wins / gross_losses) if gross_losses > 1e-9 else float("inf")
        avg_trade_pnl = float(trades["net_pnl"].mean())
        stop_exits = int(trades["exit_reason"].str.startswith("STOP_LOSS").sum())
        gap_stops = int((trades["exit_reason"] == "STOP_LOSS_GAP_OPEN").sum())
    else:
        wins = 0
        win_rate_pct = 0.0
        profit_factor = 0.0
        avg_trade_pnl = 0.0
        stop_exits = 0
        gap_stops = 0

    return {
        "name": result.name,
        "period": f"{result.start_date} to {result.end_date}",
        "initial_capital": round(result.initial_capital, 2),
        "final_equity": round(result.final_equity, 2),
        "net_profit": round(net_profit, 2),
        "realized_pnl": round(result.realized_pnl, 2),
        "unrealized_pnl": round(result.unrealized_pnl, 2),
        "total_return_pct": round(total_return_pct, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "sharpe_ratio": round(sharpe, 2),
        "total_trades": num_trades,
        "winning_trades": wins,
        "win_rate_pct": round(win_rate_pct, 2),
        "profit_factor": round(profit_factor, 2) if math.isfinite(profit_factor) else None,
        "avg_trade_pnl": round(avg_trade_pnl, 2),
        "stop_exits": stop_exits,
        "gap_stop_exits": gap_stops,
        "total_fees": round(result.total_fees, 2),
        "total_slippage": round(result.total_slippage, 2),
        "months_total": months_total,
        "months_target_hit": months_hit,
        "target_hit_rate_pct": round(target_hit_rate, 2),
        "drawdown_halt_triggered": result.drawdown_halt_triggered,
        "drawdown_halt_date": result.drawdown_halt_date,
        "open_positions_at_end": len(result.open_positions),
    }


def run_buy_and_hold_benchmark(
    ohlcv_by_symbol: Dict[str, pd.DataFrame],
    config: BacktestConfig,
    start_date: str,
    end_date: str,
) -> dict:
    """Equal-weight buy-and-hold benchmark using the exact same capital & costs."""
    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)
    symbols = sorted(ohlcv_by_symbol.keys())

    all_dates = sorted(
        {
            dt
            for df in ohlcv_by_symbol.values()
            for dt in df.index
            if start_ts <= dt <= end_ts
        }
    )
    if not all_dates:
        raise ValueError(f"No benchmark dates found in [{start_date}, {end_date}]")

    initial_capital = float(config.risk.initial_capital)
    alloc_per_symbol = initial_capital / len(symbols)
    cash = initial_capital
    holdings: Dict[str, int] = {}
    last_close: Dict[str, float] = {}
    total_fees = 0.0
    total_slippage = 0.0

    # Buy each stock on its first available open inside [start_date, end_date]
    bought: set[str] = set()
    equity_rows: List[dict] = []

    for dt in all_dates:
        for sym in symbols:
            df = ohlcv_by_symbol[sym]
            if sym not in bought and dt in df.index:
                raw_open = float(df.at[dt, "Open"])
                unit_cost = estimate_buy_unit_cost(raw_open, config.costs)
                shares = int(math.floor(min(alloc_per_symbol, cash) / unit_cost))
                while shares > 0:
                    fill = calculate_fill(raw_open, shares, "BUY", config.costs)
                    if (-fill.net_cash_delta) <= cash:
                        cash += fill.net_cash_delta
                        total_fees += fill.total_fees
                        total_slippage += fill.slippage_cost
                        holdings[sym] = shares
                        break
                    shares -= 1
                bought.add(sym)

            if dt in df.index:
                last_close[sym] = float(df.at[dt, "Close"])

        pos_val = sum(holdings.get(sym, 0) * last_close.get(sym, 0.0) for sym in symbols)
        equity_rows.append({"date": dt, "equity": cash + pos_val})

    eq_df = pd.DataFrame(equity_rows).set_index("date")
    final_equity = float(eq_df["equity"].iloc[-1])
    net_profit = final_equity - initial_capital
    monthly_df = compute_monthly_returns(eq_df, initial_capital, config.risk.monthly_profit_target_pct)

    return {
        "name": "Equal-Weight Buy & Hold",
        "period": f"{all_dates[0].strftime('%Y-%m-%d')} to {all_dates[-1].strftime('%Y-%m-%d')}",
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(final_equity, 2),
        "net_profit": round(net_profit, 2),
        "total_return_pct": round((net_profit / initial_capital) * 100.0, 2),
        "max_drawdown_pct": round(compute_max_drawdown_pct(eq_df["equity"]), 2),
        "sharpe_ratio": round(compute_sharpe_ratio(eq_df["equity"]), 2),
        "total_fees": round(total_fees, 2),
        "total_slippage": round(total_slippage, 2),
        "months_total": int(len(monthly_df)),
        "months_target_hit": int(monthly_df["target_hit"].sum()) if not monthly_df.empty else 0,
        "monthly_returns": monthly_df,
        "equity_curve": eq_df,
    }


def run_factor_ablation(
    ohlcv_by_symbol: Dict[str, pd.DataFrame],
    config: BacktestConfig,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    """Leave-one-out ablation test measuring each factor's marginal impact.

    Drops one factor at a time and renormalizes the remaining four weights
    to sum to 1.0, keeping every other parameter identical.
    """
    rows: List[dict] = []

    full_res = run_backtest(ohlcv_by_symbol, config, start_date, end_date, name="Full (5 factors)")
    full_metrics = summarize_result(full_res, config)
    rows.append(
        {
            "variant": "Full (5 factors)",
            "dropped_factor": "none",
            "net_profit": full_metrics["net_profit"],
            "return_pct": full_metrics["total_return_pct"],
            "delta_return_pct": 0.0,
            "max_dd_pct": full_metrics["max_drawdown_pct"],
            "sharpe": full_metrics["sharpe_ratio"],
            "win_rate_pct": full_metrics["win_rate_pct"],
            "trades": full_metrics["total_trades"],
        }
    )

    base_weights = config.decision.weights
    for drop_name in FACTOR_NAMES:
        rem_sum = sum(w for k, w in base_weights.items() if k != drop_name)
        new_weights = {
            k: (0.0 if k == drop_name else w / rem_sum)
            for k, w in base_weights.items()
        }
        new_decision_cfg = replace(config.decision, weights=new_weights)
        new_cfg = replace(config, decision=new_decision_cfg)

        res = run_backtest(
            ohlcv_by_symbol,
            new_cfg,
            start_date,
            end_date,
            name=f"Without {drop_name}",
        )
        m = summarize_result(res, new_cfg)
        rows.append(
            {
                "variant": f"Without {drop_name}",
                "dropped_factor": drop_name,
                "net_profit": m["net_profit"],
                "return_pct": m["total_return_pct"],
                "delta_return_pct": round(m["total_return_pct"] - full_metrics["total_return_pct"], 2),
                "max_dd_pct": m["max_drawdown_pct"],
                "sharpe": m["sharpe_ratio"],
                "win_rate_pct": m["win_rate_pct"],
                "trades": m["total_trades"],
            }
        )

    return pd.DataFrame(rows)
