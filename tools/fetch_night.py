"""每天早上抓期交所台指期（TX）夜盤收盤：寫 docs/night.json（網站上方顯示）、data/night.csv（只增不改），並用 Telegram 通知。
夜盤 15:00～隔天 05:00；期交所把夜盤算在「下一個交易日」。漲跌是相對前一個一般交易時段的收盤。|漲跌| ≥ 2% 特別標出。"""
import csv, datetime as dt, io, json, math, os, sys
import requests, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify as nt
now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8); end = now.date(); start = end - dt.timedelta(days=10)
import time
def fetch():
    for k in range(4):  # 期交所偶爾回 HTML（忙碌／維護）而不是 CSV：等一下再試
        try:
            r = requests.post("https://www.taifex.com.tw/cht/3/futDataDown", data={"down_type": "1", "commodity_id": "TX", "queryStartDate": start.strftime("%Y/%m/%d"), "queryEndDate": end.strftime("%Y/%m/%d")},
                              headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
            txt = r.content.decode("cp950", errors="replace")
            if "交易日期" in txt.split("\n", 1)[0]:
                x = pd.read_csv(io.StringIO(txt), dtype=str, index_col=False); x.columns = [c.strip() for c in x.columns]; return x
            print(f"第 {k+1} 次：期交所回應不是 CSV（HTTP {r.status_code}）", txt[:300].replace("\n", " "))
        except Exception as e: print(f"第 {k+1} 次失敗", e)
        time.sleep(40)
    return None
# 11/27：期交所夜盤資料公布時間不固定（有時 05:15 就有，有時 06 點後）。早上 07 點前抓到的還是「已通知過的前一晚」就每 3 分鐘再抓，最多約 40 分鐘。
for _try in range(14):
    df = fetch()
    if df is None: break
    _nd = df[df["交易時段"].astype(str).str.contains("盤後", na=False)]["交易日期"].astype(str).str.strip().max()
    _now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)
    # 12/01：期交所把夜盤記在「下一個交易日」。今天早上該有的那一盤，日期一定 ≥ 今天；比今天早就是舊的那盤（還沒更新）
    if _nd and pd.Timestamp(_nd).date() < _now.date() and _now.hour < 7 and _try < 13:
        print(f"{_now:%H:%M} 期交所最新夜盤還是 {_nd}（舊的），3 分鐘後再抓"); time.sleep(180); continue
    break
if df is None: print("沒有夜盤資料（期交所回應異常，重試 4 次都失敗）"); sys.exit(0)
print("筆數", len(df), "交易時段", df["交易時段"].astype(str).str.strip().unique()[:5].tolist(), "契約", df["契約"].astype(str).str.strip().unique()[:5].tolist()); print(df.tail(4).to_string())
df = df[(df["契約"].str.strip() == "TX") & ~df["到期月份(週別)"].str.contains("/", na=False)].copy()
for c in ("收盤價", "漲跌價", "成交量"):
    values = df[c].str.replace(",", "").str.strip()
    if c == "漲跌價":
        values = values.str.replace("▲", "", regex=False).str.replace(r"^▼\s*-?", "-", regex=True)
    df[c] = pd.to_numeric(values, errors="coerce")
df["交易日期"] = pd.to_datetime(df["交易日期"].str.strip()); df["月"] = df["到期月份(週別)"].str.strip()
night = df[df["交易時段"].str.contains("盤後", na=False)].dropna(subset=["收盤價"])
day = df[df["交易時段"].str.contains("一般", na=False)].dropna(subset=["收盤價"])
if night.empty: print("沒有夜盤資料"); sys.exit(0)
d = night["交易日期"].max(); n = night[night["交易日期"] == d]
n = n.sort_values("成交量", ascending=False).iloc[0]          # 成交量最大的月份＝近月主力
prev = day[(day["交易日期"] < d) & (day["月"] == n["月"])].sort_values("交易日期")
base = float(prev["收盤價"].iloc[-1]) if len(prev) else float(n["收盤價"]) - float(n["漲跌價"])
close = float(n["收盤價"]); chg = close - base; pct = chg / base * 100
rec = {"date": d.strftime("%Y-%m-%d"), "fetched": now.strftime("%Y-%m-%d %H:%M"), "month": n["月"], "close": close, "chg": round(chg, 1), "pct": round(pct, 2), "base": base, "vol": int(n["成交量"] or 0)}
official_chg = float(n["漲跌價"])
if math.isfinite(official_chg) and close - official_chg > 0:
    settlement = close - official_chg
    rec.update(officialChg=official_chg, officialPct=round(official_chg / settlement * 100, 2),
               settlement=settlement)
print(rec)
# Put/Call 比（前一個交易日；第 53 輪：只當參考數值）
try:
    pr = requests.post("https://www.taifex.com.tw/cht/3/pcRatioDown", data={"queryStartDate": (end - dt.timedelta(days=25)).strftime("%Y/%m/%d"), "queryEndDate": end.strftime("%Y/%m/%d")}, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).content.decode("cp950", errors="replace")
    pc = pd.read_csv(io.StringIO(pr), dtype=str, index_col=False); pc.columns = [c.strip() for c in pc.columns]
    v = pd.to_numeric(pc["買賣權未平倉量比率%"].str.strip(), errors="coerce").dropna(); pc_d = pd.to_datetime(pc["日期"].str.strip())
    s = pd.Series(v.values, index=pc_d[v.index]).sort_index()
    if os.path.exists("data/taifex/pcratio.csv"):  # 一次只能查約一個月，百分位用存好的歷史（2007 起）補
        H0 = pd.read_csv("data/taifex/pcratio.csv", dtype=str); H0.columns = [c.strip() for c in H0.columns]
        h0 = pd.Series(pd.to_numeric(H0["買賣權未平倉量比率%"].str.strip(), errors="coerce").values, index=pd.to_datetime(H0["日期"].str.strip())).dropna()
        s = pd.concat([h0[h0.index < s.index[0]], s]).sort_index()
    s = s[~s.index.duplicated(keep="last")].iloc[-250:]
    rec["pc"] = round(float(s.iloc[-1]), 1); rec["pc_date"] = s.index[-1].strftime("%m/%d"); rec["pc_pct"] = int(round((s.iloc[:-1] < s.iloc[-1]).mean() * 100))
except Exception as e: print("pc skipped", e)
json.dump(rec, open("docs/night.json", "w", encoding="utf-8"), ensure_ascii=False)
COLS = ["date", "fetched", "month", "close", "chg", "pct", "base", "vol", "pc", "pc_date", "pc_pct"]  # 固定欄位（pc 沒抓到就留空）
rows = list(csv.reader(open("data/night.csv", encoding="utf-8"))) if os.path.exists("data/night.csv") else []
seen = {r[0] for r in rows[1:] if r}
if rows and rows[0] != COLS:  # 舊檔只有 8 欄表頭：升級表頭，舊資料列補空欄
    with open("data/night.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(COLS); [w.writerow((r + [""] * len(COLS))[:len(COLS)]) for r in rows[1:] if r]
if rec["date"] not in seen:
    with open("data/night.csv", "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, restval="", extrasaction="ignore")
        if not rows: w.writeheader()
        w.writerow(rec)
_ps = f"{'+' if pct >= 0 else '−'}{abs(pct):.2f}%"
# 12/11：標題直接看出漲跌（台股紅漲綠跌）；超過 2% 才加「大」
flag = (f"🔴 大漲 {_ps}｜" if pct >= 2 else f"🟢 大跌 {_ps}｜" if pct <= -2 else f"漲 {_ps}｜" if pct > 0 else f"跌 {_ps}｜" if pct < 0 else "平盤｜")
# 12/01：只在當天早上 08:45（日盤開盤）前、而且是「今天早上收的那一盤」才通知；舊資料或太晚就只存檔不通知，免得誤導
_now2 = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)
_s0 = prev["交易日期"].iloc[-1] if len(prev) else d - pd.Timedelta(days=1)   # 夜盤開始那天（前一個日盤）
_wd = "一二三四五六日"
_win = f"{_s0:%m/%d}（{_wd[_s0.weekday()]}）15:00～{(_s0 + pd.Timedelta(days=1)):%m/%d}（{_wd[(_s0 + pd.Timedelta(days=1)).weekday()]}）05:00"
if d.date() < _now2.date() or (_now2.hour, _now2.minute) >= (8, 45):
    print(f"不通知：這盤是 {_win}，現在 {_now2:%m/%d %H:%M}（舊資料或已過日盤開盤）"); sys.exit(0)
nt.send(f"night-{rec['date']}", f"【夜盤】{flag}{_win}\n台指期（{rec['month']}）收 {close:,.0f}，比 {_s0:%m/%d} 日盤收盤 {base:,.0f} {'+' if chg >= 0 else '−'}{abs(chg):,.0f} 點（{_ps}）。\nhttps://dingtingdong.github.io/surge-data/")
