"""換股日早一兩天差很多：是營收公布時點的效果，還是運氣？（第 79 輪；2026/12/14 20:45 登錄，看結果前寫下，看到結果後不修改）

起因：第 65 輪發現營收期限後第 1 個交易日換股（S1）每月比 0050 多 1.89%，晚 1～4 天（S2～S5）只剩 1.03～1.43%，四段都一致。
  使用者 12/14 同意檢驗：這是「剛公布的營收資訊最有用」，還是運氣或其他日曆效果。結果不改現行規則（現行本來就用 S1）。
資料：vs0050_dloff_dl_extra.pkl（換股日與之後第 1～4 個交易日的快照），2011–2026；規則同第 65 輪（5 檔、排除 TDR、單檔上限 30%、成交修正、成本 0.6%）。
做法：
  分數三種：現行 12 項（價格＋營收）、只用價格 7 項、只用營收 5 項。各跑 S1～S5。
  每個月 Δ ＝ S1 每月超額 − S2～S5 每月超額的平均（同一個月份配對）。
  差異中的差異 DiD ＝ Δ（現行）− Δ（只用價格）。
判斷（事先寫下）：
  ① Δ（現行）的 NW t（落後 3）< 2 → 「S1 比較好可能只是運氣」。
  ② Δ（現行）t ≥ 2，而且 DiD > 0、DiD 的 NW t ≥ 2 → 「主要是營收剛公布的效果」。
  ③ Δ（現行）t ≥ 2，但 DiD 的 t < 2，而且 Δ（只用價格）t ≥ 2 → 「不是營收特有，比較像日曆效果（月初資金、換股擁擠等）」。
  ④ 其他 → 「說不清楚」。
另報：每年 S1 在 S1～S5 中排第幾（純運氣時，S1 是最好的年份比例約 20%；二項檢定 p）、四段 Δ。
結果（12/14 21:05）：判斷 ①（照字面）。
  現行分數：S1 比 S2～S5 平均每月多 0.69（t 1.88，差一點到 2）；四段 +0.38／+0.43／+0.76／+1.49 都是正的；16 年中 S1 最好 6 年（純運氣約 3 年，p 0.08）。
  只用價格：S1 只多 0.25（t 0.42），S3 反而最好（+2.18）；只用營收：S1 反而較差（−0.34）。DiD（現行−價格）+0.44、t 0.66。
  → 方向上像「剛公布的營收和價格一起用時最有用」，但統計上不夠，不能排除運氣；而且 S1 是看過結果後選的（第 58、65 輪），有選擇偏誤。
  實務：照規則準時換股；對未來期望不要算上 S1 比晚幾天多出來的那 0.5～0.7%／月。
"""
import json, os, sys
from math import comb
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.argv = sys.argv[:1]
from review8 import load, run, PRICE, REV
from review7 import summ, SEG4
from vs0050 import COMP, nw_t
import robust_select as RS

if __name__ == "__main__":
    D = load("/tmp/model_v2/vs0050_dloff_dl_extra.pkl"); days = D["days"]
    ds = pd.Series(days); dl = ds[ds.dt.day >= 10].groupby(ds.dt.to_period("M")).first(); ix = np.searchsorted(ds.values, dl.values) + 1
    res = {}; EX = {}
    for lab, fs in (("現行", COMP), ("只用價格", PRICE), ("只用營收", REV)):
        ex = {}
        for k in range(5):
            dd = set(ds.iloc[(ix + k)[(ix + k) < len(ds)]]); T = run(D, feats=fs, dates=dd)
            s = summ(T); res[f"{lab} S{k + 1}"] = s; print(lab, f"S{k + 1}", json.dumps(s, ensure_ascii=False), flush=True)
            ex[f"S{k + 1}"] = (T.r - T.b).groupby(T.index.to_period("M")).mean()
        E = pd.DataFrame(ex).dropna(); EX[lab] = E
    def dd_(E): return E.S1 - E[["S2", "S3", "S4", "S5"]].mean(axis=1)
    out = {}
    for lab, E in EX.items():
        d = dd_(E); sg = RS.seg(d.index.to_timestamp())
        yr = E.groupby(E.index.year).mean(); best = (yr.idxmax(axis=1) == "S1"); n, kk = len(best), int(best.sum())
        p = sum(comb(n, j) * 0.2 ** j * 0.8 ** (n - j) for j in range(kk, n + 1))
        out[lab] = {"Δ 每月": round(float(d.mean()), 2), "Δ t": round(nw_t(d.reset_index(drop=True), 3), 2), "月數": len(d),
                    "四段 Δ": [round(float(d[sg == q].mean()), 2) for q in SEG4], "S1 最好的年份": f"{kk}/{n}", "二項 p": round(p, 4),
                    "S1 每年排名": {int(y): int(r) for y, r in yr.rank(axis=1, ascending=False).S1.items()}}
    a, b = dd_(EX["現行"]), dd_(EX["只用價格"]); idx = a.index.intersection(b.index); did = a[idx] - b[idx]
    out["DiD（現行−只用價格）"] = {"每月": round(float(did.mean()), 2), "t": round(nw_t(did.reset_index(drop=True), 3), 2)}
    tf, td, tp = out["現行"]["Δ t"], out["DiD（現行−只用價格）"]["t"], out["只用價格"]["Δ t"]
    if tf < 2: v = "① S1 比較好可能只是運氣"
    elif out["DiD（現行−只用價格）"]["每月"] > 0 and td >= 2: v = "② 主要是營收剛公布的效果"
    elif td < 2 and tp >= 2: v = "③ 不是營收特有，比較像日曆效果"
    else: v = "④ 說不清楚"
    out["判斷"] = v; res["分析"] = out
    print(json.dumps(out, ensure_ascii=False, indent=1))
    json.dump(res, open(f"{REPO}/research/results/review13.json", "w"), ensure_ascii=False, indent=1, default=str)
