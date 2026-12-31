import json
import unittest
from datetime import date
from decimal import Decimal
from hashlib import sha256
from urllib.error import HTTPError

from official_client import OfficialClient, SourceDataError, fill_blanks, roc_date

REVENUE = {"出表日期": "1151217", "資料年月": "11511", "公司代號": "2330",
           "營業收入-當月營收": "561906541", "營業收入-上月比較增減(%)": "-4.25",
           "營業收入-去年同月增減(%)": "63.52", "累計營業收入-前期比較增減(%)": ""}
MARGIN = {"Date": "1151224", "SecuritiesCompanyCode": "6488",
          "MarginPurchaseBalance": "3,523", "ShortSaleBalance": "-"}
INST = {"Date": "1151224", "SecuritiesCompanyCode": "6488",
        "ForeignInvestorsInclude MainlandAreaInvestors-Difference": "-144",
        "SecuritiesInvestmentTrustCompanies-Difference": "60",
        "Dealers-Difference": "84", "TotalDifference": "0"}


def client(rows):
    return OfficialClient(transport=lambda *_: json.dumps(rows).encode())


class ClientTests(unittest.TestCase):
    def test_revenue_reports_period_not_publication_date(self):
        r = client([REVENUE]).revenue("TWSE", "2026-11")
        self.assertEqual(r.rows["2330"]["rev"], 561906541)
        self.assertIsNone(r.rows["2330"]["cum_yoy"])
        self.assertEqual(r.receipt.sha256, sha256(json.dumps([REVENUE]).encode()).hexdigest())
        with self.assertRaisesRegex(SourceDataError, "requested period"):
            client([REVENUE]).revenue("TWSE", "2026-12")

    def test_margin_rejects_another_session_and_filters_etfs(self):
        rows = [MARGIN, dict(MARGIN, SecuritiesCompanyCode="00411A")]
        r = client(rows).tpex_margin(date(2026, 12, 24))
        self.assertEqual(r.rows, {"6488":{"margin": 3523,"short": None}})
        with self.assertRaisesRegex(SourceDataError, "requested period"):
            client(rows).tpex_margin(date(2026, 12, 22))

    def test_institution_converts_shares_to_lots(self):
        r = client([INST]).tpex_institution(date(2026, 12, 24))
        self.assertEqual(r.rows["6488"]["foreign"], Decimal("-0.144"))
        self.assertEqual(r.rows["6488"]["inst"], 0)

    def test_duplicate_keys_are_rejected(self):
        with self.assertRaisesRegex(SourceDataError, "Duplicate"):
            client([REVENUE, REVENUE]).revenue("TWSE", "2026-11")

    def test_html_error_empty_and_schema_changes(self):
        with self.assertRaisesRegex(SourceDataError, "JSON"):
            OfficialClient(transport=lambda *_: b"<html>Maintenance</html>").revenue("TWSE", "2026-11")
        with self.assertRaisesRegex(SourceDataError, "nonempty"):
            client([]).revenue("TWSE", "2026-11")
        with self.assertRaisesRegex(SourceDataError, "schema"):
            client([{"資料年月": "11511"}]).revenue("TWSE", "2026-11")
        with self.assertRaisesRegex(SourceDataError, "Non-finite"):
            client([MARGIN | {"MarginPurchaseBalance":"NaN"}]).tpex_margin(date(2026, 12, 24))

    def test_quarter_mismatch_and_calendar(self):
        row = {"年度": "115","季別":"3","公司代號":"2330","營業收入":"3898726974.00","基本每股盈餘（元）":"66"}
        self.assertEqual(client([row]).general_earnings("TWSE",2026,3).rows["2330"]["rev"],3898726974)
        with self.assertRaisesRegex(SourceDataError, "requested period"):
            client([row]).general_earnings("TWSE",2026,2)
        with self.assertRaisesRegex(SourceDataError, "Invalid ROC"):
            roc_date("2026-12-24")

    def test_rate_limit_is_returned_without_retry(self):
        calls = []
        def blocked(url, timeout):
            calls.append(url)
            raise HTTPError(url, 429, "rate limited", {"Retry-After": "60"}, None)
        with self.assertRaises(HTTPError) as raised:
            OfficialClient(transport=blocked).revenue("TWSE", "2026-11")
        self.assertEqual(raised.exception.headers["Retry-After"], "60")
        self.assertEqual(len(calls), 1)

    def test_reconcile_only_fills_blanks(self):
        updated, conflicts = fill_blanks({"2330": 0, "6488": None, "1101": 123}, {"2330":5,"6488":7,"1101":None})
        self.assertEqual(updated, {"2330":0,"6488":7,"1101":123})
        self.assertEqual(conflicts, {"2330":(0,5)})


if __name__ == "__main__":
    unittest.main()
