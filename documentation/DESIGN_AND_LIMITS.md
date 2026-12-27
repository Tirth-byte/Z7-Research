# Z-7 Research — Design, Results, and Limits (One-Page Summary)

*Product name: **Z-7 Research** (five-factor methodology). Historical simulation only — ₹0 data cost, no paid APIs or API keys.*

## 1. Market, Official Data & Split
- **Market:** NSE India equities (delivery, long-only), ₹1,00,000 initial capital.
- **Universe:** `RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK` (`EQ` series).
- **Primary Data Source:** Official NSE India `eq_security` historical CSV downloads (`https://www.nseindia.com/report-detail/eq_security`, downloaded `2026-12-27`, ₹0 cost). **1,235 daily bars/symbol** (`2022-01-03` to `2026-12-24`). Verified 1:1 bonus adjustments applied before ex-date (`RELIANCE` `2024-10-28`, `HDFCBANK` `2025-08-26`); 0 remaining gaps `≥20%`. Cash dividends are not reinvested.
- **Chronological Split:** Warm-up `2022-01-03` to `2022-08-31` · Development `2022-09-01` to `2025-06-30` · Untouched Final Test `2025-07-01` to `2026-12-24` (zero parameter tuning).

## 2. Five Normalized Factors (`[-1, +1]`, Strictly Causal)
1. **Trend Alignment (0.30):** `tanh((0.4·(EMA20−EMA50)/EMA50 + 0.4·(EMA50−EMA100)/EMA100 + 0.2·(Close−EMA20)/EMA20) / 0.04)`
2. **Price Momentum (0.25):** `tanh(((0.4·ROC10 + 0.6·ROC20) / (max(ATR14/Close, 1e-4)·√15)) / 1.5)`
3. **Volatility Regime (0.15):** `1 − 2 · rolling_pct_rank(σ20, 120)` (calm positive, stressed negative)
4. **Volume Pressure (0.15):** 10-day Chaikin Money Flow = `sum(CLV · Volume, 10) / sum(Volume, 10)`
5. **Custom — Candle-Rejection Imbalance (0.15):** `EMA5((lower_wick − upper_wick) / (High − Low))` (dip-buying vs overhead supply rejection)

**Decision Rule:** `BUY` if composite score `≥ +0.25`, `SELL` if `≤ −0.15`, else `STAY OUT`. Signals generated at close `t` execute at open `t+1`.

## 3. Risk Management & Transaction Costs
- **Sizing:** `min(risk shares, exposure shares, cash shares)` — `1.0%` risk/trade, `25%` max exposure/position.
- **Stop-Loss:** `entry − max(2.0 · ATR14, 0.03 · entry)` with realistic gap-down fill at `Open`.
- **Circuit Breaker:** `12%` peak-to-trough drawdown halts new BUY entries.
- **Target & Costs:** `2.0%/mo` benchmark target. Delivery costs: `0%` brokerage, `0.10%` STT buy+sell, `0.00297%` NSE txn, `0.0001%` SEBI, `0.015%` buy stamp duty, `18%` GST, `₹15.93` sell DP charge, `0.05%` slippage/side.

## 4. Official NSE Backtest Results (No Final-Test Tuning)
| Metric | Dev (5-Factor) | Dev (Buy & Hold) | Final Test (5-Factor) | Final Test (Buy & Hold) |
|---|---:|---:|---:|---:|
| Final Equity (₹) | 89,984.54 | 127,100.59 | 92,397.54 | 84,786.25 |
| Net Profit (₹) | −10,015.46 | +27,100.59 | −7,602.46 | −15,213.75 |
| Total Return | −10.02% | +27.10% | −7.60% | −15.21% |
| Max Drawdown | 12.32% | 14.90% | 7.62% | 26.11% |
| Sharpe (Rf=6%) | −1.87 | 0.27 | −1.76 | −1.13 |
| Closed Trades / Win Rate | 18 / 16.67% | 5 (buy once) | 15 / 13.33% | 5 (buy once) |
| Stop-Loss Exits (Gap) | 12 (0 gap) | N/A | 12 (3 gap) | N/A |
| Monthly Target Hits (2%/mo) | 1 / 34 (2.9%) | 10 / 34 | 1 / 18 (5.6%) | 6 / 18 |
| Drawdown Halt | Yes (2023-10-25) | None | No | None |

**Leave-One-Out Ablation (Dev Split):** Full `−10.02%` (DD `12.32%`) · Without `trend` `−4.06%` (`+5.96%`) · Without `volume` `−7.49%` (`+2.53%`) · Without `momentum` `−10.56%` (`−0.54%`) · Without `rejection` `−10.70%` (`−0.68%`, DD `13.91%`) · Without `volatility` `−11.56%` (`−1.54%`).

## 5. Limitations & Deliberate Omissions
- No drawdown recovery rule (halted in cash after `2023-10-25` in Dev, missing the subsequent rally).
- Static 5-stock universe (survivorship bias), no sector cap (`HDFCBANK` + `ICICIBANK`), no trailing stops, long-only daily bars, no cash-dividend reinvestment.
- Omitted ML models, live trading, broker APIs, auth, and paid data feeds to keep the engine deterministic and auditable.
- Public redistribution of raw NSE CSVs requires NSE authorization; `data_raw_nse/` is gitignored and `import_nse_data.py` enables reproducible local import.
