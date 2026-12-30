# VOLT research architecture

The research supervisor processes a chronological request and records a local run ID. The six research agents are Python functions that exchange typed results. The supervisor coordinates the experiment and records outcomes. Each order uses a deterministic risk decision.

| Responsibility | Implementation | Output |
|---|---|---|
| Data | marketdata/spx.py and marketdata/etf.py read validated chains and daily prices, check duplicate keys, apply the calendar and record gaps. | MarketData and 01_market |
| Pricing | pricing/models.py, pricing/contracts.py and pricing/benchmarks.py provide valuations, curve interpolation, settlement, numerical inversion and tiered model checks. | Prices and 02_models |
| Volatility | volatility/surface.py, volatility/diagnostics.py and volatility/forecast.py calibrate expiry slices, measure residuals and generate rolling forecasts. | Forecasts and 03_forecasts |
| Alpha | orchestration/pipeline.py proposes signals from the model and threshold grid. | Hypotheses and candidate signals |
| Risk | risk/orders.py validates each entry and computes position capacity. risk/analysis.py compares historical and parametric estimates and reprices shocks. | Decisions and 06_risk |
| Execution | execution/simulation.py applies delayed fills, hedging, spreads, commissions and financing. audit.py reconstructs cash flows. paper.py runs a separate historical example. | Evaluation and 05_spx |
| Supervisor | orchestration/supervisor.py records structured events, configuration and the promotion decision. reporting/dashboard.py builds the local research terminal. | 09_reports and 10_verification |

## Model conventions

The default implied-volatility solver is Brent. Newton uses a vega-based update with a bracketed fallback. Bisection provides a separate check. The pricing package includes cash or physical settlement and European discrete dividends using a present-value adjustment. Numerical benchmarks use fixed inputs to compare model accuracy.

The Heston simulator uses full-truncation Euler variance and log-price steps. Arithmetic Asian options average the simulated observations. QuantLib reference checks compare 24 prices across four strikes and both sides. The reference is optional for running the core research. Install the dev extra to regenerate it.

IV rank and percentile use a 252-session window with 126 available observations. The term structure uses the eligible 25–35 day SPX expiries. Risk reversal and butterfly diagnostics interpolate the observed smile at 97%, 100% and 103% of the forward. A held-out SABR residual over one volatility point is a dislocation flag. The selected grid and expiry checks bound the scope of the diagnostics.

## Trading and risk

The entry gate requires an earlier signal, matching contract and quote dates, valid spreads, sufficient capital and a stress loss within 2% of equity. Capacity uses the tighter margin and stress constraints and a one-straddle cap. The baseline uses observed spreads. The cost sensitivity doubles trading costs.

The historical paper example holds the entry hedge until exit. Its fills are distinct from the daily rebalanced strategy. The project's promotion decision also requires positive excess return, a positive lower confidence bound, acceptable drawdown and positive excess return at double costs. The latest strategy failed this gate.

Reverse stress searches up to a 50% move in each direction at fixed volatility for a one-day 2% loss. Parametric risk uses the covariance of spot returns and volatility shifts. Daily portfolio Greeks are estimates using the option mark, rate and zero dividend yield, with the hedge included in delta. Positive option value is an exposure proxy. The liquidation spread is the estimated cost of crossing the option market from its midpoint.

## Historical coverage

SPX and three US ETF histories support options research. Local Cboe index series support relative-volatility and dispersion studies. The SPX strategy closes positions using quotes before expiration.

## Portfolio replay

The multi-position account processes daily sessions, queued orders, marks and fills. Its historical replay covers the 490 shared sessions from January 2024 through December 2025. The first weekly session supplies a signal from the equal-weight mean of trailing and EWMA volatility. Entry follows on the next session, with one straddle per instrument and a five-session target. The portfolio uses a 50% aggregate margin limit, a one-third equity allocation ceiling per symbol and a 2% aggregate stress budget at entry. Orders execute in symbol order. The book marks existing positions, records financing, pays dividends on share hedges and uses the preceding delta for rebalancing. IWM remains unhedged because its dividend history is missing.

The checkpoint holds pending orders and positions for the next session. Results include cash, daily positions, fills and the decisions behind each order. The paper replay is an exploratory historical simulation. The original strategy's promotion gate remains blocked.

## Research API

Run `python -m volt.api` from the project root to start the local read-only JSON API on 127.0.0.1:8765. Use `GET /v1/status` for the run and available routes. The portfolio, positions, fills, orders, risk, spreads, dispersion and experiments endpoints return the latest rows. The optional limit ranges from 1 to 1,000. Tables with a symbol field accept a symbol filter.

Example request

```text
GET /v1/price?model=bsm&side=call&price=100&strike=105&years=1&volatility=0.2&rate=0.03&yield=0.01
```

The pricing endpoint also supports black76 with the forward price as input. Rates, yield and volatility use decimals. Stop the local server with Ctrl+C.

The software license covers project code. Source data retains its provider terms. Keep downloaded files and derived tables local unless redistribution is permitted.
