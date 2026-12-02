"""第一根大漲（原今日發動）搶短線：1～3 天＋剔除弱股（第 75 輪；2026/12/02 09:00 登錄，看結果前寫下，看到結果後不修改）

起因：使用者 12/02 說「這種股票很少抱到 20 天，就是妖股搶短線」、「選股太多，沒辦法剔除太弱的股票」。
之前沒測過 1～3 天（normal_exits 最短 5 天：平常時期 −2.11／−1.43）。

事件：2011–2026，上市＋上櫃普通股（排除 0 開頭、91xx TDR），當天漲 ≥ 9%（2015/6 前 ≥ 6%），前 10 個交易日沒有同樣漲幅，
  前 20 日平均成交值 ≥ 300 萬（＝網站「第一根大漲」，不設當天成交值）。價格用除權息還原（older／old／根目錄 adjust 合併）。
進場：隔天開盤買；隔天開盤比前收漲 ≥ 9.5%（2015/6 前 6.5%）買不到，不計入。
出場：H1 進場當天收盤（當沖，成本 0.45%）；H2 第 2 個交易日收盤（0.6%）；H3 第 3 個交易日收盤（0.6%）。另報成本 1.1%。
  不處理跌停賣不掉（描述限制）。
超額：個股淨報酬 − 同期 0050（進場日開盤 → 出場日收盤，含息，不扣成本）。
篩選（都只用訊號日收盤前／進場日開盤時已知的資料）：
  F0 全部
  F1 量比 ≥ 3（當天成交值 ÷ 前 20 日平均）
  F2 收盤創 250 日新高（還原收盤 ≥ 前 250 日最高）
  F3 族群：同產業（data/industry.csv，現行分類）當天至少 3 檔第一根大漲（含自己）
  F4 大盤：0050 收盤 > 20 日均線
  F5 趨勢：收盤 > 60 日均線且 60 日均線比 20 天前高
  F6 F2＋F3＋F4
  F7 進場日開盤跳空 < +3%（開盤時才知道）
  F8 F2＋F4＋F7
主要看「平常時期」（上市空頭家數近 10 日最高 < 750，同 relaunch.py）；恐慌時期另報。
判斷（事先寫下；9 篩選 × 3 天數 = 27 組，所以 t 門檻提高到 3.0）：某組通過需全部成立
  ① 平常時期每筆平均超額 > 0（成本照上）② 月份 NW t（落後 3）≥ 3.0 ③ 四段（2011-15／2016-19／2020-23／2024-26）至少 3 段 > 0 且 2024–26 > 0
  ④ 成本 1.1% 仍 > 0 ⑤ 平均每天可買 ≤ 5 檔
  通過 → 剛起漲加「短線條件」標記、每天記錄前瞻，不直接當買點；都不通過 → 網站不改，結論寫進 README。
結果（12/02 09:05，平常時期，扣成本後每筆超額／月份 t）：27 組全部不通過、全部為負。
  F0 全部 H1／H2／H3 −0.89／−1.13／−1.11（t −16／−15／−12，勝率 36～38%，每天 10 檔）；四段全負。
  篩選後最好的是 F8（新高＋大盤多頭＋跳空<3%）H3 −0.49（t −1.9，每天 1.4 檔）、F6 H3 −0.64、F2 H3 −0.65；量比、族群、趨勢都沒有改善。
  未扣成本 H1 也是 −0.44：隔天開盤買本身就吃虧。恐慌時期 F0 H3 +1.54（t −0.07，不穩），F3 族群 H3 +2.39（t 0.21）。
  → 平常時期搶 1～3 天沒有用，這些篩選也分不出強弱；網站不改。
報：每組筆數、每天平均檔數、每筆平均／中位數／勝率、月份 t、四段、成本 1.1%；平常與恐慌分開。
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
    mk = p.drop_duplicates("code", keep="last").set_index("code").market
    pv = lambda c: p.pivot(index="date", columns="code", values=c).sort_index()
    C, O, A = pv("close"), pv("open"), pv("amount")
    ADJ = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in ("data/older/adjust.csv", "data/old/adjust.csv", "data/adjust.csv") if os.path.exists(f)], ignore_index=True).drop_duplicates()
    adj = ADJ.copy(); adj["date"] = pd.to_datetime(adj.date)
    adj = adj[adj.code.isin(C.columns) & adj.date.isin(C.index) & (adj.ratio > 0.05) & (adj.ratio < 20)]
    fac = adj.groupby(["date", "code"]).ratio.prod().unstack().reindex(index=C.index, columns=C.columns).fillna(1.0)
    Mx = fac.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0); Ca, Oa = C * Mx, O * Mx
    days = C.index; N = len(days)
    thr = pd.Series(np.where(days >= pd.Timestamp("2015-06-01"), 0.09, 0.06), index=days)
    r1 = Ca.pct_change(fill_method=None); up = r1.ge(thr, axis=0) & r1.notna()
    prior = up.shift(1).rolling(10, min_periods=1).max().fillna(0).astype(bool)
    a20p = A.shift(1).rolling(20, min_periods=20).mean()
    ev = up & ~prior & (a20p >= 3e6)
    volr = A / a20p
    hi250 = Ca.shift(1).rolling(250, min_periods=200).max()
    ma60 = Ca.rolling(60, min_periods=60).mean()
    # 族群
    ind = pd.read_csv("data/industry.csv", dtype={"code": str, "ind": str}).set_index("code").ind
    indc = pd.Series([ind.get(c) for c in C.columns], index=C.columns)
    grpn = {}
    for t in np.nonzero(ev.values.any(axis=1))[0]:
        cs = C.columns[ev.values[t]]; vc = indc[cs].value_counts(); grpn[t] = vc
    # 大盤、恐慌
    e5 = E50.reindex(days)
    a50 = ADJ[ADJ.code.isin(["0050", "50"])].copy(); a50["date"] = pd.to_datetime(a50.date)
    f50 = a50.groupby("date").ratio.prod().reindex(days).fillna(1.0); f50 = f50.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    c5, o5 = (e5.close * f50).values, (e5.open * f50).values
    mkt_ok = (pd.Series(c5, index=days) > pd.Series(c5, index=days).rolling(20).mean()).values
    alive = (C.notna().cumsum() > 0) & (C.notna()[::-1].cumsum()[::-1] > 0); Cf = C.ffill(limit=20).where(alive)
    mm = {n: Cf.rolling(n, min_periods=n).mean() for n in (5, 10, 20, 60)}
    twc = [c for c in C.columns if mk.get(c) == "TWSE"]
    bear = ((mm[5] < mm[10]) & (mm[10] < mm[20]) & Cf.notna() & mm[60].notna())[twc].sum(axis=1)
    panic = (bear.rolling(10, min_periods=1).max() >= 750).values
    Cv, Ov, Ocv, Crv = Ca.values, Oa.values, O.values, C.values
    COST = {1: 0.45, 2: 0.6, 3: 0.6}; rows = []
    for t, j in zip(*np.nonzero(ev.values)):
        if days[t] < pd.Timestamp("2011-01-01") or t + 3 >= N: continue
        ie = t + 1; craw = Crv[t, j]; gapl = 0.095 if days[ie] >= pd.Timestamp("2015-06-01") else 0.065
        if not (Ocv[ie, j] > 0) or (craw > 0 and Ocv[ie, j] / craw - 1 >= gapl - 1e-9): continue
        o = Ov[ie, j]; r = {"date": days[t], "code": C.columns[j], "panic": bool(panic[t])}
        for h in (1, 2, 3):
            cl = Cv[ie + h - 1, j]
            g = (cl / o - 1) * 100 if cl == cl and o > 0 else np.nan
            b = (c5[ie + h - 1] / o5[ie] - 1) * 100
            r[f"g{h}"] = g - b  # 未扣成本的超額
        g_ind = indc.iloc[j]
        F = {"F0": True, "F1": volr.values[t, j] >= 3, "F2": Cv[t, j] >= hi250.values[t, j],
             "F3": g_ind is not None and g_ind == g_ind and grpn[t].get(g_ind, 0) >= 3, "F4": bool(mkt_ok[t]),
             "F5": Cv[t, j] > ma60.values[t, j] and ma60.values[t, j] > ma60.values[t - 20, j] if t >= 20 else False,
             "F7": Ocv[ie, j] / craw - 1 < 0.03}
        F["F6"] = F["F2"] and F["F3"] and F["F4"]; F["F8"] = F["F2"] and F["F4"] and F["F7"]
        r.update({k: bool(v) for k, v in F.items()}); rows.append(r)
    E = pd.DataFrame(rows)
    nd = {False: len(set(days[(days >= "2011-01-01")][~panic[days >= "2011-01-01"]])), True: int(panic[days >= "2011-01-01"].sum())}
    res = {}; passed = []
    for pn in (False, True):
        for f in ["F0", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8"]:
            z = E[(E.panic == pn) & E[f]]
            for h in (1, 2, 3):
                y = z.dropna(subset=[f"g{h}"]); x = y[f"g{h}"] - COST[h]; x11 = y[f"g{h}"] - 1.1
                m = x.groupby(y.date.dt.to_period("M")).mean()
                sg = seg(y.date); s4 = [round(float(x[sg == q].mean()), 2) if (sg == q).any() else None for q in SEG4]
                d = {"筆數": len(y), "每天平均檔數": round(len(y) / nd[pn], 2), "每筆平均": round(float(x.mean()), 2), "中位數": round(float(x.median()), 2),
                     "勝率%": round(float((x > 0).mean() * 100)), "月份t": round(nw_t(m.reset_index(drop=True), 3), 2), "四段": s4, "成本1.1%": round(float(x11.mean()), 2)}
                if not pn:
                    ok = [d["每筆平均"] > 0, d["月份t"] >= 3.0, sum((v or 0) > 0 for v in s4) >= 3 and (s4[3] or 0) > 0, d["成本1.1%"] > 0, d["每天平均檔數"] <= 5]
                    d["通過"] = all(ok)
                    if all(ok): passed.append(f"{f}-H{h}")
                key = f"{'恐慌' if pn else '平常'} {f} H{h}"; res[key] = d; print(key, json.dumps(d, ensure_ascii=False), flush=True)
    res["通過"] = passed; print("通過：", passed)
    json.dump(res, open("research/results/short_hold.json", "w"), ensure_ascii=False, indent=1)
