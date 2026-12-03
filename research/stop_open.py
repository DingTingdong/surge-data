"""跌破開盤價就砍：小賠大賺能不能翻正（第 77 輪；2026/12/03 08:55 登錄，看結果前寫下，看到結果後不修改）

起因：使用者 12/03 說「小賠很重要，比如跌破開盤價就砍，用華通分析看看」。第 75、76 輪開盤買都虧，原因是沒鎖住的跌很多。
樣本（都 2011–2026，上市＋上櫃普通股，排除 0 開頭、91xx TDR，還原權息）：
  A 開高股：前 20 日均成交值 ≥ 1,000 萬，開盤比前收 ≥ +3% 且未開漲停，當天開盤買（同第 76 輪）
  A' A 裡的開高走低日（0050 開 ≥ +0.5%、開到收 ≤ −1%）
  B 第一根大漲隔天開盤買（同第 75 輪 F0：漲 ≥ 9%／6%、前 10 日沒有、前 20 日均額 ≥ 300 萬，隔天開漲停買不到）
停損（停損價固定在進場價 ×(1 − s)，持有期間每天檢查）：
  S0 跌破開盤價：s = 0.2%（約 1～2 檔）；S2 2%；S3 3%；S5 5%；N 不停損
  某天開盤 ≤ 停損價 → 以開盤賣；否則最低 ≤ 停損價 → 以停損價賣，再多扣 0.2% 滑價。日線看不出先後，碰到就算停損（對策略不利的一邊）。
  跌停賣不掉不處理（描述限制）。
持有：H1 當天收盤（成本 0.45%）；H5 第 5 個交易日收盤（成本 0.6%）。
超額：個股淨報酬 − 0050（進場日開盤 → 出場日收盤）。
判斷（3 樣本 × 5 停損 × 2 持有 = 30 組，t 門檻 3.0）：通過需 ① 每筆平均 > 0 ② 月份 NW t（落後 3）≥ 3.0
  ③ 四段（2011-15／2016-19／2020-23／2024-26）至少 3 段 > 0 且 2024–26 > 0 ④ 成本 1.1% 仍 > 0。
報：停損比例、每筆平均、中位數、勝率、平均賺／平均賠、月份 t、四段、成本 1.1%。
華通（2313）11/06–12/02：逐日列出開盤、最低、收盤，套 S0／S3 的結果（描述，不算檢驗）。
結果（12/03 09:20）：30 組裡只有「A' 開高走低日 S0」H1／H5 照字面通過（+1.01／+0.86），但這是登錄設計錯誤造成的假通過：
  A' 的條件用了當天 0050 收盤（開盤時不知道），而且定義上 0050 當天開到收就跌 ≥1%（平均 −1.7%），砍在開盤附近自然「贏 0050」。
  事後檢查原始報酬（不減 0050）：開高走低日 S0 每筆 −0.69%、不停損 −2.92%；全部日子 S0 −0.54%、不停損 −1.09%。→ 判定不通過。
  其餘 28 組全負。跌破開盤就砍：開高股 92% 當天會跌破開盤（開高走低日 96%）；H1 每筆 −0.63（不停損 −1.19），勝率 19%，平均賺 1.62／平均賠 −1.16。
  停損放寬（2／3／5%）反而更差（H1 −1.02／−1.06／−1.14）。B 第一根大漲隔天同樣全負（S0 −0.50）。
  華通 11/26–12/02 五天開高，S0 每天都被洗掉（各 −0.85%），錯過 11/26–12/01 四天收漲停；S3 留下了四天（+0.75／+1.77／+4.47／+2.56），12/02 −3.64。
"""
import glob, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.path.insert(0, REPO); sys.argv = sys.argv[:1]
from mp_exec import E50
from vs0050 import nw_t
SEG4 = ["2011-15", "2016-19", "2020-23", "2024-26"]
def seg(d): return np.where(d < pd.Timestamp("2016-01-01"), "2011-15", np.where(d < pd.Timestamp("2020-01-01"), "2016-19", np.where(d < pd.Timestamp("2024-01-01"), "2020-23", "2024-26")))

if __name__ == "__main__":
    os.chdir(REPO)
    fs = sorted(glob.glob("data/older/history/*.csv.gz") + glob.glob("data/old/history/*.csv.gz") + glob.glob("data/history/*.csv.gz"))
    p = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "open", "high", "low", "close", "amount", "market"]) for f in fs] +
                  [pd.read_csv("data/prices.csv", dtype={"code": str}, usecols=["date", "code", "open", "high", "low", "close", "amount", "market"])], ignore_index=True)
    p = p[~p.code.str.startswith("0") & ~p.code.str.match(r"^91\d\d$")].drop_duplicates(["date", "code"], keep="last"); p["date"] = pd.to_datetime(p.date)
    tw = set(p.loc[p.market == "TWSE", "date"]); p = p[(p.market == "TWSE") | p.date.isin(tw)]
    pv = lambda c: p.pivot(index="date", columns="code", values=c).sort_index()
    C, O, H, L, A = pv("close"), pv("open"), pv("high"), pv("low"), pv("amount")
    ADJ = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in ("data/older/adjust.csv", "data/old/adjust.csv", "data/adjust.csv") if os.path.exists(f)], ignore_index=True).drop_duplicates()
    adj = ADJ.copy(); adj["date"] = pd.to_datetime(adj.date)
    adj = adj[adj.code.isin(C.columns) & adj.date.isin(C.index) & (adj.ratio > 0.05) & (adj.ratio < 20)]
    fac = adj.groupby(["date", "code"]).ratio.prod().unstack().reindex(index=C.index, columns=C.columns).fillna(1.0)
    Mx = fac.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    Ca, Oa, Ha, La = (C * Mx).values, (O * Mx).values, (H * Mx).values, (L * Mx).values
    days = C.index; N = len(days); Craw, Oraw = C.values, O.values
    lim = np.where(days >= pd.Timestamp("2015-06-01"), 0.095, 0.065)
    e5 = E50.reindex(days); c5, o5 = e5.close.values, e5.open.values
    g50 = o5 / np.r_[np.nan, c5[:-1]] - 1; oc50 = c5 / o5 - 1; fade = (g50 >= 0.005) & (oc50 <= -0.010)
    a20 = A.shift(1).rolling(20, min_periods=20).mean().values
    pc = np.vstack([np.full(Ca.shape[1], np.nan), Ca[:-1]])
    gap = Oa / pc - 1
    # A：開高股
    selA = (a20 >= 1e7) & (gap >= 0.03) & (gap < lim[:, None]) & ~np.isnan(Ca)
    selA[days < pd.Timestamp("2011-01-01")] = False
    tA, jA = np.nonzero(selA)
    # B：第一根大漲隔天開盤
    thr = np.where(days >= pd.Timestamp("2015-06-01"), 0.09, 0.06)
    r1 = Ca / pc - 1; up = (r1 >= thr[:, None])
    prior = pd.DataFrame(up).shift(1).rolling(10, min_periods=1).max().fillna(0).values.astype(bool)
    ev = up & ~prior & (a20 >= 3e6)
    tB, jB = [], []
    for t, j in zip(*np.nonzero(ev)):
        if days[t] < pd.Timestamp("2011-01-01") or t + 1 >= N: continue
        gl = 0.095 if days[t + 1] >= pd.Timestamp("2015-06-01") else 0.065
        if not (Oraw[t + 1, j] > 0) or Oraw[t + 1, j] / Craw[t, j] - 1 >= gl - 1e-9: continue
        tB.append(t + 1); jB.append(j)
    tB, jB = np.array(tB), np.array(jB)
    STOPS = {"S0 跌破開盤": 0.002, "S2 2%": 0.02, "S3 3%": 0.03, "S5 5%": 0.05, "N 不停損": None}
    def sim(te, je, s, h):
        """回傳（毛超額%, 是否停損, 出場日）"""
        out = np.full(len(te), np.nan); stp = np.zeros(len(te), bool)
        for k, (t, j) in enumerate(zip(te, je)):
            if t + h - 1 >= N: continue
            e = Oa[t, j]
            if not (e > 0): continue
            x, ex = None, t + h - 1
            if s is not None:
                lv = e * (1 - s)
                for d in range(t, t + h):
                    o, lo = Oa[d, j], La[d, j]
                    if d > t and o == o and o <= lv: x, ex = o * (1 - 0.002), d; break
                    if lo == lo and lo <= lv: x, ex = lv * (1 - 0.002), d; break
            if x is None: x = Ca[ex, j];
            else: stp[k] = True
            if not (x == x): continue
            out[k] = (x / e - 1) * 100 - (c5[ex] / o5[t] - 1) * 100
        return out, stp
    res = {}; passed = []
    samples = {"A 開高股": (tA, jA), "A' 開高走低日": (tA[fade[tA]], jA[fade[tA]]), "B 第一根大漲隔天": (tB, jB)}
    for sn, (te, je) in samples.items():
        dts = days[te]
        for h, cost in ((1, 0.45), (5, 0.6)):
            for stn, s in STOPS.items():
                g, stp = sim(te, je, s, h); ok = ~np.isnan(g)
                x = g[ok] - cost; x11 = g[ok] - 1.1; dd = dts[ok]
                mo = pd.Series(x).groupby(pd.PeriodIndex(dd, freq="M")).mean()
                sg = seg(dd); s4 = [round(float(x[sg == q].mean()), 2) if (sg == q).any() else None for q in SEG4]
                w, l = x[x > 0], x[x <= 0]
                d = {"筆數": int(ok.sum()), "停損%": round(float(stp[ok].mean() * 100), 1), "每筆平均": round(float(x.mean()), 2), "中位數": round(float(np.median(x)), 2),
                     "勝率%": round(float((x > 0).mean() * 100)), "平均賺": round(float(w.mean()), 2) if len(w) else None, "平均賠": round(float(l.mean()), 2) if len(l) else None,
                     "月份t": round(nw_t(mo.reset_index(drop=True), 3), 2), "四段": s4, "成本1.1%": round(float(x11.mean()), 2)}
                d["通過"] = bool(d["每筆平均"] > 0 and d["月份t"] >= 3.0 and sum((v or 0) > 0 for v in s4) >= 3 and (s4[3] or 0) > 0 and d["成本1.1%"] > 0)
                if d["通過"]: passed.append(f"{sn} H{h} {stn}")
                key = f"{sn} H{h} {stn}"; res[key] = d; print(key, json.dumps(d, ensure_ascii=False), flush=True)
    res["通過"] = passed; print("通過：", passed)
    # 華通
    j = list(C.columns).index("2313"); rows = []
    for t in range(N):
        if days[t] < pd.Timestamp("2026-11-06"): continue
        o, lo, c = O.values[t, j], L.values[t, j], C.values[t, j]; prev = C.values[t - 1, j]
        rows.append({"日期": days[t].strftime("%m/%d"), "開盤%": round((o / prev - 1) * 100, 2), "最低離開盤%": round((lo / o - 1) * 100, 2), "收盤離開盤%": round((c / o - 1) * 100, 2),
                     "S0當沖": round(((o * 0.998 * 0.998 if lo < o * 0.998 else c) / o - 1) * 100 - 0.45, 2),
                     "S3當沖": round(((o * 0.97 * 0.998 if lo <= o * 0.97 else c) / o - 1) * 100 - 0.45, 2)})
    hz = pd.DataFrame(rows); print(hz.to_string(index=False)); res["華通"] = rows
    json.dump(res, open("research/results/stop_open.json", "w"), ensure_ascii=False, indent=1)
