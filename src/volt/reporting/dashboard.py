"""Build one offline website from the saved research tables."""
import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from volt.layout import CHECKS, ETF, FORECAST, GLOBAL, MARKET, MODELS, REPORTS, RESULTS, RISK, SPX


def rows(path, columns=None):
    frame = pd.read_csv(path, usecols=columns)
    return json.loads(frame.to_json(orient="records", double_precision=10))


def preview(path):
    if path.suffix == ".csv":
        frame = pd.read_csv(path,nrows=5)
    elif path.suffix == ".parquet":
        frame = next(pq.ParquetFile(path).iter_batches(batch_size=5)).to_pandas()
    else:
        return None
    return json.loads(frame.to_json(orient="split",date_format="iso",double_precision=6))


def website_data(public=False):
    config = json.loads((CHECKS/"configuration.json").read_text())
    models = pd.read_csv(MODELS/"surfaces.csv")
    selections = pd.read_csv(MARKET/"daily_selection.csv")
    sample = selections.loc[selections.valid.eq(True)].iloc[-1]
    quote = dict(date=sample.date, spot=sample.UNDERLYING_LAST, strike=sample.STRIKE,
                 days=int(sample.days), forward=sample.forward, rate=sample.rate, iv=sample.iv)
    strikes = models[["date","days","strike","observed_iv","sabr_iv","market_call","heston_call","usable"]]
    files = []
    for path in (() if public else sorted(RESULTS.rglob("*"))):
        if path.is_file() and not path.name.startswith(".") and path.suffix != ".html":
            sample = None if path.name=="manifest.csv" else preview(path)
            files.append([path.relative_to(RESULTS).as_posix(),path.stat().st_size,sample])
    data = dict(
        model=config["model"], capital=config["capital"], files=files, quote=quote,
        spx=rows(SPX/"comparison.csv"), etf=rows(ETF/"comparison.csv"),
        validation=rows(RESULTS/"04_validation/comparison.csv"),
        spreads=rows(SPX/"spread_studies/comparison.csv"),
        cross=rows(GLOBAL/"cross_market.csv"),
        risk=rows(RISK/"entry_risk.csv"), stress=rows(RISK/"stress_scenarios.csv"),
        forecast=rows(FORECAST/"forecast_scores.csv"), vix=rows(FORECAST/"vix_scores.csv"),
        horizon=rows(FORECAST/"horizon_comparison.csv"),
        reverse=rows(RISK/"reverse_stress.csv"), exposures=rows(RISK/"portfolio_greeks.csv"),
        experiments=[] if public else rows(CHECKS/"experiments.csv"),
        paper=rows(SPX/"paper_replay/fills.csv"),
        portfolio=rows(RESULTS/"11_portfolio/ledger.csv"),
        allocation=rows(RESULTS/"11_portfolio/orders.csv"),
        dispersion=rows(GLOBAL/"dispersion_summary.csv"),
        decisions=rows(RISK/"order_decisions.csv"),
        greek_checks=rows(MODELS/"greek_checks.csv"),paths=rows(MODELS/"path_pricing.csv"),
        term=rows(FORECAST/"term_structure.csv"),skew=rows(MODELS/"skew_diagnostics.csv"),
        history=rows(FORECAST/"iv_history.csv"),
        sessions=rows(MARKET/"daily_sessions.csv",["date","spot","rate","vix_close"]),
        reference=rows(MODELS/"quantlib_comparison.csv") if (MODELS/"quantlib_comparison.csv").exists() else [],
        convergence=rows(MODELS/"convergence.csv"),
        surfaces=json.loads(strikes.to_json(orient="values",double_precision=7)),
        gaps=rows(SPX/"skips.csv"),
        sources=[] if public else list(config["inputs"]),
        markets={},
    )
    for name, folder in (("SPX",SPX),("SPY",ETF/"SPY"),("QQQ",ETF/"QQQ"),("IWM",ETF/"IWM")):
        fields = ["date", "equity"]
        portfolio = pd.read_csv(folder/"strategy_ledger.csv",usecols=fields)
        portfolio["drawdown"] = portfolio.equity / portfolio.equity.cummax() - 1
        ref = folder/"comparisons/cash" if name=="SPX" else folder
        series = pd.read_csv(ref/"cash_ledger.csv",usecols=["date","equity"])
        if not series.date.equals(portfolio.date):
            raise ValueError(f"Mismatched ledger dates for {name}")
        portfolio["cash"] = series.equity
        portfolio["excess"] = portfolio.equity - portfolio.cash
        columns = ["date", "iv", "forecast_vol"] if name == "SPX" else ["date", "vol", "forecast"]
        signals = pd.read_csv(folder/("signals.csv" if name=="SPX" else "daily_signals.csv"), usecols=columns)
        signals = signals.set_index("date")
        portfolio["implied"] = portfolio.date.map(signals["iv" if name=="SPX" else "vol"])
        portfolio["forecast"] = portfolio.date.map(signals["forecast_vol" if name=="SPX" else "forecast"])
        trades = rows(folder/"trades.csv")
        fills = rows(folder/("execution_audit.csv" if name=="SPX" else "fills.csv"))
        if len(fills) != 2 * len(trades):
            raise ValueError(f"Incomplete fills for {name}")
        for i, trade in enumerate(trades):
            trade["fills"] = fills[2*i:2*i+2]
            if [fill["date"] for fill in trade["fills"]] != [trade["entry"], trade["exit"]]:
                raise ValueError(f"Unmatched trade dates for {name}")
            trade["forecast"] = signals.at[trade["signal_date"],"forecast_vol" if name=="SPX" else "forecast"]
            trade["implied"] = signals.at[trade["signal_date"],"iv" if name=="SPX" else "vol"]
        data["markets"][name] = dict(
            trades=trades, ledger=json.loads(portfolio.to_json(orient="records",double_precision=8)))
    return data


ASSETS = Path(__file__).resolve().parents[1] / "website"
SCRIPTS = (
    "core/ui.js",
    "core/charts.js",
    "views/portfolio.js",
    "views/volatility.js",
    "views/risk.js",
    "views/library.js",
    "views/pricing.js",
    "views/experiments.js",
    "core/explanations.js",
    "about/chapters.js",
    "about/guide.js",
    "core/navigation.js",
)
STYLES = ("core/base.css", "core/theme.css", "about/guide.css")


def bundle(files):
    return "\n".join((ASSETS / filename).read_text() for filename in files)


def render(out=REPORTS):
    template = (ASSETS/"dashboard.template.html").read_text()
    payload = json.dumps(website_data(),separators=(",",":"),allow_nan=False).replace("</","<\\/")
    html = template.replace("/* STYLE */",bundle(STYLES))
    html = html.replace("/* SCRIPT */",bundle(SCRIPTS)).replace("/* DATA */",payload)
    (out/"dashboard.html").write_text(html)


if __name__=="__main__":
    render()
    from volt.orchestration.pipeline import write_manifest
    write_manifest()
