"""Chronological, zero-look-ahead portfolio backtester.

Execution timing:
  - Factors and BUY/SELL/STAY OUT decisions are computed at market CLOSE of day t
    using data up to and including day t only.
  - Queued orders execute at the OPEN of day t+1 with unfavorable slippage and
    itemized NSE delivery transaction fees.
  - Stop-losses support realistic overnight gap handling (gap down exits at Open).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from trading_engine.config import BacktestConfig, FACTOR_NAMES
from trading_engine.costs import calculate_fill
from trading_engine.decision_engine import generate_decisions_df
from trading_engine.factors import compute_all_factors
from trading_engine.risk_manager import (
    check_stop_loss_gap_aware,
    is_drawdown_breached,
    size_long_position,
)


@dataclass
class OpenPosition:
    symbol: str
    shares: int
    entry_date: pd.Timestamp
    raw_entry_price: float
    entry_fill_price: float
    stop_price: float
    entry_fees: float
    entry_slippage: float
    entry_cash_outflow: float  # positive magnitude deducted from cash
    entry_score: float
    entry_reason: str
    signal_date: pd.Timestamp
    last_close: float


@dataclass
class PendingOrder:
    symbol: str
    side: str  # "BUY" or "SELL"
    signal_date: pd.Timestamp
    composite_score: float
    atr_at_signal: float
    reason: str


@dataclass
class BacktestResult:
    """Complete auditable output of a single backtest run."""

    name: str
    start_date: str
    end_date: str
    initial_capital: float
    final_equity: float
    cash: float
    realized_pnl: float
    unrealized_pnl: float
    total_fees: float
    total_slippage: float
    drawdown_halt_triggered: bool
    drawdown_halt_date: Optional[str]
    equity_curve: pd.DataFrame
    trades: pd.DataFrame
    decisions: pd.DataFrame
    open_positions: List[OpenPosition] = field(default_factory=list)
    daily_snapshots: List[dict] = field(default_factory=list)


def prepare_symbol_tables(
    ohlcv_by_symbol: Dict[str, pd.DataFrame],
    config: BacktestConfig,
) -> Dict[str, pd.DataFrame]:
    """Compute factors and explainable decisions once per symbol (strictly causal)."""
    decisions_by_symbol: Dict[str, pd.DataFrame] = {}
    for symbol, df in ohlcv_by_symbol.items():
        factors_df = compute_all_factors(df, config.factors)
        decisions_by_symbol[symbol] = generate_decisions_df(symbol, factors_df, config.decision)
    return decisions_by_symbol


def run_backtest(
    ohlcv_by_symbol: Dict[str, pd.DataFrame],
    config: BacktestConfig,
    start_date: str,
    end_date: str,
    name: str = "Full 5-Factor Model",
    precomputed_decisions: Optional[Dict[str, pd.DataFrame]] = None,
) -> BacktestResult:
    """Run a chronological portfolio simulation over [start_date, end_date]."""
    if not ohlcv_by_symbol:
        raise ValueError("ohlcv_by_symbol cannot be empty")

    decisions_by_symbol = (
        precomputed_decisions
        if precomputed_decisions is not None
        else prepare_symbol_tables(ohlcv_by_symbol, config)
    )

    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)

    # Sorted union of trading dates in the evaluation window
    all_dates = sorted(
        {
            dt
            for df in ohlcv_by_symbol.values()
            for dt in df.index
            if start_ts <= dt <= end_ts
        }
    )
    if not all_dates:
        raise ValueError(f"No trading dates found in [{start_date}, {end_date}]")

    symbols = sorted(ohlcv_by_symbol.keys())
    cash = float(config.risk.initial_capital)
    peak_equity = cash
    drawdown_halted = False
    drawdown_halt_date: Optional[str] = None

    positions: Dict[str, OpenPosition] = {}
    pending_orders: Dict[str, PendingOrder] = {}

    equity_rows: List[dict] = []
    daily_snapshots: List[dict] = []
    trade_rows: List[dict] = []
    decision_rows: List[dict] = []

    total_fees = 0.0
    total_slippage = 0.0
    realized_pnl = 0.0

    def _close_position(
        pos: OpenPosition,
        exit_date: pd.Timestamp,
        raw_exit_price: float,
        exit_reason: str,
        exit_signal_date: Optional[pd.Timestamp] = None,
    ) -> None:
        nonlocal cash, total_fees, total_slippage, realized_pnl

        fill = calculate_fill(raw_exit_price, pos.shares, "SELL", config.costs)
        cash += fill.net_cash_delta
        total_fees += fill.total_fees
        total_slippage += fill.slippage_cost

        trade_pnl = fill.net_cash_delta - pos.entry_cash_outflow
        trade_return_pct = trade_pnl / pos.entry_cash_outflow if pos.entry_cash_outflow > 0 else 0.0
        realized_pnl += trade_pnl

        trade_rows.append(
            {
                "symbol": pos.symbol,
                "signal_date": pos.signal_date.strftime("%Y-%m-%d"),
                "entry_date": pos.entry_date.strftime("%Y-%m-%d"),
                "exit_signal_date": (
                    exit_signal_date.strftime("%Y-%m-%d") if exit_signal_date is not None else ""
                ),
                "exit_date": exit_date.strftime("%Y-%m-%d"),
                "holding_days": int((exit_date - pos.entry_date).days),
                "shares": pos.shares,
                "raw_entry_price": round(pos.raw_entry_price, 4),
                "entry_fill_price": round(pos.entry_fill_price, 4),
                "stop_price": round(pos.stop_price, 4),
                "raw_exit_price": round(raw_exit_price, 4),
                "exit_fill_price": round(fill.fill_price, 4),
                "entry_fees": round(pos.entry_fees, 4),
                "exit_fees": round(fill.total_fees, 4),
                "total_fees": round(pos.entry_fees + fill.total_fees, 4),
                "total_slippage": round(pos.entry_slippage + fill.slippage_cost, 4),
                "net_pnl": round(trade_pnl, 4),
                "return_pct": round(trade_return_pct * 100.0, 4),
                "exit_reason": exit_reason,
                "entry_score": round(pos.entry_score, 4),
                "entry_reason": pos.entry_reason,
            }
        )

    for dt in all_dates:
        entered_today: set[str] = set()

        # ------------------------------------------------------------------
        # STEP 1: Execute pending SELL orders from previous close at Open
        # ------------------------------------------------------------------
        for sym in list(pending_orders.keys()):
            order = pending_orders[sym]
            if order.side != "SELL":
                continue
            df = ohlcv_by_symbol[sym]
            if dt not in df.index:
                continue
            del pending_orders[sym]
            if sym not in positions:
                continue

            pos = positions.pop(sym)
            bar_open = float(df.at[dt, "Open"])
            exit_reason = "STOP_LOSS_GAP_OPEN" if bar_open <= pos.stop_price else "SIGNAL_SELL"
            _close_position(pos, dt, bar_open, exit_reason, exit_signal_date=order.signal_date)

        # ------------------------------------------------------------------
        # STEP 2: Check overnight gap-down stop-losses at Open
        # ------------------------------------------------------------------
        for sym in list(positions.keys()):
            df = ohlcv_by_symbol[sym]
            if dt not in df.index:
                continue
            pos = positions[sym]
            bar_open = float(df.at[dt, "Open"])
            if bar_open <= pos.stop_price:
                del positions[sym]
                _close_position(pos, dt, bar_open, "STOP_LOSS_GAP_OPEN")

        # ------------------------------------------------------------------
        # STEP 3: Execute pending BUY orders from previous close at Open
        #         (sorted by descending composite score for deterministic priority)
        # ------------------------------------------------------------------
        buy_candidates = [
            order
            for sym, order in pending_orders.items()
            if order.side == "BUY" and dt in ohlcv_by_symbol[sym].index
        ]
        buy_candidates.sort(key=lambda o: (-o.composite_score, o.symbol))

        for order in buy_candidates:
            sym = order.symbol
            del pending_orders[sym]
            if sym in positions:
                continue

            df = ohlcv_by_symbol[sym]
            bar_open = float(df.at[dt, "Open"])

            # Current portfolio equity at open-time using known open prices
            open_equity = cash
            for held_sym, held_pos in positions.items():
                held_df = ohlcv_by_symbol[held_sym]
                mark = float(held_df.at[dt, "Open"]) if dt in held_df.index else held_pos.last_close
                open_equity += held_pos.shares * mark

            sizing = size_long_position(
                equity=open_equity,
                available_cash=cash,
                entry_open_price=bar_open,
                atr_value=order.atr_at_signal,
                risk_config=config.risk,
                cost_config=config.costs,
                drawdown_halted=drawdown_halted,
            )
            if not sizing.approved or sizing.shares <= 0:
                continue

            # Ensure exact fee-inclusive cash sufficiency after rounding/DP
            shares = sizing.shares
            fill = calculate_fill(bar_open, shares, "BUY", config.costs)
            while shares > 0 and (-fill.net_cash_delta) > cash:
                shares -= 1
                if shares > 0:
                    fill = calculate_fill(bar_open, shares, "BUY", config.costs)
            if shares <= 0:
                continue

            cash += fill.net_cash_delta  # negative outflow
            total_fees += fill.total_fees
            total_slippage += fill.slippage_cost

            positions[sym] = OpenPosition(
                symbol=sym,
                shares=shares,
                entry_date=dt,
                raw_entry_price=bar_open,
                entry_fill_price=fill.fill_price,
                stop_price=sizing.stop_price,
                entry_fees=fill.total_fees,
                entry_slippage=fill.slippage_cost,
                entry_cash_outflow=-fill.net_cash_delta,
                entry_score=order.composite_score,
                entry_reason=order.reason,
                signal_date=order.signal_date,
                last_close=bar_open,
            )
            entered_today.add(sym)

        # ------------------------------------------------------------------
        # STEP 4: Check intraday stop-loss breaches (using Low of day t)
        # ------------------------------------------------------------------
        for sym in list(positions.keys()):
            df = ohlcv_by_symbol[sym]
            if dt not in df.index:
                continue
            pos = positions[sym]
            bar_low = float(df.at[dt, "Low"])

            if sym in entered_today:
                # We already filled at Open, so only intraday Low below stop matters
                if bar_low <= pos.stop_price:
                    del positions[sym]
                    _close_position(pos, dt, pos.stop_price, "STOP_LOSS_INTRADAY")
            else:
                bar_open = float(df.at[dt, "Open"])
                stop_check = check_stop_loss_gap_aware(pos.stop_price, bar_open, bar_low)
                if stop_check.triggered and stop_check.exit_price is not None:
                    del positions[sym]
                    _close_position(pos, dt, stop_check.exit_price, stop_check.reason)

        # ------------------------------------------------------------------
        # STEP 5: Mark-to-market at CLOSE of day t & check drawdown breaker
        # ------------------------------------------------------------------
        positions_value = 0.0
        for sym, pos in positions.items():
            df = ohlcv_by_symbol[sym]
            if dt in df.index:
                pos.last_close = float(df.at[dt, "Close"])
            positions_value += pos.shares * pos.last_close

        equity = cash + positions_value
        if equity > peak_equity:
            peak_equity = equity
        drawdown = (peak_equity - equity) / peak_equity if peak_equity > 0 else 0.0

        if not drawdown_halted and is_drawdown_breached(equity, peak_equity, config.risk):
            drawdown_halted = True
            drawdown_halt_date = dt.strftime("%Y-%m-%d")

        equity_rows.append(
            {
                "date": dt,
                "cash": cash,
                "positions_value": positions_value,
                "equity": equity,
                "peak_equity": peak_equity,
                "drawdown": drawdown,
                "num_positions": len(positions),
                "drawdown_halted": drawdown_halted,
            }
        )

        # Read-only portfolio snapshot for historical replay (no effect on simulation)
        unrealized_total = 0.0
        open_pos_list: List[dict] = []
        for sym in sorted(positions.keys()):
            pos = positions[sym]
            market_val = pos.shares * pos.last_close
            pos_unrealized = market_val - pos.entry_cash_outflow
            unrealized_total += pos_unrealized
            open_pos_list.append(
                {
                    "symbol": pos.symbol,
                    "shares": pos.shares,
                    "signal_date": pos.signal_date.strftime("%Y-%m-%d"),
                    "entry_date": pos.entry_date.strftime("%Y-%m-%d"),
                    "raw_entry_price": round(pos.raw_entry_price, 4),
                    "entry_fill_price": round(pos.entry_fill_price, 4),
                    "stop_price": round(pos.stop_price, 4),
                    "last_close": round(pos.last_close, 4),
                    "market_value": round(market_val, 2),
                    "cost_basis": round(pos.entry_cash_outflow, 2),
                    "unrealized_pnl": round(pos_unrealized, 2),
                    "unrealized_pct": round(
                        (pos_unrealized / pos.entry_cash_outflow * 100.0)
                        if pos.entry_cash_outflow > 0
                        else 0.0,
                        2,
                    ),
                    "entry_score": round(pos.entry_score, 4),
                }
            )
        daily_snapshots.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "cash": round(cash, 2),
                "invested": round(positions_value, 2),
                "equity": round(equity, 2),
                "peak_equity": round(peak_equity, 2),
                "drawdown_pct": round(drawdown * 100.0, 2),
                "realized_pnl": round(realized_pnl, 2),
                "unrealized_pnl": round(unrealized_total, 2),
                "drawdown_halted": drawdown_halted,
                "open_positions": open_pos_list,
            }
        )

        # ------------------------------------------------------------------
        # STEP 6: Generate signals at CLOSE of day t for next session OPEN
        # ------------------------------------------------------------------
        for sym in symbols:
            dec_df = decisions_by_symbol[sym]
            if dt not in dec_df.index:
                continue

            row = dec_df.loc[dt]
            decision = str(row["decision"])
            composite = float(row["composite_score"]) if pd.notna(row["composite_score"]) else float("nan")
            atr_val = float(row["atr"]) if pd.notna(row["atr"]) else float("nan")
            reason = str(row["reason"])

            execution_note = "NONE"
            if decision == "BUY":
                if sym in positions:
                    execution_note = "SKIPPED_ALREADY_HELD"
                elif drawdown_halted:
                    execution_note = "BLOCKED_DRAWDOWN_HALT"
                else:
                    pending_orders[sym] = PendingOrder(
                        symbol=sym,
                        side="BUY",
                        signal_date=dt,
                        composite_score=composite,
                        atr_at_signal=atr_val,
                        reason=reason,
                    )
                    execution_note = "QUEUED_BUY_NEXT_OPEN"
            elif decision == "SELL":
                if sym in positions:
                    pending_orders[sym] = PendingOrder(
                        symbol=sym,
                        side="SELL",
                        signal_date=dt,
                        composite_score=composite,
                        atr_at_signal=atr_val,
                        reason=reason,
                    )
                    execution_note = "QUEUED_SELL_NEXT_OPEN"
                else:
                    execution_note = "NO_POSITION_TO_SELL"
            else:
                # Cancel stale pending BUY if signal turned neutral
                if sym in pending_orders and pending_orders[sym].side == "BUY":
                    del pending_orders[sym]

            rec = {
                "date": dt.strftime("%Y-%m-%d"),
                "symbol": sym,
                "decision": decision,
                "composite_score": composite,
                "reason": reason,
                "execution_note": execution_note,
            }
            for fname in FACTOR_NAMES:
                rec[fname] = float(row[fname]) if pd.notna(row[fname]) else float("nan")
                rec[f"contrib_{fname}"] = (
                    float(row[f"contrib_{fname}"]) if pd.notna(row[f"contrib_{fname}"]) else float("nan")
                )
            decision_rows.append(rec)

    equity_df = pd.DataFrame(equity_rows).set_index("date")
    trades_df = pd.DataFrame(trade_rows)
    decisions_df = pd.DataFrame(decision_rows)

    final_equity = float(equity_df["equity"].iloc[-1])
    unrealized_pnl = sum(
        pos.shares * pos.last_close - pos.entry_cash_outflow for pos in positions.values()
    )

    return BacktestResult(
        name=name,
        start_date=all_dates[0].strftime("%Y-%m-%d"),
        end_date=all_dates[-1].strftime("%Y-%m-%d"),
        initial_capital=float(config.risk.initial_capital),
        final_equity=final_equity,
        cash=cash,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        total_fees=total_fees,
        total_slippage=total_slippage,
        drawdown_halt_triggered=drawdown_halted,
        drawdown_halt_date=drawdown_halt_date,
        equity_curve=equity_df,
        trades=trades_df,
        decisions=decisions_df,
        open_positions=list(positions.values()),
        daily_snapshots=daily_snapshots,
    )
