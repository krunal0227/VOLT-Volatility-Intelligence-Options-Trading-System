# VOLT — Volatility Intelligence & Options Trading System

A plain-language guide to the research question, the data I collected, the models I tested, how the trades were simulated and what the results mean.

[Explore the interactive dashboard](https://volt-research.vercel.app/) · [Read the results](docs/RESULTS.md) · [Review the methodology](docs/METHODOLOGY.md) · [Run the code](#run-it)

**Did the strategy beat cash after costs?** [Trace a signal to a fill](#study-design) · [Reconcile both accounts](#evidence-checks)

**The question.** Can a forecast of how much the S&P 500 will move help identify options worth buying or selling after trading costs?

**The result.** The selected strategy made 60 simulated SPX trades from 2021 to 2023. A $1 million account grew to **$1,045,291**. The same starting balance earning the simulated Treasury cash rate grew to **$1,070,574**. The strategy finished **$25,283 behind cash** and failed the project's requirements for advancing to paper trading.

| What I built | What it covers |
| --- | --- |
| Market data pipeline | 15,556,477 SPX records from 168 monthly files |
| Pricing and calibration | Black–76, Black–Scholes–Merton, SABR, Heston and numerical pricing checks |
| Forecast comparison | Trailing volatility, EWMA, GARCH, option-implied volatility and VIX |
| Trading simulation | Next-session fills, daily delta hedging, financing, transaction costs and risk limits |
| Research extensions | ETF transfer tests, a shared portfolio, spread studies and cross-market volatility |
| Review tools | A trade journal, interactive charts, a pricing calculator and a local read-only API |

### Where to start

- [The research question](#1-the-big-picture) and [the data behind it](#2-what-i-had-and-how-i-obtained-it)
- [From option prices to volatility](#5-turning-prices-into-a-volatility-estimate) and [how the forecasts were scored](#6-building-and-judging-the-forecasts)
- [The model comparisons](#8-what-the-models-showed) and [a worked trade](#a-worked-example-from-the-first-spx-trade)
- [Performance, costs and risk](#10-results) and [the ETF and spread studies](#11-would-the-idea-work-elsewhere)
- [Limitations](#12-what-remains-uncertain), [code map](#13-the-code-in-brief) and [glossary](#14-words-to-remember)

## 1. The big picture

[![VOLT strategy performance and cash benchmark](docs/results/dashboard.png)](https://volt-research.vercel.app/#overview)

```mermaid
flowchart LR
  A[Market history] --> B[Volatility forecasts]
  B --> C[Compare with option prices]
  C --> D[Simulate trades after costs]
  D --> E[Compare with cash]
```

Follow the [SPX trade journal](https://volt-research.vercel.app/#trades) to inspect individual positions, then open [QQQ performance](https://volt-research.vercel.app/?instrument=QQQ#performance) to compare a different market. The instrument and section travel with the URL.

Suppose the S&P 500 starts the week at 4,000. One trader expects it to rise to 4,100. Another expects it to fall to 3,900. They disagree on direction, yet both expect a move of about 100 points.

VOLT studies the **size of price movements**. A market that jumps up and down can have high volatility even if it ends the week where it started.

Options make it possible to study this question in two ways. Their prices reveal how much movement the market has priced in. A pair of options can also give a trader exposure to movement in either direction.

| Instrument | Payoff at expiry |
| --- | --- |
| Call | A payoff when the index finishes above the strike at expiry |
| Put | A payoff when the index finishes below the strike at expiry |
| Straddle | A call and a put with the same strike and expiry |

At expiry, a straddle with a strike of 4,000 pays 100 index points if the index finishes at either 4,100 or 3,900. At 4,000 it pays zero. The buyer still has to recover the premium paid for both options. The seller collects that premium and takes the risk of a large move.

VOLT closes the position before expiry. During those five trading sessions, the price can change because the index moves, time passes or traders change their expectations. That is why the study needs an options pricing model, a volatility forecast and an account that records every cash flow.

## 2. What I had and how I obtained it

**[Explore the data catalog](https://volt-research.vercel.app/#data)** — Select SPX or an ETF to see ledger dates, account days and closed trades. Download the filtered metadata to keep a record of the comparison window.

[![Data sources and coverage filters](docs/results/data.png)](https://volt-research.vercel.app/#data)

I started with a research question and a requirement to spend **$0 on data**. I collected public histories and free historical option files, then built a common calendar and checked the coverage of each source.

| Source | What I collected | How VOLT uses it |
| --- | --- | --- |
| [OptionsDX](https://www.optionsdx.com/) | SPX end-of-day chains, January 2010 through December 2023 | Select contracts, infer volatility, simulate fills and track the same position over time |
| [Cboe VIX history](https://www.cboe.com/tradable_products/vix/vix_historical_data/) | Daily VIX closes | Compare 30-day forecasts, classify volatility regimes and estimate risk shocks |
| [FRED DGS1MO](https://fred.stlouisfed.org/series/DGS1MO) | One-month Treasury yields | Discount option prices, accrue interest and construct the cash benchmark |
| [FRED SP500](https://fred.stlouisfed.org/series/SP500) | Daily S&P 500 closes from December 30, 2016 in the original download | Check the underlying index, identify trading sessions and measure subsequent returns |
| [Cboe SPX specifications](https://www.cboe.com/tradable-products/sp-500/spx-options/spx-specifications/) | Contract multiplier, exercise and settlement conventions | Interpret quoted premiums and define the contract assumptions |
| [Philipp D. Dubach's ETF dataset](https://github.com/anahatsingh-ui/options-dataset-hist) | SPY, QQQ and IWM options for 2024–2025 and underlying prices | Test whether the rule transfers to other instruments |
| [Cboe index histories](https://www.cboe.com/tradable_products/vix/vix_historical_data/) | GVZ, OVX, VXEEM, VXAPL, COR1M, COR3M and DSPX | Study relative volatility, implied correlation and dispersion |

The OptionsDX download arrived in compressed archives. I extracted monthly text files, checked that every month was present and kept the original files separate from the processed tables. The ETF study needed extended Treasury yields through 2025. The separate VIX study needed S&P 500 closes through January 2026 to complete the last 30-day measurement windows.

### What one row represents

Each SPX row describes a call and put on one quote date, at one strike and expiry. A single day can contain thousands of rows because many combinations trade at once.

| Field | Meaning |
| --- | --- |
| `QUOTE_DATE`, `EXPIRE_DATE` | When the quote was recorded and when the contract expires |
| `UNDERLYING_LAST` | The S&P 500 level recorded with the chain |
| `STRIKE` | The index level used to calculate the payoff |
| `C_BID`, `C_ASK`, `P_BID`, `P_ASK` | Prices available to sell or buy the call and put |
| `C_SIZE`, `P_SIZE` | Displayed bid and ask quantities |
| `C_IV`, `P_IV` | The vendor's implied volatility estimates |
| `C_DELTA`, `P_DELTA` | How much each option price is expected to change for a small index move |

### How the files fit together

I used the daily closing values for the index and VIX and the daily percentage yield for the one-month Treasury series. For example, a yield quoted as 4.5 becomes 0.045 in the pricing and interest calculations. I kept the original percentage alongside the decimal rate.

The preparation pipeline joins the daily series by date. It keeps a record of missing observations so the research stage can decide which dates to use. The full dataset stays local. The repository includes the preparation code, [input layout](docs/DATA.md) and [seven aggregate result tables](docs/RESULTS.md).

## 3. Why the problem is hard

- **The forecast and the trade cover different periods.** The options have about 30 calendar days left. The strategy holds them for five sessions. A useful forecast for the full month can still lead to a losing week.
- **The market price includes compensation for risk.** A seller may collect a premium for accepting losses during sharp moves. A difference between predicted and implied volatility can reflect that risk.
- **A quote is a range.** The midpoint is useful for estimating value. A buyer usually pays the ask and a seller receives the bid. Both sides of the trade matter.
- **Contracts change every day.** The nearest strike on Monday may be different on Tuesday. A backtest that silently switches strikes measures a different position.
- **A hedge is imperfect.** Delta changes as the index moves. A hedge adjusted once per day leaves exposure between adjustments.
- **Cash earns interest.** A positive account return can conceal losses on the options. The comparison needs a separate cash account.

The main timing rule is simple. **A decision made from a closing quote can first trade on the following session.** Future returns are used to score a forecast after the fact.

## 4. Looking at the data first

The [preparation script](scripts/prepare/prepare_data.py) reads the monthly files in batches, checks the schema and writes Parquet tables. The raw option files occupied about 5.2 GB. The consolidated table occupied about 1.23 GB, a reduction of roughly 76%.

| What I found | What I did |
| --- | --- |
| 168 monthly files with the same 33 source columns | Added source file, year and month for traceability |
| No duplicate date–expiry–strike keys within files and no overlapping quote dates between files | Checked uniqueness again before constructing the trading lookup |
| 186 crossed call quotes and 166 crossed put quotes | Recorded all 352 in the quality report and excluded them from eligible pairs |
| Missing Treasury observations | Preserved missing values in preparation and used the latest available prior rate for trading |
| FRED index history begins late in the SPX sample | Used the index level recorded by OptionsDX for the main return series |
| No contract root or settlement identifier | Excluded ambiguous monthly expiry dates and used quoted exits before expiration |

On 1,741 dates with both SPX observations and FRED closes, the median absolute difference was 0.25 index points. The maximum was 8.06. The two sources can reflect different observation times, so I kept the original values.

### Two different filters

The [ATM preparation script](scripts/prepare/prepare_straddle_quotes.py) retained 15,230,124 of 15,556,477 rows after basic quote checks. It then selected the strike closest to the underlying for each date and expiry, producing **104,697 pairs**. This table is useful for inspecting the chain.

Of the 326,353 rows removed by the basic filter, 292,360 had zero or negative time remaining after the earlier checks. The rest failed bid, ask or spread checks. Removing a row from this analysis leaves the original record available for inspection.

The trading study applies a stricter rule to the consolidated chain. It chooses a strike near the **forward**, checks displayed size and restricts the expiry window. Of 3,522 sessions in the main calendar, **2,804 had a usable daily implied-volatility estimate**. A usable quote is only the first step toward a trade.

## 5. Turning prices into a volatility estimate

### Step 1. Measure past movement

The daily log return is the logarithm of today's level divided by yesterday's. Squaring the return makes a rise and a fall of equal magnitude contribute equally.

```text
daily return        = ln(S_today / S_yesterday)
annualized variance = 252 × mean(squared daily returns)
annualized volatility = square root of annualized variance
```

For the trailing model, VOLT uses the last 21 sessions and requires at least 18 valid returns. The factor 252 approximates one trading year. A volatility of 0.20 means 20% annualized.

### Step 2. Find a comparable contract

The [SPX reader](src/volt/marketdata/spx.py) tracks contracts with 1–35 days remaining and strikes within 20% of the index. For a new signal it narrows the pool to 25–35 calendar days and strikes within 5% of spot. Both legs need positive bids, higher asks, positive displayed size and usable vendor risk inputs.

The chain lacks the identifiers needed to distinguish standard SPX settlement from SPXW settlement reliably. The selection rule excludes weekends, third Fridays and the preceding Thursdays. It then ranks eligible contracts by proximity to 30 days, expiry date, distance from the forward, spread and strike.

### Step 3. Estimate the forward

The **forward** is the index level for future delivery implied by today's prices. For a European call and put at the same strike, put–call parity gives a way to estimate it.

```text
midpoint = (bid + ask) / 2
forward  = strike + exp(rate × years to expiry) × (call midpoint − put midpoint)
```

VOLT takes the median forward estimate across eligible strikes for each date and expiry. It requires the chosen strike to lie within 1% of that estimate. Taking the median reduces the influence of an unusual quote.

### Step 4. Work backward from the option price

Black–76 takes a forward, strike, time to expiry, rate and volatility and returns an option price. VOLT knows the quoted price and solves for the volatility that reproduces it. This is **implied volatility**, or IV.

The default solver uses Brent’s method. The [pricing module](src/volt/pricing/models.py) also includes Newton and bisection methods. VOLT inverts the bid, midpoint and ask of each leg, then averages the two midpoint IVs for the signal. The vendor's deltas and volatility estimates remain available for hedging and stress calculations.

## 6. Building and judging the forecasts

| Model | What it uses | How it behaves |
| --- | --- | --- |
| Trailing 21 sessions | Mean of the last 21 squared returns | Each valid observation receives equal weight |
| EWMA | Exponentially weighted squared returns, with a 6% weight on the newest observation | Recent shocks matter more and their influence fades gradually |
| GARCH(1,1) | A long-run variance level, the previous variance and the latest squared return | Captures clusters of large moves and forecasts a gradual return toward the long-run level |

For a simple illustration, if the average squared daily return is 0.0001, annualized variance is 0.0252. Its square root is about 15.87% annualized volatility. This is the number that can be compared with an implied volatility quote.

The [forecast code](src/volt/volatility/forecast.py) refits GARCH every quarter using up to five years of earlier returns for SPX. The separate public VIX experiment uses a rolling three-year fit. The trailing and EWMA estimates update daily. GARCH also accounts for the length of the forecast horizon.

### How I score a forecast

For each eligible date, VOLT adds the squared returns after the forecast date through the end of the window and annualizes the sum using the number of calendar days. It skips incomplete windows and windows that cross the development cutoff.

```text
realized variance = sum of future squared log returns × 365 / calendar days
absolute error    = |forecast variance − realized variance|
QLIKE             = ln(forecast variance) + realized variance / forecast variance
```

Lower scores are better. Absolute error measures the size of the miss. QLIKE penalizes forecasts that are too small relative to the movement that follows. The implementation omits a term shared by models on the same observations, so negative QLIKE scores are possible.

The project also compares forecasts against the **five returns after entry**. On a signal at session `t`, the entry is at `t+1` and the planned exit is at `t+6`. This [horizon check](src/volt/research/horizon.py) uses development data only. It helps distinguish the question of forecasting the next week from the question of pricing an option with a month remaining.

## 7. Keeping the test honest

The same data can serve different purposes. I separated the dates used to fit models, choose the trading rule and evaluate the result.

| Period | Role |
| --- | --- |
| 2010–2014 | Prior SPX history for rolling estimates and initial model fitting |
| 2015–2020 | Compare nine trading rules, calibrate volatility surfaces and study alternative spreads |
| 2021–2023 | Evaluate the selected SPX rule and compare it with cash and other strategies |
| 2024–2025 | Test the rule on ETF options and run a separate multi-instrument portfolio |

The public VIX experiment has its own timeline. It uses 2017–2019 for initial estimation, 2020–2023 for validation and 2024–2025 for evaluation.

### Why the calendar matters

Until December 29, 2016, the SPX study uses VIX observations to identify sessions. From December 30, 2016 onward, it uses dates with a FRED S&P 500 close. The first evaluation used VIX dates throughout. I found 12 holidays in 2022–2023 where that choice affected the trading calendar, corrected the calendar and reran the same strategy rules.

A false session can move the entry, change how many days a position is held or create a missing exit quote. Because I inspected the original evaluation, I describe 2021–2023 as a **historical evaluation**. A fresh independent test would require later observations.

### What a decision can see

- The forecast uses returns through the signal date.
- The Treasury rate comes from the latest available prior observation.
- Entry uses the next session's quote for the original strike and expiry.
- Hedge updates use the preceding option delta.
- Risk estimates use shocks observed before entry.
- Future returns enter the scoring tables only after the forecast window ends.

## 8. What the models showed

### Forecast accuracy

The next table compares mean absolute **variance** errors. The numbers are in annualized variance units. High volatility means VIX was at least 25 on the forecast date.

| Forecast | SPX 2021–2023, high | SPX 2021–2023, low | 30-day test 2024–2025, high | 30-day test 2024–2025, low |
| --- | ---: | ---: | ---: | ---: |
| Trailing | 0.01520 | 0.01072 | 0.11872 | 0.01928 |
| EWMA | 0.01623 | 0.01027 | 0.10461 | 0.01933 |
| GARCH | 0.01819 | 0.01325 | 0.09440 | **0.01826** |
| Option-implied | **0.01454** | **0.00920** | — | — |
| VIX | — | — | **0.07324** | 0.02029 |

In the SPX study, the selected option pair's implied variance had the lowest mean absolute error in both regimes. The trailing model had fewer usable observations than the other models, so the averages cover slightly different dates.

In the separate 30-day study, **VIX had the lowest QLIKE score in both regimes**. It also had the lowest mean absolute variance error when volatility was high. In the low-volatility group, **GARCH had the lowest absolute error**. The two measures reward different aspects of a forecast.

The 2024–2025 sample contains only 24 high-volatility dates and 478 low-volatility dates per model. Consecutive 30-day windows overlap, so the dates do not provide 502 independent tests.

[SPX forecast scores](docs/results/forecasts.csv) · [VIX forecast scores](docs/results/vix.csv)

### What happens when the strike changes?

Options with different strikes often imply different volatilities. Plotting those values for one expiry produces a **volatility smile**. Comparing several expiries produces a **volatility surface**.

I used 24 quarter-end snapshots from 2015–2020. For each snapshot, the [calibration code](src/volt/volatility/surface.py) sampled expiries 20–100 days away and strikes within 5% of the forward. It held out every fourth usable sampled strike for testing.

| Model | What was fitted | Error on 1,609 held-out observations |
| --- | --- | ---: |
| SABR | One volatility curve per expiry, with beta fixed at 0.5 | 0.1575 volatility points |
| Heston | One parameter set across expiries on each date | 0.7845 index points per call |

Both figures are mean absolute errors. The units differ because SABR estimates volatility and Heston estimates prices. The held-out strikes test how well a model fills gaps in an observed surface. They do not test its ability to predict the next quarter.

The [diagnostics module](src/volt/volatility/diagnostics.py) also tracks where today's IV sits within the last 252 sessions. IV rank measures its position between the historical minimum and maximum. IV percentile measures how often earlier observations were at or below that level. A single extreme observation can affect the rank much more than the percentile.

The module compares IV near 97%, 100% and 103% of the forward. The difference between the two outer IVs measures skew. Their average minus the center IV measures curvature. These diagnostics help explain the shape of the surface.

The code checks whether total variance falls across expiries, whether call prices increase with strike and whether the call curve violates convexity. Of 5,473 sampled rows, 5,405 belonged to slices that passed these checks. The checks cover the sampled grid.

### How I checked the pricing code

I compared 24 prices with QuantLib across four strikes, calls and puts, and three models. The largest absolute difference was about `3.53 × 10⁻⁹` price units. These fixed-input checks test implementation accuracy. The market calibration above tests fit to real quotes.

The [pricing benchmarks](src/volt/pricing/benchmarks.py) also compare analytical sensitivities with numerical estimates and simulate European and arithmetic-average Asian payoffs. The [convergence study](src/volt/pricing/convergence.py) compares a binomial tree, finite differences and Monte Carlo with Black–Scholes–Merton.

## 9. Turning a forecast into a trade

<a id="study-design"></a>

### Trace a signal to a fill

![From a signal to a simulated trade](docs/results/workflow.svg)

The signal uses information available at the decision date. The simulated fill happens in the next session. That gap lets a reader separate the price used to identify an opportunity from the price available to trade it.

The trading signal is the difference between two **volatilities** expressed in the same units.

```text
gap = forecast volatility − implied volatility
```

| Forecast | Implied | Gap | Decision |
| ---: | ---: | ---: | --- |
| 22% | 19% | +3 points | Buy the call and put |
| 18% | 21% | −3 points | Sell the call and put |
| 20% | 19.5% | +0.5 point | Stay in cash |

The selected threshold is one percentage point. The gap must be strictly larger than that threshold in absolute value.

### How the rule was chosen

I crossed three forecasts with thresholds of one, two and three volatility points. I ranked the nine combinations by the annualized Sharpe ratio of daily returns above cash.

| Forecast | Threshold | Trades | Annual excess | Sharpe |
| --- | ---: | ---: | ---: | ---: |
| **Trailing** | **1 point** | **130** | **−0.59%** | **−0.432** |
| Trailing | 2 points | 109 | −0.96% | −0.755 |
| Trailing | 3 points | 75 | −0.63% | −0.564 |
| EWMA | 1 point | 130 | −1.14% | −0.876 |
| EWMA | 2 points | 88 | −0.86% | −0.689 |
| EWMA | 3 points | 64 | −0.69% | −0.599 |
| GARCH | 1 point | 126 | −0.70% | −0.747 |
| GARCH | 2 points | 86 | −0.60% | −0.682 |
| GARCH | 3 points | 62 | −0.53% | −0.625 |

Every candidate underperformed cash in 2015–2020. The trailing model with a one-point threshold had the highest Sharpe ratio. I carried it forward to see how it behaved in the later period. The decision about whether it qualified for paper trading was separate.

[Validation table](docs/results/validation.csv)

### How the backtest works

1. **Generate a signal.** On the first trading session of the week, look for an eligible pair if the account is flat and has no pending order.
2. **Wait a session.** Carry the original strike, expiry and direction into the next session. Reject the entry if the quote is missing or invalid.
3. **Check risk.** Limit the account to one straddle. Estimate margin and test four combinations of a ±5% index move and a ±10-point volatility shift. The worst modeled loss must fit within 2% of available capital.
4. **Execute.** Buy at the ask or sell at the bid. Each SPX index point is worth $100. The simulation charges $1.50 per leg per side, or $6 for a complete two-leg round trip.
5. **Hedge.** Offset the option position's estimated directional exposure with fractional index units. Rebalance daily using the preceding delta. Charge one basis point of hedge turnover.
6. **Mark the account.** Value the options at their midpoints, account for hedge gains or losses and accrue interest on cash using the prior Treasury rate. The SPX hedge assumes zero dividends.
7. **Close the position.** Aim to exit five sessions after the entry. A margin breach can trigger an earlier close. If the exit quote is unavailable, carry forward the last mark and wait for a usable quote. A final buffer prevents new positions near the end of the sample.

The [simulation](src/volt/execution/simulation.py) calculates a daily ledger. A separate [execution audit](src/volt/execution/audit.py) reconstructs fills and checks cash flows against the ledger.

### A worked example from the first SPX trade

On January 4, 2021, the index was at 3,701.38. The estimated forward was 3,698.87. VOLT selected the 3,700 strike with a February 1 expiry, 28 days away.

| Observation | Value |
| --- | ---: |
| Call midpoint | 83.895 |
| Put midpoint | 83.745 |
| Average midpoint IV | 20.51% |
| Trailing forecast | 9.50% |
| Gap | −11.01 volatility points |
| Decision | Sell one straddle |

The forecast was far below the implied volatility. The entry check estimated $94,677.54 of margin and a worst-case loss of $13,791.14 across its four scenarios. The loss was below the roughly $20,000 limit. The order passed.

On January 5, the simulation sold the call at 93.00 and the put at 68.50. On January 12, it bought back the same contracts at 139.40 and 34.20.

```text
Premium received = (93.00 + 68.50) × 100    = $16,150
Buyback cost     = (139.40 + 34.20) × 100  = $17,360
Option loss at executable prices          =  $1,210
```

The midpoint loss was $1,059.50. Crossing the spread cost another $150.50, which reconciles the midpoint loss to the $1,210 loss at executable prices.

| Component | Contribution |
| --- | ---: |
| Option P&L at midpoints | −$1,059.50 |
| Hedge P&L | +$114.99 |
| Bid–ask spreads | −$150.50 |
| Commissions | −$6.00 |
| Hedge trading costs | −$37.22 |
| Financing relative to cash | −$1.54 |
| **Trade P&L relative to cash** | **−$1,139.76** |

The total uses unrounded values. The hedge softened the loss, but the call became much more expensive to buy back. The trade illustrates why a large forecast gap is insufficient on its own.

![VOLT trade journal with historical SPX positions](docs/results/journal.png)

[Inspect the trade journal](https://volt-research.vercel.app/#trades)

## 10. Results

<a id="evidence-checks"></a>

### Reconcile both accounts

![SPX performance review](docs/results/checks.svg)

Follow a position from the journal to the daily ledger. The journal counts completed trades. The ledger also includes days when cash earns interest. Compare both accounts on the same final date to measure the cost of choosing the strategy.

### The SPX evaluation

| Metric | 2021–2023 result | What it means |
| --- | ---: | --- |
| Starting capital | $1,000,000 | Same initial amount for the strategy and cash |
| Final account value | $1,045,290.88 | Includes interest earned during the simulation |
| Final cash benchmark | $1,070,573.83 | A separate account compounding at the prior Treasury rate |
| Difference at the end | **−$25,282.95** | How far the trading account finished behind cash |
| Annualized return | 1.49% | Compounded strategy return |
| Annualized cash return | 2.31% | Compounded benchmark return |
| Annualized excess return | **−0.793%** | Average daily return above cash multiplied by 252 |
| Excess-return Sharpe ratio | −0.681 | Average excess return relative to its variability |
| Maximum drawdown | 1.95% | Largest fall from a previous equity peak |
| Peak margin | 25.30% | Highest modeled margin as a share of equity |
| Profitable trades | 27 of 60 | 45% of trades made money relative to cash |

The difference between the two compounded annual returns is approximately −0.82 percentage points. The reported −0.793% uses daily excess returns and arithmetic annualization. These are two different calculations.

### Where the money came from

| Component | Total |
| --- | ---: |
| Option movements at midpoints | −$18,080.50 |
| Hedge gains | +$17,444.69 |
| **Options and hedge before costs** | **−$635.81** |
| Bid–ask spreads | −$20,638.50 |
| Commissions | −$360.00 |
| Hedge turnover | −$2,038.36 |
| **Total trading costs** | **−$23,036.86** |
| Interest on cash | +$68,963.55 |
| **Net account gain** | **+$45,290.88** |

The account grew because interest exceeded the losses and trading costs. The spread accounted for about 90% of total trading costs. The 42 short trades lost $7,582.72 relative to cash. The 18 long trades lost $16,224.22.

### Why two measures of the shortfall appear

The sum of the trade journal's P&L is **−$23,806.94**. It subtracts the interest that could have been earned on the strategy's own opening equity each day. The **−$25,282.95** terminal difference uses a separate cash account that compounds on its own balance. Once the balances diverge, the daily interest amounts differ too.

### Checks that challenged the strategy

| Test | Trades | Annualized excess | Maximum drawdown |
| --- | ---: | ---: | ---: |
| Selected rule | 60 | −0.793% | 1.95% |
| Double trading costs | 60 | −1.652% | 3.38% |
| Two-session entry delay | 60 | −0.919% | 1.31% |
| Hedge every other session | 60 | −1.012% | 2.66% |
| No hedge | 60 | −1.542% | 4.37% |
| Always buy eligible straddles | 74 | −1.889% | 3.51% |
| Always sell eligible straddles | 74 | −0.017% | 1.92% |
| Cash | 0 | 0.000% | 0.00% |

The daily hedge helped relative to the unhedged version. Always selling came closest to cash, but its estimated excess return was still negative. I kept the original selection rule for the evaluation.

[Full SPX comparison](docs/results/spx.csv)

### How much confidence should we place in the result?

Daily returns can be related across a trade. To preserve some of that dependence, VOLT resamples ten-session blocks of daily excess returns 2,000 times. The 95% interval for annual excess return runs from **−1.857% to +0.211%**. It includes zero. The sample does not establish a reliable advantage over cash.

| Requirement for advancing to paper trading | Outcome |
| --- | --- |
| Positive annual excess return | Failed |
| Lower end of the 95% interval above zero | Failed |
| Drawdown within 10% | Passed |
| Positive excess return with twice the trading costs | Failed |

The strategy passed one of four requirements. The separate paper replay in the dashboard is a historical example of order handling.

### What the risk estimates revealed

A delta hedge can reduce exposure to a small price move while leaving the position sensitive to a volatility jump or a large move. I compared several one-day loss estimates at each entry using the preceding 252 available pairs of SPX returns and VIX changes.

| Risk measure | Median across entries |
| --- | ---: |
| 99% delta-normal value at risk | $1,262 |
| 99% parametric value at risk using price and volatility changes | $4,371 |
| 99% historical value at risk with full repricing | $6,029 |
| Historical expected shortfall | $8,459 |
| 99% Monte Carlo value at risk using 10,000 simulated shocks | $4,996 |
| Monte Carlo expected shortfall | $5,900 |
| Worst loss across four stress scenarios | $15,088 |

Value at risk estimates a loss threshold. Expected shortfall averages losses in the tail beyond that threshold. Here the delta-only estimate was much smaller than the full repricing estimates. That difference is why the [risk module](src/volt/risk/analysis.py) also examines volatility shocks, changing option sensitivities and the moves that would trigger a 2% loss.

## 11. Would the idea work elsewhere?

### Transferring the rule to ETFs

I applied the 21-session forecast and one-point threshold to three exchange-traded funds in 2024–2025. These studies use the nearest strike to spot and the average of the vendor's call and put IVs. SPY and QQQ use share hedges and recorded dividends. IWM has incomplete dividend and split information, so its strategy uses price returns and no hedge.

| Market | Exposure | Trades | Annual excess | 95% interval |
| --- | --- | ---: | ---: | ---: |
| SPY | S&P 500 | 47 | +0.003% | −0.352% to +0.531% |
| QQQ | Nasdaq-100 | 45 | −0.162% | −0.373% to +0.074% |
| IWM | Russell 2000 | 46 | +0.010% | −0.201% to +0.159% |

All three intervals include zero. The small positive estimates for SPY and IWM are difficult to distinguish from noise, and the different hedge treatment limits direct comparisons.

[ETF study](docs/results/etf.csv)

### Putting the three markets into one account

The [portfolio simulation](src/volt/portfolio/account.py) combines the trailing and EWMA volatility forecasts with equal weights. It uses a shared cash balance, one straddle per instrument, a 50% aggregate margin limit, a one-third allocation ceiling per symbol and a 2% aggregate stress budget at entry.

Across 490 shared sessions in 2024–2025, the account recorded 624 fills and held up to three positions at once. It finished at **$1,092,728.99** versus **$1,097,725.76** for cash. The difference was **−$4,996.77**. A checkpoint stores the open positions and pending orders so the account can resume from a saved state.

### Trying different option structures

I also tested four ways of combining SPX options in 2015–2020. The studies use next-session entry, five-session exits and observed bid and ask prices. They allow overlapping positions and include only complete quote pairs. Their dollar totals exclude hedging and financing.

| Structure | What it tests | Trades | Gross P&L | Costs | Net P&L |
| --- | --- | ---: | ---: | ---: | ---: |
| Vertical | Buy a near-spot call and sell a higher-strike call | 305 | $38,024 | $62,152 | −$24,128 |
| Calendar | Buy a longer-dated call and sell a shorter-dated call at the same strike | 303 | $3,462 | $77,675 | −$74,213 |
| Butterfly | Buy two outer calls and sell two center calls | 304 | −$7,274 | $153,533 | −$160,807 |
| Skew | Buy a put near 97% of spot and sell a call near 103% | 305 | −$107,443 | $42,088 | −$149,531 |

The vertical and calendar spreads earned positive gross P&L. Costs erased those gains. These are exploratory comparisons because a missing quote can remove a trade from the sample.

[Spread results](docs/results/spreads.csv)

### Looking beyond SPX options

The [cross-market study](src/volt/research/cross_market.py) asks whether volatility in gold, oil, emerging markets or Apple tends to move back toward its usual relationship with VIX. It compares the log ratio of each index to VIX with the preceding 252 paired sessions. A signal occurs when the ratio is more than two standard deviations from its historical mean. The study measures the next five paired sessions after a one-session delay.

The correlation and dispersion study uses COR1M, COR3M and DSPX. It examines the relationship between changes in implied correlation and changes in dispersion. These series describe index movements. Testing an actual dispersion trade would require constituent option chains and historical index weights.

[Dispersion summary](docs/results/dispersion.csv)

## 12. What remains uncertain

- **The strategy has a small sample.** Sixty SPX trades provide limited evidence about rare events. A few large losses can materially change the result.
- **The forecast horizon differs from the holding period.** A 30-day option can become more expensive in five days even if the full-month volatility forecast is accurate.
- **The hedge is a model.** SPX uses fractional index units and zero dividends. A tradable hedge would introduce its own price, financing and execution differences.
- **End-of-day quotes have limits.** The simulation uses displayed prices and size checks. It cannot reconstruct intraday order queues or guarantee execution at those prices.
- **Missing quotes affect timing.** The evaluation recorded five missing marks, two dates without an eligible quote and one deferred exit. A carried-forward price can temporarily hide a loss.
- **Settlement identifiers are absent.** The expiry filter reduces ambiguity. A hold-to-expiry strategy would need verified contract identifiers and settlement values.
- **The risk estimates depend on assumptions.** Changes in VIX stand in for changes in the selected option's IV. A parallel volatility shift can miss changes in the shape of the surface.
- **The evaluation has been inspected.** The calendar correction means a later period would be needed for a genuinely fresh test.

The evidence supports a narrow conclusion. **The tested rule did not earn a reliable return above cash after costs.** The pricing and forecasting studies still show how well the models fit quotes and how their errors change with market conditions.

## 13. The code in brief

The [research pipeline](src/volt/orchestration/pipeline.py) passes the output of each stage to the next. It records the run configuration, input and code hashes, stage events and a file manifest. This lets a reviewer trace a result back to the inputs that produced it.

| File | Job |
| --- | --- |
| [`scripts/prepare/prepare_data.py`](scripts/prepare/prepare_data.py) | Validate raw files, convert to Parquet and build the daily reference table |
| [`scripts/prepare/prepare_straddle_quotes.py`](scripts/prepare/prepare_straddle_quotes.py) | Produce an independent nearest-strike table and quote-quality report |
| [`src/volt/marketdata/spx.py`](src/volt/marketdata/spx.py) | Build sessions, filter the chain and select the daily SPX pair |
| [`src/volt/marketdata/etf.py`](src/volt/marketdata/etf.py) | Match ETF calls and puts, align dividends and interest rates |
| [`src/volt/pricing/models.py`](src/volt/pricing/models.py) | Price options, solve for implied volatility and calculate sensitivities |
| [`src/volt/pricing/contracts.py`](src/volt/pricing/contracts.py) | Represent contracts, discount curves and settlement rules |
| [`src/volt/volatility/forecast.py`](src/volt/volatility/forecast.py) | Fit rolling forecasts and score future realized variance |
| [`src/volt/volatility/surface.py`](src/volt/volatility/surface.py) | Calibrate SABR and Heston and check held-out strikes |
| [`src/volt/volatility/diagnostics.py`](src/volt/volatility/diagnostics.py) | Compute IV rank, percentile, term structure, skew and calibration residuals |
| [`src/volt/risk/orders.py`](src/volt/risk/orders.py) | Check entry timing, quote quality, margin and stress capacity |
| [`src/volt/execution/simulation.py`](src/volt/execution/simulation.py) | Track options, hedges, interest, costs and equity by session |
| [`src/volt/execution/audit.py`](src/volt/execution/audit.py) | Reconstruct fills and check the ledger independently |
| [`src/volt/risk/analysis.py`](src/volt/risk/analysis.py) | Estimate one-day losses, stress scenarios and option exposures |
| [`src/volt/research/`](src/volt/research/) | Run the ETF, cross-market, spread and forecast-horizon studies |
| [`src/volt/portfolio/account.py`](src/volt/portfolio/account.py) | Manage the shared portfolio and save checkpoints |
| [`src/volt/orchestration/supervisor.py`](src/volt/orchestration/supervisor.py) | Record stage progress, run history and the promotion decision |
| [`src/volt/reporting/dashboard.py`](src/volt/reporting/dashboard.py) | Build the offline dashboard from saved tables |
| [`src/volt/website/`](src/volt/website/) | Provide the interactive charts, trade journal and pricing calculator |
| [`src/volt/api/service.py`](src/volt/api/service.py) | Serve local prices and research results as JSON |
| [`scripts/publish/build.py`](scripts/publish/build.py) | Generate the hosted dashboard with selected research outputs |
| [`tests/`](tests/) | Check pricing, order handling, simulation, accounting and output integrity |

### How to follow one decision through the system

The [live dashboard](https://volt-research.vercel.app/#about) opens with a walkthrough. Choose **Inspect this trade** to see the January 2021 example. The trade journal also lets you filter by position and inspect the prices and P&L for each trade.

After a full local run, the corresponding files are under `results/`.

1. Find January 4, 2021 in `05_spx/signals.csv` to see the forecast, implied volatility and direction.
2. Check January 5 in `06_risk/order_decisions.csv` for the entry decision and stress estimate.
3. Match both dates of execution in `05_spx/execution_audit.csv` using strike 3,700 and expiry February 1.
4. Follow the daily cash balance, hedge and option marks in `05_spx/strategy_ledger.csv`.
5. Compare the total in `05_spx/trades.csv` with the risk estimates in `06_risk/entry_risk.csv`.

The [architecture guide](docs/ARCHITECTURE.md) describes how these pieces fit together. The [results guide](docs/RESULTS.md) maps each generated directory to its contents.

## 14. Words to remember

| Term | Plain meaning |
| --- | --- |
| SPX | The S&P 500 index symbol used for the options study |
| Strike | The index level used to determine the option payoff |
| Premium | The price paid for an option |
| Bid and ask | The price a seller receives and the price a buyer pays |
| Spread | The gap between the ask and bid |
| Straddle | A call and a put at the same strike and expiry |
| Forward | The future delivery level implied by current prices and financing |
| Volatility | The typical size of price movements |
| Variance | Volatility squared |
| Implied volatility | The volatility that makes a model reproduce the quoted option price |
| Realized volatility | Volatility calculated from movements that actually occurred |
| VIX | A measure of the market's expected 30-day S&P 500 volatility |
| Delta | How much an option price changes for a small move in the underlying |
| Gamma | How quickly delta changes as the underlying moves |
| Vega | How sensitive the option price is to a change in volatility |
| Theta | How the option price changes as time passes |
| Calibration | Choosing model parameters that fit observed prices |
| Look-ahead bias | Using information that would have been unavailable when making a decision |
| Excess return | The strategy return above the cash benchmark |
| Sharpe ratio | Average excess return divided by its variability, annualized here |
| Drawdown | The decline from a previous equity peak |
| Value at risk | A modeled loss threshold for a stated horizon and confidence level |
| Expected shortfall | The average loss in the tail beyond that threshold |

> The most important result was the difference between a profitable-looking account and a profitable trading rule. Tracking interest, spreads and hedging separately showed where the gain actually came from.

## Run it

### Try the code without market files

Use Python 3.11 and run these commands from the repository root. The package uses NumPy, pandas, SciPy and PyArrow. The optional development dependencies include QuantLib for the independent pricing comparisons.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python examples/quickstart.py
python -m unittest discover -s tests
```

The quickstart calculates a European option price, recovers its implied volatility and reports sensitivities. With QuantLib installed, 22 checks run without market files. Five release checks require a completed research run. The [GitHub Actions workflow](.github/workflows/research.yml) runs the data-independent suite.

### Reproduce the historical study

Use the [data guide](docs/DATA.md) to place the original files under `data/`. The full experiment also needs the ETF files, extended rates and index closes, and seven Cboe index histories. The pipeline checks for 22 required inputs before starting.

```bash
python scripts/prepare/prepare_data.py
python scripts/prepare/prepare_straddle_quotes.py
python -m volt.run
python -m unittest discover -s tests
```

The first two commands prepare the source data. The research run builds the study tables, generates the offline dashboard and records checksums. The five additional tests verify hashes, daily accounting, ETF and spread fills, and the portfolio replay. All 27 tests passed on the completed local study.

The original data snapshots matter. A newer FRED download can have different historical coverage. The [methodology](docs/METHODOLOGY.md) documents the periods used here.

### Explore the results locally

Open `results/09_reports/dashboard.html` in a browser. To refresh the dashboard from the saved tables, run `python -m volt.report`.

For the read-only API, start the server in one terminal.

```bash
python -m volt.api
```

In a second terminal, request a European call price using decimal inputs for volatility and rates.

```bash
curl 'http://127.0.0.1:8765/v1/price?model=bsm&side=call&price=100&strike=105&years=1&volatility=0.2&rate=0.03&yield=0.01'
```

The pricing endpoint works without market files. The research endpoints use saved results. The [API guide](docs/ARCHITECTURE.md#research-api) explains the available routes.

To build the public website from a completed study, run `python -m scripts.publish.build`. The deployable files are in `scripts/publish/public/`. The public build omits the raw downloads, local file previews and private run history.

### Check the dashboard in a browser

After generating the results, use Playwright to check the walkthrough, the payoff calculator, chart interactions, trade details and downloads at three screen sizes. The public test reads the static build locally.

```bash
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/check-website.cjs
node tests/check-website.cjs --public
```

The project walkthrough lives in `src/volt/website/about/`. Its chapter text, interactive graphics and layout are separate from the research views. Chart explanations live in `src/volt/website/core/explanations.js`. The offline and hosted versions use the same source files.

## Repository layout

```text
.
├── .github/workflows/       Automated checks
├── docs/                    Methodology, architecture and data guide
│   └── results/             Seven aggregate CSV tables from the study
├── examples/                Pricing quickstart
├── scripts/
│   ├── prepare/             Raw data conversion and quote checks
│   └── publish/             Public website builder
├── src/volt/
│   ├── marketdata/          SPX, ETF and Cboe readers
│   ├── pricing/             Option models and independent benchmarks
│   ├── volatility/          Forecasting, calibration and diagnostics
│   ├── execution/           Simulated trades and reconciliation
│   ├── risk/                Order limits, loss estimates and stress tests
│   ├── portfolio/           Shared account and checkpoints
│   ├── research/            Comparative studies
│   ├── orchestration/       Pipeline and run history
│   ├── reporting/           Offline report generation
│   ├── website/             Shared web interface
│   │   ├── about/           Guided project walkthrough and payoff simulator
│   │   ├── core/            Navigation, chart rendering, explanations and exports
│   │   └── views/           Market, portfolio, pricing, risk and research screens
│   └── api/                 Local read-only service
├── tests/                   Unit and release checks
├── pyproject.toml           Package metadata and dependencies
└── LICENSE                  MIT license for the code
```

The local `data/`, `results/`, generated website and virtual environment are excluded by [`.gitignore`](.gitignore). The [MIT license](LICENSE) applies to the project code. The market data retains its providers' terms.
