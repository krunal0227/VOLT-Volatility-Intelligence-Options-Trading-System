"""Point-in-time market data and contract selection."""
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from volt.pricing.models import implied

from volt.layout import ROOT, DATA, CHAIN, DAILY


def sessions():
    data = pd.read_parquet(DAILY).sort_values("date")
    data["date"] = pd.to_datetime(data.date)
    data["rate"] = data.risk_free_rate.ffill().shift(1)
    sessions = data.sp500_close.notna() | ((data.date<"2016-12-30") & data.vix_close.notna())
    data = data[sessions].set_index("date")
    data["spot"] = data.optionsdx_underlying_last
    data["returns"] = np.log(data.spot).diff()
    data["week"] = data.index.to_period("W-FRI")
    return data


def chain():
    columns = ["QUOTE_DATE","EXPIRE_DATE","STRIKE","UNDERLYING_LAST","C_BID","C_ASK",
               "P_BID","P_ASK","C_SIZE","P_SIZE","C_DELTA","P_DELTA","C_IV","P_IV"]
    batches = []
    for batch in pq.ParquetFile(CHAIN).iter_batches(batch_size=250000,columns=columns):
        df = batch.to_pandas(date_as_object=False)
        days = (df.EXPIRE_DATE-df.QUOTE_DATE).dt.days
        df = df.loc[days.between(1,35) & (abs(df.STRIKE/df.UNDERLYING_LAST-1)<=0.20)].copy()
        batches.append(df)
    df = pd.concat(batches,ignore_index=True)
    df["days"] = (df.EXPIRE_DATE-df.QUOTE_DATE).dt.days
    df["valid"] = True
    for leg in ("C","P"):
        size = df[leg+"_SIZE"].str.extract(r"^\s*(\d+)\s*x\s*(\d+)\s*$").astype(float)
        bid,ask = df[leg+"_BID"],df[leg+"_ASK"]
        df["valid"] &= (bid>0) & (ask>bid) & (size.min(axis=1)>0) & size.notna().all(axis=1)
        df[leg+"_mid"] = (bid+ask)/2
    df["mid"] = df.C_mid+df.P_mid
    df["spread"] = df.C_ASK+df.P_ASK-df.C_BID-df.P_BID
    df["delta"] = df.C_DELTA+df.P_DELTA
    df["vol"] = (df.C_IV+df.P_IV)/2
    df["valid"] &= df.delta.between(-1,1) & df.vol.between(0.01,3)
    return df


def select(df, daily, output=None):
    # SPX and SPXW roots are absent. Exclude the third Friday and preceding
    # Thursday, including holiday-adjusted expiries. Settlement is never used.
    expiry = df.EXPIRE_DATE
    ambiguous = ((expiry.dt.weekday==4) & expiry.dt.day.between(15,21)) | (
        (expiry.dt.weekday==3) & expiry.dt.day.between(14,20))
    eligible = df.valid & df.days.between(25,35) & ~ambiguous & (expiry.dt.weekday<5) & (abs(df.STRIKE/df.UNDERLYING_LAST-1)<=0.05)
    pool = df.loc[eligible].copy()
    pool["rate"] = pool.QUOTE_DATE.map(daily.rate)
    pool["forward"] = pool.STRIKE+np.exp(pool.rate*pool.days/365)*(pool.C_mid-pool.P_mid)
    keys = ["QUOTE_DATE","EXPIRE_DATE"]
    pool["forward"] = pool.groupby(keys).forward.transform("median")
    pool["distance"] = abs(pool.STRIKE/pool.forward-1)
    pool["gap"] = abs(pool.days-30)
    pool = pool[pool.distance<=0.01].sort_values(
        ["QUOTE_DATE","gap","EXPIRE_DATE","distance","spread","STRIKE"])
    if output is not None:
        from volt.volatility.diagnostics import diagnostics
        pool.to_parquet(output/"candidate_strikes.parquet",index=False)
    chosen = pool.drop_duplicates("QUOTE_DATE").set_index("QUOTE_DATE").copy()
    for leg,sign in (("C",1),("P",-1)):
        for field in ("BID","mid","ASK"):
            chosen[leg+"_"+field+"_iv"] = [
                implied(price,f,k,d/365,r,sign) for price,f,k,d,r in zip(
                    chosen[leg+"_"+field],chosen.forward,chosen.STRIKE,chosen.days,chosen.rate)]
    chosen["iv"] = (chosen.C_mid_iv+chosen.P_mid_iv)/2
    selected = chosen.dropna(subset=["iv"]).reindex(daily.index)
    if output is not None:
        diagnostics(selected,pool)
    return selected
