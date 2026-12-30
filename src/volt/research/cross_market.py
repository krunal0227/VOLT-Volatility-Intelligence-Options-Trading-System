"""Study the persistence of implied volatility across Cboe markets."""
import numpy as np
import pandas as pd
from volt.marketdata.spx import DATA

from volt.layout import GLOBAL as OUT
from volt.marketdata.indices import INDICES, CORRELATION, load_index


def dispersion():
    levels = pd.concat([load_index(name) for name in CORRELATION],axis=1).dropna().sort_index()
    levels = levels.loc["2015":"2025"].copy()
    if levels.empty or levels.index.has_duplicates:
        raise ValueError("Empty or duplicate correlation data")
    levels["term_spread"] = levels.COR3M-levels.COR1M
    levels["dispersion_change"] = levels.DSPX.diff()
    levels["correlation_change"] = levels.COR1M.diff()
    levels["rolling_correlation"] = levels.dispersion_change.rolling(63).corr(levels.correlation_change)
    levels.index.name = "date"
    levels.to_csv(OUT/"dispersion_daily.csv")
    annual = levels.groupby(levels.index.year).agg(
        sessions=("COR1M","size"),correlation_1m=("COR1M","mean"),correlation_3m=("COR3M","mean"),
        dispersion=("DSPX","mean"),term_spread=("term_spread","mean"))
    annual["change_correlation"] = levels.groupby(levels.index.year).apply(
        lambda frame:frame.dispersion_change.corr(frame.correlation_change))
    annual.index.name = "year"
    annual.to_csv(OUT/"dispersion_summary.csv")
    return annual


def run():
    dispersion()
    vix = pd.read_parquet(DATA/"cboe/vix_clean.parquet")
    vix.index = pd.to_datetime(vix.date)
    levels = pd.concat([vix.vix_close.rename("VIX"),*(load_index(s) for s in INDICES)],axis=1)
    levels = levels.loc["2010":"2023"].sort_index()
    levels = levels.where(levels>0)
    levels.to_csv(OUT/"global_volatility.csv")
    rows, observations = [], []
    for asset in INDICES:
        pair = levels[["VIX",asset]].dropna()
        spread = np.log(pair[asset]/pair.VIX)
        prior = spread.shift(1).rolling(252,min_periods=252)
        score = (spread-prior.mean())/prior.std()
        # The first observable move starts one session after the signal.
        change = spread.shift(-6)-spread.shift(-1)
        observations.append(pair.assign(asset=asset,log_ratio=spread,z_score=score,future_change=change))
        for start,end in ((2015,2020),(2021,2023)):
            sample = pd.DataFrame({"score":score,"change":change,"future":spread.index.to_series().shift(-6)})
            sample = sample.loc[str(start):str(end)].dropna()
            sample = sample[sample.future.dt.year<=end]
            sample = sample.groupby(sample.index.to_period("W-FRI")).head(1)
            for label,mask in (("rich",sample.score>=2),("cheap",sample.score<=-2)):
                values = sample.loc[mask,"change"]
                direction = -1 if label=="rich" else 1
                rows.append(dict(asset=asset,start=start,end=end,signal=label,observations=len(values),
                                 mean_reversion=direction*values.mean(),median_reversion=direction*values.median(),
                                 fraction_reverting=(direction*values>0).mean()))
    result = pd.DataFrame(rows)
    pd.concat(observations).to_csv(OUT/"daily_ratios.csv")
    result.to_csv(OUT/"cross_market.csv",index=False)
    print(result.to_string(index=False))


if __name__=="__main__":
    run()
