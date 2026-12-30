"""Numerical pricing benchmark on synthetic contracts."""
from math import exp
import pandas as pd
from volt.layout import MODELS
from volt.pricing.models import bsm, tree, finite_difference, monte_carlo, baw, heston


def run():
    rows = []
    args = (100,105,1,.03,.01,.2)
    for side in (1,-1):
        reference = bsm(*args,side)
        for steps in (100,200,400,800):
            for model,price in (("CRR",tree(*args,side,steps,False)),
                                ("PDE",finite_difference(*args,side,steps))):
                rows.append(dict(model=model,side=side,resolution=steps,price=price,
                                 reference=reference,error=price-reference))
        for paths in (10000,100000,500000):
            price,stderr = monte_carlo(*args,side,paths)
            rows.append(dict(model="Monte Carlo",side=side,resolution=paths,price=price,
                             reference=reference,error=price-reference,standard_error=stderr))
    reference = tree(*args,steps=2000)
    price = baw(*args)
    rows.append(dict(model="BAW American put",side=-1,price=price,reference=reference,error=price-reference))
    reference = bsm(*args)
    for xi in (.1,.01,.001):
        price = heston(100*exp(.02),105,1,.03,.04,2,.04,xi,0)
        rows.append(dict(model="Heston constant variance limit",side=1,resolution=xi,
                         price=price,reference=reference,error=price-reference))
    pd.DataFrame(rows).to_csv(MODELS/"convergence.csv",index=False)
