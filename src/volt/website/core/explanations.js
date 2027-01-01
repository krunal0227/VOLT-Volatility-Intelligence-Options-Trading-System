const explanations = {
  projectEquity:"The solid line includes options, hedges, costs and interest. The dashed line tracks interest alone.",
  equity:"Each line shows the value of the original $1 million account. A gap below cash means trading reduced wealth. The year filter changes the chart only. The summary covers the full test.",
  drawdown:"Each point measures the fall from the strategy’s highest value so far. Zero means a new or matched peak. A deeper dip means a larger loss from that peak.",
  excess:"Subtract the cash account from the strategy account on each date. Below zero means cash was ahead. The final point is the dollar difference at the end of the test.",
  vol:"The solid line comes from option quotes. The dashed line uses recent index returns. A gap above one volatility point can trigger a trade on a weekly decision date. Breaks indicate missing estimates.",
  smile:"Each point is a different strike for one expiry. The curves show implied volatility from market quotes and the SABR fit. A gap is a fitting error. The table compares Heston call prices with observed midpoints.",
  riskChart:"For each entry, the solid line shows the estimated one-day loss threshold at 99% confidence. The dashed line averages losses in the worst tail. These are estimates from past shocks.",
  bookEquity:"The solid line includes all three ETFs in one account. The dashed line shows what the same starting capital would have earned in cash. The gap measures the impact of trading.",
  rankPlot:"The solid line shows implied volatility near the forward. The dashed line marks the highest value in the last 252 sessions. A wide gap means today’s estimate is well below that peak."
};
const reading = {
  "P&L breakdown":"Interest, option movements and hedge gains add to the balance. Trading costs reduce it. Bar lengths compare the size of each contribution.",
  "Trade history":"Long means buying both options. Short means selling both. P&L measures the result after costs and financing relative to cash. Open a trade to see the original signal and both fills.",
  "Skipped orders and missing marks":"A missing mark means the last quote was carried forward. A deferred exit means the position stayed open until a valid quote arrived.",
  "Strategy comparison":"Excess is the average daily return above cash, annualized. An interval spanning zero leaves the direction uncertain. Sharpe compares excess return with its variability.",
  "ETF transfer test":"The same rule was tested on three funds. The intervals all span zero, including the two funds with small positive estimates.",
  "SPX validation · 2015–2020":"The highest Sharpe ratio determined the rule used in the later test. All nine candidates had negative excess returns.",
  "SPX spread studies · 2015–2020":"Gross measures the change in option midpoints. Net subtracts spreads and commissions. The calendar and vertical gains disappeared after costs.",
  "SPX · 2021–2023":"Lower scores indicate better variance forecasts. The option-implied estimate had the lowest absolute error in both regimes. High VIX means 25 or higher.",
  "VIX · 2024–2025":"VIX had the lowest QLIKE score in both regimes. GARCH had the lowest absolute error in quiet markets. QLIKE penalizes underestimating large movements.",
  "Forecast horizon · 2015–2020":"Compare the two rows for each model. The question is whether forecasting a week or a month better explains the movement during the trade.",
  "Cross-market volatility":"Rich means the volatility ratio to VIX was unusually high. Cheap means it was unusually low. Reverted counts the fraction of signals that moved back toward normal.",
  "Implied correlation and dispersion":"Correlation measures how closely stocks move together. Dispersion measures how widely their returns differ. The last column compares daily changes in the two measures.",
  "Numerical convergence":"Smaller errors indicate estimates closer to the benchmark. Compare resolutions within the same model and option type.",
  "Risk by entry":"The delta-only estimate focuses on small index moves. Full repricing also captures changing option values as volatility and time move. Compare the estimates for the same date.",
  "Independent pricing checks":"Each row compares the same contract under two implementations. A small difference checks the calculations under fixed inputs.",
  "Path simulation":"European options use the final price. Asian options use the average along the path. Standard error measures uncertainty from the finite number of simulations.",
  "Greek validation":"Greeks describe how prices respond to changes in inputs. The numerical column estimates each sensitivity by changing an input slightly and repricing.",
  "Order decisions · SPX":"The trade proceeds when the required margin fits available capital and the modeled stress loss is within the 2% budget.",
  "Paper order replay":"This example holds the entry hedge fixed. The cash balance includes the premium and hedge transactions. The account also holds the open position until exit.",
  "Execution costs":"Doubling costs tests how sensitive the same trading rule is to more expensive execution. Compare the two excess returns.",
  "Market coverage":"These are the dates used for each instrument’s trading evaluation. Earlier observations provide history for the models.",
  "Results library":"Search by name or filter by study. Preview the first rows to check the fields before downloading the full table.",
  "Data sources":"OptionsDX supplied the SPX chain. Cboe supplied volatility indices. FRED supplied Treasury yields and index closes. The ETF options came from the Dubach dataset."
};
const explain = copy => '<p class="reading">'+copy+'</p>';
