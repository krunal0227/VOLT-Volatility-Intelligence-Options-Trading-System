"""Stable project paths shared by the research stages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT/"data").is_dir() and (Path.cwd()/"data").is_dir():
    ROOT = Path.cwd()
DATA = ROOT/"data/processed"
CHAIN = DATA/"optionsdx/optionsdx_spx_eod_2010_2023.parquet"
DAILY = DATA/"merged/daily_market_reference.parquet"
ETF_INPUT = ROOT/"data/etf"
SYMBOLS = ("spy","qqq","iwm")

RESULTS = ROOT/"results"
MARKET = RESULTS/"01_market"
MODELS = RESULTS/"02_models"
FORECAST = RESULTS/"03_forecasts"
VALIDATION = RESULTS/"04_validation"
SPX = RESULTS/"05_spx"
RISK = RESULTS/"06_risk"
GLOBAL = RESULTS/"07_cross_market"
ETF = RESULTS/"08_etf"
REPORTS = RESULTS/"09_reports"
CHECKS = RESULTS/"10_verification"


def prepare():
    for path in (MARKET,MODELS,FORECAST,VALIDATION,SPX,RISK,GLOBAL,ETF,REPORTS,CHECKS):
        path.mkdir(parents=True,exist_ok=True)
