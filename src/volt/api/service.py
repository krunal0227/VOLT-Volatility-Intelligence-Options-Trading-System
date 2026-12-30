"""Read-only local VOLT JSON API. Run python -m volt.api from the project root."""
import argparse
import json
from math import isfinite
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server
import pandas as pd
from volt.layout import CHECKS, SPX, GLOBAL, RISK
from volt.pricing.models import bsm, black, greeks
from volt.portfolio.account import OUT


TABLES = {
    "/v1/portfolio": OUT/"ledger.csv",
    "/v1/positions": OUT/"positions.csv",
    "/v1/orders": OUT/"orders.csv",
    "/v1/fills": OUT/"fills.csv",
    "/v1/spreads": SPX/"spread_studies/comparison.csv",
    "/v1/risk": RISK/"entry_risk.csv",
    "/v1/dispersion": GLOBAL/"dispersion_summary.csv",
    "/v1/experiments": CHECKS/"experiments.csv",
}


def price(query):
    model = query.get("model","bsm")
    if model not in ("bsm","black76"):
        raise ValueError("Unknown model")
    side = query.get("side","call")
    if side not in ("call","put"):
        raise ValueError("Invalid option type")
    direction = 1 if side=="call" else -1
    s,k,t,v = [float(query[key]) for key in ("price","strike","years","volatility")]
    r,q = float(query.get("rate",0)),float(query.get("yield",0))
    if not all(isfinite(x) for x in (s,k,t,v,r,q)) or not (0<s<=1e9 and 0<k<=1e9 and
            0<t<=30 and 0<v<=10 and abs(r)<=1 and abs(q)<=1):
        raise ValueError("Invalid valuation input")
    if model=="black76":
        value = black(s,k,t,r,v,direction)
        q = r
    else:
        value = bsm(s,k,t,r,q,v,direction)
    output = dict(model=model,side=side,value=value,greeks=greeks(s,k,t,r,q,v,direction))
    if model=="black76":
        # The forward is held constant, so the rate derivative only reflects discounting.
        output["greeks"]["rho"] = -t*value
    return output


def dispatch(path,query):
    if path=="/v1/price":
        return price(query)
    if path=="/v1/status":
        return dict(run=json.loads((CHECKS/"configuration.json").read_text())["run"],
                    mode="historical",endpoints=[*TABLES,"/v1/price"])
    if path not in TABLES:
        raise LookupError("Unknown endpoint")
    limit = int(query.get("limit",100))
    if not 1<=limit<=1000:
        raise ValueError("Limit must be 1–1000")
    data = pd.read_csv(TABLES[path])
    if "symbol" in query:
        if "symbol" not in data:
            raise ValueError("This table has no symbols")
        data = data[data.symbol==query["symbol"].upper()]
    return dict(count=len(data),rows=json.loads(data.tail(limit).to_json(orient="records")))


def application(environ,start_response):
    status = "200 OK"
    try:
        if environ["REQUEST_METHOD"]!="GET":
            status,body = "405 Method Not Allowed",{"error":"GET only"}
        else:
            args = parse_qs(environ.get("QUERY_STRING",""),max_num_fields=16)
            body = dispatch(environ["PATH_INFO"],{k:v[-1] for k,v in args.items()})
    except (ValueError,KeyError,OverflowError):
        status,body = "400 Bad Request",{"error":"Invalid or missing parameters"}
    except LookupError:
        status,body = "404 Not Found",{"error":"Unknown endpoint"}
    except FileNotFoundError:
        status,body = "503 Service Unavailable",{"error":"Research output unavailable"}
    payload = json.dumps(body,allow_nan=False).encode()
    start_response(status,[("Content-Type","application/json"),("Content-Length",str(len(payload))),
                           ("Cache-Control","no-store")])
    return [payload]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8765)
    args = parser.parse_args()
    with make_server("127.0.0.1",args.port,application) as server:
        print(f"VOLT API listening on 127.0.0.1:{server.server_port}",flush=True)
        server.serve_forever()
