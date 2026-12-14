"""系統自我檢查（12/14 加）：沒有 Claude 排程盯著之後，由各流程互相檢查有沒有漏跑，漏了就發 Telegram。
用法：
  python tools/watchdog.py night       夜盤流程（05:13）跑：前一個交易日的收盤資料、融資有沒有到齊
  python tools/watchdog.py morning     盤中流程（08:47）跑：同上，再加今天的夜盤通知有沒有發（週二～週五）
  python tools/watchdog.py afternoon   每日更新跑（15:00 後）：今天盤中收集有沒有完成
同一件事一天只通知一次（key＝watchdog-階段-日期）。絕對不印 token。"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify as nt

TZ = dt.timezone(dt.timedelta(hours=8))
SITE = "\nhttps://dingtingdong.github.io/surge-data/"
HOW = "\n處理：到 cron-job.org 看對應任務的執行紀錄（204 才算成功），或到 GitHub → Actions 手動按 Run workflow。"

def holidays():
    h = set()
    if os.path.exists("data/holidays.txt"): h |= set(open("data/holidays.txt").read().split())
    try: h |= set(json.load(open("data/twse_holidays.json", encoding="utf-8")).keys())
    except Exception: pass
    return h

HOL = holidays()
def is_td(d): return d.weekday() < 5 and d.strftime("%Y-%m-%d") not in HOL
def prev_td(d):
    d -= dt.timedelta(days=1)
    while not is_td(d): d -= dt.timedelta(days=1)
    return d

def last_price_date():
    """data/prices.csv 最後的日期（只讀檔尾，不載入整個檔）。"""
    with open("data/prices.csv", "rb") as f:
        f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 200000))
        lines = f.read().decode("utf-8", "ignore").splitlines()[1:]
    ds = [l.split(",", 1)[0] for l in lines if l[:4].isdigit()]
    return max(ds) if ds else ""

def check_close(p):
    """前一個交易日 p 的收盤資料與融資。"""
    out = []; ps = p.strftime("%Y-%m-%d"); lp = last_price_date()
    if lp < ps: out.append(f"{p:%m/%d} 的收盤資料沒有更新（目前停在 {lp[5:].replace('-', '/') or '?'}），網站名單是舊的。")
    else:
        try:
            sys.path.insert(0, "."); from composite_score import margin_ok
            if not margin_ok(ps): out.append(f"{p:%m/%d} 的融資資料沒有補到（晚上 22:15 那次更新可能沒跑；換股日的正式月選名單要等它）。")
        except Exception as e: print("margin check skipped", type(e).__name__)
    return out

def check_night(p):
    try: d = json.load(open("docs/night.json", encoding="utf-8")).get("date", "")
    except Exception: d = ""
    return [] if d >= p.strftime("%Y-%m-%d") else [f"今天早上的夜盤通知沒有發（夜盤資料停在 {d[5:].replace('-', '/') or '?'}），05:13 的夜盤流程可能沒跑。"]

def main(stage):
    now = dt.datetime.now(TZ); today = now.date()
    if stage == "afternoon":
        if not is_td(today) or now.strftime("%H%M") < "1450": return print("watchdog afternoon: skip")
        issues = [] if os.path.exists(f"data/intraday/{today:%Y-%m-%d}.csv") else ["今天的盤中收集沒有完成（08:47 的盤中流程可能沒跑），隔夜微台中午提醒、持股跌停提醒也不會有。"]
        log, key = "data/notify_log.csv", f"watchdog-pm-{today:%Y%m%d}"
    else:
        # night（05:13，週二～六）與 morning（08:47，交易日）都檢查前一個交易日；morning 另外檢查夜盤
        if stage == "morning" and not is_td(today): return print("watchdog morning: not a trading day")
        p = prev_td(today)
        issues = check_close(p)
        if stage == "morning" and today.weekday() in (1, 2, 3, 4) and is_td(p): issues += check_night(p)
        log = "data/notify_log_live.csv" if stage == "morning" else "data/notify_log.csv"
        key = f"watchdog-{stage}-{today:%Y%m%d}"
    print(f"watchdog {stage}:", issues or "ok")
    if issues: nt.send(key, "【系統檢查】⚠ " + "\n".join(issues) + HOW + SITE, log=log)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "morning")
