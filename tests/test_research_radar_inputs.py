"""Regression checks for the opt-in research inputs."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from radar_core import load_prices, tiers
from research.radar_inputs import gather_returns, load_cached_prices, pack_tier_inputs


class ResearchInputsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        before = Path.cwd()
        self.addCleanup(os.chdir, before)
        os.chdir(directory.name)
        Path("data/history").mkdir(parents=True)
        self.write_prices("data/history/2025.csv.gz", [
            ("2025-01-02", "1234", 10, "TWSE"),
            ("2025-01-02", "0031", 5, "TWSE"),
            ("2025-01-03", "5678", 30, "TPEX"),
        ])
        self.write_prices("data/prices.csv", [("2025-01-02", "1234", 20, "TWSE")])

    def write_prices(self, name, rows):
        pd.DataFrame(rows, columns=["date", "code", "close", "market"]).to_csv(name, index=False)

    def assert_prices(self, left, right):
        pd.testing.assert_frame_equal(left, right, check_exact=True)
        self.assertEqual(left.code.tolist(), ["1234"])

    def test_cold_warm_invalidation_and_corruption(self):
        expected = load_prices()
        self.assert_prices(expected, load_cached_prices("cache"))
        path, = Path("cache").glob("*.parquet")
        prior = path.stat()
        self.assert_prices(expected, load_cached_prices("cache"))
        self.assertEqual(path.stat().st_ino, prior.st_ino)
        self.assertEqual(path.stat().st_mtime_ns, prior.st_mtime_ns)
        path.write_bytes(b"truncated")
        self.assert_prices(expected, load_cached_prices("cache"))
        self.assertGreater(path.stat().st_size, len(b"truncated"))

        self.write_prices("data/prices.csv", [("2025-01-02", "1234", 21, "TWSE")])
        updated = load_cached_prices("cache")
        self.assert_prices(load_prices(), updated)
        self.assertEqual(updated.close.tolist(), [21])
        self.assertEqual(len(list(Path("cache").glob("*.parquet"))), 2)

    def test_concurrent_cold_writers(self):
        with ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn")) as pool:
            a, b = (pool.submit(load_cached_prices, "cache") for _ in range(2))
            self.assert_prices(a.result(timeout=20), b.result(timeout=20))
        self.assertEqual(len(list(Path("cache").glob("*.parquet"))), 1)

    def test_detects_changes_while_loading(self):
        original = load_prices

        def changing_loader():
            data = original()
            self.write_prices("data/prices.csv", [("2025-01-02", "1234", 99, "TWSE")])
            return data

        with patch("research.radar_inputs.load_prices", changing_loader):
            with self.assertRaisesRegex(RuntimeError, "Price sources changed"):
                load_cached_prices("cache")
        self.assertEqual(list(Path("cache").glob("*.parquet")), [])

    def test_tiers_match_with_missing_rows_and_ties(self):
        days = pd.date_range("2025-01-02", periods=3, name="date")
        codes = pd.Index(["1234", "2345", "5678"], name="code")
        sample = pd.DataFrame(10.0, index=days, columns=codes)
        fields = "v rg atr lu mx am amt ch r5 r20 dh c n60 bk sn snp a1 a20p vr ru up5".split()
        frames = {key: sample.copy() for key in fields}
        frames["n60"][:] = 60
        frames["n60"].iloc[0, 1] = 54
        frames["c"].iloc[1, 1] = np.nan
        frames["ch"].iloc[1, 2] = 9
        frames["snp"].iloc[1, 2] = 11
        frames["a1"].iloc[1, 2] = 20
        markets = pd.DataFrame(
            [["TPEX", "TWSE", "TPEX"]] * len(days), index=days, columns=codes,
        )
        for since in (None, days[1], days[-1] + pd.Timedelta(days=1)):
            original = tiers(frames, markets, since=since)
            packed = tiers(frames, markets, since=since, pack=pack_tier_inputs)
            pd.testing.assert_frame_equal(original, packed, check_exact=True)


    def test_return_gather_preserves_left_order_and_missing_price(self):
        days = pd.date_range("2025-01-02", periods=2, name="date")
        codes = pd.Index(["1234", "5678"], name="code")
        returns = pd.DataFrame([[np.nan, 2.0], [3.0, -4.0]], index=days, columns=codes)
        blocked = pd.DataFrame([[True, False], [False, False]], index=days, columns=codes)
        signals = pd.DataFrame({"date": days[[1, 0, 0]], "code": ["5678", "1234", "1234"]},
                               index=[4, 7, 9])
        expected = signals.merge(returns.stack(future_stack=True).rename("ret").reset_index(),
                                 on=["date", "code"], how="left")
        expected = expected.merge(blocked.stack(future_stack=True).rename("blk").reset_index(),
                                  on=["date", "code"], how="left")
        pd.testing.assert_frame_equal(expected, gather_returns(signals, returns, blocked), check_exact=True)
        self.assertIsNone(gather_returns(signals.assign(code="9999"), returns, blocked))


if __name__ == "__main__":
    unittest.main()
