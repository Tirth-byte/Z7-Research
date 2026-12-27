# Z-7 Research — Short Demonstration Script (~2–3 Minutes)

Designed for the Dumroo Hackathon 2026 live evaluation walkthrough. (*Z-7 Research* is the product name; the methodology uses five normalized factors.)

## 0:00 – 0:25 | Opening & Architecture
- Launch with `python server.py` and open the **Terminal** workspace.
- State scope clearly: historical simulation only on 5 liquid NSE equities (`RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`), ₹1,00,000 capital, daily OHLCV (`2022-01-03` to `2026-12-24`).
- Point out the top bar: `Dev` vs `Final Test` split switcher, Light/Dark/System theme toggle, and `Historical Simulation` status.

## 0:25 – 1:10 | Terminal Workstation & Replay Isolation
- Switch instruments in Market Watch (`RELIANCE` → `TCS` → `HDFCBANK`) to show synchronized candlestick chart, EMA 20/50/100 overlays, OHLCV header, and Five-Factor Decision Engine.
- Hover a marked bar (`B`, `S`, `ST`, `G`) to show the compact execution detail bar distinguishing **signal date (close)** from **execution fill date (next session open)**.
- Scrub the **Historical Replay** slider backward (e.g., to `2023-10-25` in Dev): confirm future bars disappear, the header distinguishes `Hover:` from `Replay:`, and the bottom portfolio strip updates cash, invested capital, open positions, realized/unrealized P&L, and the `12%` drawdown breaker status.

## 1:10 – 1:55 | Backtest & Honest Evaluation
- Open **Backtest** (`Dev` split): show `-10.02%` return, `-12.32%` max drawdown, drawdown breaker triggered `2023-10-25`, vs Equal-Weight Buy & Hold `+27.10%` (price return, official NSE `eq_security` data with 1:1 bonus adjustments).
- Show the **Leave-One-Out Factor Ablation** table (explicitly Development Split Only): dropping `trend` improved dev return (`-4.06%`), while dropping `volatility` (`-1.54%`), `momentum` (`-0.54%`), or the custom `Candle-Rejection Imbalance` factor (`-0.68%`, max DD worsened `12.32%` → `13.91%`) hurt performance.
- Switch top bar to **Final Test** (`2025-07-01` to `2026-12-24`, untouched): show `-7.60%` return and `7.62%` max DD vs Buy & Hold `-15.21%` and `26.11%` max DD — risk controls outperformed by `+7.61%` with >3x lower drawdown during the down market.

## 1:55 – 2:30 | Trade Ledger, Risk & Methodology
- Open **Trade Ledger**: filter by `Stop-Loss (Gap Open)`, select a trade, inspect the entry factor breakdown, click **Open in Terminal** to jump straight to its historical session, and export CSV.
- Open **Risk**: highlight separation between configured rules (`config.py`) and observed outcomes, plus overnight gap risk.
- Open **Methodology**: show exact formulas for all 5 factors (including the custom Candle-Rejection Imbalance wick factor), look-ahead bias prevention, and honest limitations.
