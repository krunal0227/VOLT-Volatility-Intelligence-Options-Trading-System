"""Immutable risk limits and deterministic approval of simulated entry orders."""
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from volt.pricing.models import bsm


@dataclass(frozen=True)
class Limits:
    stress_fraction: float = .02
    margin_fraction: float = 1.
    max_contracts: int = 1

    def __post_init__(self):
        if (not 0<self.stress_fraction<=1 or not 0<self.margin_fraction<=1
                or type(self.max_contracts) is not int or self.max_contracts<1):
            raise ValueError("Invalid portfolio limits")


@dataclass(frozen=True)
class Order:
    signal_date: object
    expiry: object
    strike: float
    direction: float
    delta: float
    fill: int


@dataclass(frozen=True)
class Decision:
    approved: bool
    reason: str
    hedge: float = 0.
    margin: float = 0.
    stress_loss: float = 0.
    contracts: int = 0


def stress(quote, direction, hedge, rate, multiplier=100):
    spot,k,t = quote.UNDERLYING_LAST,quote.STRIKE,quote.days/365
    def value(s,v):
        return sum(bsm(s,k,t,rate,0,v,side) for side in (1,-1))
    base = value(spot,quote.vol)
    return max(0.,max(-direction*multiplier*(value(spot*(1+move),max(.01,quote.vol+shift))-base)
                      -hedge*spot*move for move in (-.05,.05) for shift in (-.10,.10)))


def approve(order, quote, date, cash, rate, spot, hedged=True, limits=Limits(), multiplier=100):
    if quote is None or not quote.valid:
        return Decision(False,"missing fill")
    if (order.direction not in (-1,1) or not order.signal_date<date<order.expiry
            or quote.QUOTE_DATE!=date or quote.STRIKE!=order.strike or quote.days<=0
            or getattr(quote,"EXPIRE_DATE",order.expiry)!=order.expiry):
        return Decision(False,"invalid order")
    values = [rate,spot,cash,order.delta,quote.delta,quote.mid,quote.vol,quote.spread]
    if (not all(isinstance(x,Real) and isfinite(x) for x in values)
            or min(cash,spot,quote.mid,quote.vol,quote.spread)<=0
            or abs(order.delta)>1 or abs(quote.delta)>1):
        return Decision(False,"invalid market or capital")
    for leg in ("C","P"):
        bid,ask = getattr(quote,leg+"_BID"),getattr(quote,leg+"_ASK")
        if not 0<bid<ask or not isfinite(ask):
            return Decision(False,"invalid spread")
    hedge = -order.direction*multiplier*order.delta if hedged else 0.
    margin = abs(hedge)*spot*.5+multiplier*(quote.mid+(.2*spot if order.direction<0 else 0))
    loss = stress(quote,order.direction,hedge,rate,multiplier)
    capacity = min(limits.max_contracts,int(cash*limits.margin_fraction/margin),
                   int(cash*limits.stress_fraction/loss) if loss>0 else limits.max_contracts)
    return Decision(capacity>=1,"approved" if capacity>=1 else "risk limit",hedge,margin,loss,capacity)
