"""換股日：營收效應還是運氣？（第 79 輪；2026/12/15 11:20 登錄，看結果前寫下，看到結果後不修改）

起因：第 65 輪發現準時換股（營收期限日的下一個交易日，S1）每月 +1.89，晚 1～4 天 +1.03～+1.43，結論「晚換一致變差」。
  但沒有檢查「提前」換股：如果準時最好只是運氣，提前幾天應該也可能一樣好；如果是營收公布後的效應，提前（還用不到新營收）應該明顯較差。
資料：vs0050.py 以 FD_RULE=deadline FD_DLOFF=-8,-6,-4,-3,-2,-1,1,2,3,4,6,8,10,12 FD_TAG=placebo 重建（換股日前後各天都有快照）。
  營收特性在快照日只用「已公布」的營收（vs0050.py 以 ym 的下個月 10 日當公布日），所以期限日之前的快照用的是舊營收。
做法：現行規則（5 檔、排除 TDR、單檔上限 30%、成本 0.6%，同 review8.run），只在「換股日＋k 個交易日」換股，k＝−8…+12，各自算每月減 0050。
判斷（事先寫下）：
  H1 營收效應：提前（k=−8～−1）的平均明顯低於 S1（差 ≥ 0.5%／月），且 S1 是所有 k 裡最高或前 2 名。
  H0 運氣：提前的平均和準時差不到 0.3%／月，或有 3 個以上 k 高於 S1。
  介於中間＝無法判斷。
另報：每個 k 的 2024–26、最大回落；k 之間每月超額的相關。
結果（12/15 11:40，GitHub research-run #49443335534；結果檔沒推上來，數字取自執行紀錄）：判斷＝營收效應。
  每月減 0050（2024–26｜回落）：k=−8 +0.43（−2.98｜−33）、−6 +0.56、−4 +0.55（回落 −49）、−3 +1.08、−2 +0.56、−1 +1.65（+2.03｜−30）、
  0 準時 +1.90（+0.89｜−22）、+1 +1.43、+2 +1.03、+3 +1.04、+4 +1.31、+6 +0.70、+8 +1.35、+10 +0.91、+12 +1.07。
  提前平均 +0.80、晚 1～4 平均 +1.20、晚 6～12 平均 +1.01；準時第 1 名，沒有任何 k 高於準時。
  k=−1（期限日當天收盤換）+1.65：多數公司在期限日前就公布營收，所以期限日當天已用到大部分新營收，和營收效應一致；k≤−2 明顯較差。
  → 換股日的差異不是運氣：營收公布後換股最好，維持現行換股日；實盤要準時。
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.argv = sys.argv[:1]
from review8 import load, run
from review7 import summ
if __name__ == "__main__":
    pk = "/tmp/model_v2/vs0050_dl_placebo_extra.pkl" if os.path.exists("/tmp/model_v2/vs0050_dl_placebo_extra.pkl") else "/tmp/model_v2/vs0050_placebo_dl_extra.pkl"
    D = load(pk); days = D["days"]; ds = pd.Series(days)
    dl = ds[ds.dt.day >= 10].groupby(ds.dt.to_period("M")).first(); ix = np.searchsorted(ds.values, dl.values) + 1
    res, ex = {}, {}
    for k in (-8, -6, -4, -3, -2, -1, 0, 1, 2, 3, 4, 6, 8, 10, 12):
        jj = ix + k; dd = set(ds.iloc[jj[(jj >= 0) & (jj < len(ds))]])
        T = run(D, dates=dd); s = summ(T); res[f"k={k:+d}"] = s; ex[k] = (T.r - T.b).groupby(T.index.to_period("M")).mean()
        print(f"k={k:+d}", json.dumps(s, ensure_ascii=False), flush=True)
    m = {k: res[f"k={k:+d}"]["2011–2026"] for k in ex}
    pre = np.mean([m[k] for k in m if k < 0]); post = np.mean([m[k] for k in m if 1 <= k <= 4]); far = np.mean([m[k] for k in m if k >= 6])
    rank = sorted(m, key=lambda k: -m[k]).index(0) + 1; above = sum(m[k] > m[0] for k in m if k != 0)
    h1 = (m[0] - pre >= 0.5) and rank <= 2; h0 = (abs(m[0] - pre) < 0.3) or above >= 3
    res["摘要"] = {"準時": m[0], "提前平均": round(pre, 2), "晚1～4平均": round(post, 2), "晚6～12平均": round(far, 2), "準時名次": rank, "高於準時的k數": above,
                 "判斷": "營收效應" if h1 and not h0 else "運氣" if h0 and not h1 else "無法判斷"}
    E = pd.DataFrame(ex).dropna(); res["相鄰k每月超額相關"] = {f"{a}/{b}": round(float(E[a].corr(E[b])), 2) for a, b in zip(list(E.columns)[:-1], list(E.columns)[1:])}
    print(json.dumps(res["摘要"], ensure_ascii=False))
    json.dump(res, open(f"{REPO}/research/results/placebo79.json", "w"), ensure_ascii=False, indent=1, default=str)
