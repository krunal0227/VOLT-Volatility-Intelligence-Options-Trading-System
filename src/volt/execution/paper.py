"""Local paper order replay using dated quote snapshots and the standard risk gate."""
from dataclasses import asdict, dataclass
from math import exp
import pandas as pd
from volt.layout import MARKET, SPX
from volt.risk.orders import Order, approve
from volt.execution.simulation import CAPITAL, FEE, HEDGE_COST, MULTIPLIER


@dataclass(frozen=True)
class PaperFill:
    date: str
    side: str
    call: float
    put: float
    hedge_units: float
    cash: float


def replay(order, snapshots, sessions, capital=CAPITAL):
    """Simulate a single straddle with one delayed entry and a five-session exit.

    Consume snapshots in order. Reject missing fills and defer an unavailable exit.
    The educational replay holds the entry hedge constant until the exit.
    """
    date = sessions.index[order.fill]
    quote = snapshots.get((date,order.expiry,order.strike))
    session = sessions.loc[date]
    decision = approve(order,quote,date,capital,session.rate,session.spot)
    if not decision.approved:
        return decision,[]
    units = order.direction*MULTIPLIER
    fills = []
    cash = capital
    previous = date
    for index in range(order.fill,len(sessions)):
        date = sessions.index[index]
        session = sessions.loc[date]
        cash *= exp(session.rate*(date-previous).days/365)
        previous = date
        if index==order.fill:
            amount = units
        elif index>=order.fill+5:
            if date>=order.expiry:
                raise ValueError("Missing exit before expiration")
            quote = snapshots.get((date,order.expiry,order.strike))
            if quote is None or not quote.valid:
                continue
            amount = -units
        else:
            continue
        side = "ASK" if amount>0 else "BID"
        call,put = getattr(quote,"C_"+side),getattr(quote,"P_"+side)
        hedge = decision.hedge if amount==units else -decision.hedge
        cash -= amount*(call+put)+hedge*session.spot+abs(hedge)*session.spot*HEDGE_COST+2*FEE
        fills.append(PaperFill(str(date.date()),"buy" if amount>0 else "sell",call,put,hedge,cash))
        if len(fills)==2:
            return decision,fills
    raise ValueError("Insufficient sessions to finish replay")


def example():
    from volt.marketdata.spx import sessions
    daily = sessions()
    history = pd.read_csv(SPX/"trades.csv",parse_dates=["entry","signal_date","expiry"])
    first = history.iloc[0]
    tracked = pd.read_parquet(MARKET/"tracked_contracts.parquet")
    tracked = tracked[(tracked.EXPIRE_DATE==first.expiry)&(tracked.STRIKE==first.strike)]
    snapshots = {(q.QUOTE_DATE,q.EXPIRE_DATE,q.STRIKE):q for q in tracked.itertuples()}
    source = snapshots[first.signal_date,first.expiry,first.strike]
    order = Order(first.signal_date,first.expiry,first.strike,first.direction,source.delta,
                  daily.index.get_loc(first.entry))
    decision,fills = replay(order,snapshots,daily)
    folder = SPX/"paper_replay"
    folder.mkdir(exist_ok=True)
    pd.DataFrame([asdict(decision)]).to_csv(folder/"approval.csv",index=False)
    pd.DataFrame([asdict(fill) for fill in fills]).to_csv(folder/"fills.csv",index=False)
    return fills
