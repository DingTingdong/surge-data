"""Headless checks of the real mobile template using a synthetic strategy snapshot."""
import json
import os
from pathlib import Path
import unittest

from playwright.sync_api import expect, sync_playwright

TEMPLATE = Path(__file__).resolve().parents[1] / "site_template.html"
URL = "https://c02-fixture.invalid/"
DAY = "2026-12-24"


class StrategyAlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manager = sync_playwright().start()
        cls.addClassCleanup(manager.stop)
        executable = os.environ.get("C02_CHROMIUM")
        cls.browser = manager.chromium.launch(**({"executable_path": executable} if executable else {}))
        cls.addClassCleanup(cls.browser.close)

    def render(self, stamp, *, market_closures=(), fake_timers=False, requests=None,
               overnight_compare=None, **rows):
        page = self.browser.new_page(viewport={"width": 375, "height": 812},
                                     is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        data = {"headline": "C02 synthetic fixture", "date": "2026/12/24",
                "cards": [["fixture"] * 10], "notes": [[["fixture", "fixture"]]] * 3,
                "twDays": {DAY: "open"}, "usDays": {DAY: "open"}} | rows
        marker = "/*STRATEGY_PREVIEW*/"
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(template.count(marker), 1)
        meta = "/*META*/{}"
        self.assertEqual(template.count(meta), 1)
        snapshot = {"date": DAY, "fwd": "2026-11-17", "sum": {}, "marketClosures": market_closures}
        html = template.replace(meta, json.dumps(snapshot)).replace(
            marker, f"loadSnapshot({json.dumps(data)});"
        )
        if overnight_compare is not None:
            html = html.replace("/*OVCOMPARE*/null", json.dumps(overnight_compare))
        if fake_timers:
            page.clock.install(time=stamp)
        else:
            page.clock.set_fixed_time(stamp)
        def serve(route):
            url = route.request.url
            if requests is not None:
                requests.append(url)
            if url == URL:
                route.fulfill(status=200, content_type="text/html", body=html)
            elif requests is not None and url.startswith(URL + "overnight.json?"):
                route.fulfill(path=str(TEMPLATE.parent / "docs" / "overnight.json"),
                              content_type="application/json")
            elif requests is not None and any(url.startswith(URL + name + "?") for name in ("lt.json", "tonight.json")):
                route.fulfill(json={})
            else:
                route.abort()

        page.route("**/*", serve)
        page.goto(URL)
        expect(page.get_by_role("heading", name="策略提醒")).to_be_visible()
        expect(page.locator("#stMsg")).to_have_text("策略研究　2026/12/24 快照 · 未接即時行情")
        return page

    def card(self, page, title):
        return page.locator("#todayStatus article").filter(has=page.get_by_role("heading", name=title))

    def test_strategy_clock_is_distinct_from_snapshot_data_time(self):
        page = self.render("2026-12-28T09:00:00+08:00", asof=f"{DAY} 21:45")
        expect(page.locator("#todayStatus .alertIntro time")).to_have_text("2026-12-28（台北）")
        cutoff = page.locator("#todayStatus .alertCutoff time")
        expect(cutoff).to_have_text(f"{DAY} 21:45")
        expect(cutoff).to_have_attribute("datetime", f"{DAY}T21:45+08:00")

    def test_overnight_history_compares_completed_trades_and_drawdown(self):
        first = ["2026-12-14", "2026-12-15", "202701", 20000, 20200, 90]
        second = ["2026-12-15", "2026-12-16", "202701", 20000, 19900, -60]
        third = ["2026-12-16", "2026-12-17", "202701", 20000, 19950, -30]
        stats = {"net": 20, "double": 15, "joint": 10, "method": "日報"}
        data = {"paper_start": "2026-12-28", "history_until": "2026-12-17", "paper": [],
                "products": {
                    "TX": stats | {"name": "臺股期貨", "n": 3, "rows": [first, second, third]},
                    "M1F": stats | {"name": "臺灣中型100期貨", "n": 2, "rows": [first, third]},
                }}
        page = self.render(f"{DAY}T09:00:00+08:00", requests=[], overnight_compare=data)
        page.get_by_role("button", name="隔夜", exact=True).click()
        history = page.locator(".ovcompare-history")
        history.locator(":scope > summary").press("Enter")
        table = history.get_by_role("table")
        self.assertTrue(table.evaluate("(node) => node.getBoundingClientRect().right <= innerWidth"))
        tx = table.get_by_role("row").filter(has_text="臺股期貨")
        m1f = table.get_by_role("row").filter(has_text="臺灣中型100期貨")
        expect(tx).to_contain_text("3 / 3")
        expect(tx).to_contain_text("36,000")
        expect(m1f).to_contain_text("2 / 3")
        expect(m1f).to_contain_text("1 筆未配對")
        expect(m1f).to_contain_text("600")

    def test_overnight_requests_start_when_opening_the_tab(self):
        requests = []
        page = self.render(f"{DAY}T09:00:00+08:00", requests=requests)
        page.wait_for_load_state("networkidle")
        names = ("overnight.json", "lt.json", "tonight.json")
        def counts():
            return [sum(url.startswith(URL + name + "?") for url in requests) for name in names]

        self.assertEqual(counts(), [0, 0, 0])
        page.get_by_role("button", name="隔夜", exact=True).click()
        page.wait_for_load_state("networkidle")
        self.assertEqual(counts(), [1, 1, 1])
        page.get_by_role("button", name="策略提醒", exact=True).click()
        page.get_by_role("button", name="隔夜", exact=True).click()
        page.wait_for_load_state("networkidle")
        self.assertEqual(counts(), [1, 1, 1])

    def test_holiday_weekend_does_not_count_as_stale(self):
        page = self.render("2026-12-27T14:52:00+08:00", market_closures=["2026-12-25"])
        expect(page.locator("#alert")).to_be_hidden()

    def test_stale_notice_auto_hides_and_does_not_repeat_on_reload(self):
        page = self.render("2026-12-28T19:10:00+08:00", market_closures=["2026-12-25"], fake_timers=True)
        notice = page.locator("#alert")
        expect(notice).to_contain_text("落後 1 個交易日")
        nav_top = page.locator("#rules").bounding_box()["y"]
        page.clock.fast_forward(8100)
        expect(notice).to_be_hidden()
        self.assertEqual(page.locator("#rules").bounding_box()["y"], nav_top)
        page.reload()
        expect(notice).to_be_hidden()

    def test_new_stale_snapshot_can_notify_and_dismiss(self):
        page = self.render("2026-12-28T19:10:00+08:00", market_closures=["2026-12-25"])
        page.evaluate("localStorage.setItem('close-data-alert', '2026-12-23')")
        page.reload()
        notice = page.locator("#alert")
        expect(notice).to_be_visible()
        notice.get_by_role("button", name="關閉").click()
        expect(notice).to_be_hidden()
        page.reload()
        expect(notice).to_be_hidden()

    def test_b15_complete_at_0855_requires_flat_confirmation(self):
        early = {"day": DAY, "count": 300, "through": f"{DAY} 04:59", "state": "short"}
        page = self.render(f"{DAY}T08:55:00+08:00", early=early)
        card = self.card(page, "凌晨反向 · 微台")
        expect(card.locator("strong")).to_have_text("09:01 放空 · 空手待核")
        self.assertTrue(card.evaluate("(el) => el.getBoundingClientRect().right <= innerWidth"))

    def test_b15_partial_window_is_not_ready(self):
        early = {"day": DAY, "count": 299, "through": f"{DAY} 04:59", "state": "short"}
        page = self.render(f"{DAY}T08:55:00+08:00", early=early)
        expect(self.card(page, "凌晨反向 · 微台").locator("strong")).to_have_text("凌晨行情待齊")

    def test_r140_rejects_hit_one_second_after_cutoff(self):
        page = self.render(f"{DAY}T08:56:00+08:00", r140={
            "day": DAY, "state": "hit", "checkedAt": f"{DAY}T08:55:01+08:00",
        })
        expect(self.card(page, "次晨放空 · 微台").locator("strong")).to_have_text("超過盤前核對時間 · 跳過")

    def test_r140_rejects_future_timestamp(self):
        page = self.render(f"{DAY}T08:53:00+08:00", r140={
            "day": DAY, "state": "hit", "checkedAt": f"{DAY}T08:54:00+08:00",
        })
        card = self.card(page, "次晨放空 · 微台")
        expect(card.locator("strong")).to_have_text("公告待核")
        expect(card.locator(".through")).to_have_count(0)

    def test_r140_at_frozen_cutoff_is_timely(self):
        page = self.render(f"{DAY}T08:55:01+08:00", r140={
            "day": DAY, "state": "hit", "checkedAt": f"{DAY}T00:55:00Z",
        })
        card = self.card(page, "次晨放空 · 微台")
        expect(card.locator("strong")).to_have_text("09:01 放空 · 空手待核")
        expect(card.locator(".through")).to_have_text("統計核對時間 08:55（台北）")

    def test_r117_calendar_alone_only_displays_review(self):
        page = self.render(f"{DAY}T08:56:00+08:00", r117=[{"day": DAY, "ordinal": 2}])
        expect(self.card(page, "月初前三日 · 第 2 日").locator("strong")).to_have_text("08:59 做多 · 一檔與空手待核")

    def test_s2_incomplete_or_blocks_hit(self):
        page = self.render(f"{DAY}T23:05:15+08:00", orb={
            "day": DAY, "state": "hit", "through": f"{DAY} 22:59", "event": f"{DAY} 23:05",
        })
        expect(self.card(page, "S2 夜盤突破").locator("strong")).to_have_text("行情待更新 · 先跳過")

    def test_s2_timely_signal_still_requires_flat_and_quote(self):
        page = self.render(f"{DAY}T23:05:15+08:00", orb={
            "day": DAY, "state": "hit", "through": f"{DAY} 23:05", "event": f"{DAY} 23:05",
        })
        expect(self.card(page, "S2 夜盤突破").locator("strong")).to_have_text("首次突破 · 空手與一檔待核")


if __name__ == "__main__":
    unittest.main()
