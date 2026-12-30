"""Contract conventions and curve-aware European valuation."""
from dataclasses import dataclass
from math import exp, log
import numpy as np
from volt.pricing.models import black, tree


@dataclass(frozen=True)
class Curve:
    currency: str
    tenors: tuple
    rates: tuple

    def __post_init__(self):
        if (not self.currency or len(self.tenors)!=len(self.rates) or not self.tenors
                or not np.isfinite(self.tenors).all() or not np.isfinite(self.rates).all()
                or min(self.tenors)<=0 or np.any(np.diff(self.tenors)<=0)):
            raise ValueError("Invalid discount curve")

    def discount(self, years):
        if years<0 or years>self.tenors[-1]:
            raise ValueError("Outside curve coverage")
        logs = -np.asarray(self.rates)*self.tenors
        return float(exp(np.interp(years,[0,*self.tenors],[0,*logs])))


@dataclass(frozen=True)
class Contract:
    symbol: str
    asset: str
    currency: str
    exercise: str
    settlement: str
    multiplier: int

    def __post_init__(self):
        if self.exercise not in ("European","American") or self.settlement not in ("cash","physical"):
            raise ValueError("Invalid contract convention")
        if self.multiplier<=0 or self.asset not in ("index","equity"):
            raise ValueError("Invalid instrument")

    def settle(self, spot, strike, side, quantity=1):
        """Return cash and delivery units at exercise, including written contracts."""
        if side not in (-1,1) or not np.isfinite([spot,strike,quantity]).all() or min(spot,strike)<=0:
            raise ValueError("Invalid settlement")
        if side*(spot-strike)<=0:
            return 0.,0.
        units = side*quantity*self.multiplier
        return (units*(spot-strike),0.) if self.settlement=="cash" else (-units*strike,units)

    def price(self, spot, strike, years, vol, domestic, side=1, dividends=(), yield_rate=0.):
        if domestic.currency!=self.currency or min(spot,strike,years,vol)<=0 or side not in (-1,1):
            raise ValueError("Invalid pricing inputs")
        rate = -log(domestic.discount(years))/years
        if self.exercise=="American":
            if dividends:
                raise ValueError("Discrete dividends require a European contract")
            return tree(spot,strike,years,rate,yield_rate,vol,side)
        # Escrowed-dividend approximation, fixed cash payments only.
        for when,amount in dividends:
            if not 0<when<=years or amount<0:
                raise ValueError("Invalid dividend schedule")
            spot -= amount*domestic.discount(when)
        if spot<=0:
            raise ValueError("Non-positive adjusted spot")
        return black(spot*exp((rate-yield_rate)*years),strike,years,rate,vol,side)


INSTRUMENTS = {symbol:Contract(symbol,"equity","USD","American","physical",100)
               for symbol in ("SPY","QQQ","IWM")}
INSTRUMENTS["SPX"] = Contract("SPX","index","USD","European","cash",100)
