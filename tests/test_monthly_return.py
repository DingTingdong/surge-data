"""Browser regression tests for the monthly portfolio summary."""
import json
import os
from pathlib import Path
import unittest

from playwright.sync_api import expect, sync_playwright

TEMPLATE = Path(__file__).resolve().parents[1] / "site_template.html"
FIXTURE_URL = "https://monthly-fixture.invalid/"
HOLDINGS = [
    {"t": code, "n": name, "m3": 1, "m20": rank, "c": close, "ch": change, "m20r": ret}
    for rank, (code, name, close, change, ret) in enumerate([
        ("2397", "友通", 66.9, 1.7, 10.4), ("3029", "零壹", 165.5, 0.6, 13.7),
        ("5490", "同享", 50.2, -4.7, 16.2), ("6024", "群益期", 56.2, 0.4, -2.1),
        ("6782", "視陽", 361, 0.6, 6.8),
    ], start=1)
]
BASE_PERIOD = {"f": "26/12/11", "e": "12/14", "done": False, "r3": 8.4, "b": 1.8}


def fixture_html(**overrides):
    model = {"entry": "12/14", "form": "12/11", "next": "01/12", "np": 5, "avg3": 9.0,
             "b": 1.8, "hist": [BASE_PERIOD], "fwd3": {"n": 1, "r": 8.4, "b": 1.8}} | overrides
    return TEMPLATE.read_text(encoding="utf-8").replace(
        "/*DATA*/[]", json.dumps(HOLDINGS)
    ).replace("/*META*/{}", json.dumps({"date": "2026-12-24", "m20": model}))


class MonthlyReturnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manager = sync_playwright().start()
        cls.addClassCleanup(manager.stop)
        executable = os.environ.get("C02_CHROMIUM")
        cls.browser = manager.chromium.launch(**({"executable_path": executable} if executable else {}))
        cls.addClassCleanup(cls.browser.close)

    def render(self, width=375, **overrides):
        page = self.browser.new_page(viewport={"width": width, "height": 812}, is_mobile=True)
        self.addCleanup(page.close)
        page.clock.set_fixed_time("2026-12-24T14:50:00+08:00")
        html = fixture_html(**overrides)
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html)
                   if route.request.url == FIXTURE_URL else route.abort())
        page.goto(FIXTURE_URL)
        page.get_by_role("button", name="月選").click()
        card = page.get_by_role("region", name="月選組合")
        expect(card).to_be_visible()
        return card

    def test_net_gross_and_same_period_benchmark_are_distinct(self):
        card = self.render(hist=[BASE_PERIOD | {"b": 1.8}], b=2.3)
        expect(card.locator(".month-net dd")).to_have_text("+8.4%")
        expect(card.locator(".month-benchmark dd")).to_have_text("+1.8%")
        expect(card.locator(".month-context")).to_contain_text("領先 6.6 個百分點")
        expect(card.locator(".month-context")).to_contain_text("未扣成本 +9.0%")
        expect(card.get_by_text("累計淨報酬")).to_have_count(0)

    def test_320_px_holds_detail_and_avoids_page_overflow(self):
        card = self.render(width=320)
        expect(card.get_by_role("table")).to_have_count(0)
        card.get_by_text("查看持股明細").click()
        expect(card.get_by_role("row")).to_have_count(6)
        self.assertTrue(card.get_by_role("table").evaluate(
            "(table) => table.getBoundingClientRect().right <= innerWidth"
        ))
        self.assertTrue(card.evaluate("() => document.documentElement.scrollWidth <= innerWidth"))

    def test_missing_net_does_not_substitute_gross_or_prior_period(self):
        card = self.render(hist=[BASE_PERIOD | {"f": "26/11/11"}])
        expect(card.locator(".month-net dd")).to_have_text("待更新")
        expect(card.locator(".month-context")).to_have_text("未扣成本 +9.0%")

    def test_negative_net_and_multi_period_cumulative(self):
        card = self.render(hist=[BASE_PERIOD | {"r3": -3.2}],
                           fwd3={"n": 2, "r": -1.1, "b": 2.8})
        expect(card.locator(".month-net dd")).to_have_text("−3.2%")
        expect(card.locator(".month-context")).to_contain_text("落後 5.0 個百分點")
        expect(card.get_by_text("累計淨報酬 −1.1%・0050 +2.8%")).to_be_visible()


if __name__ == "__main__":
    unittest.main()
