import unittest
import numpy as np
from volt.pricing.models import bsm, black, implied, tree, baw, finite_difference, monte_carlo, greeks, heston, sabr


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.args = (100,105,1,.03,.01,.2)

    def test_parity(self):
        call = bsm(*self.args)
        put = bsm(*self.args,-1)
        self.assertAlmostEqual(call-put,100*np.exp(-.01)-105*np.exp(-.03))

    def test_inversion(self):
        for sign in (1,-1):
            price = black(100,105,1,.03,.2,sign)
            self.assertAlmostEqual(implied(price,100,105,1,.03,sign),.2)
        self.assertTrue(np.isnan(implied(101,100,105,1,.03)))

    def test_tree(self):
        self.assertAlmostEqual(tree(*self.args,american=False,steps=1000),bsm(*self.args,-1),delta=.01)
        self.assertGreater(tree(*self.args),bsm(*self.args,-1))

    def test_baw(self):
        self.assertAlmostEqual(baw(*self.args),tree(*self.args),delta=.15)

    def test_pde(self):
        self.assertAlmostEqual(finite_difference(*self.args),bsm(*self.args),delta=.03)

    def test_simulation(self):
        price,error = monte_carlo(*self.args)
        self.assertAlmostEqual(price,bsm(*self.args),delta=4*error)

    def test_greeks(self):
        g = greeks(*self.args)
        for name,index in (("delta",0),("vega",5),("rho",3),("theta",2)):
            x = list(self.args)
            x[index] += 1e-5
            derivative = (bsm(*x)-bsm(*self.args))/1e-5
            self.assertAlmostEqual(g[name],derivative*(-1 if name=="theta" else 1),delta=.003)

    def test_sabr(self):
        self.assertAlmostEqual(sabr(100,100,1,.2,0,0,1),.2)

    def test_heston(self):
        self.assertAlmostEqual(heston(100,105,1,.03,.04,2,.04,.001,0),black(100,105,1,.03,.2),delta=.0001)


if __name__=="__main__":
    unittest.main()
