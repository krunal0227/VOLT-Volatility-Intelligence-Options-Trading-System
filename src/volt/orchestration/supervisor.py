"""Typed inputs and events for the local research supervisor."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, NamedTuple, TypeVar
from uuid import uuid4
import json
import pandas as pd

from volt.layout import CHECKS
from volt.risk.orders import Limits


@dataclass(frozen=True)
class Request:
    validation_start: int = 2015
    validation_end: int = 2020
    evaluation_start: int = 2021
    evaluation_end: int = 2023
    thresholds: tuple = (.01,.02,.03)
    limits: Limits = Limits()

    def __post_init__(self):
        if not self.validation_start <= self.validation_end < self.evaluation_start <= self.evaluation_end:
            raise ValueError("Validation and evaluation must be chronological and disjoint")
        if not self.thresholds or not all(0<x<1 for x in self.thresholds):
            raise ValueError("Invalid signal thresholds")


class MarketData(NamedTuple):
    sessions: pd.DataFrame
    chains: pd.DataFrame


class Prices(NamedTuple):
    sessions: pd.DataFrame
    selected: pd.DataFrame
    quotes: Dict[tuple,object]


class Forecasts(NamedTuple):
    prices: Prices
    variance: pd.DataFrame


class Hypotheses(NamedTuple):
    forecasts: Forecasts
    signals: Dict[str,pd.Series]


class Experiment(NamedTuple):
    hypotheses: Hypotheses
    winner: str
    validation: pd.DataFrame


class Evaluation(NamedTuple):
    comparison: pd.DataFrame
    approved: bool


T = TypeVar("T")


class Supervisor:
    def __init__(self, request: Request):
        self.request = request
        self.id = uuid4().hex[:12]
        self.log = CHECKS/"events.jsonl"
        self.history = CHECKS/"experiments.csv"

    def emit(self, agent, status, **facts):
        event = dict(run=self.id,utc=datetime.now(timezone.utc).isoformat(),agent=agent,status=status,**facts)
        with self.log.open("a") as output:
            output.write(json.dumps(event)+"\n")

    def call(self, agent: str, task: Callable[...,T], *args) -> T:
        self.emit(agent,"started")
        try:
            value = task(*args)
        except Exception as exc:
            self.emit(agent,"failed",error=str(exc))
            raise
        self.emit(agent,"completed",output=type(value).__name__)
        return value

    def finish(self, evaluation: Evaluation, winner: str):
        row = evaluation.comparison.loc["strategy"]
        record = dict(run=self.id,utc=datetime.now(timezone.utc).isoformat(),model=winner,
                      trades=int(row.trades),annual_excess=row.annual_excess,sharpe=row.sharpe,
                      approved=evaluation.approved,request=json.dumps(asdict(self.request)))
        pd.DataFrame([record]).to_csv(self.history,mode="a",header=not self.history.exists(),index=False)
        self.emit("supervisor","completed",model=winner,approved=evaluation.approved)
