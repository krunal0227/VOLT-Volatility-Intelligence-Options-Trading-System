"""Apply the fixed SPX signal to ETF contracts with separately observed quotes."""
import numpy as np
import pandas as pd
from volt.layout import ETF_INPUT as SOURCE, SYMBOLS


def market(symbol):
    daily = pd.read_parquet(SOURCE/symbol/"underlying_prices.parquet")
    daily.index = pd.to_datetime(daily.pop("date"))
    daily = daily.sort_index().loc["2023-11":"2025"].copy()
    daily["spot"] = daily.close
    daily["week"] = daily.index.to_period("W-FRI")
    rates = pd.read_csv(SOURCE/"DGS1MO.csv",parse_dates=["observation_date"]).set_index("observation_date")
    daily["rate"] = rates.DGS1MO.dropna().reindex(daily.index,method="ffill",tolerance="7D")/100
    daily["rate"] = daily.rate.shift(1)
    if daily.loc["2024":,"rate"].isna().any():
        raise ValueError("Incomplete rates")
    hedged = daily.dividend_amount.notna().all() and daily.split_coefficient.eq(1).all()
    if hedged:
        daily["dividend"] = daily.dividend_amount
        daily["returns"] = np.log((daily.spot+daily.dividend)/daily.spot.shift(1))
    else:
        daily["returns"] = np.log(daily.spot).diff()
    return daily,hedged


def contracts(symbol,daily):
    fields = ["date","expiration","strike","type","bid","ask","bid_size","ask_size",
              "delta","implied_volatility","contract_id"]
    files = [SOURCE/symbol/f"options_{year}.parquet" for year in (2024,2025)]
    frame = pd.concat([pd.read_parquet(path,columns=fields) for path in files],ignore_index=True)
    frame["date"] = pd.to_datetime(frame.date)
    frame["expiration"] = pd.to_datetime(frame.expiration)
    frame["days"] = (frame.expiration-frame.date).dt.days
    frame["spot"] = frame.date.map(daily.spot)
    frame = frame[frame.days.between(1,35) & (abs(frame.strike/frame.spot-1)<=.2)]
    frame = frame[(frame.bid>0)&(frame.ask>frame.bid)&(frame.bid_size>0)&(frame.ask_size>0)
                  & frame.implied_volatility.between(.01,3)&frame.delta.between(-1,1)]
    keys = ["date","expiration","strike","spot","days"]
    calls = frame[frame.type=="call"].drop(columns="type").set_index(keys).add_prefix("C_")
    puts = frame[frame.type=="put"].drop(columns="type").set_index(keys).add_prefix("P_")
    pairs = calls.join(puts,how="inner",validate="one_to_one").reset_index()
    pairs = pairs.rename(columns={"date":"QUOTE_DATE","expiration":"EXPIRE_DATE","strike":"STRIKE",
                                  "spot":"UNDERLYING_LAST","C_bid":"C_BID","C_ask":"C_ASK",
                                  "P_bid":"P_BID","P_ask":"P_ASK"})
    pairs["spread"] = pairs.C_ASK+pairs.P_ASK-pairs.C_BID-pairs.P_BID
    pairs["mid"] = (pairs.C_ASK+pairs.P_ASK+pairs.C_BID+pairs.P_BID)/2
    pairs["vol"] = (pairs.C_implied_volatility+pairs.P_implied_volatility)/2
    pairs["delta"] = pairs.C_delta+pairs.P_delta
    pairs["valid"] = pairs.delta.between(-1,1)
    pairs["distance"] = abs(pairs.STRIKE/pairs.UNDERLYING_LAST-1)
    pairs["gap"] = abs(pairs.days-30)
    eligible = pairs[pairs.valid & pairs.days.between(25,35) & (pairs.distance<=.01)]
    chosen = eligible.sort_values(["QUOTE_DATE","gap","EXPIRE_DATE","distance","spread","STRIKE"])
    chosen = chosen.drop_duplicates("QUOTE_DATE").set_index("QUOTE_DATE").reindex(daily.index)
    track = pairs.merge(chosen[["EXPIRE_DATE","STRIKE"]].dropna().drop_duplicates(),on=["EXPIRE_DATE","STRIKE"])
    quotes = {(q.QUOTE_DATE,q.EXPIRE_DATE,q.STRIKE):q for q in track.itertuples(index=False)}
    return chosen,quotes
