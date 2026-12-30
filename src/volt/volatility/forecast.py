"""Walk-forward variance forecasts. Only past returns enter model fits."""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.signal import lfilter


def fit_garch(values):
    scale = np.mean(values**2)
    squared = values**2/scale

    def loss(params):
        a,b = params
        omega = 1-a-b
        variance = lfilter([1],[1,-b],omega+a*squared,zi=[b])[0]
        return np.mean(np.log(variance[:-1])+squared[1:]/variance[:-1])

    result = minimize(loss,[0.06,0.9],bounds=[(0.001,0.35),(0.01,0.995)],
                      constraints={"type":"ineq","fun":lambda x:0.999-x.sum()},
                      method="SLSQP",options={"ftol":1e-8})
    if not result.success:
        raise RuntimeError(result.message)
    return scale,*result.x


def forecasts(daily, days, years=5, first_year=2015):
    squared = daily.returns**2
    horizon = (days*252/365).round().clip(lower=1)
    out = pd.DataFrame(index=daily.index)
    out["trailing"] = squared.rolling(21,min_periods=18).mean()*252
    out["ewma"] = squared.ewm(alpha=0.06,adjust=False,min_periods=21,ignore_na=True).mean()*252
    out["garch"] = np.nan
    parameters = []
    for quarter,group in daily.groupby(daily.index.to_period("Q")):
        if quarter.year<first_year:
            continue
        start = quarter.start_time
        training = daily.returns.loc[(daily.index>=start-pd.DateOffset(years=years)) & (daily.index<start)]
        if training.count()<252:
            continue
        scale,a,b = fit_garch(training.dropna().to_numpy())
        parameters.append(dict(quarter=str(quarter),variance=scale,alpha=a,beta=b))
        variance = scale
        for date,value in pd.concat([training,group.returns]).items():
            variance = scale*(1-a-b)+a*(value**2 if np.isfinite(value) else variance)+b*variance
            if date >= start:
                n = horizon.loc[date]
                weight = (1-(a+b)**n)/(n*(1-a-b))
                out.loc[date,"garch"] = 252*(scale+weight*(variance-scale))
    return out,parameters


def evaluate(daily, days, predictions, cutoff=2020):
    records = []
    for date in daily.index[daily.index.year>=2015]:
        if pd.isna(days.loc[date]):
            continue
        end = date+pd.Timedelta(days=days.loc[date])
        if end>daily.index[-1] or (date.year<=cutoff and end.year>cutoff):
            continue
        window = daily.returns.loc[(daily.index>date)&(daily.index<=end)]
        if window.empty or window.isna().any():
            continue
        realised = window.pow(2).sum()*365/days.loc[date]
        for model,variance in predictions.loc[date].items():
            if np.isfinite(variance) and variance>0:
                records.append(dict(date=date,model=model,realised=realised,forecast=variance,
                                    qlike=np.log(variance)+realised/variance,
                                    error=abs(variance-realised),regime="high" if daily.at[date,"vix_close"]>=25 else "low",
                                    period="validation" if date.year<=cutoff else "holdout"))
    return pd.DataFrame(records)
