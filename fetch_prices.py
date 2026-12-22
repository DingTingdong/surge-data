"""每日抓取證交所(上市)與櫃買中心(上櫃)的四碼個股日行情，累積成 data/prices.csv。
第一次執行會從 START 補到今天；之後只補缺的日期。"""
import csv, os, re, time, datetime as dt, requests

START = dt.date(2026, 1, 1)
OUT, HOL = "data/prices.csv", "data/holidays.txt"
# chg = 對當天「參考價」的漲跌（官方欄位）。參考價已反映除權息與減資，所以 close − chg 就是參考價，
# 用它算漲跌幅就不會把除息當成下跌。舊資料沒有這欄時留空。
COLS = ["date", "market", "code", "name", "open", "high", "low", "close", "volume", "amount", "chg"]
H = {"User-Agent": "Mozilla/5.0 (compatible; personal-research)"}
NO_TRADE_OUT = "data/no_trade.csv"
NO_TRADE_COLS = ["date", "market", "code"]

def num(x):
    try:
        v = float(str(x).replace(",", "").strip())
        return v if v == v else None
    except ValueError:
        return None

def get(url, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=30)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(4 * (i + 1))
    return None  # 連線失敗(不是休市)

def idx(fields, key, exact=False):
    for i, f in enumerate(fields):
        f = re.sub(r"<[^>]+>", "", str(f)).strip()
        if (f == key) if exact else (key in f):
            return i
    return None

def signed(sign, value):
    """證交所：漲跌(+/-) 可能是 HTML，'X' 表示不比價（例如除權息、新上市）→ 無法判定。"""
    s = re.sub(r"<[^>]+>", "", str(sign)).strip()
    v = num(value)
    if v is None or "X" in s.upper():
        return None
    return -v if "-" in s else v

def keep(market, d, code, name, o, h, l, c, v, a, chg=None):
    code = str(code).strip()
    if re.fullmatch(r"\d{4}", code) and num(c) is not None:
        return [d.isoformat(), market, code, str(name).strip(), num(o), num(h), num(l), num(c), num(v), num(a), chg]

def record_no_trade(rows, market, d, code, close, volume):
    code = str(code).strip()
    if rows is not None and re.fullmatch(r"\d{4}", code) and str(close).strip() in {"--", "---", "----"} and num(volume) == 0:
        rows.add((d.isoformat(), market, code))

def twse(d, no_trade=None):
    j = get(f"https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={d:%Y%m%d}&type=ALLBUT0999")
    if j is None:
        return None
    tabs = list(j.get("tables") or [])
    for n in range(1, 10):  # 舊格式：fields9/data9 等
        if j.get(f"fields{n}"):
            tabs.append({"fields": j.get(f"fields{n}"), "data": j.get(f"data{n}")})
    out = []
    for t in tabs:
        f, data = t.get("fields") or [], t.get("data") or []
        if idx(f, "證券代號") is None or idx(f, "收盤價") is None:
            continue
        k = [idx(f, x) for x in ["證券代號", "證券名稱", "開盤價", "最高價", "最低價", "收盤價", "成交股數", "成交金額"]]
        ks, kv = idx(f, "漲跌(+/-)", True), idx(f, "漲跌價差", True)
        for r in data:
            if k[0] is not None and k[5] is not None and k[6] is not None:
                record_no_trade(no_trade, "TWSE", d, r[k[0]], r[k[5]], r[k[6]])
            chg = signed(r[ks], r[kv]) if ks is not None and kv is not None else None
            row = keep("TWSE", d, r[k[0]], r[k[1]], r[k[2]], r[k[3]], r[k[4]], r[k[5]], r[k[6]], r[k[7]], chg)
            if row:
                out.append(row)
    return out

def tpex_chg(x):
    s = str(x).replace(",", "").strip()
    return num(s) if re.fullmatch(r"[+-]?\d+(\.\d+)?", s) else None  # 「除息」等文字 → 無法判定

def tpex(d, no_trade=None):
    j = get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=EW&response=json")
    out = []
    if j is not None and j.get("tables") and (j["tables"][0].get("data") or []):
        t = j["tables"][0]
        f, data = t.get("fields") or [], t.get("data") or []
        k = [idx(f, x) for x in ["代號", "名稱", "開盤", "最高", "最低", "收盤", "成交股數", "成交金額"]]
        kc = idx(f, "漲跌", True)
        identified = None not in k
        if not identified:
            k = [0, 1, 4, 5, 6, 2, 7, 8]
        if kc is None:
            kc = 3
        for r in data:
            if identified:
                record_no_trade(no_trade, "TPEX", d, r[k[0]], r[k[5]], r[k[6]])
            row = keep("TPEX", d, r[k[0]], r[k[1]], r[k[2]], r[k[3]], r[k[4]], r[k[5]], r[k[6]], r[k[7]], tpex_chg(r[kc]))
            if row:
                out.append(row)
        return out
    if j is not None:
        return []  # 新網址正常回覆但沒資料 → 休市（舊網址遇到休市會回傳最新一天的行情，不能用）
    j2 = get(f"https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&d={d.year-1911}/{d:%m/%d}&o=json")
    if j2 is None:
        return None
    rd = str(j2.get("reportDate") or j2.get("date") or "")
    if rd and rd.replace("/", "").lstrip("0") not in (f"{d.year-1911}{d:%m%d}", f"{d:%Y%m%d}"):
        return []  # 回傳日期不是要的那天
    for r in j2.get("aaData") or j2.get("tables", [{}])[0].get("data", []):
        row = keep("TPEX", d, r[0], r[1], r[4], r[5], r[6], r[2], r[8], r[9], tpex_chg(r[3]))
        if row:
            out.append(row)
    return out

def write_no_trades(rows):
    found = set()
    if os.path.exists(NO_TRADE_OUT):
        with open(NO_TRADE_OUT, newline="", encoding="utf-8") as src:
            found = {tuple(row[col] for col in NO_TRADE_COLS) for row in csv.DictReader(src)}
    with open(NO_TRADE_OUT, "a", newline="", encoding="utf-8") as dst:
        writer = csv.writer(dst)
        if dst.tell() == 0:
            writer.writerow(NO_TRADE_COLS)
        writer.writerows(sorted(rows - found))

def migrate():
    """舊的 prices.csv 沒有 chg 欄 → 補一個空欄。"""
    if not os.path.exists(OUT):
        return
    with open(OUT, encoding="utf-8") as f:
        head = f.readline().strip().split(",")
    if "chg" in head:
        return
    import pandas as pd
    pd.read_csv(OUT, dtype={"code": str}).assign(chg=None)[COLS].to_csv(OUT, index=False)

def main():
    """休市只在連續確認後才記下；最近14天內記過的休市每次都重新查一次，避免把一次抓取失敗永久當成休市。
    抓取失敗與空資料另外記在 data/fetch_log.csv。"""
    os.makedirs("data", exist_ok=True)
    migrate()
    have = set()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                have.add((r["date"], r["market"]))
    hol = set(open(HOL).read().split()) if os.path.exists(HOL) else set()
    today = dt.date.today()
    recheck = (today - dt.timedelta(days=14)).isoformat()
    skip = {h for h in hol if h < recheck}
    new = not os.path.exists(OUT)
    issues = []
    d = START
    with open(OUT, "a", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        if new:
            w.writerow(COLS)
        while d <= today:
            ds = d.isoformat()
            if d.weekday() < 5 and ds not in skip:
                res = {}
                for m, fn in (("TWSE", twse), ("TPEX", tpex)):
                    if (ds, m) in have:
                        res[m] = "have"
                        continue
                    no_trade = set()
                    rows = fn(d, no_trade)
                    time.sleep(3.5)
                    if rows:
                        if no_trade:
                            write_no_trades(no_trade)
                        w.writerows(rows); fo.flush(); res[m] = "ok"
                        print(d, m, len(rows), flush=True)
                    else:
                        res[m] = "failed" if rows is None else "empty"
                if ds in hol and "ok" in res.values():
                    hol.discard(ds)  # 之前誤記成休市，現在有資料了
                closed = all(v == "empty" for v in res.values())
                if closed and d < today - dt.timedelta(days=1):
                    hol.add(ds)  # 兩個市場都回空資料、且不是今天昨天 → 休市
                for m, v in res.items():
                    if v in ("failed", "empty") and not (closed and ds in hol):
                        issues.append([dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"), ds, m, v])
            d += dt.timedelta(days=1)
    open(HOL, "w").write("\n".join(sorted(hol)))
    if issues:
        newlog = not os.path.exists("data/fetch_log.csv")
        with open("data/fetch_log.csv", "a", newline="", encoding="utf-8") as f:
            lw = csv.writer(f)
            if newlog:
                lw.writerow(["run_utc", "date", "market", "status"])
            lw.writerows(issues)

if __name__ == "__main__":
    main()
