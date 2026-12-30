"""Read local Cboe volatility, correlation and dispersion histories."""
import pandas as pd
from volt.layout import DATA

SOURCE = DATA/"cross_market"
INDICES = ("GVZ","OVX","VXEEM","VXAPL")
CORRELATION = ("COR1M","COR3M","DSPX")


def load_index(symbol):
    path = SOURCE/(symbol+"_History.csv")
    series = pd.read_csv(path)
    series.index = pd.to_datetime(series.DATE,format="%m/%d/%Y")
    if series.index.has_duplicates:
        raise ValueError(f"Duplicate dates for {symbol}")
    column = symbol if symbol in series else "CLOSE"
    return pd.to_numeric(series[column],errors="coerce").sort_index().rename(symbol)
