"""Synthetic example for a checkout without market data."""
from math import exp
from volt import bsm, greeks, implied


def main():
    spot, strike, years, rate, yield_rate, volatility = 100., 105., 1., .03, .01, .20
    price = bsm(spot, strike, years, rate, yield_rate, volatility)
    forward = spot * exp((rate-yield_rate)*years)
    recovered = implied(price, forward, strike, years, rate)
    assert abs(recovered-volatility)<1e-8
    print("Call price", round(price, 6), "implied volatility", round(recovered, 6))
    print("Greeks", greeks(spot, strike, years, rate, yield_rate, volatility))


if __name__=="__main__":
    main()
