"""ETF strategy transfer tests on historical chains."""
import pandas as pd
import numpy as np
from volt.marketdata.etf import contracts, market
from volt.layout import ETF, SYMBOLS
from volt.execution.audit import reconcile
from volt.execution.simulation import simulate, metrics


def run():
    results = []
    markets = {}
    for symbol in SYMBOLS:
        out = ETF/symbol.upper()
        out.mkdir(exist_ok=True)
        daily,hedged = market(symbol)
        chosen,quotes = contracts(symbol,daily)
        markets[symbol.upper()] = (daily, hedged, chosen, quotes)
        realised = np.sqrt(daily.returns.pow(2).rolling(21,min_periods=18).mean()*252)
        gap = realised-chosen.vol
        signal = np.sign(gap).where(gap.abs()>.01,0)
        chosen.assign(forecast=realised,gap=gap,signal=signal).loc["2024":].to_csv(out/"daily_signals.csv")
        daily.loc["2024":].to_csv(out/"underlying.csv")
        for variant,direction in (("strategy",None),("long",1),("short",-1),("cash",0)):
            orders = signal if direction is None else pd.Series(direction,index=daily.index)
            ledger,trades,skips = simulate(daily,chosen,quotes,orders,2024,2025,hedged=hedged)
            ledger.to_csv(out/(variant+"_ledger.csv"),index=False)
            results.append(dict(symbol=symbol.upper(),variant=variant,hedged=hedged,
                                **metrics(ledger,trades)))
            if variant=="strategy":
                fills = reconcile(ledger,trades,quotes,daily)
                for leg in ("C","P"):
                    fills[leg+"_contract_id"] = [getattr(quotes[f.date,f.expiry,f.strike],leg+"_contract_id")
                                                 for f in fills.itertuples()]
                fills.to_csv(out/"fills.csv",index=False)
                trades.to_csv(out/"trades.csv",index=False)
                skips.to_csv(out/"skips.csv",index=False)
    result = pd.DataFrame(results)
    result.to_csv(ETF/"comparison.csv",index=False)
    print(result[["symbol","variant","hedged","trades","annual_excess"]].to_string(index=False))
    return markets
