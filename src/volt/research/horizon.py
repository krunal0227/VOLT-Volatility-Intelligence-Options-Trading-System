"""Compare forecasts on the actual five-session holding window, development data only."""
import pandas as pd
import numpy as np
from volt.volatility.forecast import forecasts
from volt.layout import FORECAST, MARKET


def run(daily):
    chosen = pd.read_csv(MARKET/"daily_selection.csv",parse_dates=["date"]).set_index("date")
    expiry = pd.read_csv(FORECAST/"daily_variance.csv",parse_dates=["date"]).set_index("date")
    horizon = pd.Series(5*365/252,index=daily.index)
    short,_ = forecasts(daily,horizon)
    # Signal at t, entry at t+1, then five close-to-close return observations.
    future = daily.returns.pow(2).rolling(5).sum().shift(-6)*252/5
    end = daily.index.to_series().shift(-6)
    eligible = (daily.index.year>=2015)&(end.dt.year<=2020)&chosen.iv.notna()
    records = []
    for model in short:
        for label,prediction in (("five sessions",short[model]),("expiry",expiry[model])):
            frame = pd.DataFrame(dict(prediction=prediction,realised=future,model=model,horizon=label))
            frame = frame.loc[eligible].dropna()
            frame = frame[frame.prediction>0]
            frame["qlike"] = np.log(frame.prediction)+frame.realised/frame.prediction
            frame["absolute_error"] = (frame.prediction-frame.realised).abs()
            records.append(frame)
    observations = pd.concat(records)
    observations.to_csv(FORECAST/"horizon_observations.csv")
    summary = observations.groupby(["model","horizon"]).agg(
        observations=("qlike","size"),qlike=("qlike","mean"),absolute_error=("absolute_error","mean"))
    summary.to_csv(FORECAST/"horizon_comparison.csv")
    return summary
