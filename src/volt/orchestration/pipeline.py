"""Run the VOLT research experiment from the project root."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from volt.marketdata.spx import sessions, chain, select
from volt.layout import ROOT, CHAIN, DAILY, ETF_INPUT, SYMBOLS
from volt.marketdata.indices import SOURCE, INDICES, CORRELATION
from volt.volatility.forecast import forecasts, evaluate
from volt.execution.simulation import simulate, metrics, CAPITAL, DRAWDOWN_LIMIT

from volt.layout import MARKET, MODELS, FORECAST, VALIDATION, SPX, RISK, GLOBAL, ETF, REPORTS, CHECKS, RESULTS, prepare


from volt.orchestration.supervisor import (Request, Supervisor, MarketData, Prices, Forecasts,
                           Hypotheses, Experiment, Evaluation)
from dataclasses import asdict


def load_market() -> MarketData:
    daily = sessions()
    daily.to_csv(MARKET/"daily_sessions.csv")
    daily.loc[daily.spot.isna() | daily.rate.isna()].to_csv(MARKET/"missing_inputs.csv")
    data = chain()
    if not daily.index.is_unique or not daily.index.is_monotonic_increasing:
        raise ValueError("Invalid session calendar")
    if data.duplicated(["QUOTE_DATE","EXPIRE_DATE","STRIKE"]).any():
        raise ValueError("Duplicate market observations")
    return MarketData(daily,data)


def price(market: MarketData) -> Prices:
    from volt.pricing.benchmarks import run as advanced_pricing
    from volt.pricing.convergence import run as benchmarks
    advanced_pricing()
    benchmarks()
    daily,data = market
    selected = select(data,daily,MARKET)
    selected.dropna(subset=["iv"]).to_parquet(MARKET/"eligible_quotes.parquet")
    selected.to_csv(MARKET/"daily_selection.csv")
    contracts = selected[["EXPIRE_DATE","STRIKE"]].dropna().drop_duplicates()
    data = data.merge(contracts,on=["EXPIRE_DATE","STRIKE"])
    data.to_parquet(MARKET/"tracked_contracts.parquet",index=False)
    quotes = {(q.QUOTE_DATE,q.EXPIRE_DATE,q.STRIKE):q for q in data.itertuples(index=False)}
    if len(quotes)!=len(data):
        raise ValueError("Duplicate contract keys")
    del data
    print("Eligible sessions",selected.iv.count(),flush=True)
    return Prices(daily,selected,quotes)


def model_volatility(prices: Prices) -> Forecasts:
    from volt.volatility.surface import run as calibrate
    from volt.volatility.diagnostics import fit_diagnostics
    calibrate()
    fit_diagnostics()
    daily,selected,_ = prices
    predicted,parameters = forecasts(daily,selected.days)
    predicted.assign(implied=selected.iv**2,days=selected.days).to_csv(FORECAST/"daily_variance.csv")
    results = evaluate(daily,selected.days,predicted.assign(implied=selected.iv**2))
    public = daily.loc[daily.sp500_close.notna(),["sp500_close"]].copy()
    extended = pd.read_csv(ROOT/"data/etf/SP500_extension.csv",parse_dates=["observation_date"])
    extended = extended.set_index("observation_date").rename(columns={"SP500":"sp500_close"}).dropna()
    public = pd.concat([public,extended]).sort_index()
    public.index.name = "date"
    vix = pd.read_csv(ROOT/"data/cboe/VIX_History.csv",parse_dates=["DATE"],date_format="%m/%d/%Y")
    public["vix_close"] = vix.set_index("DATE").CLOSE
    public["returns"] = np.log(public.sp500_close).diff()
    horizon = pd.Series(30,index=public.index)
    public_predictions,public_parameters = forecasts(public,horizon,years=3,first_year=2020)
    public_predictions["vix"] = (public.vix_close/100)**2
    benchmark = evaluate(public,horizon,public_predictions,cutoff=2023).query("2020 <= date.dt.year <= 2025")
    public.join(public_predictions).to_csv(FORECAST/"vix_daily_inputs.csv")
    pd.DataFrame(public_parameters).to_csv(MODELS/"vix_garch_parameters.csv",index=False)
    results.to_csv(FORECAST/"spx_observations.csv",index=False)
    benchmark.to_csv(FORECAST/"vix_observations.csv",index=False)
    pd.DataFrame(parameters).to_csv(MODELS/"garch_parameters.csv",index=False)
    for name,frame in (("forecast",results),("vix",benchmark)):
        frame.groupby(["period","model","regime"])[["qlike","error"]].mean().to_csv(FORECAST/(name+"_scores.csv"))
    return Forecasts(prices,predicted)


def propose(models: Forecasts, request: Request) -> Hypotheses:
    predicted = models.variance
    selected = models.prices.selected
    candidates = {}
    for model in predicted:
        gap = np.sqrt(predicted[model])-selected.iv
        for threshold in request.thresholds:
            name = f"{model}_{threshold:.2f}"
            signal = np.sign(gap).where(gap.abs()>threshold,0)
            candidates[name] = signal
    pd.DataFrame(candidates).to_csv(VALIDATION/"candidate_signals.csv")
    return Hypotheses(models,candidates)


def validate(hypotheses: Hypotheses, request: Request) -> Experiment:
    daily,selected,quotes = hypotheses.forecasts.prices
    rows = []
    for name,signal in hypotheses.signals.items():
        ledger,trades,skips = simulate(daily,selected,quotes,signal,request.validation_start,request.validation_end,limits=request.limits)
        folder = VALIDATION/name
        folder.mkdir(exist_ok=True)
        ledger.to_csv(folder/"ledger.csv",index=False)
        trades.to_csv(folder/"trades.csv",index=False)
        skips.to_csv(folder/"skips.csv",index=False)
        rows.append(dict(name=name,**metrics(ledger,trades)))
    validation = pd.DataFrame(rows).set_index("name")
    winner = validation.sharpe.idxmax()
    print(validation[["trades","sharpe","annual_excess"]],flush=True)
    print("Frozen selection",winner,flush=True)
    validation.to_csv(VALIDATION/"comparison.csv")
    return Experiment(hypotheses,winner,validation)


def local_inputs():
    inputs = [CHAIN, DAILY, ROOT/"data/processed/cboe/vix_clean.parquet",
              ETF_INPUT/"DGS1MO.csv", ETF_INPUT/"SP500_extension.csv", ROOT/"data/cboe/VIX_History.csv"]
    for symbol in SYMBOLS:
        inputs.extend(ETF_INPUT/symbol/name for name in
                      ("underlying_prices.parquet", "options_2024.parquet", "options_2025.parquet"))
    inputs.extend(SOURCE/f"{index}_History.csv" for index in (*INDICES, *CORRELATION))
    missing = [str(path.relative_to(ROOT)) for path in inputs if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing local research inputs:\n" + "\n".join(missing))
    return inputs


def configure(winner: str, supervisor: Supervisor):
    inputs = local_inputs()
    config = dict(run=supervisor.id,request=asdict(supervisor.request),model=winner,capital=CAPITAL,drawdown_limit=DRAWDOWN_LIMIT,
                  validation="2015–2020",holdout="2021–2023",bootstrap_seed=42,
                  inputs={str(p.relative_to(ROOT)):checksum(p) for p in inputs},
                  code={str(p.relative_to(ROOT)):checksum(p) for p in sorted((ROOT/"src/volt").rglob("*"))
                        if p.is_file() and p.suffix in {".py",".js",".css",".html"}})
    (CHECKS/"configuration.json").write_text(json.dumps(config,indent=2))

def execute_orders(experiment: Experiment, request: Request) -> Evaluation:
    daily,selected,quotes = experiment.hypotheses.forecasts.prices
    predicted = experiment.hypotheses.forecasts.variance
    winner = experiment.winner
    signal = experiment.hypotheses.signals[winner]
    selected.assign(forecast_vol=np.sqrt(predicted[winner.split("_")[0]]),
                    gap=np.sqrt(predicted[winner.split("_")[0]])-selected.iv,
                    signal=signal,weekly_decision=daily.week.ne(daily.week.shift())).loc["2021":].to_csv(SPX/"signals.csv")
    decisions = []
    variants = {"strategy":{}, "double_cost":{"cost":2}, "delayed":{"delay":2},
                "alternate_days":{"frequency":2}, "unhedged":{"hedged":False},
                "long":{},"short":{},"cash":{}}
    rows = []
    for name,settings in variants.items():
        direction = {"long":1,"short":-1,"cash":0}.get(name)
        orders = signal if direction is None else pd.Series(direction,index=daily.index)
        ledger,trades,skips = simulate(daily,selected,quotes,orders,request.evaluation_start,request.evaluation_end,
                                       decisions=decisions if name=='strategy' else None,limits=request.limits,**settings)
        rows.append(dict(name=name,**metrics(ledger,trades)))
        folder = SPX/"comparisons"/name
        if name!="strategy":
            folder.mkdir(parents=True,exist_ok=True)
            trades.to_csv(folder/"trades.csv",index=False)
            skips.to_csv(folder/"skips.csv",index=False)
        else:
            folder = SPX
        ledger.to_csv(folder/(name+"_ledger.csv"),index=False)
        if name=="strategy":
            from volt.execution.audit import reconcile
            reconcile(ledger,trades,quotes,daily).to_csv(SPX/"execution_audit.csv",index=False)
            trades.to_csv(SPX/"trades.csv",index=False)
            skips.to_csv(SPX/"skips.csv",index=False)
    table = pd.DataFrame(rows).set_index("name")
    table.to_csv(SPX/"comparison.csv")
    print(table[["trades","annual_excess","sharpe","max_drawdown","ci_low","ci_high"]])
    print("Skipped",pd.read_csv(SPX/"skips.csv").reason.value_counts())
    pd.DataFrame(decisions).to_csv(RISK/"order_decisions.csv",index=False)
    strategy = table.loc["strategy"]
    passed = bool(strategy.annual_excess>0 and strategy.ci_low>0 and
                  strategy.max_drawdown>=-DRAWDOWN_LIMIT and table.at["double_cost","annual_excess"]>0)
    return Evaluation(table,passed)


def research_extensions(daily):
    from volt.risk.analysis import run as risk_report
    from volt.research.cross_market import run as compare_markets
    risk_report()
    compare_markets()
    from volt.research.etf import run as compare_etfs
    etf_markets = compare_etfs()
    from volt.research.spreads import run as compare_spreads
    compare_spreads(daily)
    from volt.execution.paper import example
    example()
    from volt.portfolio.account import run as run_portfolio
    run_portfolio(etf_markets)
    from volt.research.horizon import run as compare_horizons
    compare_horizons(daily)


def execute():
    local_inputs()
    prepare()
    request = Request()
    supervisor = Supervisor(request)
    supervisor.emit("supervisor","started",request=asdict(request))
    market = supervisor.call("data",load_market)
    prices = supervisor.call("pricing",price,market)
    del market
    models = supervisor.call("volatility",model_volatility,prices)
    hypotheses = supervisor.call("alpha",propose,models,request)
    experiment = supervisor.call("risk",validate,hypotheses,request)
    configure(experiment.winner,supervisor)
    evaluation = supervisor.call("execution",execute_orders,experiment,request)
    supervisor.call("risk",research_extensions,prices.sessions)
    supervisor.finish(evaluation,experiment.winner)
    from volt.reporting.dashboard import render
    render()
    write_manifest()


def write_manifest():
    files = sorted(p for p in RESULTS.rglob("*") if p.is_file() and p.name!="manifest.csv" and not p.name.startswith("."))
    pd.DataFrame([dict(file=str(p.relative_to(RESULTS)),bytes=p.stat().st_size,sha256=checksum(p))
                  for p in files]).to_csv(CHECKS/"manifest.csv",index=False)


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda:source.read(1024*1024),b""):
            digest.update(block)
    return digest.hexdigest()


if __name__=="__main__":
    execute()
