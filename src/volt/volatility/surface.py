"""Fit a sample of historical surfaces and report held-out strike errors."""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import least_squares
from volt.marketdata.spx import CHAIN, sessions, DATA
from volt.pricing.models import sabr, heston, implied

from volt.layout import MODELS as OUT


def fit_day(frame,rate):
    slices = []
    for expiry,group in frame.groupby("EXPIRE_DATE"):
        days = (expiry-group.QUOTE_DATE.iloc[0]).days
        if not 20<=days<=100 or expiry.weekday()>=5:
            continue
        t = days/365
        k = group.STRIKE.to_numpy()
        calls = (group.C_ASK+group.C_BID).to_numpy()/2
        puts = (group.P_ASK+group.P_BID).to_numpy()/2
        f = np.median(k+np.exp(rate*t)*(calls-puts))
        sample = np.flatnonzero(abs(k/f-1)<.05)
        if len(sample)<12:
            continue
        indices = sample[np.linspace(0,len(sample)-1,min(17,len(sample)),dtype=int)]
        k,calls,puts = k[indices],calls[indices],puts[indices]
        iv = np.array([implied(c if strike>=f else p,f,strike,t,rate,1 if strike>=f else -1)
                       for strike,c,p in zip(k,calls,puts)])
        mask = np.isfinite(iv)
        if mask.sum()<10:
            continue
        k,iv,calls = k[mask],iv[mask],calls[mask]
        train = np.arange(len(k))%4!=0
        params = least_squares(lambda x:sabr(f,k[train],t,*x)-iv[train],
                               [iv.mean()*np.sqrt(f),-.3,.5],bounds=([.001,-.99,.001],[100,.99,5])).x
        fit = sabr(f,k,t,*params)
        slices.append((t,f,k,calls,iv,train,fit,params))
    if len(slices)<2:
        return []
    def objective(x):
        return np.concatenate([(heston(f,k[train],t,rate,*x)-calls[train])/f
                               for t,f,k,calls,iv,train,fit,params in slices])
    params = least_squares(objective,[.04,2,.04,.4,-.5],bounds=([.001,.1,.001,.01,-.99],[1,15,1,3,.99]),
                           max_nfev=80).x
    results = []
    previous = None
    for t,f,k,calls,iv,train,fit,sabr_params in slices:
        hprices = heston(f,k,t,rate,*params)
        grid = np.linspace(-.03,.03,31)
        variance = sabr(f,f*np.exp(grid),t,*sabr_params)**2*t
        calendar = bool(previous is not None and (variance<previous).any())
        previous = variance
        slopes = np.diff(hprices)/np.diff(k)
        butterfly = bool((np.diff(slopes)< -1e-7).any())
        monotonicity = bool((slopes>1e-7).any() or (slopes< -np.exp(-rate*t)-1e-7).any())
        usable = not (calendar or butterfly or monotonicity)
        for i in range(len(k)):
            results.append(dict(days=round(t*365),strike=k[i],forward=f,observed_iv=iv[i],
                                sabr_iv=fit[i],heston_call=hprices[i],market_call=calls[i],
                                held_out=not train[i],calendar_violation=calendar,butterfly_violation=butterfly,
                                monotonicity_violation=monotonicity,usable=usable,
                                alpha=sabr_params[0],rho=sabr_params[1],nu=sabr_params[2],
                                v0=params[0],kappa=params[1],theta=params[2],xi=params[3],correlation=params[4]))
    return results


def run():
    daily = sessions()
    dates = daily.loc["2015":"2020"].groupby(daily.loc["2015":"2020"].index.to_period("Q")).tail(1).index
    fields = ["QUOTE_DATE","EXPIRE_DATE","STRIKE","UNDERLYING_LAST","C_BID","C_ASK","P_BID","P_ASK"]
    frames = []
    for batch in pq.ParquetFile(CHAIN).iter_batches(columns=fields):
        df = batch.to_pandas(date_as_object=False)
        mask = df.QUOTE_DATE.isin(dates) & (df.C_BID>0) & (df.P_BID>0) & (df.C_ASK>df.C_BID) & (df.P_ASK>df.P_BID)
        if mask.any():
            frames.append(df[mask])
    rows = []
    for date,frame in pd.concat(frames).groupby("QUOTE_DATE"):
        for row in fit_day(frame.sort_values("STRIKE"),daily.at[date,"rate"]):
            rows.append(dict(date=date,**row))
    result = pd.DataFrame(rows)
    result.to_csv(OUT/"surfaces.csv",index=False)
    result.drop_duplicates(["date","days"]).to_csv(OUT/"expiry_checks.csv",index=False)
    result.loc[result.usable].to_parquet(OUT/"usable_surfaces.parquet",index=False)
    test = result[result.held_out]
    errors = test.assign(sabr_error=abs(test.sabr_iv-test.observed_iv),
                         heston_error=abs(test.heston_call-test.market_call))
    errors.groupby("date")[["sabr_error","heston_error"]].mean().to_csv(OUT/"held_out_errors.csv")
    print("Surface dates",result.date.nunique(),"held-out strikes",len(test))
    print("SABR IV MAE",abs(test.sabr_iv-test.observed_iv).mean(),"Heston call MAE",abs(test.heston_call-test.market_call).mean())


if __name__=="__main__":
    run()
