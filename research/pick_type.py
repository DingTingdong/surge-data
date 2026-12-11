"""月選選到「金融股」或「股價其實在跌」的股票，之後表現如何（第 78 輪；2026/12/12 00:45 登錄，看結果前寫下，看到結果後不修改）

起因：12/11 正式月選選進群益期（金融保險、近 20 日 −0.5%、近 60 日 −6%），靠營收暴增和「大盤跌更多」排進前 20，
  再因 20 日波動最低排第 1。使用者 12/12 要求回測：這種股票歷史上常不常被選到、結果好不好。這輪只描述，不改規則、不改這期名單。

資料與規則：vs0050_dl_extra.pkl（第 58 輪換股日），2011–2026 共 190 期；現行規則＝排除 TDR（重算百分位）、不跳過高價股、
  單檔權重上限 30%、L+W+X+B 成交修正、5 檔、成本 0.6%（同第 64 輪 B＋A1＋E）。
單位：每一期每一檔持股（新買＋續抱）一筆；報酬＝該期進場開盤 → 下期換股開盤（同 sim_cap 的 rr），減同期 0050，不扣成本。
分組（都用換股日當天已知的資料）：
  G1 產業：金融保險（data/industry.csv 現行分類，有前視偏差但影響小）vs 其他
  G2 本身近 20 日報酬 ≤ 0 vs > 0（r20）
  G3 本身近 60 日報酬 ≤ 0 vs > 0（r60）
  G4 群益期型：近 20 日 ≤ 0 且 近 60 日 ≤ 0
  期層級 G5：換股日 0050 近 20 日 ≤ 0（大盤弱）vs > 0，整個月選組合每期減 0050
報：筆數（期數）、占全部持股比例、每筆平均超額、中位數、勝率、兩組差異的 t（Welch）、四段（2011-15／2016-19／2020-23／2024-26）。
判斷（事先寫下）：某組「每筆平均超額比另一組低 ≥ 2 個百分點、Welch t ≤ −2、四段至少 3 段方向相同」→ 記為「值得事先登錄做規則測試」的警訊；
  否則記為「沒有證據顯示這類股票比較差」。不論結果，這期名單照買。
結果（12/12 01:05）：重現現行規則 +1.89（t 3.84），持股 950 筆。四組都沒有警訊。
  G1 金融保險 40 筆（4.2%、30 期，多為券商期貨商：康和證 6、宏遠證 5、致和證 5、統一證 4、群益證 3、群益期 3）：每筆 +6.89（中位數 +3.96、勝率 60%）vs 其他 +2.20，t 1.88，反而較好。
  G2 近 20 日 ≤ 0：28 筆 +1.48 vs +2.43（t −0.56）；G3 近 60 日 ≤ 0：42 筆 +1.51 vs +2.44（t −0.81）；G4 兩者都 ≤ 0：9 筆 +2.63 vs +2.40。
  G5 大盤弱的換股日：71 期每期 +2.10 vs 119 期 +1.76（t 0.29），2024–26 大盤弱時 −2.49（期數少）。
  → 沒有證據顯示這類股票比較差；樣本小（金融 40 筆、群益期型 9 筆），也不能說比較好。不改規則。
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.argv = sys.argv[:1]
import review7 as R
from mp_exec import prep
from price_cap import addraw
import robust_select as RS

def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2: return None
    return round(float((a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))), 2)

if __name__ == "__main__":
    D = prep(R.PK, "2011-01-01", "2027-01-01"); D["cols"] = list(pd.read_pickle(R.PK)["cols"]); D = addraw(D, R.PK); D["F0"] = D["F"].copy()
    R.rescore(D, keep=lambda F: ~F.code.str.match(r"^91\d\d$"))
    T, _ = R.sim_cap(D, wcap=0.30, L=True, W=True, Xs=True, B=True, n=5, cap=None)
    s = R.summ(T); print("重現現行規則：", json.dumps(s, ensure_ascii=False))
    O, Cff, bO, POS, CJ, ND = D["O"], D["Cff"], D["bO"], D["POS"], D["CJ"], D["ND"]
    F = D["F"].set_index(["date", "code"])
    ind = pd.read_csv(os.path.join(REPO, "data/industry.csv"), dtype={"code": str}).set_index("code").ind_name
    FDS = D["FDS"]; nxt = dict(zip(FDS[:-1], FDS[1:])); rows = []
    for a in T.index:
        ie, ix = POS[a] + 1, POS[nxt[a]] + 1
        b = (bO[ix] / bO[ie] - 1) * 100
        for c in [x for x in T.codes[a].split(",") if x]:
            j = CJ[c]; o = O[ie, j] if O[ie, j] > 0 else Cff[ie - 1, j]; exn = O[ix, j] if O[ix, j] > 0 else np.nan
            if not np.isfinite(exn): exn = Cff[ix, j] if np.isfinite(Cff[ix, j]) else Cff[ix - 1, j]
            r = (exn / o - 1) * 100 if (np.isfinite(exn) and o > 0) else 0.0
            f = F.loc[(a, c)] if (a, c) in F.index else None
            rows.append({"date": a, "code": c, "x": r - b, "fin": ind.get(c) == "金融保險",
                         "r20": float(f["r20"]) if f is not None else np.nan, "r60": float(f["r60"]) if f is not None else np.nan})
    P = pd.DataFrame(rows); P["seg"] = RS.seg(pd.DatetimeIndex(P.date))
    def grp(m, lab_a, lab_b):
        A, B = P[m], P[~m & m.notna()]
        d = {}
        for lab, Z in ((lab_a, A), (lab_b, B)):
            d[lab] = {"筆數": len(Z), "占比%": round(len(Z) / len(P) * 100, 1), "期數": int(Z.date.nunique()), "每筆平均": round(float(Z.x.mean()), 2),
                      "中位數": round(float(Z.x.median()), 2), "勝率%": round(float((Z.x > 0).mean() * 100)),
                      "四段": [round(float(Z.x[Z.seg == q].mean()), 2) if (Z.seg == q).any() else None for q in R.SEG4]}
        d["差（前−後）"] = round(d[lab_a]["每筆平均"] - d[lab_b]["每筆平均"], 2); d["Welch t"] = welch(A.x, B.x)
        sa, sb = d[lab_a]["四段"], d[lab_b]["四段"]; same = sum(1 for p, q in zip(sa, sb) if p is not None and q is not None and np.sign(p - q) == np.sign(d["差（前−後）"]))
        d["警訊"] = bool(d["差（前−後）"] <= -2 and (d["Welch t"] or 0) <= -2 and same >= 3)
        return d
    res = {"現行規則": s, "持股筆數": len(P)}
    res["G1 金融保險"] = grp(P.fin, "金融保險", "其他")
    res["G2 近20日≤0"] = grp(P.r20 <= 0, "近20日≤0", "近20日>0")
    res["G3 近60日≤0"] = grp(P.r60 <= 0, "近60日≤0", "近60日>0")
    res["G4 群益期型"] = grp((P.r20 <= 0) & (P.r60 <= 0), "20日與60日都≤0", "其他")
    # 期層級
    e = (D["bO"])  # 0050 開盤序列
    weak = {}
    for a in T.index:
        i = POS[a]; weak[a] = (e[i] / e[i - 20] - 1) <= 0 if i >= 20 else np.nan
    T2 = T.assign(x=T.r - T.b, weak=pd.Series(weak)); T2["seg"] = RS.seg(T2.index)
    g5 = {}
    for lab, Z in (("大盤弱（0050 近20日≤0）", T2[T2.weak == True]), ("大盤不弱", T2[T2.weak == False])):
        g5[lab] = {"期數": len(Z), "每期平均": round(float(Z.x.mean()), 2), "中位數": round(float(Z.x.median()), 2), "贏0050%": round(float((Z.x > 0).mean() * 100)),
                   "四段": [round(float(Z.x[Z.seg == q].mean()), 2) if (Z.seg == q).any() else None for q in R.SEG4]}
    g5["Welch t"] = welch(T2.x[T2.weak == True], T2.x[T2.weak == False]); res["G5 期層級"] = g5
    fin_list = P[P.fin].assign(d=lambda z: z.date.dt.strftime("%Y-%m"))[["d", "code", "x"]].round(1).values.tolist()
    res["金融股持股明細"] = fin_list
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    json.dump(res, open(os.path.join(HERE, "results/pick_type.json"), "w"), ensure_ascii=False, indent=1, default=str)
