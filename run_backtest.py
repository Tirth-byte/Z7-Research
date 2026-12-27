"""CLI entry point to fetch real NSE data and run Phase 1 backtests.

Usage:
    python run_backtest.py
    python run_backtest.py --refresh
"""

import argparse
import json
from pathlib import Path

from trading_engine.analytics import (
    compute_monthly_returns,
    run_buy_and_hold_benchmark,
    run_factor_ablation,
    summarize_result,
)
from trading_engine.backtester import run_backtest
from trading_engine.config import BacktestConfig
from trading_engine.data_loader import fetch_and_cache_universe


def _print_summary(title: str, metrics: dict, bench: dict) -> None:
    print(f"\n{'=' * 72}")
    print(f"{title} ({metrics['period']})")
    print(f"{'=' * 72}")
    print(
        f"{'Metric':<30} {'5-Factor Engine':>18} {'Buy & Hold':>18}"
    )
    print("-" * 72)
    rows = [
        ("Initial Capital (INR)", f"{metrics['initial_capital']:,.2f}", f"{bench['initial_capital']:,.2f}"),
        ("Final Equity (INR)", f"{metrics['final_equity']:,.2f}", f"{bench['final_equity']:,.2f}"),
        ("Net Profit (INR)", f"{metrics['net_profit']:,.2f}", f"{bench['net_profit']:,.2f}"),
        ("Total Return (%)", f"{metrics['total_return_pct']:.2f}%", f"{bench['total_return_pct']:.2f}%"),
        ("Max Drawdown (%)", f"{metrics['max_drawdown_pct']:.2f}%", f"{bench['max_drawdown_pct']:.2f}%"),
        ("Sharpe Ratio (Rf=6%)", f"{metrics['sharpe_ratio']:.2f}", f"{bench['sharpe_ratio']:.2f}"),
        ("Total Fees (INR)", f"{metrics['total_fees']:,.2f}", f"{bench['total_fees']:,.2f}"),
        ("Total Slippage (INR)", f"{metrics['total_slippage']:,.2f}", f"{bench['total_slippage']:,.2f}"),
        ("Closed Trades", f"{metrics['total_trades']}", "5 (buy once)"),
        ("Win Rate (%)", f"{metrics['win_rate_pct']:.2f}%", "N/A"),
        ("Profit Factor", f"{metrics['profit_factor']}", "N/A"),
        ("Stop-Loss Exits (Gap)", f"{metrics['stop_exits']} ({metrics['gap_stop_exits']})", "N/A"),
        (
            "Monthly Target Hits",
            f"{metrics['months_target_hit']}/{metrics['months_total']} ({metrics['target_hit_rate_pct']:.1f}%)",
            f"{bench['months_target_hit']}/{bench['months_total']}",
        ),
        (
            "Drawdown Halt",
            f"{metrics['drawdown_halt_triggered']} ({metrics['drawdown_halt_date'] or '-'})",
            "None",
        ),
    ]
    for label, left, right in rows:
        print(f"{label:<30} {left:>18} {right:>18}")
    print(
        f"Realized PnL: INR {metrics['realized_pnl']:,.2f} | "
        f"Unrealized PnL: INR {metrics['unrealized_pnl']:,.2f} "
        f"({metrics['open_positions_at_end']} open)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="5-Factor NSE Trading Research Engine")
    parser.add_argument("--refresh", action="store_true", help="Force re-download from yfinance")
    args = parser.parse_args()

    cfg = BacktestConfig()
    print("Loading NSE daily OHLCV data...")
    data = fetch_and_cache_universe(
        symbols=cfg.universe,
        start=cfg.data_start,
        end=cfg.data_end,
        data_dir="data",
        force_refresh=args.refresh,
    )
    for sym, df in data.items():
        print(f"  {sym:<12} {len(df):>5} bars  ({df.index[0].date()} to {df.index[-1].date()})")

    # Development split
    dev_res = run_backtest(data, cfg, cfg.dev_start, cfg.dev_end, name="5-Factor (Dev)")
    dev_metrics = summarize_result(dev_res, cfg)
    dev_bench = run_buy_and_hold_benchmark(data, cfg, cfg.dev_start, cfg.dev_end)
    dev_monthly = compute_monthly_returns(
        dev_res.equity_curve, cfg.risk.initial_capital, cfg.risk.monthly_profit_target_pct
    )
    _print_summary("DEVELOPMENT SPLIT", dev_metrics, dev_bench)

    # Untouched final test split (NO parameter tuning performed here)
    test_res = run_backtest(data, cfg, cfg.test_start, cfg.test_end, name="5-Factor (Final Test)")
    test_metrics = summarize_result(test_res, cfg)
    test_bench = run_buy_and_hold_benchmark(data, cfg, cfg.test_start, cfg.test_end)
    test_monthly = compute_monthly_returns(
        test_res.equity_curve, cfg.risk.initial_capital, cfg.risk.monthly_profit_target_pct
    )
    _print_summary("UNTOUCHED FINAL TEST SPLIT", test_metrics, test_bench)

    # Factor ablation on DEVELOPMENT split only (keep test split untouched for model selection!)
    print(f"\n{'=' * 72}")
    print("FACTOR ABLATION (DEVELOPMENT SPLIT — LEAVE-ONE-OUT)")
    print(f"{'=' * 72}")
    ablation_dev = run_factor_ablation(data, cfg, cfg.dev_start, cfg.dev_end)
    print(ablation_dev.to_string(index=False))

    # Persist auditable reports
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    dev_monthly.to_csv(reports_dir / "monthly_returns_dev.csv", index=False)
    test_monthly.to_csv(reports_dir / "monthly_returns_test.csv", index=False)
    dev_res.trades.to_csv(reports_dir / "trades_dev.csv", index=False)
    test_res.trades.to_csv(reports_dir / "trades_test.csv", index=False)
    dev_res.decisions.to_csv(reports_dir / "decisions_dev.csv", index=False)
    test_res.decisions.to_csv(reports_dir / "decisions_test.csv", index=False)
    ablation_dev.to_csv(reports_dir / "ablation_dev.csv", index=False)

    summary_payload = {
        "dev": {
            "strategy": dev_metrics,
            "benchmark": {k: v for k, v in dev_bench.items() if k not in ("monthly_returns", "equity_curve")},
        },
        "test": {
            "strategy": test_metrics,
            "benchmark": {k: v for k, v in test_bench.items() if k not in ("monthly_returns", "equity_curve")},
        },
    }
    (reports_dir / "summary.json").write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    print(f"\nSaved all CSV/JSON reports to {reports_dir.resolve()}")


if __name__ == "__main__":
    main()
