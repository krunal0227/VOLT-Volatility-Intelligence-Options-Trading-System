# VOLT · SPX research release

See the [architecture and coverage guide](ARCHITECTURE.md) for the research roles, model assumptions, risk controls and remaining data dependencies.

For a clean checkout, install the package with `python -m pip install ".[dev]"` and run `python examples/quickstart.py`. The synthetic tests and example require no market files. The full research run uses the local datasets. QuantLib is optional for the base models and required to reproduce the independent reference checks.

The [project guide](../README.md) gives the run commands. The run reads the OptionsDX and daily market reference Parquet files under data/processed. The [results guide](RESULTS.md) links aggregate tables and explains the generated outputs. The model tests use synthetic prices.

## Research protocol

The calendar uses VIX sessions through 2016-12-29 and FRED SP500 closes thereafter. The first evaluation used VIX dates throughout. After identifying 12 holidays in 2022–2023, the calendar was corrected and the identical strategy rules were rerun. Treat 2021–2023 as a historical evaluation that has been inspected. A future independent test requires fresh observations.

The main price series uses OptionsDX. Missing underlying values leave gaps in returns. Rates use the latest prior observation, with DGS1MO treated as a short-rate proxy for continuous discounting and cash accrual. The separate VIX comparison uses 2017–2019 for initial estimation, 2020–2023 for validation and 2024–2025 for evaluation, with a rolling three-year fit. January 2026 closes complete the last 30-day windows. Daily variance forecasts use 252 sessions per year and realised windows use calendar days. SPX GARCH parameters use up to five years of preceding returns, refitted quarterly. Forecast scores use QLIKE up to an additive constant and absolute variance error. High volatility means VIX at least 25.

Each week the first session provides a signal. Select an expiry 25–35 calendar days away, nearest 30. Exclude weekends, third Fridays and the preceding Thursdays. The data lacks contract roots and settlement identifiers. Estimate forwards by median put–call parity, then select the nearest strike within 1% of the forward. Require positive bids, wider asks and positive displayed size on both sides. Invert midpoint prices using Black-76. Store vendor Greeks and IV separately for hedge and stress calculations.

The 2015–2020 validation ranks nine combinations by annualised excess-return Sharpe ratio. The selected model uses 21-session trailing variance with at least 18 observations. The signal buys above a one-point forecast minus implied volatility gap and sells below minus one point. Entry uses the next session's same contract. Exit follows five trading sessions. The final ten sessions plus entry delay form a buffer. Missing marks carry the prior quote and defer exits until an eligible quote arrives. Tracking covers strikes within 20% of spot and one to 35 days remaining.

The simulated account starts with USD 1 million. Each straddle uses one call and put with a 100 multiplier. The hedge uses fractional index units and the preceding quote's combined delta. The ledger charges half the quoted spread per trade side, USD 1.50 per leg and one basis point of hedge turnover. The synthetic hedge models cash financing and assumes zero dividends. Margin is a proxy using 50% of hedge exposure, premium and 20% of spot notional for shorts. Entry stress uses joint spot moves of ±5% and volatility shifts of ±10 points, with a 2% equity cap. The research drawdown limit is 10%.

The dashboard reports annualised returns, excess returns over cash, drawdown and 95% confidence intervals from 2,000 circular ten-session block resamples. The ledger estimates gamma, theta and vega contributions using a zero-dividend approximation. Residuals include directional moves and higher-order effects. The strategy failed the positive excess-return criterion. The simulation is a historical paper exercise.

## Calibration and risk

The convergence table compares CRR, finite differences and Monte Carlo with Black–Scholes–Merton for a synthetic one-year option. The BAW approximation uses a 2,000-step American tree as its reference. The Heston benchmark reduces vol-of-vol toward zero with initial and long-run variance both at 0.04.

Surface calibration uses 2015–2020 quarter-end snapshots, 20–100 days to expiry and strikes within 5% of the forward. SABR uses fixed beta 0.5 by expiry. Heston uses a common parameter vector across expiries. Every fourth sampled strike is held out. Calendar and butterfly checks cover the sampled grid. Entry risk compares delta-normal VaR with historical and Monte Carlo full repricing at 99% confidence. Repricing uses the preceding 252 available joint index and VIX shocks, a VIX-change proxy for option volatility changes and zero dividends.

## Execution audit

The independent audit reconstructs every fill from the matching strike and expiry. It checks the option cash flows, daily interest, hedge turnover, fees and terminal balance. The trade file records account_change including interest and pnl after subtracting the daily cash benchmark. The sum of trade pnl equals the account gain less benchmark interest accrued on each day's opening equity. That dollar comparison differs from compounding a separate cash account.

The 60 trades lost USD 635.81 before costs and financing. Spreads cost USD 20,638.50, commissions USD 360 and hedge turnover USD 2,038.36. Financing relative to cash cost USD 134.27. The resulting trade P&L above daily cash accrual was negative USD 23,806.94. This explains the gap between the positive account return and the negative excess return.

## Cross-market research

The local Cboe histories cover gold (GVZ), crude oil (OVX), emerging markets (VXEEM) and Apple (VXAPL). The source is the [Cboe volatility history page](https://www.cboe.com/tradable-products/vix/vix-historical-data).

For each market, calculate the log ratio to VIX and standardise it against the prior 252 paired sessions. Sample the first paired observation each week. A signal occurs beyond two standard deviations. Measure the change from the following session through five more paired sessions, with positive values indicating a move toward the historical mean. These are index movements. The small sample sizes and lack of matching option chains limit conclusions about execution.

The SPX simulation uses a five-session holding period. A hold-to-expiry test requires verified settlement values. The paper-trading promotion rule requires positive excess returns, a positive lower confidence bound, drawdown within the preset limit and positive excess returns under doubled costs.

## ETF transfer test

The ETF experiment applies the 21-session trailing model and one-point threshold to 2024–2025 SPY, QQQ and IWM chains. The ETF inputs are the free historical dataset by Philipp D. Dubach, preserved in a public mirror. The local copy includes its license. [Dataset and provenance](https://github.com/anahatsingh-ui/options-dataset-hist)

ETF selection uses the nearest strike to spot within 1% and the nearest expiry to 30 days within 25–35 days. It uses the average of the vendor's call and put implied volatilities and the same quote size and spread checks as the SPX experiment. Share hedges receive or pay dividends on the recorded ex-date. IWM lacks dividend and split data, so it uses price returns and an unhedged strategy. The study uses observed premiums for entry and exit, with no simulated exercise or assignment. The same one-contract size, capital, costs and stress proxy apply to each ETF. These results measure transfer across instruments and periods with different pricing inputs.

## Exploratory spread studies

Use the first SPX session each week in 2015–2020. The calendar buys a 45–60 day call and sells a 25–35 day call at the same strike near spot. The skew study buys a put near 97% of spot and sells a call near 103% of spot with the same expiry. Both enter on the next session and exit after five sessions, with one contract per leg, bid and ask fills and USD 1.50 commission per leg per side.

The studies allow overlapping positions and use only complete quote pairs. Their totals measure observed premium changes after costs. They omit financing, hedging and account-level risk limits. Missing quotes introduce selection bias, so the results are exploratory. Separate files record selections, omitted cases, fills and completed spreads.

The vertical buys a near-spot call and sells a higher call about 2% of spot away. The butterfly buys equally spaced lower and upper calls and sells two center calls. Both use actual bid and ask quotes and charge per contract on entry and exit. Each study uses the same 2015–2020 development period and five-session holding window. See the [spread comparison](results/spreads.csv).

The [dispersion study](results/dispersion.csv) uses Cboe COR1M, COR3M and DSPX histories for 2015–2025. It reports the annual means and the correlation of daily changes in COR1M and DSPX. The local daily series includes a rolling 63-session correlation. Index observations support this comparison. A constituent-level dispersion trade requires individual option chains and point-in-time index weights.

The multi-position portfolio is a separate historical simulation. The [architecture guide](ARCHITECTURE.md) documents its limits, signal aggregation, checkpoint and local API. For the full regression suite with local data, use `python -m unittest discover -s tests`.
