"""Stochastic-volatility and path-dependent pricing with reproducible benchmarks."""
import numpy as np
import pandas as pd
from volt.pricing.models import bsm, black, heston, baw, greeks, implied
from volt.layout import MODELS


def simulate_paths(spot,strike,t,r,q,v0,kappa,theta,xi,rho,steps=252,paths=40000,seed=42):
    """Full-truncation Euler for variance, log Euler for spot, arithmetic Asian call."""
    if min(spot,strike,t,v0,kappa,theta,steps,paths)<=0 or xi<0 or abs(rho)>1:
        raise ValueError("Invalid simulation parameters")
    rng = np.random.default_rng(seed)
    dt = t/steps
    log_spot = np.full(paths,np.log(spot))
    variance = np.full(paths,v0,dtype=float)
    average = np.zeros(paths)
    for _ in range(steps):
        z,w = rng.standard_normal((2,paths))
        positive = np.maximum(variance,0)
        shock = np.sqrt(positive*dt)
        log_spot += (r-q-positive/2)*dt+shock*z
        variance += kappa*(theta-positive)*dt+xi*shock*(rho*z+np.sqrt(1-rho*rho)*w)
        average += np.exp(log_spot)/steps
    values = {}
    for name,underlying in (("European",np.exp(log_spot)),("Asian",average)):
        payoff = np.exp(-r*t)*np.maximum(underlying-strike,0)
        values[name] = (payoff.mean(),payoff.std(ddof=1)/np.sqrt(paths))
    return values


def validate_greeks():
    rows = []
    for side in (1,-1):
        args = [100,105,1,.03,.01,.2]
        analytic = greeks(*args,side)
        def value(**changes):
            x = list(args)
            for index,change in changes.items():
                x[int(index)] += change
            return bsm(*x,side)
        def diff(index,h):
            return (value(**{str(index):h})-value(**{str(index):-h}))/(2*h)
        def second(index,h):
            return (value(**{str(index):h})-2*value()+value(**{str(index):-h}))/h**2
        def mixed(index,h):
            return sum(a*b*value(**{"0":a*.01,str(index):b*h}) for a in (-1,1) for b in (-1,1))/(4*.01*h)
        numerical = dict(delta=diff(0,.01),gamma=second(0,.01),theta=-diff(2,.0001),
                         rho=diff(3,.0001),vega=diff(5,.0001),volga=second(5,.0001),
                         vanna=mixed(5,.0001),charm=-mixed(2,.0001))
        for name,estimate in numerical.items():
            rows.append(dict(side=side,greek=name,analytic=analytic[name],numerical=estimate,
                             error=analytic[name]-estimate))
    return pd.DataFrame(rows)


def quantlib_comparison():
    import QuantLib as ql
    today = ql.Date(2,1,2025)
    maturity = today+365
    dc = ql.Actual365Fixed()
    ql.Settings.instance().evaluationDate = today
    spot = ql.QuoteHandle(ql.SimpleQuote(100))
    rates = ql.YieldTermStructureHandle(ql.FlatForward(today,.03,dc))
    dividend = ql.YieldTermStructureHandle(ql.FlatForward(today,.01,dc))
    volatility = ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today,ql.NullCalendar(),.2,dc))
    process = ql.BlackScholesMertonProcess(spot,dividend,rates,volatility)
    stochastic = ql.HestonProcess(rates,dividend,spot,.04,2,.04,.35,-.6)
    engine = ql.AnalyticHestonEngine(ql.HestonModel(stochastic),144)
    rows = []
    for strike in (90,100,105,115):
        for side in (1,-1):
            payoff = ql.PlainVanillaPayoff(side,strike)
            option = ql.VanillaOption(payoff,ql.EuropeanExercise(maturity))
            forward = 100*np.exp(.02)
            for model,ref,local in (
                    ("BSM",ql.AnalyticEuropeanEngine(process),bsm(100,strike,1,.03,.01,.2,side)),
                    ("Heston",engine,heston(forward,strike,1,.03,.04,2,.04,.35,-.6)
                     -(forward-strike)*np.exp(-.03)*(side<0))):
                option.setPricingEngine(ref)
                rows.append(dict(model=model,strike=strike,side=side,local=local,reference=option.NPV()))
            option = ql.VanillaOption(payoff,ql.AmericanExercise(today,maturity))
            option.setPricingEngine(ql.BaroneAdesiWhaleyApproximationEngine(process))
            rows.append(dict(model="BAW",strike=strike,side=side,local=baw(100,strike,1,.03,.01,.2,side),
                             reference=option.NPV()))
    frame = pd.DataFrame(rows)
    frame["error"] = frame.local-frame.reference
    frame["quantlib"] = ql.__version__
    return frame


def run():
    checks = validate_greeks()
    checks.to_csv(MODELS/"greek_checks.csv",index=False)
    samples = []
    for steps in (64,252):
        for name,(price,stderr) in simulate_paths(100,105,1,.03,.01,.04,2,.04,.35,-.6,steps).items():
            reference = heston(100*np.exp(.02),105,1,.03,.04,2,.04,.35,-.6) if name=="European" else None
            samples.append(dict(payoff=name,steps=steps,paths=40000,seed=42,price=price,
                                standard_error=stderr,reference=reference))
    pd.DataFrame(samples).to_csv(MODELS/"path_pricing.csv",index=False)
    try:
        reference = quantlib_comparison()
    except ModuleNotFoundError as exc:
        if exc.name!="QuantLib":
            raise
        print("QuantLib benchmark requires the optional validation dependency.")
    else:
        reference.to_csv(MODELS/"quantlib_comparison.csv",index=False)
        print("QuantLib maximum absolute errors",reference.groupby("model").error.apply(lambda x:x.abs().max()))
