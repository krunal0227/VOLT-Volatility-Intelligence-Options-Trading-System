import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from volt.pricing.benchmarks import simulate_paths, validate_greeks, quantlib_comparison
from volt.pricing.contracts import Curve, Contract, INSTRUMENTS
from volt.pricing.models import black, implied
from volt.risk.orders import Order, Limits, approve
from volt.orchestration.supervisor import Request


class ArchitectureTests(unittest.TestCase):
    def test_checkpoint(self):
        from volt.portfolio.account import Account
        import json
        book = Account()
        date = pd.Timestamp("2025-02-03")
        order = Order(date,date+pd.Timedelta(days=30),100,1,0,1)
        book.step(date,.03,{},{"SPY":order},{})
        restored = Account.restore(json.loads(json.dumps(book.checkpoint(),default=str)))
        self.assertEqual(book.checkpoint(),restored.checkpoint())
        with self.assertRaises(ValueError):
            restored.step(date,.03,{}, {}, {})

    def test_api(self):
        from volt.api.service import application
        import json
        def request(path,query="",method="GET"):
            statuses = []
            result = application({"REQUEST_METHOD":method,"PATH_INFO":path,"QUERY_STRING":query},
                                 lambda status,headers: statuses.append(status))
            return statuses[0],json.loads(result[0])
        status,body = request("/v1/price","price=100&strike=105&rate=.03&volatility=.2&years=1")
        self.assertEqual(status,"200 OK")
        self.assertAlmostEqual(body["value"],black(100*np.exp(.03),105,1,.03,.2))
        self.assertEqual(request("/v1/price","price=NaN")[0],"400 Bad Request")
        self.assertEqual(request("/v1/price",method="POST")[0],"405 Method Not Allowed")
        self.assertEqual(request("/v1/unknown")[0],"404 Not Found")
    def test_inversion(self):
        for side in (-1,1):
            for method in ("newton","bisection","brent"):
                price = black(105,100,.5,.03,.23,side)
                self.assertAlmostEqual(implied(price,105,100,.5,.03,side,method),.23,places=9)
        self.assertTrue(np.isnan(implied(-1,105,100,.5,.03)))

    def test_settlement(self):
        self.assertEqual(INSTRUMENTS["SPX"].settle(105,100,1), (500,0))
        self.assertEqual(INSTRUMENTS["SPY"].settle(95,100,-1),(10000,-100))
        self.assertEqual(INSTRUMENTS["SPY"].settle(105,100,-1),(0,0))

    def test_curves(self):
        domestic = Curve("USD",(.5,1),(.03,.04))
        stock = Contract("SPX","index","USD","European","cash",100)
        call = stock.price(100,105,1,.2,domestic)
        put = stock.price(100,105,1,.2,domestic,-1)
        self.assertAlmostEqual(call-put,100-105*domestic.discount(1))
        with self.assertRaises(ValueError):
            domestic.discount(2)

    def test_limits(self):
        with self.assertRaises(ValueError):
            Limits(stress_fraction=-1)
        with self.assertRaises(ValueError):
            Request(evaluation_start=2020)

    def test_order_gate(self):
        date = pd.Timestamp("2023-01-03")
        order = Order(date-pd.Timedelta(days=1),date+pd.Timedelta(days=30),100,1,0,1)
        q = SimpleNamespace(QUOTE_DATE=date,STRIKE=100,days=30,valid=True,mid=4,spread=.4,delta=0,vol=.2,
                            UNDERLYING_LAST=100,C_BID=1.9,C_ASK=2.1,P_BID=1.9,P_ASK=2.1)
        self.assertTrue(approve(order,q,date,100000,.03,100).approved)
        self.assertFalse(approve(order,q,date,10,.03,100).approved)
        short = Order(order.signal_date,order.expiry,100,-1,0,1)
        self.assertFalse(approve(short,q,date,100000,.03,100,limits=Limits(.00001)).approved)
        q.C_BID = 5
        self.assertFalse(approve(order,q,date,100000,.03,100).approved)

    def test_greeks(self):
        self.assertLess(validate_greeks().error.abs().max(),.00001)

    def test_paths(self):
        args = (100,105,1,.03,.01,.04,2,.04,.35,-.6)
        result = simulate_paths(*args,steps=24,paths=1000)
        self.assertEqual(result,simulate_paths(*args,steps=24,paths=1000))
        self.assertGreater(result["European"][0],result["Asian"][0])

    def test_quantlib(self):
        try:
            results = quantlib_comparison()
        except ModuleNotFoundError as exc:
            if exc.name!="QuantLib":
                raise
            self.skipTest("Optional QuantLib dependency")
        self.assertEqual(len(results),24)
        self.assertLess(results.error.abs().max(),1e-6)


if __name__=="__main__":
    unittest.main()
