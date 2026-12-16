"""12/15：每天收盤後算「台指 VIX」（自己算的價平隱含波動率），給隔夜微台的參考條件用。
做法同研究（claude.ai 專案「第二輪研究_VIX價差台積電期」）：期交所臺指選擇權當天日盤收盤價，取 7～45 天內最近到期的契約，
買賣權平價推算指數 F，價平履約價的買權、賣權用 Black-76 反推隱含波動率取平均。存 data/iv_daily.csv（只增不改）。
判斷：某晚用「前一個交易日」的 IV；門檻＝到那天之前所有 IV 的 1/3 分位（逐步更新，不偷看未來）；IV ≤ 門檻＝偏低（參考規則：不做）。"""
import csv, datetime as dt, io, math, os, time
import requests, pandas as pd
F_CSV = "data/iv_daily.csv"


def _cdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def b76(F, K, T, s, cp):
    d1 = (math.log(F / K) + s * s * T / 2) / (s * math.sqrt(T)); d2 = d1 - s * math.sqrt(T)
    return F * _cdf(d1) - K * _cdf(d2) if cp == "c" else K * _cdf(-d2) - F * _cdf(-d1)


def implied(F, K, T, px, cp):
    lo, hi = 0.01, 3.0
    if not (b76(F, K, T, lo, cp) <= px <= b76(F, K, T, hi, cp)): return None
    for _ in range(80):
        m = (lo + hi) / 2
        if b76(F, K, T, m, cp) < px: lo = m
        else: hi = m
    return (lo + hi) / 2


def fetch(day):
    for k in range(3):
        try:
            r = requests.post("https://www.taifex.com.tw/cht/3/optDataDown", data={"down_type": "1", "commodity_id": "TXO", "commodity_id2": "",
                              "queryStartDate": day.strftime("%Y/%m/%d"), "queryEndDate": day.strftime("%Y/%m/%d")}, headers={"User-Agent": "Mozilla/5.0"}, timeout=90)
            txt = r.content.decode("cp950", errors="replace")
            if "交易日期" in txt[:300]: return pd.read_csv(io.StringIO(txt), dtype=str, index_col=False)
            print("TXO 回應不是 CSV", r.status_code)
        except Exception as e:
            print("TXO 失敗", type(e).__name__)
        time.sleep(20)
    return None


def compute(df, day, last_dates):
    df = df.copy(); df.columns = [c.strip() for c in df.columns]
    for c in df.columns: df[c] = df[c].astype(str).str.strip()
    df = df[df["到期月份(週別)"].str.fullmatch(r"\d{6}(W\d|F\d)?") & df["交易時段"].isin(["一般"])]
    for c in ("履約價", "收盤價", "成交量"): df[c] = pd.to_numeric(df[c].str.replace(",", ""), errors="coerce")
    df = df[df["成交量"] > 0]
    best = None
    for e, g in df.groupby("到期月份(週別)"):
        ld = last_dates(e)
        if ld is None: continue
        dte = (ld - day).days
        if 7 <= dte <= 45 and (best is None or dte < best[1]): best = (e, dte, g)
    if not best: return None
    e, dte, g = best
    P = g.pivot_table(index="履約價", columns="買賣權", values="收盤價").dropna()
    if len(P) < 3 or "買權" not in P or "賣權" not in P: return None
    P["gap"] = (P["買權"] - P["賣權"]).abs(); top = P.sort_values("gap").head(3)
    F = float((top.index + top["買權"] - top["賣權"]).median()); K = float(top.index[0]); T = dte / 365
    v = [x for x in (implied(F, K, T, float(P.loc[K, "買權"]), "c"), implied(F, K, T, float(P.loc[K, "賣權"]), "p")) if x]
    return {"d": day.isoformat(), "iv": round(sum(v) / len(v), 4), "F": round(F), "dte": dte} if v else None


def expiry_date(e, hol):
    """契約代碼 → 到期日：月選＝第三個週三；W 週別＝該月第 n 個週三；F 週別＝第 n 個週五（遇休市順延）。"""
    y, m = int(e[:4]), int(e[4:6]); wd, n = (2, 3) if len(e) == 6 else ((2, int(e[7])) if e[6] == "W" else (4, int(e[7])))
    d0 = dt.date(y, m, 1); d = d0 + dt.timedelta(days=(wd - d0.weekday()) % 7 + 7 * (n - 1))
    if d.month != m: return None
    while d.weekday() >= 5 or d in hol: d += dt.timedelta(days=1)
    return d


def update(day, hol):
    rows = list(csv.DictReader(open(F_CSV, encoding="utf-8"))) if os.path.exists(F_CSV) else []
    if any(r["d"] == day.isoformat() for r in rows): return rows
    df = fetch(day)
    if df is None: return rows
    r = compute(df, day, lambda e: expiry_date(e, hol))
    if r:
        with open(F_CSV, "a", newline="", encoding="utf-8") as f: csv.DictWriter(f, fieldnames=["d", "iv", "F", "dte"]).writerow(r)
        rows.append({k: str(v) for k, v in r.items()}); print("IV", r)
    return rows


def flags(rows, dates):
    """每個進場日 d：用 d 之前最近一天的 IV 和門檻（d 之前所有 IV 的 1/3 分位）。"""
    s = pd.Series({r["d"]: float(r["iv"]) for r in rows}).sort_index(); out = {}
    for d in dates:
        p = s[s.index < d]
        if len(p) < 60: continue
        thr = float(p.quantile(1 / 3)); hth = float(p.quantile(2 / 3)); iv = float(p.iloc[-1])   # 12/16 加 hth（2/3 分位）給「今晚恐慌程度」
        out[d] = {"iv": round(iv, 4), "thr": round(thr, 4), "hth": round(hth, 4), "low": iv <= thr, "high": iv > hth, "ivd": p.index[-1]}
    return out
