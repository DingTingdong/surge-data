import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json

GROUPS = {
    "twse openapi": {
        "twse_revenue": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "twse_earnings": "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",
        "twse_quotes": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    },
    "tpex": {
        "tpex_revenue": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
        "tpex_earnings": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci",
        "tpex_quotes": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
        "tpex_institution": "https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading",
        "tpex_margin": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance",
        "tpex_margin_1222": "https://www.tpex.org.tw/www/zh-tw/margin/balance?date=2026%2F12%2F22&response=json",
        "tpex_margin_1221": "https://www.tpex.org.tw/www/zh-tw/margin/balance?date=2026%2F12%2F21&response=json",
        "tpex_inst_1217": "https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2026%2F12%2F17&response=json",
    },
    "mops": {
        "mops_twse_local": "https://mopsov.twse.com.tw/nas/t21/sii/t21sc03_115_11_0.html",
        "mops_twse_foreign": "https://mopsov.twse.com.tw/nas/t21/sii/t21sc03_115_11_1.html",
        "mops_tpex_local": "https://mopsov.twse.com.tw/nas/t21/otc/t21sc03_115_11_0.html",
        "mops_tpex_foreign": "https://mopsov.twse.com.tw/nas/t21/otc/t21sc03_115_11_1.html",
    },
    "twse historical": {
        "twse_2330_2026": "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date=20261201&stockNo=2330&response=json",
        "twse_2330_2009": "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date=20090101&stockNo=2330&response=json",
    },
}

def probe(group, output):
    results = {}
    for i, (name, url) in enumerate(group.items()):
        if i:
            sleep(3.2)
        t = monotonic()
        report = {"url": url}
        try:
            req = Request(url, headers={"User-Agent": "radar-source-audit/1.0 (low-volume research)", "Accept": "application/json,text/html"})
            with urlopen(req, timeout=16) as r:
                data = r.read()
                report.update(http=r.status, size=len(data), sha256=sha256(data).hexdigest(),
                              modified=r.headers.get("Last-Modified"), content_type=r.headers.get("Content-Type"))
                report["rate_headers"] = {h:r.headers[h] for h in r.headers
                                          if h.lower().startswith(("ratelimit","x-ratelimit")) or h.lower()=="retry-after"}
            (output/"raw"/name).write_bytes(data)
            try:
                obj = json.loads(data)
                if isinstance(obj, list):
                    report.update(rows=len(obj), fields=list(obj[0]) if obj else [])
                else:
                    report.update(rows=len(obj.get("data", [])), stat=obj.get("stat"), date=obj.get("date"),
                                  tables=[{"count":len(tab.get("data",[])), "fields":tab.get("fields")} for tab in obj.get("tables",[])],
                                  fields=obj.get("fields", []))
            except (json.JSONDecodeError, UnicodeError):
                pass
        except HTTPError as e:
            report.update(http=e.code, retry_after=e.headers.get("Retry-After"))
        except (URLError, TimeoutError) as e:
            report.update(error=type(e).__name__)
        report.update(seconds=round(monotonic()-t,3), collected_utc=datetime.now(timezone.utc).isoformat())
        print(name, report.get("http"), report.get("rows"), report.get("seconds"), flush=True)
        results[name]=report
        if report.get("http") in (403,429):
            # Respect refusal or throttling. Remaining URLs for this origin are untested.
            break
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Small, fixed read-only audit of official sources")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    (args.output / "raw").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(lambda group: probe(group, args.output), GROUPS.values()))
    (args.output/"probe.json").write_text(json.dumps({k:v for g in groups for k,v in g.items()}, ensure_ascii=False, indent=2)+"\n")
