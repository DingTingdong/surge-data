"""隔夜微台（12/06 起）：週一～週三 13:40 前買 1 口微台近月，隔天 08:45 開盤賣。研究見 claude.ai 專案「台指期隔夜留倉研究」。
這支程式做三件事：
1. 進出場日曆：之後 15 個平日每天「進場／不進場（原因）」。只用事先知道的資訊：星期幾、結算日、證交所事先公告的休市日。
   颱風等臨時休市事先不知道 → 照常進場（研究也是這樣算）。
2. 理論紀錄：期交所每日行情（微台 TMF，日盤），進場參考價＝當天日盤收盤（13:45），出場參考價＝下一個開盤日的開盤（08:45），同一個契約月份。
   和研究用的 1 分 K（13:40 那根收盤）差 5 分鐘，只是參考價，用來和你的實際成交比滑價。只增不改：data/overnight_web.csv。
3. Telegram：早上（夜盤流程）今天要做什麼；中午（overnight.yml）13:40 前買的提醒；下午（每日更新）昨晚的結果。
輸出 docs/overnight.json（網站追蹤頁讀）。絕對不印 token。
用法：python tools/overnight.py [morning|noon|afternoon]（不給參數＝只更新資料不通知）"""
import csv, datetime as dt, io, json, os, sys, time
import requests, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify as nt

START = dt.date(2026, 12, 7)
MULT, FEE, SLIP, TAX = 10, 50, 1, 0.00002      # 微台 1 點 10 元；手續費每邊 50 元（12/15 依群益對帳單更正，原假設 20 元）；滑價每邊 1 點；期交稅 10 萬分之 2
OM, MM = 35_050, 26_900                         # 原始、維持保證金（期交所，頁面更新 2026-08-12；會調整）
LOG, HOLI, OUT = "data/overnight_web.csv", "data/twse_holidays.json", "docs/overnight.json"
COLS = ["進場日", "星期", "動作", "契約", "出場日", "臨時休市", "進場參考", "出場參考", "點數", "損益元"]
WD = "一二三四五六日"
now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)
today = now.date()


def roc(s):
    s = str(s).strip()
    return dt.date(int(s[:3]) + 1911, int(s[3:5]), int(s[5:])) if len(s) == 7 and s.isdigit() else pd.Timestamp(s).date()


def holidays():
    """證交所事先公告的休市日（openapi 只有當年度，所以存檔累積）。不加 data/holidays.txt：那裡有颱風等臨時休市，事後才知道，不能拿來決定要不要進場。"""
    cache = json.load(open(HOLI, encoding="utf-8")) if os.path.exists(HOLI) else {}
    try:
        js = requests.get("https://openapi.twse.com.tw/v1/holidaySchedule/holidaySchedule", timeout=30).json()
        for r in js:
            name = r.get("Name", "")
            if any(k in name for k in ("交易日", "開始交易", "最後交易", "結算")):
                continue
            cache[roc(r.get("Date")).isoformat()] = name
        json.dump(cache, open(HOLI, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    except Exception as e:
        print("證交所休市日抓取失敗，用存檔：", type(e).__name__)
    return {dt.date.fromisoformat(k): v for k, v in cache.items()}


def settle(y, m, hol):
    d0 = dt.date(y, m, 1)
    d = d0 + dt.timedelta(days=(2 - d0.weekday()) % 7 + 14)   # 第三個星期三，遇休市順延
    while d in hol or d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def next_open(d, hol):
    d += dt.timedelta(days=1)
    while d.weekday() >= 5 or d in hol:
        d += dt.timedelta(days=1)
    return d


def plan(d, hol):
    """d 這天的動作（只用事先知道的資訊）。回傳 (動作, 原因)。"""
    if d.weekday() >= 5 or d in hol: return "休市", hol.get(d, "週末")
    if d.weekday() == 3: return "不進場", "週四（研究：週四晚上平均是虧的）"
    if d.weekday() == 4: return "不進場", "週五（隔兩晚，研究沒優勢）"
    if d == settle(d.year, d.month, hol): return "不進場", "結算日（近月 13:30 到期）"
    n = d + dt.timedelta(days=1)
    while n.weekday() >= 5: n += dt.timedelta(days=1)
    if n in hol: return "不進場", f"明天{hol[n]}休市"
    return "進場", ""


def contract(d, hol):
    """d 晚上留倉用的近月：到期（結算日）在 d 之後的最近月份。進場日不會是結算日，所以就是當月或下月。"""
    y, m = d.year, d.month
    if settle(y, m, hol) <= d:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y}{m:02d}"


def fetch1(start, end):
    for k in range(3):
        try:
            r = requests.post("https://www.taifex.com.tw/cht/3/futDataDown",
                              data={"down_type": "1", "commodity_id": "TMF", "commodity_id2": "", "queryStartDate": start.strftime("%Y/%m/%d"), "queryEndDate": end.strftime("%Y/%m/%d")},
                              headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
            txt = r.content.decode("cp950", errors="replace")
            if "交易日期" in txt[:200]:
                return pd.read_csv(io.StringIO(txt), dtype=str, index_col=False)
            print(f"第 {k+1} 次：期交所回應不是 CSV（HTTP {r.status_code}）", txt[:160].replace("\n", " "))
        except Exception as e:
            print(f"第 {k+1} 次失敗", type(e).__name__)
        time.sleep(20)
    return None


def fetch(start, end):
    """12/09 修正：期交所一次只能查同一個月，跨月會回錯誤頁 → 逐月抓再合併。"""
    out, s = [], start
    while s <= end:
        e = min(dt.date(s.year + (s.month == 12), s.month % 12 + 1, 1) - dt.timedelta(days=1), end)
        x = fetch1(s, e)
        if x is not None: out.append(x)
        s = e + dt.timedelta(days=1)
    return pd.concat(out, ignore_index=True) if out else None


def daily(df):
    """日盤（一般）每個交易日、每個月份的開盤與收盤。"""
    df = df.copy(); df.columns = [c.strip() for c in df.columns]
    for c in df.columns: df[c] = df[c].astype(str).str.strip()
    df = df[(df["契約"] == "TMF") & (df["交易時段"] == "一般") & df["到期月份(週別)"].str.fullmatch(r"\d{6}")]
    for c in ("開盤價", "收盤價", "成交量"): df[c] = pd.to_numeric(df[c].str.replace(",", ""), errors="coerce")
    df["d"] = pd.to_datetime(df["交易日期"]).dt.date
    return {(r.d, r["到期月份(週別)"]): (r["開盤價"], r["收盤價"]) for _, r in df.dropna(subset=["開盤價", "收盤價"]).iterrows()}


def cost(px): return 2 * (TAX * px * MULT + FEE + SLIP * MULT)


def update(px, hol):
    rows = list(csv.DictReader(open(LOG, encoding="utf-8"))) if os.path.exists(LOG) else []
    done = {r["進場日"] for r in rows}
    days = sorted({d for d, _ in px})
    new = []
    for i, d in enumerate(days[:-1]):
        if d < START or d.isoformat() in done: continue
        a, why = plan(d, hol)
        c = contract(d, hol); nd = days[i + 1]
        if (d, c) not in px or (nd, c) not in px: continue
        e, x = float(px[(d, c)][1]), float(px[(nd, c)][0])
        new.append({"進場日": d.isoformat(), "星期": WD[d.weekday()], "動作": a if a == "進場" else f"不進場（{why.split('（')[0]}）", "契約": c,
                    "出場日": nd.isoformat(), "臨時休市": "是" if nd != next_open(d, hol) else "",
                    "進場參考": int(e), "出場參考": int(x), "點數": int(x - e), "損益元": round((x - e) * MULT - cost(e))})
    if new:
        exist = os.path.exists(LOG)
        with open(LOG, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            if not exist: w.writeheader()
            w.writerows(new)
        rows += new
    return rows


def main(mode):
    hol = holidays()
    px = {}
    hmf = now.hour * 100 + now.minute
    df = None if (today.weekday() < 5 and 845 <= hmf < 1400) else fetch(today - dt.timedelta(days=35), today)   # 交易時間期交所不給下載，省掉 2 分鐘重試
    if df is not None: px = daily(df)
    else: print("期交所資料沒抓到，只更新日曆")
    rows = update(px, hol) if px else (list(csv.DictReader(open(LOG, encoding="utf-8"))) if os.path.exists(LOG) else [])
    # 之後 15 個平日的日曆（從今天起；週末跳過）
    cal, d = [], today
    while len(cal) < 15:
        if d.weekday() < 5:
            a, why = plan(d, hol)
            cal.append({"d": d.isoformat(), "w": WD[d.weekday()], "a": a, "why": why, "c": contract(d, hol) if a == "進場" else "", "x": next_open(d, hol).isoformat() if a == "進場" else ""})
        d += dt.timedelta(days=1)
    last_close = None
    if not px and os.path.exists(OUT):
        try: last_close = json.load(open(OUT, encoding="utf-8")).get("last")
        except Exception: pass
    if px:
        dd = max(k[0] for k in px); c = contract(dd, hol)
        if (dd, c) in px: last_close = {"d": dd.isoformat(), "c": c, "px": int(px[(dd, c)][1])}
    T = [r for r in rows if r["動作"] == "進場"]
    # 12/08 使用者：開盤後先用期交所即時行情的開盤價「暫估」昨晚結果，下午正式資料出來後由上面的紀錄取代
    est = None
    hm0 = now.hour * 100 + now.minute
    # 期交所每日行情在交易時間不給下載 → 昨天收盤價改用上次（下午）存的 docs/overnight.json 的 last
    ref = None
    if px:
        dd = max(d for d, _ in px if d < today) if any(d < today for d, _ in px) else None
        if dd and (dd, contract(dd, hol)) in px: ref = (dd, contract(dd, hol), float(px[(dd, contract(dd, hol))][1]))
    if ref is None and os.path.exists(OUT):
        try:
            L = json.load(open(OUT, encoding="utf-8")).get("last")
            if L and L["d"] < today.isoformat(): ref = (dt.date.fromisoformat(L["d"]), L["c"], float(L["px"]))
        except Exception: pass
    if ref is None and today.weekday() < 5:   # 都沒有時：用即時行情的參考價（昨天結算價，和收盤價差幾點），只是暫估
        y = today - dt.timedelta(days=1)
        while y.weekday() >= 5 or y in hol: y -= dt.timedelta(days=1)
        try:
            import taifex_live as tl
            q0 = tl.day_open("TMF", contract(y, hol))
            if q0 and q0.get("ref"): ref = (y, contract(y, hol), float(q0["ref"]))
        except Exception: pass
    if today.weekday() < 5 and today not in hol and 846 <= hm0 < 1600 and ref and not any(r["出場日"] == today.isoformat() for r in rows):
        d, c, e = ref; a, why = plan(d, hol)
        if d >= START and contract(d, hol) == c:
            try:
                import taifex_live as tl
                q = tl.day_open("TMF", c)
            except Exception: q = None
            if q and q.get("date") == today.strftime("%Y%m%d") and q.get("open"):
                o = float(q["open"])
                est = {"d": d.isoformat(), "w": WD[d.weekday()], "a": a if a == "進場" else f"不進場（{why.split('（')[0]}）", "c": c, "x": today.isoformat(),
                       "e": int(e), "o": int(o), "pt": int(o - e), "pl": round((o - e) * MULT - cost(e))}
    # 12/15：IV 參考條件（前一天 IV ≤ 過去 1/3 分位＝偏低，參考規則不做；實測規則不變）
    ivf = {}
    try:
        import iv as IV
        ivrows = list(csv.DictReader(open(IV.F_CSV, encoding="utf-8"))) if os.path.exists(IV.F_CSV) else []
        if px:
            for d in sorted({d for d, _ in px if (today - d).days <= 14}):
                ivrows = IV.update(d, hol)
        want = sorted({r["進場日"] for r in rows} | {c["d"] for c in cal})
        ivf = IV.flags(ivrows, want)
    except Exception as e:
        print("IV 失敗", type(e).__name__, str(e)[:120])
    js = {"upd": now.strftime("%Y-%m-%d %H:%M"), "start": START.isoformat(), "om": OM, "mm": MM, "mult": MULT, "fee": FEE, "slip": SLIP, "tax": TAX,
          "cal": cal, "last": last_close, "est": est, "ivf": ivf,
          "log": [{"d": r["進場日"], "w": r["星期"], "a": r["動作"], "c": r["契約"], "x": r["出場日"], "ty": r["臨時休市"], "e": int(r["進場參考"]), "o": int(r["出場參考"]), "pt": int(r["點數"]), "pl": int(r["損益元"])} for r in rows]}
    json.dump(js, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"隔夜微台：紀錄 {len(rows)} 筆（進場 {len(T)}）；今天 {cal[0] if cal and cal[0]['d'] == today.isoformat() else '週末'}")

    site = "\nhttps://dingtingdong.github.io/surge-data/"
    t0 = cal[0] if cal and cal[0]["d"] == today.isoformat() else None
    hm = now.hour * 100 + now.minute
    if mode == "morning" and False:   # 12/08 使用者：提醒太多，早上不發；只在盤中 13:10 後提醒一次（intraday_collect.py）
        msg = []
        prev = [r for r in rows if r["出場日"] == today.isoformat() and r["動作"] == "進場"]
        y = today - dt.timedelta(days=1)
        while y.weekday() >= 5 or y in hol: y -= dt.timedelta(days=1)
        if plan(y, hol)[0] == "進場" and y >= START:
            msg.append(f"今天 08:45 開盤平倉昨天（{y:%m/%d}）買的 1 口微台。預約單會在開盤送出，08:46 後看一下成交回報。")
        if t0 and t0["a"] == "進場" and today >= START:
            msg.append(f"今天（{t0['w']}）要做：收盤前（13:40 前）買 1 口微台 {t0['c']}（市價）。買到後掛預約單：賣出、平倉、市價、IOC，{dt.date.fromisoformat(t0['x']):%m/%d} 開盤賣。")
        elif t0 and t0["a"] == "不進場" and today >= START:
            msg.append(f"今天（{t0['w']}）不進場：{t0['why']}。")
        if t0 and "結算日" in t0["why"] and today >= START:
            msg[-1:] = [m for m in msg[-1:] if "不進場" not in m]
            msg.append(f"⚠ 今天（{t0['w']}）是結算日：不要買。近月 13:30 就到期停止交易，研究也不做這一天。")
        if msg: nt.send(f"ovn-am-{today}", "【隔夜微台】\n" + "\n".join(msg) + site)
    if mode == "noon" and t0 and t0["a"] == "進場" and today >= START and 1215 <= hm < 1340:
        nt.send(f"ovn-noon-{today}", f"【隔夜微台】今天收盤前買 1 口微台 {t0['c']}（市價；期貨 13:45 收盤，13:40 前下單比較保險），買到後掛預約單明天開盤賣（賣出、平倉、市價、IOC）。" + site, log="data/notify_log_live.csv")
    if mode == "afternoon":
        r = [x for x in rows if x["出場日"] == today.isoformat() and x["動作"] == "進場"]
        if r:
            r = r[-1]; tot = sum(int(x["損益元"]) for x in T)
            nt.send(f"ovn-res-{r['進場日']}", f"【隔夜微台】{r['進場日'][5:].replace('-', '/')}（{r['星期']}）結果：收盤 {int(r['進場參考']):,} → 今天開盤 {int(r['出場參考']):,}，"
                    f"{'+' if int(r['點數']) >= 0 else '−'}{abs(int(r['點數']))} 點，扣成本約 {'+' if int(r['損益元']) >= 0 else '−'}{abs(int(r['損益元'])):,} 元（參考價）。"
                    f"\n{START:%m/%d} 起 {len(T)} 筆累計 {'+' if tot >= 0 else '−'}{abs(tot):,} 元。實際成交請到網站雷達頁「隔夜」分頁登記。" + site)

        monthly(rows, hol, site)


def monthly(rows, hol, site):
    """12/14 使用者：每月月初發一則上個月的整理（觀望期用參考價）。上個月有紀錄、這個月還沒發過才發。"""
    pm = (today.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    R = [r for r in rows if r["進場日"].startswith(pm)]
    if not R: return
    sg = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(round(v)):,}"
    _b = lambda xs: sum(int(x["損益元"]) / (int(x["進場參考"]) * MULT) for x in xs) / len(xs) * 1e4
    bps = lambda xs: (lambda v: ("+" if v >= 0 else "−") + f"{abs(v):.1f}")(_b(xs))
    E = [r for r in R if r["動作"] == "進場"]; N = [r for r in R if r["動作"] != "進場"]
    L = [f"【隔夜微台】{pm.replace('-', ' 年 ')} 月整理（參考價：期交所 13:45 收盤 → 隔天 08:45 開盤，1 口、扣成本）"]
    if E:
        w = sum(int(x["損益元"]) > 0 for x in E); t = sum(int(x["損益元"]) for x in E)
        best = max(E, key=lambda x: int(x["損益元"])); worst = min(E, key=lambda x: int(x["損益元"]))
        L.append(f"規則有做的晚上（週一～週三）：{len(E)} 晚，賺 {w} 晚，合計 {sg(t)} 元，平均每晚 {bps(E)} bps。")
        L.append(f"最好 {best['進場日'][5:].replace('-', '/')}（{best['星期']}）{sg(int(best['損益元']))}；最差 {worst['進場日'][5:].replace('-', '/')}（{worst['星期']}）{sg(int(worst['損益元']))}。")
        L.append(f"研究的合理預期是每晚 +5～9 bps；一個月約 12 晚，單月差很多是正常的，要看好幾個月的累積。")
    for wd_, nm in (("四", "週四"), ("五", "週五")):
        X = [r for r in N if r["星期"] == wd_]
        if X: L.append(f"沒做的{nm}晚上：{len(X)} 晚，假如有做合計 {sg(sum(int(x['損益元']) for x in X))} 元（{bps(X)} bps）。")
    O = [r for r in N if r["星期"] not in ("四", "五")]
    if O: L.append(f"其他沒做的晚上（結算日、休市前）：{len(O)} 晚，假如有做合計 {sg(sum(int(x['損益元']) for x in O))} 元。")
    A = [r for r in rows if r["動作"] == "進場"]
    if A: L.append(f"{START:%m/%d} 起規則晚上累計：{len(A)} 晚，{sg(sum(int(x['損益元']) for x in A))} 元，平均 {bps(A)} bps。")
    L.append("你登記的實際成交只存在手機，這裡不含；網站「隔夜」分頁會一起算。")
    nt.send(f"ovn-month-{pm}", "\n".join(L) + site)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
