import unittest

import numpy as np
import pandas as pd

from research.monthly_candidates import MonthlyCandidates, candidate_book


class MonthlyCandidatesTest(unittest.TestCase):
    def test_ties_keep_legacy_order_at_different_top_k(self):
        dates = pd.to_datetime(["2025-01-02", "2025-02-03"])
        frame = pd.DataFrame({
            "date": np.repeat(dates, 32),
            "code": [str(code) for code in range(1100, 1164)],
            "cs": np.tile([.8, .8, .8, .5], 16),
            "vol20": np.tile([np.nan, .01, .01, .002], 16),
        })
        book = MonthlyCandidates(frame)
        for date in dates:
            scored = frame[frame.date.eq(date)].sort_values("cs", ascending=False)
            expected_rank = {code: i for i, code in enumerate(scored.code, 1)}
            for limit in (20, 7, 50, 20):
                top = scored.head(limit).assign(v=lambda row: row.vol20.fillna(np.inf))
                expected = tuple(top.sort_values(["v", "cs"], ascending=[True, False]).code)
                expected += tuple(scored.code.iloc[limit:])
                self.assertEqual(book.for_period(date, limit), (expected_rank, expected))
                self.assertEqual(candidate_book(frame, None).for_period(date, limit),
                                 (expected_rank, expected))
        with self.assertRaisesRegex(ValueError, "different score frame"):
            candidate_book(frame.copy(), book)
