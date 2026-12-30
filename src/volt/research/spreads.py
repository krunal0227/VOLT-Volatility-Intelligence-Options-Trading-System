"""Exploratory SPX spread replays on the 2015–2020 development period."""
import pandas as pd
import numpy as np
import pyarrow.parquet as pq
from volt.layout import SPX
from volt.marketdata.spx import CHAIN
from volt.execution.simulation import FEE, MULTIPLIER


def quotes_for_study():
    fields = ["QUOTE_DATE","EXPIRE_DATE","STRIKE","UNDERLYING_LAST","C_BID","C_ASK",
              "P_BID","P_ASK","C_SIZE","P_SIZE","C_IV","P_IV"]
    frames = []
    for batch in pq.ParquetFile(CHAIN).iter_batches(columns=fields):
        df = batch.to_pandas(date_as_object=False)
        days = (df.EXPIRE_DATE-df.QUOTE_DATE).dt.days
        expiry = df.EXPIRE_DATE
        excluded = (expiry.dt.weekday>=5) | ((expiry.dt.weekday==4)&expiry.dt.day.between(15,21))
        excluded |= (expiry.dt.weekday==3)&expiry.dt.day.between(14,20)
        keep = df.QUOTE_DATE.dt.year.between(2015,2020)&days.between(10,60)&~excluded
        keep &= abs(df.STRIKE/df.UNDERLYING_LAST-1)<=.12
        if keep.any():
            frames.append(df.loc[keep].assign(days=days[keep]))
    df = pd.concat(frames,ignore_index=True)
    for leg in ("C","P"):
        size = df[leg+"_SIZE"].str.extract(r"^\s*(\d+)\s*x\s*(\d+)\s*$").astype(float)
        df[leg+"_valid"] = (df[leg+"_BID"]>0)&(df[leg+"_ASK"]>df[leg+"_BID"])&(size.min(axis=1)>0)
    return df


def choose(day,study):
    front = day[day.days.between(25,35)]
    if front.empty:
        return None
    expiry = front.loc[(front.days-30).abs().idxmin(),"EXPIRE_DATE"]
    front = front[front.EXPIRE_DATE==expiry]
    spot = front.UNDERLYING_LAST.iloc[0]
    if study in ("vertical","butterfly"):
        calls = front[front.C_valid].set_index("STRIKE",drop=False)
        if calls.empty:
            return None
        center = calls.loc[abs(calls.STRIKE/spot-1).idxmin()]
        if abs(center.STRIKE/spot-1)>.01:
            return None
        widths = sorted((strike-center.STRIKE for strike in calls.index if strike>center.STRIKE),
                        key=lambda width:abs(width/spot-.02))
        for width in widths:
            if not .015<=width/spot<=.025:
                continue
            upper = calls.loc[center.STRIKE+width]
            if study=="vertical":
                return [(center,"C",1),(upper,"C",-1)]
            lower = center.STRIKE-width
            if lower in calls.index:
                return [(calls.loc[lower],"C",1),(center,"C",-2),(upper,"C",1)]
        return None
    if study=="calendar":
        far = day[day.days.between(45,60)&day.C_valid]
        common = front[front.C_valid & front.STRIKE.isin(far.STRIKE)]
        if common.empty:
            return None
        near = common.loc[abs(common.STRIKE/spot-1).idxmin()]
        if abs(near.STRIKE/spot-1)>.01:
            return None
        far = far[far.STRIKE==near.STRIKE]
        back = far.loc[abs(far.days-50).idxmin()]
        return [(near,"C",-1),(back,"C",1)]
    legs = []
    for leg,target,direction in (("P",.97,1),("C",1.03,-1)):
        subset = front[front[leg+"_valid"]]
        if subset.empty:
            return None
        row = subset.loc[abs(subset.STRIKE/spot-target).idxmin()]
        if abs(row.STRIKE/spot-target)>.005:
            return None
        legs.append((row,leg,direction))
    return legs


def run(daily):
    folder = SPX/"spread_studies"
    folder.mkdir(exist_ok=True)
    df = quotes_for_study()
    dates = daily.loc["2015":"2020"].index
    weekly = dates[~dates.to_period("W-FRI").duplicated()]
    selected = []
    for date,group in df[df.QUOTE_DATE.isin(weekly)].groupby("QUOTE_DATE"):
        group = group.sort_values(["EXPIRE_DATE","STRIKE"])
        for study in ("calendar","skew","vertical","butterfly"):
            legs = choose(group,study)
            if legs is None:
                continue
            index = dates.get_loc(date)
            if index+6>=len(dates):
                continue
            for quote,leg,direction in legs:
                selected.append(dict(study=study,signal=date,entry=dates[index+1],exit=dates[index+6],
                                     expiry=quote.EXPIRE_DATE,strike=quote.STRIKE,leg=leg,
                                     direction=direction,signal_iv=quote[leg+"_IV"]))
    selection = pd.DataFrame(selected)
    selection.to_csv(folder/"selections.csv",index=False)
    keys = ["EXPIRE_DATE","STRIKE"]
    tracking = df.merge(selection[["expiry","strike"]].drop_duplicates(),left_on=keys,right_on=["expiry","strike"])
    lookup = tracking.set_index(["QUOTE_DATE",*keys])
    if not lookup.index.is_unique:
        raise ValueError("Ambiguous spread quotes")
    trades, fills, skips = [], [], []
    for (study,date),legs in selection.groupby(["study","signal"]):
        prices = []
        for leg in legs.itertuples():
            for when,side in ((leg.entry,leg.direction),(leg.exit,-leg.direction)):
                key = (when,leg.expiry,leg.strike)
                if key not in lookup.index or not lookup.at[key,leg.leg+"_valid"]:
                    continue
                bid,ask = lookup.at[key,leg.leg+"_BID"],lookup.at[key,leg.leg+"_ASK"]
                price = ask if side>0 else bid
                prices.append(dict(study=study,signal=date,session=when,expiry=leg.expiry,
                                   strike=leg.strike,leg=leg.leg,side=side,bid=bid,ask=ask,
                                   price=price,mid_cash=-side*(bid+ask)*MULTIPLIER/2,
                                   cashflow=-side*price*MULTIPLIER,commission=FEE*abs(side)))
        if len(prices)!=2*len(legs):
            skips.append(dict(study=study,signal=date,reason="incomplete quote pair"))
            continue
        fills.extend(prices)
        gross = sum(row["mid_cash"] for row in prices)
        net = sum(row["cashflow"]-row["commission"] for row in prices)
        trades.append(dict(study=study,signal=date,entry=legs.entry.iloc[0],exit=legs.exit.iloc[0],
                           gross=gross,costs=gross-net,net=net))
    pd.DataFrame(fills).to_csv(folder/"fills.csv",index=False)
    pd.DataFrame(skips).to_csv(folder/"skipped.csv",index=False)
    table = pd.DataFrame(trades)
    table.to_csv(folder/"trades.csv",index=False)
    summary = table.groupby("study").agg(trades=("net","size"),gross=("gross","sum"),
                                        costs=("costs","sum"),net=("net","sum"),median=("net","median"))
    summary.to_csv(folder/"comparison.csv")
    print(summary)
