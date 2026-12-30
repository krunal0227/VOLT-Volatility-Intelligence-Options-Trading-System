"""Independently reconstruct fills and financing from the market snapshots."""
import numpy as np
import pandas as pd
from volt.execution.simulation import CAPITAL, MULTIPLIER, FEE, HEDGE_COST


def check(actual, expected, label):
    if not np.allclose(actual, expected, rtol=0, atol=1e-5):
        raise ArithmeticError(f"Failed reconciliation for {label}")


def reconcile(ledger, trades, quotes, daily):
    dates = ledger.date
    cash = CAPITAL
    account = ledger.set_index("date")
    fills = []
    for trade in trades.itertuples():
        if not trade.signal_date < trade.entry < trade.exit < trade.expiry:
            raise ValueError("Invalid trade chronology")
        span = account.loc[trade.entry:trade.exit]
        units = trade.direction*MULTIPLIER
        prices = []
        for date,side in ((trade.entry,1),(trade.exit,-1)):
            quote = quotes[date,trade.expiry,trade.strike]
            if not quote.valid:
                raise ValueError("Invalid execution quote")
            trade_side = "ASK" if units*side>0 else "BID"
            call = getattr(quote,"C_"+trade_side)
            put = getattr(quote,"P_"+trade_side)
            prices.append(call+put)
            fills.append(dict(date=date,expiry=trade.expiry,strike=trade.strike,
                              side="buy" if units*side>0 else "sell",call=call,put=put,
                              option_cashflow=-side*units*(call+put)))
        check(units*(prices[1]-prices[0]),span.option_pnl.sum()-span.spread_cost.sum(),"option fills")
        check(span.commission.sum(),4*FEE,"commissions")
        check(trade.pnl,trade.account_change-span.benchmark_interest.sum(),"trade excess P&L")
    fills = pd.DataFrame(fills,columns=["date","expiry","strike","side","call","put","option_cashflow"])
    if fills.date.duplicated().any():
        raise ValueError("Multiple entries or exits on the same day")
    flows = fills.set_index("date").option_cashflow.reindex(dates,fill_value=0)
    hedge = 0
    prior = dates.iloc[0]
    for row,flow in zip(ledger.itertuples(),flows):
        rate = daily.at[row.date,"rate"]
        interest = cash*np.expm1(rate*(row.date-prior).days/365)
        change = row.hedge-hedge
        hedge_flow = change*daily.at[row.date,"spot"] if change else 0
        check(row.hedge_cost,abs(hedge_flow)*HEDGE_COST,"hedge costs")
        check(row.interest,interest,"interest")
        cash += interest+flow-hedge_flow-abs(hedge_flow)*HEDGE_COST-row.commission+hedge*daily.loc[row.date].get("dividend",0.)
        check(cash,row.closing_cash,"cash balance")
        hedge,prior = row.hedge,row.date
    check(cash,ledger.equity.iloc[-1],"terminal equity")
    total = trades.pnl.sum() if not trades.empty else 0.
    check(total,cash-CAPITAL-ledger.benchmark_interest.sum(),"total excess P&L")
    return fills
