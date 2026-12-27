# Z-7 Research

An explainable, zero-look-ahead, **five-factor** NSE equity trading engine and desktop research terminal built for the Dumroo Hackathon 2026 (Problem 1 · Finance).

> *Z-7 Research* is the product name; the underlying methodology combines **five** normalized mathematical factors. This repository provides historical research and simulation only—no live trading, broker integration, real-money execution, paid APIs, or external AI inference services.

---

## 1. Introduction

Quantitative trading systems frequently fail live review for two reasons: opaque decision logic and unrealistic backtests that overlook execution timing, transaction costs, and overnight gaps. **Z-7 Research** addresses both constraints in a compact, auditable codebase:

- **Deterministic decision engine:** Every `BUY`, `SELL`, or `STAY OUT` signal decomposes linearly into five bounded factors in $[-1, +1]$, accompanied by individual weighted contributions and a human-readable explanation.
- **Strict causal simulation:** Signals are computed at market close $t$ using data up to and including day $t$, and executed at the open of session $t+1$ with itemized NSE equity delivery fees, unfavorable slippage, and gap-down stop-loss handling.
- **Zero-cost, reproducible stack:** Python standard library HTTP server, NumPy, Pandas, pytest, and locally vendored TradingView Lightweight Charts (offline-capable, both Light and Dark appearances).

---

## 2. Actual Product Screenshots

All screenshots below are captured directly from the running Z-7 Research terminal on official NSE daily OHLCV data.

### Terminal — Light Mode (Development Split)
![Z-7 Research Terminal in Light Mode](assets/screenshots/terminal-light.png)

### Terminal — Dark Mode (Final Test Holdout, 3M Zoom & Open Positions)
![Z-7 Research Terminal in Dark Mode](assets/screenshots/terminal-dark.png)

### Backtest Workspace — Dark Mode (Final Test Holdout)
![Z-7 Research Backtest Workspace in Dark Mode](assets/screenshots/backtest-dark.png)

### Trade Ledger & Entry Factor Inspection — Light Mode
![Z-7 Research Trade Ledger in Light Mode](assets/screenshots/trade-ledger-light.png)

---

## 3. Research Objective

The objective of Z-7 Research is to test whether a transparent, equal-discipline combination of five distinct price-action and market-regime signals—**trend alignment**, **volatility-adjusted momentum**, **volatility regime**, **volume pressure**, and a custom **candle-rejection imbalance** factor—can generate disciplined, risk-controlled long-only equity decisions on liquid Indian large-cap equities (`RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`) with ₹1,00,000 simulated capital.

---

## 4. System Architecture

```mermaid
flowchart TD
    A["Official NSE Daily OHLCV CSVs<br/>(eq_security, EQ series, 2022–2026)"] --> B["Data Validation & Corporate-Action Adjustment<br/>(import_nse_data.py, 1:1 bonus adjustments)"]
    B --> C["Five Causal Factor Calculations<br/>(trading_engine/factors.py, data <= close t)"]
    C --> D["Normalization & Weighted Scoring<br/>(bounded in [-1, +1], weights sum to 1.00)"]
    D --> E["Explainable Trading Decision<br/>(BUY / SELL / STAY OUT + audit reason)"]
    E --> F["Risk Management<br/>(1% risk sizing, 25% cap, 12% DD breaker)"]
    F --> G["Simulated Execution at Next Open (t+1)<br/>(gap-aware stops, NSE fees, 5 bps slippage)"]
    G --> H["Backtesting & Analytics<br/>(equity, drawdown, benchmark, ablation)"]
    H --> I["Research Terminal<br/>(server.py + web/ Light & Dark UI)"]
```

### Close-to-Next-Open Execution & Look-Ahead Prevention

| Stage | Timing | Rule |
|---|---|---|
| **Factor evaluation** | Market close of session $t$ | Strictly uses OHLCV bars $\le t$; mutated future bars leave all earlier outputs invariant (verified in `tests/test_factors.py`). |
| **Order queuing** | Market close of session $t$ | Queues `BUY` or `SELL` orders only if all active factors are finite (non-NaN warm-up gate) and risk constraints permit. |
| **Execution fill** | Market open of session $t+1$ | Executes at $O_{t+1}$ adjusted unfavorably for $5\text{ bps}$ slippage per side plus itemized NSE delivery fees. |
| **Overnight gap stop** | Market open of session $t+1$ | If $O_{t+1} \le P_{\text{stop}}$, exits immediately at $O_{t+1}$ (not the theoretical stop price). |
| **Intraday stop** | Intraday range of session $t+1$ | If $O_{t+1} > P_{\text{stop}}$ and $L_{t+1} \le P_{\text{stop}}$, exits at $P_{\text{stop}}$ (less slippage and fees). |

---

## 5. Mathematical Framework

At the close of trading day $t$, let $O_t, H_t, L_t, C_t, V_t$ denote the split/bonus-adjusted open, high, low, close, and traded volume, and let $\mathrm{EMA}_n(X)_t$ denote the exponential moving average with smoothing span $n$ (`adjust=False`, `min_periods=n`). Let $\mathrm{ATR}_{14,t}$ denote Wilder's 14-day Average True Range:

```math
\mathrm{TR}_t = \max\left(H_t - L_t,\; \left|H_t - C_{t-1}\right|,\; \left|L_t - C_{t-1}\right|\right), \qquad \mathrm{ATR}_{14,t} = \mathrm{EMA}_{\alpha=1/14}(\mathrm{TR})_t
```

All five factors are mapped onto the normalized interval $[-1, +1]$, where positive values indicate favorable conditions for a long equity position and negative values indicate adverse conditions.

### Configured Factor Weight Distribution

![Configured Five-Factor Weight Distribution](assets/charts/factor-weights.png)

---

## 6. Five-Factor Analysis

### 6.1 Trend Alignment ($w_{\text{trend}} = 0.30$)

Measures multi-horizon directional structure across approximately 1, 2.5, and 5 trading months.

```math
\begin{aligned}
r_{\text{fast},t} &= \frac{\mathrm{EMA}_{20}(C)_t - \mathrm{EMA}_{50}(C)_t}{\mathrm{EMA}_{50}(C)_t}, \\[4pt]
r_{\text{slow},t} &= \frac{\mathrm{EMA}_{50}(C)_t - \mathrm{EMA}_{100}(C)_t}{\mathrm{EMA}_{100}(C)_t}, \\[4pt]
r_{\text{price},t} &= \frac{C_t - \mathrm{EMA}_{20}(C)_t}{\mathrm{EMA}_{20}(C)_t}, \\[4pt]
f_{\text{trend},t} &= \tanh\left(\frac{0.4\,r_{\text{fast},t} + 0.4\,r_{\text{slow},t} + 0.2\,r_{\text{price},t}}{0.04}\right) \in (-1, 1)
\end{aligned}
```

- **Rationale:** Aligning fast, medium, and slow moving averages favors established uptrends and penalizes bear phases.
- **Normalization:** Hyperbolic tangent scaled by $0.04$ (a blended $4\%$ spread yields $\tanh(1) \approx 0.76$).
- **Ablation finding:** Removing `trend` improved development-split return from $-10.02\%$ to $-4.06\%$ ($+5.96\text{ pp}$), indicating that lagging moving-average alignment entered large-cap swings late before pullbacks stopped out positions.

### 6.2 Price Momentum ($w_{\text{mom}} = 0.25$)

Measures blended short- and medium-term rate of change adjusted by recent volatility so high- and low-beta stocks compare on a common dimensionless scale.

```math
\begin{aligned}
\mathrm{ROC}_{n,t} &= \frac{C_t}{C_{t-n}} - 1, \\[4pt]
f_{\text{mom},t} &= \tanh\left(\frac{0.4\,\mathrm{ROC}_{10,t} + 0.6\,\mathrm{ROC}_{20,t}}{1.5 \cdot \max\left(\frac{\mathrm{ATR}_{14,t}}{C_t},\; 10^{-4}\right) \cdot \sqrt{15}}\right) \in (-1, 1)
\end{aligned}
```

- **Rationale:** Volatility-scaled momentum captures persistent directional thrust while discounting noisy spikes.
- **Normalization:** Noise-normalized ratio passed through $\tanh(\cdot / 1.5)$.
- **Ablation finding:** Removing `momentum` reduced development return by $-0.54\text{ pp}$ (to $-10.56\%$) and lowered Sharpe from $-1.87$ to $-2.60$.

### 6.3 Volatility Regime ($w_{\text{vol}} = 0.15$)

Classifies current realized volatility relative to its trailing 6-month (120-session) empirical distribution.

```math
\begin{aligned}
\ell_t &= \ln\left(\frac{C_t}{C_{t-1}}\right), \\[4pt]
\sigma_{20,t} &= \sqrt{252} \cdot \mathrm{std}_{20}(\ell)_t, \\[4pt]
\mathrm{rank}_{120,t} &= \frac{1}{120}\sum_{i=0}^{119} \mathbf{1}\left\{\sigma_{20,t-i} \le \sigma_{20,t}\right\} \in [0, 1], \\[4pt]
f_{\text{vol},t} &= 1 - 2 \cdot \mathrm{rank}_{120,t} \in [-1, 1]
\end{aligned}
```

- **Rationale:** Long-only equities generally experience steadier drift in calm regimes and sharper drawdowns during expanding volatility spikes.
- **Normalization:** Linear inversion of the trailing percentile rank maps the lowest volatility to $+1$, median to $0$, and highest spike to $-1$.
- **Ablation finding:** Removing `volatility` produced the largest degradation in development return ($-1.54\text{ pp}$, down to $-11.56\%$) and increased max drawdown from $-12.32\%$ to $-13.02\%$.

### 6.4 Volume Pressure ($w_{\text{volp}} = 0.15$)

Computes the 10-day Chaikin Money Flow (CMF), weighting daily trading volume by where price closes within its intraday range.

```math
\begin{aligned}
\mathrm{CLV}_t &=
\begin{cases}
\dfrac{(C_t - L_t) - (H_t - C_t)}{H_t - L_t}, & \text{if } H_t - L_t > 10^{-8} \\[8pt]
0, & \text{otherwise}
\end{cases} \\[8pt]
f_{\text{volp},t} &= \frac{\sum_{i=0}^{9} \mathrm{CLV}_{t-i} \cdot V_{t-i}}{\sum_{i=0}^{9} V_{t-i}} \in [-1, 1]
\end{aligned}
```

- **Rationale:** High volume closing near session highs suggests accumulation; high volume closing near lows suggests distribution.
- **Normalization:** Naturally bounded in $[-1, +1]$ whenever cumulative volume is positive.
- **Ablation finding:** Removing `volume` improved development return from $-10.02\%$ to $-7.49\%$ ($+2.53\text{ pp}$), though max drawdown rose slightly from $-12.32\%$ to $-12.98\%$.

### 6.5 Summary Table

| Factor | Weight | Window / Params | Normalization | Dev Ablation Δ Return |
|---|---:|---|---|---:|
| Trend Alignment | $0.30$ | $\mathrm{EMA}_{20,50,100}$, scale $0.04$ | $\tanh$ | $+5.96\text{ pp}$ when removed |
| Price Momentum | $0.25$ | $\mathrm{ROC}_{10,20}$, $\mathrm{ATR}_{14}$, scale $1.5$ | $\tanh$ | $-0.54\text{ pp}$ when removed |
| Volatility Regime | $0.15$ | $\sigma_{20}$, lookback $120$ | Linear percentile inversion | $-1.54\text{ pp}$ when removed |
| Volume Pressure | $0.15$ | 10-day CMF | Naturally bounded | $+2.53\text{ pp}$ when removed |
| Candle-Rejection Imbalance *(Custom)* | $0.15$ | $\mathrm{EMA}_5$ of wick imbalance | Naturally bounded | $-0.68\text{ pp}$ when removed |

---

## 7. Custom Candle-Rejection Imbalance Factor ($w_{\text{rej}} = 0.15$)

Standard OHLC indicators collapse each candlestick into its closing price or total range, discarding intrabar auction rejection. The custom **Candle-Rejection Imbalance** factor isolates the relative strength of lower wicks (demand absorption / dip buying) versus upper wicks (supply rejection / rally selling).

![Candle-Rejection Imbalance — Anatomy of a Daily Candlestick](assets/charts/candle-anatomy.svg)

```math
\begin{aligned}
w_{\text{lower},t} &= \min(O_t, C_t) - L_t, \\[4pt]
w_{\text{upper},t} &= H_t - \max(O_t, C_t), \\[4pt]
r_t &=
\begin{cases}
\dfrac{w_{\text{lower},t} - w_{\text{upper},t}}{H_t - L_t}, & \text{if } H_t - L_t > 10^{-8} \\[8pt]
0, & \text{otherwise}
\end{cases} \\[8pt]
f_{\text{rej},t} &= \mathrm{EMA}_5(r)_t \in [-1, 1]
\end{aligned}
```

- **Boundary behavior:** A pure hammer ($w_{\text{upper}} = 0,\; w_{\text{lower}} = H - L$) scores $+1.0$. A pure shooting star scores $-1.0$. Symmetric doji, marubozu, or zero-range candles score $0.0$.
- **Smoothing:** A 5-day EMA reduces single-session noise while retaining multi-day absorption or distribution signals.
- **Ablation finding:** On the official NSE development split, removing `rejection` reduced return by $-0.68\text{ pp}$ (from $-10.02\%$ to $-10.70\%$) and worsened maximum drawdown from $-12.32\%$ to $-13.91\%$. The effect is modest and defensive rather than a standalone trading edge.

---

## 8. Decision Engine

The composite score $S_t$ is the weighted linear combination of the five normalized factor scores:

```math
S_t = \sum_{k \in \mathcal{F}} w_k \, f_{k,t}, \qquad \sum_{k \in \mathcal{F}} w_k = 1.00, \qquad S_t \in [-1, +1]
```

where $\mathcal{F} = \{\text{trend}, \text{momentum}, \text{volatility}, \text{volume}, \text{rejection}\}$. Asymmetric hysteresis thresholds require stronger conviction to enter than to exit, limiting turnover near zero:

```math
D_t =
\begin{cases}
\mathrm{BUY}, & \text{if } S_t \ge +0.25 \\[4pt]
\mathrm{SELL}, & \text{if } S_t \le -0.15 \\[4pt]
\mathrm{STAY\ OUT}, & \text{if } -0.15 < S_t < +0.25
\end{cases}
```

If any active factor ($w_k > 0$) is `NaN` during indicator warm-up, the engine strictly emits `STAY OUT`. Every decision row records all five factor scores, their weighted contributions $w_k f_{k,t}$, the composite score, execution status, and a human-readable explanation listing the leading positive drivers and negative drags.

---

## 9. Risk Management and Position Sizing

All limits are fixed in `trading_engine/config.py` before final-test evaluation:

| Parameter | Configured Value | Mathematical / Operational Rule |
|---|---|---|
| Initial simulated capital | ₹1,00,000.00 | Long-only NSE equity delivery account |
| Risk per trade | $1.0\%$ of equity | $R_t = 0.01 \cdot E_t$ |
| Max exposure per position | $25.0\%$ of equity | Allows up to 4 concurrent names across 5 stocks |
| Initial stop-loss distance | $\max(2.0 \cdot \mathrm{ATR}_{14},\; 0.03 \cdot P)$ | $P_{\text{stop}} = \max(P_{\text{open}} - d_{\text{stop}},\; 0.01)$ |
| Portfolio drawdown breaker | $12.0\%$ peak-to-trough | Halts new `BUY` entries when $(E_{\text{peak}} - E_t)/E_{\text{peak}} \ge 0.12$ |
| Monthly profit target | $2.0\%$ / month | Benchmark target reported against every calendar month |

Integer share quantity satisfies all three constraints simultaneously:

```math
Q = \min\left(\left\lfloor \frac{0.01 \cdot E_t}{d_{\text{stop}}} \right\rfloor,\;\; \left\lfloor \frac{0.25 \cdot E_t}{O_{t+1}} \right\rfloor,\;\; \left\lfloor \frac{C_{\text{avail}}}{c_{\text{buy}}(O_{t+1})} \right\rfloor\right)
```

where $c_{\text{buy}}(O_{t+1})$ is the fee- and slippage-inclusive unit entry cost.

### NSE Delivery Transaction Costs & Slippage

| Component | Rate / Charge | Applies To |
|---|---|---|
| Brokerage (discount broker) | $0.00\%$ | Equity delivery |
| Securities Transaction Tax (STT) | $0.10\%$ | Buy and sell turnover |
| Exchange transaction charge (NSE) | $0.00297\%$ | Both sides |
| SEBI turnover fee | $0.0001\%$ | Both sides |
| Stamp duty | $0.015\%$ | Buy side only |
| GST | $18.0\%$ | Brokerage + exchange + SEBI |
| DP charge | ₹15.93 flat | Sell orders only |
| Estimated slippage | $0.05\%$ (5 bps) | Unfavorable per side |

![Simulated Transaction Costs and Slippage](assets/charts/cost-breakdown.png)

---

## 10. Historical Data and Evaluation Methodology

- **Source:** Official National Stock Exchange of India (`eq_security`, EQ series, ₹0 cost, downloaded `2026-12-27`).
- **Universe:** `RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`.
- **Coverage:** `2022-01-03` to `2026-12-24` (**1,235 daily bars per symbol**, nearly 5 years).
- **Corporate-action adjustments:** Automated overnight-gap detection flagged two 1:1 bonus issues in the raw NSE CSVs:
  - `RELIANCE` (ex-date `2024-10-28`, raw gap $-49.66\%$): 699 pre-ex bars adjusted ($\text{OHLC} / 2$, $\text{Volume} \times 2$).
  - `HDFCBANK` (ex-date `2025-08-26`, raw gap $-50.13\%$): 905 pre-ex bars adjusted ($\text{OHLC} / 2$, $\text{Volume} \times 2$).
  - Remaining overnight gaps $\ge 20\%$ across all five symbols: **0**.
- **Chronological splits:**
  - Warm-up (indicator stabilization only): `2022-01-03` to `2022-08-31`
  - **Development split:** `2022-09-01` to `2025-06-30` (used for research and leave-one-out ablation)
  - **Final test holdout:** `2025-07-01` to `2026-12-24` (configured cutoff `2026-12-26`; **re-evaluation of the existing holdout period on official NSE data with zero parameter tuning**)
- **Benchmark:** Equal-weight Buy & Hold across the same five instruments with identical starting capital (₹1,00,000), entry date, and transaction cost model.

---

## 11. Backtest Results and Charts

*Source of truth: `reports/summary.json` (official NSE dataset). Historical performance does not guarantee future results.*

| Metric | Dev (Z-7) | Dev (Buy & Hold) | Final Test (Z-7) | Final Test (Buy & Hold) |
|---|---:|---:|---:|---:|
| Actual sessions | `2022-09-01` to `2025-06-30` | same | `2025-07-01` to `2026-12-24` | same |
| Initial capital (INR) | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 |
| Final equity (INR) | ₹89,984.54 | ₹1,27,100.59 | ₹92,397.54 | ₹84,786.25 |
| Net profit / loss (INR) | −₹10,015.46 | +₹27,100.59 | −₹7,602.46 | −₹15,213.75 |
| Total return | **−10.02%** | +27.10% | **−7.60%** | −15.21% |
| Relative vs Buy & Hold | −37.12 pp | baseline | **+7.61 pp** | baseline |
| Maximum drawdown | −12.32% | −14.90% | **−7.62%** | −26.11% |
| Sharpe ratio ($R_f = 6\%$) | −1.87 | 0.27 | −1.76 | −1.13 |
| Closed trades / winners | 18 / 3 | 5 (buy once) | 15 / 2 | 5 (buy once) |
| Win rate | 16.67% | N/A | 13.33% | N/A |
| Stop-loss exits (gap open) | 12 (0 gap) | N/A | 12 (3 gap) | N/A |
| Total fees / slippage (INR) | ₹1,149.67 / ₹387.98 | ₹115.26 / ₹48.56 | ₹998.20 / ₹339.86 | ₹111.48 / ₹46.97 |
| Monthly target hits (2%/mo) | 1 / 34 (2.9%) | 10 / 34 | 1 / 18 (5.6%) | 6 / 18 |
| Drawdown breaker (12%) | Yes (`2023-10-25`) | None | No | None |

**Honest interpretation:** Z-7 Research was **not profitable in absolute terms** during either evaluation period (−10.02% Dev, −7.60% Final Test) and missed the 2%/month target in 33 of 34 Dev months and 17 of 18 Final Test months. On the Final Test holdout, however, risk controls limited both loss and peak-to-trough drawdown compared to Equal-Weight Buy & Hold (+7.61 percentage points relative outperformance; −7.62% vs −26.11% max drawdown).

### Development Equity Curve
![Development Split Equity Curve](assets/charts/equity-dev.png)

### Final Test Equity Curve
![Final Test Equity Curve](assets/charts/equity-test.png)

### Drawdown Comparison
![Portfolio Drawdown Comparison](assets/charts/drawdown-comparison.png)

### Monthly Returns vs 2.0% Target
![Monthly Returns vs Target](assets/charts/monthly-returns.png)

---

## 12. Factor Ablation

Leave-one-out ablation is run **strictly on the development split** (`2022-09-01` to `2025-06-30`). Each variant removes one factor and renormalizes the remaining four weights to sum to $1.00$.

![Leave-One-Out Factor Ablation](assets/charts/factor-ablation.png)

| Variant | Dropped | Net P&L (INR) | Return | Δ vs Full (pp) | Max DD | Sharpe | Win Rate | Trades |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Full (5 factors) | none | −₹10,015.46 | −10.02% | baseline | −12.32% | −1.87 | 16.67% | 18 |
| Without `trend` | `trend` | −₹4,063.22 | −4.06% | +5.96 pp | −12.44% | −0.92 | 35.00% | 40 |
| Without `volume` | `volume` | −₹7,490.37 | −7.49% | +2.53 pp | −12.98% | −0.92 | 28.21% | 39 |
| Without `momentum` | `momentum` | −₹10,556.96 | −10.56% | −0.54 pp | −12.27% | −2.60 | 8.33% | 12 |
| Without `rejection` | `rejection` | −₹10,698.78 | −10.70% | −0.68 pp | −13.91% | −1.70 | 26.32% | 19 |
| Without `volatility` | `volatility` | −₹11,558.54 | −11.56% | −1.54 pp | −13.02% | −2.03 | 15.79% | 19 |

Removing `volatility` (−1.54 pp), `rejection` (−0.68 pp, drawdown worse by 1.59 pp), or `momentum` (−0.54 pp) each degraded development performance. Removing `trend` or `volume` improved development return, suggesting future research (strictly out-of-sample) should evaluate faster trend horizons rather than tuning against the existing holdout.

---

## 13. Product Features

- **Terminal:** 3-column workstation (Market Watch, TradingView Lightweight Charts candlestick/volume/EMA/markers, Five-Factor Decision Engine with diverging contribution bars) plus Historical Replay isolating future bars and future portfolio state.
- **Backtest:** Horizontal metrics strip, Strategy vs Buy & Hold equity curves, Drawdown Analysis with 12% breaker line, Monthly Returns chart & ledger, and Development-split Factor Ablation.
- **Trade Ledger:** Search, sort, instrument/outcome/exit/date filters, CSV export, inline Trade Inspection panel with entry factor breakdown, and **Open in Terminal** replay jump.
- **Risk:** Configured policies separated from observed historical outcomes, gap-risk explanation, and itemized NSE delivery cost schedule.
- **Methodology:** Exact formulas, data provenance, corporate-action adjustments, limitations, and Sources & Credits.
- **Native Light & Dark Themes:** Instant `Light` / `Dark` / `System` toggle persisted in `localStorage` without resetting instrument, replay date, zoom, or filters.

---

## 14. Project Structure

```text
Z7-Research/
├── README.md
├── SUBMISSION_CHECKLIST.md
├── requirements.txt
├── pytest.ini
├── server.py                  # Stdlib HTTP server (API + static web/ UI)
├── run_backtest.py            # CLI backtest & ablation runner
├── import_nse_data.py         # Offline official NSE eq_security importer
├── trading_engine/
│   ├── config.py              # Justified parameters, costs, splits
│   ├── data_loader.py         # OHLCV validation & CSV cache loader
│   ├── factors.py             # 5 normalized causal factors + ATR(14)
│   ├── decision_engine.py     # Weighted scoring & audit explanations
│   ├── risk_manager.py        # Sizing, exposure cap, gap-aware stop, halt
│   ├── costs.py               # Itemized NSE delivery fees + slippage
│   ├── backtester.py          # Chronological close->next-open simulation
│   ├── analytics.py           # Metrics, benchmark, monthly, ablation
│   └── report_data.py         # Authoritative JSON serializer for UI
├── web/
│   ├── index.html, styles.css, app.js
│   └── vendor/
│       ├── lightweight-charts.standalone.production.js
│       └── NOTICE
├── tests/
│   └── test_backtester.py, test_decision_engine.py, test_factors.py, test_risk_manager.py
├── reports/                   # Derived machine-readable CSV & JSON outputs
├── assets/
│   ├── screenshots/           # Actual Light & Dark terminal captures
│   └── charts/                # Official NSE charts & candle-anatomy SVG
└── documentation/
    ├── Z7_Research_Backtest_Report.pdf
    ├── Z7_Research_One_Page_Design_and_AI_Log.pdf
    ├── ATTRIBUTION.md
    ├── AI_LOG.md
    ├── DESIGN_AND_LIMITS.md
    └── DEMO_SCRIPT.md
```

---

## 15. Installation and Data Import

### Prerequisites
- Python `3.10+` (tested on Python `3.12`)
- Modern desktop browser
- Zero paid APIs, subscriptions, or API keys

### Install Dependencies

```bash
git clone https://github.com/Tirth-byte/Z7-Research.git
cd Z7-Research
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Authorized Official NSE Data Setup (₹0)

Raw and normalized NSE CSV files are **excluded** from this repository because public redistribution requires authorization from NSE / NSE Data & Analytics Ltd. To reproduce the exact dataset locally:

1. Open [https://www.nseindia.com/report-detail/eq_security](https://www.nseindia.com/report-detail/eq_security) in a browser (no login required).
2. Download daily CSVs (series `EQ`, `2022-01-01` to latest) for: `RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`.
3. Place the 5 CSV files inside `data_raw_nse/` at the repository root.
4. Import, validate, and apply the two verified 1:1 bonus adjustments:
   ```bash
   python import_nse_data.py --download-date YYYY-MM-DD
   ```
5. Regenerate machine-readable reports:
   ```bash
   python run_backtest.py
   ```

---

## 16. Running the Application

```bash
python server.py
```

Open `http://127.0.0.1:8000` (or pass `--port 8765` to choose a custom port). If `data/*.csv` are absent, `server.py` exits cleanly with an informative `[DATA SETUP REQUIRED]` message rather than substituting synthetic or unauthorized data.

---

## 17. Automated Testing

```bash
pytest
```

Expected: **14 passed**, covering factor bounds and mutation-invariance (zero look-ahead), exact hammer/shooting-star/CMF math, weight validation, NaN warm-up gating, risk/exposure/cash sizing, gap-down stop fills at `Open`, drawdown halt blocking, next-open execution timing, and the exact portfolio accounting identity.

---

## 18. Research Limitations

- **Negative absolute returns:** Lost −10.02% on Dev and −7.60% on Final Test; missed the 2%/month target in most months.
- **No drawdown recovery rule:** Once the 12% breaker fired on `2023-10-25` (Dev), the engine stayed in cash through the subsequent bull market.
- **Static universe & survivorship bias:** Uses five current Nifty 50 constituents rather than point-in-time historical membership.
- **No sector concentration cap:** `HDFCBANK` and `ICICIBANK` are both banking stocks and may be held simultaneously.
- **No trailing stops or dynamic profit-taking:** Only initial ATR stops and composite `SELL` signals close positions.
- **Pre-bonus adjustment side effects:** Back-adjusting pre-bonus OHLC preserves percentage returns and turnover, but slightly affects integer share rounding and flat per-sell DP fees (₹15.93). Cash dividends are not reinvested.
- **Prior prototype note:** Initial development used Yahoo Finance's undocumented chart endpoint (dividend-adjusted); all results in this README reflect the official NSE `eq_security` dataset.

---

## 19. Data Provenance and Licensing

- **Market data:** Official National Stock Exchange of India Limited (`eq_security`, EQ series, ₹0 manual download, `2022-01-03` to `2026-12-24`, downloaded `2026-12-27`). Underlying market data remains the property of NSE / NSE Data & Analytics Ltd; raw/normalized CSVs are excluded from public redistribution.
- **Project documentation:** See [documentation/ATTRIBUTION.md](documentation/ATTRIBUTION.md), [documentation/AI_LOG.md](documentation/AI_LOG.md), [documentation/DESIGN_AND_LIMITS.md](documentation/DESIGN_AND_LIMITS.md), [documentation/Z7_Research_Backtest_Report.pdf](documentation/Z7_Research_Backtest_Report.pdf), and [documentation/Z7_Research_One_Page_Design_and_AI_Log.pdf](documentation/Z7_Research_One_Page_Design_and_AI_Log.pdf).

---

## 20. Third-Party Acknowledgements

- **TradingView Lightweight Charts™ `v4.2.1`** — Apache License 2.0, Copyright (c) TradingView, Inc., [https://www.tradingview.com/](https://www.tradingview.com/). Full notice preserved in [web/vendor/NOTICE](web/vendor/NOTICE).
- **National Stock Exchange of India Limited (NSE)** — Underlying equity market and official historical archives ([https://www.nseindia.com/](https://www.nseindia.com/)).
- **Python `3.12`** (PSF License), **NumPy** (BSD-3-Clause), **Pandas** (BSD-3-Clause), **pytest** (MIT).
- **Development assistance:** Antigravity, ChatGPT, and HeyClicky (documented honestly in [documentation/AI_LOG.md](documentation/AI_LOG.md)).

*Z-7 Research is an independent research project and is not affiliated with, sponsored by, or endorsed by NSE or TradingView.*
