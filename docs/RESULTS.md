# VOLT research results

Start with the [live dashboard](https://volt-research.vercel.app/). These aggregate tables are a snapshot of the historical study. Returns use decimal units, so 0.01 represents 1%.

[SPX backtest](results/spx.csv) · [Validation](results/validation.csv) · [ETF comparison](results/etf.csv) · [Forecast scores](results/forecasts.csv) · [VIX test](results/vix.csv) · [Spreads](results/spreads.csv) · [Dispersion](results/dispersion.csv)

## Trace one SPX trade in a local run

The paths below are relative to the generated `results/` directory.

1. Find a signal date in `05_spx/trades.csv`. Check the original quote, implied volatility, forecast and decision in `05_spx/signals.csv`.
2. Match the strike and expiry to `05_spx/execution_audit.csv`. The trade uses the original strike throughout its life.
3. Follow the daily cash balance, fees, hedge and marks in the `05_spx/strategy_ledger.csv`. The mark date shows when the quoted option price was last observed.
4. Compare the entry date with `06_risk/stress_scenarios.csv` and `06_risk/entry_risk.csv`.

## Folder guide

| Folder | Contents |
|---|---|
| `01_market/` | Session calendar, missing inputs, strike candidates, daily selections and tracked contracts. The two large intermediate quote tables use Parquet. |
| `02_models/` | Quarterly model parameters, volatility surfaces, held-out strike errors and expiry checks. Use usable_surfaces.parquet for slices that pass the sampled checks. |
| `03_forecasts/` | Daily forecasts and realised outcomes with dates, regimes, errors and summary scores. Variance is annualised in decimal units. |
| `04_validation/` | Comparison, daily signals and individual ledgers, trades and skipped dates for nine configurations from 2015–2020. |
| `05_spx/` | 2021–2023 evaluation, fills, P&L, skips and sensitivity tests. The comparisons folder includes each benchmark and cost scenario. |
| `06_risk/` | Entry risk, historical shocks and scenario losses in USD. |
| `07_cross_market/` | Daily volatility levels, log ratios, standardised signals and five-session changes. |
| `08_etf/` | 2024–2025 transfer tests. Each ETF has a separate folder for its daily data, fills, trades, skipped dates and benchmark ledgers. |
| `09_reports/` | Local HTML dashboard with embedded plots and links to the source tables. |
| `10_verification/` | Input and code hashes, configuration and a file inventory with SHA-256 checksums. |
| `11_portfolio/` | Shared account, positions, orders, fills and replay checkpoint. |
