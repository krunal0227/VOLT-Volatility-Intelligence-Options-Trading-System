"""Multi-instrument paper account. Every session consumes only that day's marks."""
from dataclasses import dataclass, asdict
from math import exp, isfinite
import json
import numpy as np
import pandas as pd
from volt.risk.orders import Order, Limits, approve, stress
from volt.execution.simulation import CAPITAL, FEE, HEDGE_COST, MULTIPLIER
from volt.layout import RESULTS

OUT = RESULTS/"11_portfolio"
SYMBOLS = ("SPY","QQQ","IWM")


@dataclass
class Position:
    symbol: str
    entry: str
    expiry: str
    strike: float
    units: int
    hedge: float
    spot: float
    mid: float
    delta: float
    margin: float
    stress: float
    age: int = 0


class Account:
    """One position per symbol, with pooled cash and a shared stress budget."""
    def __init__(self,capital=CAPITAL,limits=Limits(.02,.5,3)):
        if not isfinite(capital) or capital<=0:
            raise ValueError("Invalid initial cash")
        self.cash = capital
        self.benchmark = capital
        self.limits = limits
        self.positions = {}
        self.pending = {}
        self.previous = None
        self.session = 0
        self.fills,self.orders,self.ledger,self.marks = [],[],[],[]

    def equity(self):
        return self.cash+sum(p.mid*p.units+p.spot*p.hedge for p in self.positions.values())

    def fill(self,date,p,quote,units,hedge,action):
        side = "ASK" if units>0 else "BID"
        call,put = getattr(quote,"C_"+side),getattr(quote,"P_"+side)
        fees = (2*FEE if units else 0)+abs(hedge)*p.spot*HEDGE_COST
        flow = -units*(call+put)-hedge*p.spot-fees
        self.cash += flow
        self.fills.append(dict(date=date,symbol=p.symbol,action=action,expiry=p.expiry,strike=p.strike,
                               contracts=units/MULTIPLIER,call=call if units else None,
                               put=put if units else None,hedge_change=hedge,spot=p.spot,
                               fees=fees,cashflow=flow,cash=self.cash))

    def step(self,date,rate,markets,signals,quotes):
        if self.previous is not None and date<=self.previous:
            raise ValueError("Sessions must be strictly increasing")
        if not isfinite(rate) or any(not isfinite(m.spot) or m.spot<=0 for m in markets.values()):
            raise ValueError("Invalid session")
        elapsed = (date-self.previous).days if self.previous is not None else 0
        growth = exp(rate*elapsed/365)
        self.benchmark *= growth
        interest = self.cash*(growth-1)
        self.cash += interest
        dividends = 0.
        for symbol,p in list(self.positions.items()):
            session = markets[symbol]
            p.age += 1
            p.spot = session.spot
            dividend = p.hedge*session.dividend
            dividends += dividend
            self.cash += dividend
            if date>=pd.Timestamp(p.expiry):
                raise ValueError("Unresolved position at expiry")
            quote = quotes.get((symbol,date,pd.Timestamp(p.expiry),p.strike))
            if quote is None or not quote.valid:
                self.orders.append(dict(date=date,symbol=symbol,status="deferred",reason="missing mark"))
                continue
            p.mid = quote.mid
            if p.age>=5:
                self.fill(date,p,quote,-p.units,-p.hedge,"exit")
                del self.positions[symbol]
                continue
            target = -p.units*p.delta if session.hedged else 0
            if target!=p.hedge:
                self.fill(date,p,quote,0,target-p.hedge,"rebalance")
                p.hedge = target
            p.delta = quote.delta
            p.margin = abs(p.hedge)*p.spot*.5+MULTIPLIER*(quote.mid+(.2*p.spot if p.units<0 else 0))
            p.stress = stress(quote,p.units/MULTIPLIER,p.hedge,rate)
        for symbol,order in sorted(self.pending.items()):
            session = markets[symbol]
            quote = quotes.get((symbol,date,order.expiry,order.strike))
            decision = approve(order,quote,date,self.cash,rate,session.spot,session.hedged,self.limits)
            reason = decision.reason
            equity = self.equity()
            if len(self.positions)>=self.limits.max_contracts:
                reason = "position cap"
            elif sum(p.margin for p in self.positions.values())+decision.margin>equity*self.limits.margin_fraction:
                reason = "portfolio margin"
            elif sum(p.stress for p in self.positions.values())+decision.stress_loss>equity*self.limits.stress_fraction:
                reason = "portfolio stress"
            elif decision.margin>equity/len(SYMBOLS):
                reason = "symbol allocation"
            self.orders.append(dict(date=date,symbol=symbol,signal_date=order.signal_date,
                                    status="filled" if reason=="approved" else "rejected",reason=reason,
                                    stress=decision.stress_loss,margin=decision.margin))
            if reason!="approved":
                continue
            p = Position(symbol,str(date.date()),str(order.expiry.date()),order.strike,
                         int(order.direction*MULTIPLIER),decision.hedge,session.spot,quote.mid,quote.delta,
                         decision.margin,decision.stress_loss)
            self.fill(date,p,quote,p.units,p.hedge,"entry")
            self.positions[symbol] = p
        self.pending = {symbol:order for symbol,order in signals.items() if symbol not in self.positions}
        self.ledger.append(dict(date=date,cash=self.cash,interest=interest,dividends=dividends,
                                equity=self.equity(),cash_benchmark=self.benchmark,
                                excess=self.equity()-self.benchmark,positions=len(self.positions),
                                margin=sum(p.margin for p in self.positions.values()),
                                stress=sum(p.stress for p in self.positions.values())))
        self.marks.extend(dict(date=date,**asdict(p)) for p in self.positions.values())
        self.previous = date
        self.session += 1

    def checkpoint(self):
        return dict(cash=self.cash,benchmark=self.benchmark,session=self.session,previous=self.previous,limits=asdict(self.limits),
                    positions={k:asdict(v) for k,v in self.positions.items()},
                    pending={k:asdict(v) for k,v in self.pending.items()})

    @classmethod
    def restore(cls,state):
        book = cls(state["cash"],Limits(**state["limits"]))
        book.benchmark = state["benchmark"]
        book.session = state["session"]
        book.previous = pd.Timestamp(state["previous"]) if state["previous"] else None
        book.positions = {k:Position(**v) for k,v in state["positions"].items()}
        book.pending = {k:Order(**{**v,"signal_date":pd.Timestamp(v["signal_date"]),
                                   "expiry":pd.Timestamp(v["expiry"])}) for k,v in state["pending"].items()}
        return book


def run(markets=None):
    from volt.marketdata.etf import market,contracts
    OUT.mkdir(exist_ok=True)
    feeds,quotes,signals = {},{},{}
    for symbol in SYMBOLS:
        if markets is None:
            daily, hedged = market(symbol.lower())
            selected, prices = contracts(symbol.lower(), daily)
        else:
            daily, hedged, selected, prices = markets[symbol]
            daily = daily.copy()
        daily["hedged"] = hedged
        if not hedged:
            daily["dividend"] = 0.
        feeds[symbol] = daily
        quotes.update({(symbol,*key):value for key,value in prices.items()})
        variance = daily.returns**2
        trailing = np.sqrt(variance.rolling(21,min_periods=18).mean()*252)
        ewma = np.sqrt(variance.ewm(alpha=.06,adjust=False,min_periods=21).mean()*252)
        combined = (trailing+ewma)/2
        gap = combined-selected.vol
        signals[symbol] = selected.assign(trailing=trailing,ewma=ewma,combined=combined,gap=gap,
                                          signal=np.sign(gap).where(gap.abs()>.01,0))
    dates = feeds["SPY"].loc["2024":].index
    for frame in feeds.values():
        dates = dates.intersection(frame.index)
    dates = dates.sort_values()
    book = Account()
    for i,date in enumerate(dates):
        sessions = {s:feeds[s].loc[date] for s in SYMBOLS}
        orders = {}
        if i+10<len(dates) and (i==0 or sessions["SPY"].week!=feeds["SPY"].at[dates[i-1],"week"]):
            for symbol in SYMBOLS:
                row = signals[symbol].loc[date]
                if pd.notna(row.STRIKE) and row.signal:
                    orders[symbol] = Order(date,row.EXPIRE_DATE,row.STRIKE,row.signal,row.delta,i+1)
        book.step(date,sessions["SPY"].rate,sessions,orders,quotes)
    if book.positions or book.pending:
        raise ValueError("Unresolved paper positions")
    for name,records in (("ledger",book.ledger),("orders",book.orders),("fills",book.fills),
                         ("positions",book.marks)):
        pd.DataFrame(records).to_csv(OUT/(name+".csv"),index=False)
    pd.concat([signals[s].loc[dates,["trailing","ewma","combined","vol","gap","signal"]].assign(symbol=s)
               for s in SYMBOLS]).to_csv(OUT/"signals.csv")
    (OUT/"checkpoint.json").write_text(json.dumps(book.checkpoint(),default=str,indent=2))
    ledger = pd.DataFrame(book.ledger)
    fills = pd.DataFrame(book.fills)
    expected = CAPITAL+ledger.interest.sum()+ledger.dividends.sum()+fills.cashflow.sum()
    if abs(expected-book.cash)>1e-5:
        raise ArithmeticError("Paper ledger failed reconciliation")
    print("Portfolio",len(ledger),"sessions",len(fills),"fills",ledger.positions.max(),"peak positions",book.cash)
    print("Cash benchmark",book.benchmark,"excess",book.cash-book.benchmark)
