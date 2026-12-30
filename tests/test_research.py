"""Regression checks for delayed trading, financing and the recorded research run."""
import hashlib
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
from volt.execution.audit import reconcile
from volt.execution.simulation import simulate, CAPITAL
from volt.layout import SPX, CHECKS, RESULTS, ETF
from volt.marketdata.spx import ROOT
from volt.orchestration.pipeline import checksum


class SimulationTests(unittest.TestCase):
    def setUp(self):
        dates = pd.bdate_range("2023-01-02",periods=20)
        self.daily = pd.DataFrame(dict(spot=100.,rate=.05,week=dates.to_period("W-FRI")),index=dates)
        self.expiry = pd.Timestamp("2023-02-01")
        self.selected = pd.DataFrame(dict(STRIKE=100.,EXPIRE_DATE=self.expiry,delta=0.),index=dates)
        self.quotes = {}
        for date in dates:
            self.quotes[date,self.expiry,100.] = SimpleNamespace(
                QUOTE_DATE=date,valid=True,UNDERLYING_LAST=100.,STRIKE=100.,days=(self.expiry-date).days,
                vol=.2,mid=4.,spread=.4,delta=0.,C_BID=1.9,P_BID=1.9,C_ASK=2.1,P_ASK=2.1)

    def replay(self,direction):
        signal = pd.Series(0.,index=self.daily.index)
        signal.iloc[0] = direction
        ledger,trades,skips = simulate(self.daily,self.selected,self.quotes,signal,2023,2023)
        reconcile(ledger,trades,self.quotes,self.daily)
        return ledger,trades,skips

    def test_spreads_and_fees(self):
        for direction in (-1,1):
            ledger,trades,_ = self.replay(direction)
            self.assertEqual(trades.entry.iloc[0],self.daily.index[1])
            self.assertEqual(trades.exit.iloc[0],self.daily.index[6])
            self.assertAlmostEqual(trades.spread_cost.sum(),40)
            self.assertAlmostEqual(trades.commission.sum(),6)
            self.assertAlmostEqual(trades.pnl.sum(),-46+ledger.financing.sum(),places=6)

    def test_missing_exit(self):
        del self.quotes[self.daily.index[6],self.expiry,100.]
        _,trades,skips = self.replay(1)
        self.assertEqual(trades.exit.iloc[0],self.daily.index[7])
        self.assertIn("deferred exit",skips.reason.values)

    def test_cash(self):
        ledger,trades,_ = self.replay(0)
        self.assertTrue(trades.empty)
        self.assertAlmostEqual(ledger.equity.iloc[-1],CAPITAL*np.exp(.05*25/365),places=6)


@unittest.skipUnless((CHECKS / "configuration.json").is_file(), "Requires a completed local research run")
class ReleaseTests(unittest.TestCase):
    def test_manifest(self):
        config = json.loads((CHECKS/"configuration.json").read_text())
        for name,expected in config["code"].items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),expected)
        for name,expected in config["inputs"].items():
            self.assertEqual(checksum(ROOT/name),expected)
        for row in pd.read_csv(CHECKS/"manifest.csv").itertuples():
            self.assertEqual(checksum(RESULTS/row.file),row.sha256)

    def test_ledger(self):
        root = SPX
        trades = pd.read_csv(root/"trades.csv")
        fills = pd.read_csv(root/"execution_audit.csv")
        ledger = pd.read_csv(root/"strategy_ledger.csv")
        self.assertEqual(len(fills),2*len(trades))
        self.assertTrue((trades.signal_date<trades.entry).all())
        self.assertTrue((trades.entry<trades.exit).all())
        self.assertTrue((trades.exit<trades.expiry).all())
        self.assertAlmostEqual(trades.pnl.sum(),ledger.equity.iloc[-1]-CAPITAL-ledger.benchmark_interest.sum(),places=5)
        self.assertAlmostEqual(fills.option_cashflow.sum(),ledger.option_pnl.sum()-ledger.spread_cost.sum(),places=5)
        np.testing.assert_allclose(ledger.fees,ledger.spread_cost+ledger.hedge_cost+ledger.commission)

    def test_etf_fills(self):
        for symbol in ("SPY","QQQ","IWM"):
            folder = ETF/symbol
            fills = pd.read_csv(folder/"fills.csv")
            trades = pd.read_csv(folder/"trades.csv")
            self.assertEqual(len(fills),2*len(trades))
            for leg in ("C","P"):
                ids = fills[leg+"_contract_id"].to_numpy()
                np.testing.assert_array_equal(ids[::2],ids[1::2])
            ledger = pd.read_csv(folder/"strategy_ledger.csv")
            self.assertAlmostEqual(trades.pnl.sum(),ledger.equity.iloc[-1]-CAPITAL-ledger.benchmark_interest.sum(),places=5)

    def test_spread_fills(self):
        folder = SPX/"spread_studies"
        fills = pd.read_csv(folder/"fills.csv")
        trades = pd.read_csv(folder/"trades.csv").set_index(["study","signal"])
        groups = fills.groupby(["study","signal"])
        self.assertTrue(groups.size().eq(pd.Series([6 if k[0]=="butterfly" else 4 for k in groups.size().index],
                                                 index=groups.size().index)).all())
        self.assertTrue(groups.side.sum().eq(0).all())
        self.assertTrue((fills.commission==1.5*fills.side.abs()).all())
        self.assertTrue((fills.price==np.where(fills.side>0,fills.ask,fills.bid)).all())
        butterfly = fills[(fills.study=="butterfly")&(fills.session==fills.groupby(["study","signal"]).session.transform("min"))]
        for _,legs in butterfly.groupby("signal"):
            legs = legs.sort_values("strike")
            self.assertEqual(legs.side.tolist(),[1,-2,1])
            self.assertAlmostEqual(legs.strike.iloc[0]+legs.strike.iloc[2],2*legs.strike.iloc[1])
        cash = (fills.cashflow-fills.commission).groupby([fills.study,fills.signal]).sum()
        np.testing.assert_allclose(trades.net.sort_index(),cash.sort_index(),atol=1e-7)
        self.assertTrue((fills.session>fills.signal).all())
        self.assertTrue((fills.session<fills.expiry).all())

    def test_portfolio(self):
        folder = RESULTS/"11_portfolio"
        ledger = pd.read_csv(folder/"ledger.csv")
        fills = pd.read_csv(folder/"fills.csv")
        opens = fills[fills.action=="entry"]
        exits = fills[fills.action=="exit"]
        self.assertEqual(len(opens),len(exits))
        self.assertTrue(ledger.positions.between(0,3).all())
        self.assertEqual(ledger.positions.iloc[-1],0)
        expected = CAPITAL+ledger.interest.sum()+ledger.dividends.sum()+fills.cashflow.sum()
        self.assertAlmostEqual(expected,ledger.equity.iloc[-1],places=5)
        cashflows = fills.groupby("date").cashflow.sum().reindex(ledger.date,fill_value=0)
        cash = CAPITAL+(cashflows.to_numpy()+ledger.interest+ledger.dividends).cumsum()
        np.testing.assert_allclose(cash,ledger.cash,atol=1e-5,rtol=0)
        baseline = CAPITAL*(1+ledger.interest/ledger.cash.shift(1)).fillna(1).cumprod()
        np.testing.assert_allclose(ledger.cash_benchmark,baseline,atol=1e-5,rtol=0)
        np.testing.assert_allclose(ledger.excess,ledger.equity-baseline,atol=1e-5,rtol=0)
        marks = pd.read_csv(folder/"positions.csv")
        value = (marks.units*marks.mid+marks.hedge*marks.spot).groupby(marks.date).sum()
        np.testing.assert_allclose(ledger.equity,ledger.cash+value.reindex(ledger.date,fill_value=0).to_numpy(),atol=1e-5,rtol=0)


if __name__=="__main__":
    unittest.main()
