"""One-day risk estimates for entry portfolios using only past shocks."""
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.special import ndtr
from volt.marketdata.spx import DATA, sessions
from volt.execution.simulation import MULTIPLIER

from volt.layout import SPX, MARKET, RISK as OUT
from volt.pricing.models import greeks
from scipy.optimize import brentq
from volt.execution.simulation import STRESS_LIMIT


def run():
    daily = sessions()
    shocks = pd.DataFrame({"spot":daily.returns,"vol":daily.vix_close.diff()/100})
    trades = pd.read_csv(SPX/"trades.csv",parse_dates=["entry","expiry","signal_date"])
    ledger = pd.read_csv(SPX/"strategy_ledger.csv",parse_dates=["date"]).set_index("date")
    tracked = pd.read_parquet(MARKET/"tracked_contracts.parquet").set_index(
        ["QUOTE_DATE","EXPIRE_DATE","STRIKE"]).sort_index()
    rows, scenarios, samples, exposures, reverse = [], [], [], [], []
    for trade in trades.itertuples():
        date = trade.entry
        history = shocks.loc[shocks.index<date].dropna().tail(252)
        spot = daily.at[date,"spot"]
        rate = daily.at[date,"rate"]
        t = (trade.expiry-date).days/365
        units = trade.direction*MULTIPLIER
        hedge = ledger.at[date,"hedge"]
        vol = ledger.at[date,"entry_vol"]
        strike = trade.strike
        def straddle(s,v,t):
            d = (np.log(s/strike)+(rate+v*v/2)*t)/(v*np.sqrt(t))
            return s*(2*ndtr(d)-1)-strike*np.exp(-rate*t)*(2*ndtr(d-v*np.sqrt(t))-1)
        initial = straddle(spot,vol,t)
        def losses(log_return,shift):
            s = spot*np.exp(log_return)
            v = np.maximum(.01,vol+shift)
            return -units*(straddle(s,v,t-1/365)-initial)-hedge*(s-spot)
        historical = losses(history.spot,history.vol)
        rng = np.random.default_rng(42)
        z1,z2 = rng.standard_normal((2,10000))
        correlation = history.spot.corr(history.vol)
        spot_shock = history.spot.mean()+history.spot.std()*z1
        vol_shock = history.vol.mean()+history.vol.std()*(correlation*z1+np.sqrt(1-correlation**2)*z2)
        monte_carlo = losses(spot_shock,vol_shock)
        sigma = history.spot.std()*spot*abs(ledger.at[date,"delta"])
        row = dict(date=date,delta_normal_var=norm.ppf(.99)*sigma)
        gradient = np.array([ledger.at[date,"delta"]*spot,
                             units*sum(greeks(spot,strike,t,rate,0,vol,side)["vega"] for side in (1,-1))])
        deviation = np.sqrt(gradient @ history.cov().to_numpy() @ gradient)
        row["parametric_var"] = norm.ppf(.99)*deviation
        row["parametric_es"] = norm.pdf(norm.ppf(.99))/.01*deviation
        limit = ledger.at[date,"equity"]*STRESS_LIMIT
        for direction in (-1,1):
            def breach(move):
                return losses(np.log1p(direction*move),0)-limit
            grid = np.linspace(0,.5,101)
            hits = np.flatnonzero([breach(move)>=0 for move in grid])
            shock = None
            if len(hits):
                index = hits[0]
                shock = direction*brentq(breach,grid[index-1],grid[index]) if index else 0.
            reverse.append(dict(entry=date,direction="down" if direction<0 else "up",
                                loss_limit=limit,spot_move=shock,breached=shock is not None))
        for session,mark in ledger.loc[date:trade.exit].iterrows():
            if pd.isna(mark.mark_date):
                continue
            mark_date = pd.Timestamp(mark.mark_date)
            quote = tracked.loc[mark_date,trade.expiry,trade.strike]
            g = [greeks(quote.UNDERLYING_LAST,trade.strike,quote.days/365,
                        daily.at[mark_date,"rate"],0,quote.vol,side) for side in (1,-1)]
            exposure = {key:units*sum(values[key] for values in g) for key in g[0]}
            exposure["delta"] += mark.hedge
            exposures.append(dict(date=session,mark_date=mark_date,expiry=trade.expiry,strike=trade.strike,
                                  liquidation_spread=quote.spread*abs(units)/2,
                                  positive_market_value=max(units*quote.mid,0),**exposure))
        for label,sample in (("historical",historical),("monte_carlo",monte_carlo)):
            cutoff = np.quantile(sample,.99)
            row[label+"_var"] = cutoff
            row[label+"_es"] = sample[sample>=cutoff].mean()
        grid = [(move,shift,losses(np.log1p(move),shift)) for move in (-.05,.05) for shift in (-.10,.10)]
        scenarios.extend(dict(entry=date,spot_change=m,vol_change=v,loss=loss) for m,v,loss in grid)
        samples.append(history.assign(entry=date,loss=historical))
        row["stress_loss"] = max(item[2] for item in grid)
        rows.append(row)
    frame = pd.DataFrame(rows)
    if not np.isfinite(frame.drop(columns="date")).all().all():
        raise ArithmeticError("Invalid risk calculation")
    frame.to_csv(OUT/"entry_risk.csv",index=False)
    pd.DataFrame(reverse).to_csv(OUT/"reverse_stress.csv",index=False)
    pd.DataFrame(exposures).to_csv(OUT/"portfolio_greeks.csv",index=False)
    pd.DataFrame(scenarios).to_csv(OUT/"stress_scenarios.csv",index=False)
    pd.concat(samples).to_csv(OUT/"historical_shocks.csv")
    print(frame.drop(columns="date").median())


if __name__=="__main__":
    run()
