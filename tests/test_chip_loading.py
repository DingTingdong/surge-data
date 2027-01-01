import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from radar_core import load_chips


class ChipLoadingTests(unittest.TestCase):
    def test_header_only_new_year_preserves_numeric_columns(self):
        header = "date,market,code,foreign,trust,dealer,inst,margin,short\n"
        with tempfile.TemporaryDirectory() as directory:
            previous = Path(directory) / "2026.csv"
            current = Path(directory) / "2027.csv"
            previous.write_text(header + "2026-12-30,TWSE,0050,0,,,0,0,\n"
                                "2026-12-31,TWSE,0050,0,,,0,25,\n")
            current.write_text(header)
            columns = ["date", "code", "margin"]
            expected = load_chips([previous], usecols=columns)
            result = load_chips([previous, current], usecols=columns)
            full = load_chips([previous, current])

        pd.testing.assert_frame_equal(result, expected)
        self.assertEqual(full.code.tolist(), ["0050", "0050"])
        self.assertEqual(full.margin.dtype, np.dtype("float64"))
        margin = result.pivot(index="date", columns="code", values="margin")
        ratio = (margin / margin.shift()).replace([np.inf, -np.inf], np.nan)
        self.assertTrue(ratio.isna().all().all())
