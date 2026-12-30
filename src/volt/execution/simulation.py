"""Daily cash ledger with delayed fills and fixed contract identifiers."""
import numpy as np
import pandas as pd
from volt.pricing.models import greeks
from volt.risk.orders import Order, approve, Limits

CAPITAL = 1_000_000
MULTIPLIER = 100
FEE = 1.50
HEDGE_COST = 0.0001
STRESS_LIMIT = 0.02
DRAWDOWN_LIMIT = 0.10


def simulate(daily, selected, quotes, signal, start, end, delay=1, cost=1, frequency=1, hedged=True,
             decisions=None,limits=Limits(STRESS_LIMIT)):
    if delay<1 or frequency<1 or cost<0:
        raise ValueError("Invalid execution settings")
    dates = daily.index[(daily.index.year>=start)&(daily.index.year<=end)]
    cash = equity = CAPITAL
    position = order = None
    hedge = 0
    rows, trades, skips = [], [], []
    previous = None
    first_sessions = daily.week.ne(daily.week.shift())
    for i,date in enumerate(dates):
        session = daily.loc[date]
        rate = session.rate
        spot = session.spot
        elapsed = (date-dates[i-1]).days if i else 0
        interest = cash*np.expm1(rate*elapsed/365)
        cash += interest
        dividend = hedge*session.get("dividend",0.)
        cash += dividend
        option_pnl = hedge_pnl = fees = turnover = gamma = theta = vega = 0.
        spread_cost = commission = hedge_cost = 0.
        opening_cash = cash-interest-dividend
        cash_benchmark = equity*np.expm1(rate*elapsed/365)
        mark_date = None
        entry_vol = np.nan
        margin = 0.
        action = ""
        if position:
            key = (date,position["expiry"],position["strike"])
            quote = quotes.get(key)
            if quote is None or not quote.valid:
                skips.append((date,"missing mark"))
                quote = previous
            if np.isfinite(spot):
                hedge_pnl = hedge*(spot-position["last_spot"])
                position["last_spot"] = spot
            option_pnl = position["units"]*(quote.mid-previous.mid)
            if quote is not previous:
                for side in (1,-1):
                    g = greeks(previous.UNDERLYING_LAST,previous.STRIKE,previous.days/365,
                               rate,0,previous.vol,side)
                    gamma += position["units"]*g["gamma"]*(quote.UNDERLYING_LAST-previous.UNDERLYING_LAST)**2/2
                    theta += position["units"]*g["theta"]*(quote.days-previous.days)/-365
                    vega += position["units"]*g["vega"]*(quote.vol-previous.vol)
            margin = abs(hedge)*position["last_spot"]*.5 + (
                (quote.mid+.2*position["last_spot"])*MULTIPLIER if position["units"]<0 else 0)
            if i>=position["exit"] or margin>equity:
                if quote is previous:
                    skips.append((date,"deferred exit"))
                else:
                    units = position["units"]
                    spread_cost = cost*abs(units)*quote.spread/2
                    commission = cost*2*FEE
                    hedge_cost = cost*abs(hedge)*spot*HEDGE_COST
                    fees = spread_cost+commission+hedge_cost
                    turnover = abs(units)*quote.mid+abs(hedge)*spot
                    cash += units*quote.mid+hedge*spot-fees
                    trades.append(dict(entry=position["entry"],exit=date,signal_date=position["signal_date"],
                                       expiry=position["expiry"],strike=position["strike"],direction=units/100,
                                       account_change=cash-position["initial"],entry_mid=position["entry_mid"],exit_mid=quote.mid))
                    hedge = margin = 0
                    position = None
                    action = "exit"
            elif np.isfinite(spot) and (i-position["entry_index"])%frequency==0:
                target = -position["units"]*previous.delta if hedged else 0
                turnover = abs(target-hedge)*spot
                hedge_cost = fees = cost*turnover*HEDGE_COST
                cash -= (target-hedge)*spot+fees
                hedge = target
            previous = quote
        if order and i==order.fill:
            key = (date,order.expiry,order.strike)
            quote = quotes.get(key)
            units = order.direction*MULTIPLIER
            decision = approve(order,quote,date,cash,rate,spot,hedged,limits)
            if decisions is not None:
                decisions.append(dict(date=date,signal_date=order.signal_date,expiry=order.expiry,
                                      strike=order.strike,direction=order.direction,capital=cash,
                                      approved=decision.approved,reason=decision.reason,hedge=decision.hedge,
                                      margin=decision.margin,stress_loss=decision.stress_loss,
                                      contracts=decision.contracts))
            if not decision.approved:
                skips.append((date,decision.reason))
            else:
                target = decision.hedge
                spread_cost = cost*MULTIPLIER*quote.spread/2
                commission = cost*2*FEE
                hedge_cost = cost*abs(target)*spot*HEDGE_COST
                fees = spread_cost+commission+hedge_cost
                entry_vol = quote.vol
                turnover = MULTIPLIER*quote.mid+abs(target)*spot
                position = dict(signal_date=order.signal_date,expiry=order.expiry,strike=order.strike,
                                units=units,entry=date,entry_index=i,exit=i+5,
                                initial=opening_cash,entry_mid=quote.mid,last_spot=spot)
                cash -= units*quote.mid+target*spot+fees
                hedge,previous,margin = target,quote,decision.margin
                action = "entry"
            order = None
        value = cash+(position["units"]*previous.mid+hedge*position["last_spot"] if position else 0)
        hedge_pnl += dividend
        if abs(value-equity-interest-option_pnl-hedge_pnl+fees)>1e-5:
            raise ArithmeticError(f"Ledger mismatch {date}")
        if position:
            mark_date = previous.QUOTE_DATE
        rows.append(dict(date=date,equity=value,return_net=value/equity-1,
                         opening_cash=opening_cash,closing_cash=cash,benchmark_interest=cash_benchmark,dividend=dividend,
                         financing=interest-cash_benchmark,spread_cost=spread_cost,commission=commission,
                         hedge_cost=hedge_cost,mark_date=mark_date,entry_vol=entry_vol,
                         cash_return=np.expm1(rate*elapsed/365),interest=interest,option_pnl=option_pnl,
                         hedge_pnl=hedge_pnl,fees=fees,turnover=turnover,margin=margin,
                         gamma=gamma,theta=theta,vega=vega,residual=option_pnl-gamma-theta-vega,
                         action=action,hedge=hedge,delta=hedge+position["units"]*previous.delta if position else 0))
        equity = value
        if first_sessions.at[date] and not position and not order and i+delay+10<len(dates):
            chosen = selected.loc[date]
            direction = signal.at[date]
            if pd.isna(chosen.STRIKE):
                skips.append((date,"no eligible quote"))
            elif np.isfinite(direction) and direction:
                order = Order(signal_date=date,expiry=chosen.EXPIRE_DATE,strike=chosen.STRIKE,
                             direction=direction,delta=chosen.delta,fill=i+delay)
    if position:
        raise RuntimeError(f"Unresolved final position {position}")
    ledger = pd.DataFrame(rows)
    history = pd.DataFrame(trades,columns=["entry","exit","signal_date","expiry","strike","direction",
                                           "account_change","entry_mid","exit_mid"])
    if not history.empty:
        by_day = ledger.set_index("date")
        components = ["option_pnl","hedge_pnl","spread_cost","commission","hedge_cost","financing"]
        for i,trade in history.iterrows():
            period = by_day.loc[trade.entry:trade.exit]
            history.loc[i,components] = period[components].sum()
            history.loc[i,"pnl"] = (period.option_pnl+period.hedge_pnl-period.fees+period.financing).sum()
    return ledger,history,pd.DataFrame(skips,columns=["date","reason"])


def metrics(ledger,trades):
    excess = ledger.return_net-ledger.cash_return
    excess = excess.mask(excess.abs()<1e-12,0.)
    equity = ledger.equity
    returns = ledger.return_net
    drawdown = equity/equity.cummax()-1
    tail = returns[returns<=returns.quantile(.05)]
    rng = np.random.default_rng(42)
    starts = rng.integers(0,len(excess),size=(2000,int(np.ceil(len(excess)/10))))
    blocks = (starts[:,:,None]+np.arange(10))%len(excess)
    boot = excess.to_numpy()[blocks].reshape(2000,-1)[:,:len(excess)].mean(axis=1)*252
    return dict(trades=len(trades),annual_return=(equity.iloc[-1]/CAPITAL)**(252/len(equity))-1,
                annual_excess=excess.mean()*252,sharpe=excess.mean()/excess.std()*np.sqrt(252) if excess.std()>0 else np.nan,
                max_drawdown=drawdown.min(),expected_shortfall=-tail.mean(),
                turnover=ledger.turnover.sum()/CAPITAL,peak_margin=(ledger.margin/equity).max(),
                ci_low=np.quantile(boot,.025),ci_high=np.quantile(boot,.975),
                net_dollars=equity.iloc[-1]-CAPITAL,top_five_days=excess.nlargest(5).sum(),
                **ledger[["option_pnl","hedge_pnl","fees","interest","gamma","theta","vega","residual"]].sum().to_dict())
