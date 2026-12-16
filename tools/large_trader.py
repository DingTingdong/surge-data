"""大戶訊號（觀察用，不下單）— 2026-12-16

訊號：期交所「大額交易人未沖銷部位」臺股期貨（全部月份），前十大交易人淨多 − 前十大特定法人淨多，佔全市場未平倉 %。
數值 ≤ 過去所有日子（2015 起）的 20% 分位 → 「訊號出現」。
研究（2016–2026，台指期，含成本）：出現後隔天收盤買、抱 20 個交易日，27 筆勝率 78%、每筆平均 +3.8%；樣本少，只觀察。
資料 data/large_traders.csv（d,v）；觀察紀錄 data/lt_watch.csv；網站讀 docs/lt.json。
用法：python tools/large_trader.py（收盤後跑；期交所約下午公布）
"""
import csv, datetime as dt, io, json, os, sys, time
import pandas as pd, requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DATA = "data/large_traders.csv"; WATCH = "data/lt_watch.csv"; OUT = "docs/lt.json"; START = "2026-12-16"; HOLD = 20
URL = "https://www.taifex.com.tw/cht/3/largeTraderFutDown"

def fetch_month(s, e):
    for k in range(3):
        try:
            r = requests.post(URL, data={"queryStartDate": s.strftime("%Y/%m/%d"), "queryEndDate": e.strftime("%Y/%m/%d")},
                              headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.taifex.com.tw/cht/3/largeTraderFutQry"}, timeout=60)
            txt = r.content.decode("cp950", errors="replace")
            if "日期" in txt[:300]: return pd.read_csv(io.StringIO(txt), dtype=str, index_col=False)
            print("大額交易人：回應不是 CSV", r.status_code)
        except Exception as ex: print("大額交易人：失敗", type(ex).__name__)
        time.sleep(15)
    return None

def parse(x):
    x.columns = [c.strip() for c in x.columns]
    for c in x.columns: x[c] = x[c].astype(str).str.strip()
    x = x[(x["商品(契約)"] == "TX") & (x["到期月份(週別)"] == "999999")]
    num = lambda s: pd.to_numeric(s.str.replace(",", ""), errors="coerce")
    out = {}
    for d, g in x.groupby("日期"):
        a = g[g["交易人類別"] == "0"]; b = g[g["交易人類別"] == "1"]
        if a.empty or b.empty: continue
        oi = num(a["全市場未沖銷部位數"]).iloc[0]
        n10 = num(a["前十大交易人買方"]).iloc[0] - num(a["前十大交易人賣方"]).iloc[0]
        s10 = num(b["前十大交易人買方"]).iloc[0] - num(b["前十大交易人賣方"]).iloc[0]
        if oi and oi == oi: out[pd.Timestamp(d).strftime("%Y-%m-%d")] = round((n10 - s10) / oi * 100, 3)
    return out

def update():
    S = pd.read_csv(DATA, dtype={"d": str}).set_index("d").v.to_dict() if os.path.exists(DATA) else {}
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).date()
    for back in (1, 0):   # 上個月＋這個月
        m0 = dt.date(today.year, today.month, 1)
        s = (m0 - dt.timedelta(days=1)).replace(day=1) if back else m0
        e = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        x = fetch_month(s, min(e, today))
        if x is not None: S.update(parse(x))
        time.sleep(3)
    pd.Series(S, name="v").rename_axis("d").sort_index().to_csv(DATA)
    return pd.Series(S).sort_index()

def tmf_close(start, end):
    """微台每天成交量最大月份的收盤（連續報酬用同一個月份相乘）"""
    import overnight as O
    df = O.fetch(start, end)
    if df is None: return {}
    df.columns = [c.strip() for c in df.columns]
    for c in df.columns: df[c] = df[c].astype(str).str.strip()
    df = df[(df["契約"] == "TMF") & (df["交易時段"] == "一般") & df["到期月份(週別)"].str.fullmatch(r"\d{6}")].copy()
    for c in ("收盤價", "成交量"): df[c] = pd.to_numeric(df[c].str.replace(",", ""), errors="coerce")
    df["d"] = pd.to_datetime(df["交易日期"]).dt.strftime("%Y-%m-%d")
    return {(r.d, r["到期月份(週別)"]): r["收盤價"] for _, r in df.dropna(subset=["收盤價"]).iterrows()}, df.sort_values("成交量").groupby("d").tail(1).set_index("d")["到期月份(週別)"].to_dict()

def chain(px, near, d0, d1, days):
    """d0 收盤 → d1 收盤，逐日用同一月份相乘"""
    ds = [d for d in days if d0 <= d <= d1]; r = 1.0
    for a, b in zip(ds[:-1], ds[1:]):
        m = near.get(b)
        if (a, m) in px and (b, m) in px: r *= px[(b, m)] / px[(a, m)]
    return r - 1

def main():
    S = update(); days = list(S.index)
    th = S.expanding(250).quantile(0.2).shift(1)
    d = days[-1]; v = float(S.iloc[-1]); t = float(th.iloc[-1]); on = v <= t
    # 觀察紀錄：上線（START）之後的訊號
    W = list(csv.DictReader(open(WATCH, encoding="utf-8"))) if os.path.exists(WATCH) else []
    busy_until = W[-1]["exit_d"] if W else ""
    for x in [x for x in days if x >= START and S[x] <= th[x]]:
        if busy_until and x <= busy_until: continue
        i = days.index(x)
        entry = days[i + 1] if i + 1 < len(days) else ""
        W.append({"sig_d": x, "entry_d": entry, "exit_d": "", "ret": ""}); busy_until = "9999"
    # 補進場日、出場日（交易日用大額交易人資料的日期）
    for w in W:
        i = days.index(w["sig_d"])
        if not w["entry_d"] and i + 1 < len(days): w["entry_d"] = days[i + 1]
        if w["entry_d"] and not w["exit_d"]:
            j = days.index(w["entry_d"])
            if j + HOLD < len(days): w["exit_d"] = days[j + HOLD]
    open_w = [w for w in W if w["entry_d"] and (not w["exit_d"] or w["ret"] == "")]
    if open_w:
        start = dt.date.fromisoformat(min(w["entry_d"] for w in open_w)); end = dt.date.fromisoformat(days[-1])
        got = tmf_close(start, end)
        if got:
            px, near = got
            for w in open_w:
                last = w["exit_d"] or days[-1]
                r = chain(px, near, w["entry_d"], last, days)
                if w["exit_d"]: w["ret"] = round(r * 100, 2)
                else: w["now"] = round(r * 100, 2)
    with open(WATCH, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["sig_d", "entry_d", "exit_d", "ret"]); wr.writeheader()
        for w in W: wr.writerow({k: w.get(k, "") for k in ("sig_d", "entry_d", "exit_d", "ret")})
    cur = next((w for w in W if not w["exit_d"] or w["ret"] == ""), None)
    J = {"d": d, "v": round(v, 2), "th": round(t, 2), "on": bool(on), "cur": cur, "past": [w for w in W if w["ret"] != ""][-6:]}
    json.dump(J, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), default=str)
    print("大戶訊號", d, v, "門檻", round(t, 2), "出現" if on else "沒有", "觀察中" if cur else "")

if __name__ == "__main__":
    main()
