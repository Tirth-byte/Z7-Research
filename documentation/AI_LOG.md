# Honest AI Development Log — Z-7 Research

This log documents how AI assistance (**ChatGPT** and **Antigravity**) was used during Phase 1 (five-factor trading engine) and Phase 2 (research terminal UI), what failed or got wrong, and what was changed or rejected.

## Phase 1 — Core Five-Factor Trading Engine

### What AI Was Used For
- Designing the modular Python package layout (`config`, `data_loader`, `factors`, `decision_engine`, `risk_manager`, `costs`, `backtester`, `analytics`).
- Implementing the five mathematically defined, normalized `[-1, +1]` factors, including the custom **Candle-Rejection Imbalance** wick factor.
- Writing the chronological close-signal → next-open execution loop with itemized NSE delivery costs, slippage, and gap-down stop-loss handling.
- Writing the 14 automated `pytest` tests verifying causality, exact formulas, risk limits, and portfolio accounting.
- Drafting documentation (`README.md`, `DESIGN_AND_LIMITS.md`, and this log).

### What Failed or Went Wrong (and How It Was Fixed)
1. **Dependency installation stalled on `yfinance`:**
   - Initial setup attempted `pip install numpy pandas yfinance pytest` into a Python 3.12 virtual environment. The first install failed with version resolution errors; a second standalone `pip install yfinance` hung without completing.
   - **Fix:** Replaced `yfinance` with a small, zero-extra-dependency client inside `trading_engine/data_loader.py` that calls Yahoo Finance's public `v8/finance/chart` JSON endpoint via Python's standard library (`urllib.request`, `json`) and applies the `adjclose / close` adjustment factor consistently to `Open`, `High`, `Low`, and `Close`. Removed `yfinance` from `requirements.txt`.
2. **Problem statement PDF location:**
   - The workspace `/Users/macbookair/Z-5` started empty; the PDF (`Dumroo-Hackathon-1-Trading-Decision-System.pdf`) was located on `~/Desktop/` and read directly before designing the engine.
3. **Strategy performance reality check (no curve-fitting):**
   - On the real NSE dataset (`2022-01-03` to `2026-12-24`), the initial fixed 5-factor parameters underperformed Equal-Weight Buy & Hold on the Development split (`-10.82%` vs `+33.93%`) and triggered the `12%` drawdown circuit breaker on `2023-10-03`.
   - **Decision:** Rather than tuning thresholds or weights against the final test split to manufacture prettier numbers, all parameters were left untouched and reported honestly. The ablation test revealed why: on this 5-stock large-cap universe, lagging trend/volume entries combined with a tight `2*ATR` / `3%` stop caused frequent stop-outs (`12/18` trades in Dev, `12/16` in Final Test). On the untouched Final Test split (`2025-07-01` to `2026-12-24`), the same risk controls protected capital better than Buy & Hold (`-8.35%` and `9.12%` max DD vs `-13.62%` and `25.91%` max DD).

## Phase 2 — Z-7 Research Trading Terminal (formerly Z-5)

### What AI Was Used For
- Extending `trading_engine/backtester.py` with a strictly read-only `daily_snapshots` list so historical replay exposes exact cash, invested capital, open positions, stop-loss levels, realized P&L, and unrealized P&L for every session without altering any simulation logic.
- Writing `trading_engine/report_data.py` and stdlib `server.py` to serve authoritative Python-computed JSON bundles and local static assets with zero additional Python dependencies.
- Vendoring TradingView Lightweight Charts v4.2.1 into `web/vendor/` so candlestick, volume, EMA, equity, drawdown, and monthly return charts work offline.
- Designing and implementing the flat, light-surface institutional UI across all five workspaces (`Terminal`, `Backtest`, `Trade Ledger`, `Risk`, `Methodology`).

### Bugs Caught & Verification Limits in Phase 2
1. **Composite score tick-label misalignment:**
   - During code review, `.score-ticks` used `justify-content: space-between`, placing `-0.15` at `25%` and `+0.25` at `75%` instead of directly beneath the mathematical threshold markers at `42.5%` and `62.5%`.
   - **Fix:** Switched `.score-ticks` to absolute positioning matching the exact `((score + 1) / 2) * 100%` scale.
2. **Numeric parity verified against Phase 1 reports:**
   - Verified `TerminalDataStore` against `reports/summary.json`; every numerical metric across both `dev` and `test` splits matched identically (only the descriptive `name` string differed: `'5-Factor (Development Split)'` vs `'5-Factor (Dev)'`).
3. **Browser screenshot audit limitation:**
   - Attempted automated browser inspection of `http://127.0.0.1:8765`, but Google Chrome remote debugging was not active (`DevToolsActivePort` missing). Functional verification was completed via `pytest` (14/14 passing), `node --check web/app.js`, and live `curl` checks against every API endpoint and static asset. Manual visual inspection in Chrome at `1440×900`, `1920×1080`, and `1280×720` is recommended once opened locally.

## AI Tools Used
- **Antigravity:** Codebase generation, Python backtester & reporting layer, automated pytest suite, custom HTML/CSS/JS terminal frontend, light/dark theme tokens, and compliance/attribution documentation.
- **ChatGPT:** Prompt structuring, product requirements framing, and iterative planning/review support.

## Final Branding & Compliance Audit
- Renamed product branding from **Z-5** to **Z-7 Research** while keeping the five-factor methodology, parameters, and historical results completely unchanged.
- Added `web/vendor/NOTICE` (TradingView Lightweight Charts™ Apache 2.0 attribution) and a Sources & Credits section in Methodology with link to `https://www.tradingview.com/`.
- Explicitly disclosed that Yahoo Finance's `v8/finance/chart` endpoint is undocumented, not officially supported, carries no SLA, and restricts automated scraping and public redistribution — cached CSVs must not be publicly redistributed without authorization.

## Official NSE Data Migration (₹0 Cost)
- Attempted `curl` against `https://data.nseindia.com/raw-data`, `https://www.nseindia.com/report-detail/eq_security`, and `https://www.nseindia.com/all-reports`; all returned `HTTP/2 INTERNAL_ERROR`. Stopped without bypassing bot protections or scraping.
- Built `import_nse_data.py` and imported the 5 manually downloaded official NSE `eq_security` CSV files (`2022-01-03` to `2026-12-24`, **1,235 bars/symbol**, downloaded `2026-12-27`).
- Automated gap detection caught both real-world 1:1 bonus issues (`RELIANCE` `2024-10-28`: `-49.66%`; `HDFCBANK` `2025-08-26`: `-50.13%`). Applied documented pre-ex-date adjustments (OHLC ÷ 2, Volume × 2), reducing remaining gaps `≥20%` to `0`.
- Regenerated all backtest reports without changing any strategy parameter. On official NSE data:
  - Dev (`2022-09-01` to `2025-06-30`): `−10.02%` (DD `12.32%`, halt `2023-10-25`) vs Buy & Hold `+27.10%` (prior Yahoo dividend-adjusted reference: `−10.82%` vs `+33.93%`).
  - Final Test (`2025-07-01` to `2026-12-24`, untouched): `−7.60%` (DD `7.62%`) vs Buy & Hold `−15.21%` (DD `26.11%`) (prior Yahoo reference: `−8.35%` vs `−13.62%`).
  - Ablation (Dev): removing `rejection` hurt return (`−0.68%`) and increased max DD (`12.32%` → `13.91%`).
- Added one-page PDF summary (`Z7_Research_One_Page_Design_and_AI_Log.pdf`).

## Demonstration Video Iteration (HeyClicky vs Earlier Automated Recordings)
- **Rejected earlier automated recordings:** Two programmatic Playwright/FFmpeg recordings were generated first: (1) an initial macOS `say` (`Daniel`) system-voice walkthrough (`2m 40s`), rejected for robotic voice quality and rushed pacing; and (2) a slower `edge-tts` (`en-US-AndrewNeural`) neural-voice walkthrough (`5m 49s`) with progressive SVG annotations, also rejected in favor of a cleaner presenter-led flow.
- **Final demo presentation (HeyClicky):** HeyClicky was used to produce the successful final demonstration presentation for Z-7 Research.

## What Was Rejected or Intentionally Left Out
- **No parameter optimization on the final test split:** Preserved strict out-of-sample integrity.
- **No synthetic/fabricated data:** Cached real NSE daily bars with provenance metadata in `data/metadata.json`.
- **No frontend calculation of authoritative financial metrics:** All scores, P&L, drawdowns, Sharpe ratios, and ablation rows come strictly from the Python engine.
- **No auth, live brokerage, AI chatbot, or decorative SaaS chrome:** Kept strictly focused on an explainable research workstation.
