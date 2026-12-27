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

    def render(self, stamp, **rows):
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
        html = template.replace(meta, json.dumps({"date": DAY})).replace(
            marker, f"loadSnapshot({json.dumps(data)});"
        )
        page.clock.set_fixed_time(stamp)
        page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=html)
                   if route.request.url == URL else route.abort())
        page.goto(URL)
        expect(page.get_by_role("heading", name="策略提醒")).to_be_visible()
        expect(page.locator("#stMsg")).to_have_text("策略研究　2026/12/24 快照 · 未接即時行情")
        return page

    def card(self, page, title):
        return page.locator("#todayStatus article").filter(has=page.get_by_role("heading", name=title))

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
