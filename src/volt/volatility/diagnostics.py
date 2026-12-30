"""Observable volatility diagnostics on the existing SPX research sample."""
import numpy as np
import pandas as pd
from volt.layout import MODELS, FORECAST
from volt.pricing.models import implied


def diagnostics(selected, candidates):
    iv = selected.iv
    window = iv.rolling(252,min_periods=126)
    low,high = window.min(),window.max()
    rank = (iv-low)/(high-low).replace(0,np.nan)
    percentile = window.rank(pct=True)
    pd.DataFrame(dict(atm_iv=iv,iv_rank=rank,iv_percentile=percentile,
                      trailing_low=low,trailing_high=high)).to_csv(FORECAST/"iv_history.csv")
    # Near-forward proxies use the closest observed strike.
    pool = candidates.dropna(subset=["forward","rate"]).copy()
    keys = ["QUOTE_DATE","EXPIRE_DATE"]
    pool["distance"] = abs(pool.STRIKE/pool.forward-1)
    nearest = pool.sort_values(["distance","spread","STRIKE"]).drop_duplicates(keys).copy()
    for leg,side in (("C",1),("P",-1)):
        nearest[leg+"_iv"] = [implied(p,f,k,d/365,r,side) for p,f,k,d,r in zip(
            nearest[leg+"_mid"],nearest.forward,nearest.STRIKE,nearest.days,nearest.rate)]
    nearest["atm_iv"] = (nearest.C_iv+nearest.P_iv)/2
    nearest[keys+["days","STRIKE","forward","atm_iv"]].sort_values(keys).to_csv(
        FORECAST/"term_structure.csv",index=False)
    return int(iv.count())


def fit_diagnostics():
    slices = pd.read_csv(MODELS/"surfaces.csv")
    rows = []
    for (date,days),group in slices.groupby(["date","days"]):
        f = group.forward.iloc[0]
        strikes = group.strike.to_numpy()
        iv = group.observed_iv.to_numpy()
        if strikes.min()>f*.97 or strikes.max()<f*1.03:
            continue
        put,atm,call = np.interp([f*.97,f,f*1.03],strikes,iv)
        rows.append(dict(date=date,days=days,atm_iv=atm,put_iv=put,call_iv=call,
                         risk_reversal=call-put,butterfly=(call+put)/2-atm,usable=group.usable.iloc[0]))
    pd.DataFrame(rows).to_csv(MODELS/"skew_diagnostics.csv",index=False)
    slices["sabr_residual"] = slices.observed_iv-slices.sabr_iv
    slices["heston_residual"] = slices.market_call-slices.heston_call
    slices["dislocation"] = slices.held_out & slices.usable & (slices.sabr_residual.abs()>.01)
    slices[["date","days","strike","held_out","usable","sabr_residual","heston_residual","dislocation"]].to_csv(
        MODELS/"calibration_residuals.csv",index=False)
    parameters = slices.groupby("date")[["alpha","rho","nu","v0","kappa","theta","xi","correlation"]].median()
    parameters.join(parameters.diff().add_suffix("_change")).to_csv(MODELS/"parameter_stability.csv")
    return len(rows)
