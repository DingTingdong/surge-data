"""第 81 輪（12/16）：月選換股時「新買的股票」改用當天收盤價買，賣出仍是開盤賣
理由：熱門股隔夜漲、白天跌（2020 起成交值前 50 名：隔夜 +0.49%、白天 −0.34%），開盤買等於先吃白天的跌。
做法：複製 review7.sim_cap，只改新買股票的成本價（開盤 → 當天收盤；收盤漲停買不到 → 隔天開盤）；續抱、賣出、0050 基準都不變。
輸出 research/results/combo81_timing.json：兩種的摘要、逐期差、各段、2024–26、2025–26。
"""
import glob, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.argv = sys.argv[:1]
from review8 import load, rescore, COMP, NOTDR, KW
from review7 import summ
import mp_exec as M

def sim_at(D, wcap=0.30, xcost=None, buy="open", **kw):   # xcost（11/27 第 65 輪加）：callable(date, 新買代號, 權重) → 額外成本 %；不設時不變
    """mp_exec.sim 的權重上限版本（只在 W=True 時有作用）：先照原規則換股，再把 > wcap 的持股減到 0.25。"""
    # 直接重寫一份：和 mp_exec.sim 相同，只在算完 w 之後加上限
    O, Cff, bO, POS, CJ, ND, pc, days = D["O"], D["Cff"], D["bO"], D["POS"], D["CJ"], D["ND"], D["prevc"], D["days"]
    n, cap = kw.get("n", 5), kw.get("cap")
    G = {d: g for d, g in D["F"].groupby("date")}; rows, held, val = [], [], {}; trims = 0
    FDS = D["FDS"]; NB = [0]
    for a, b_ in zip(FDS[:-1], FDS[1:]):
        ie, ix = POS[a] + 1, POS[b_] + 1
        if ix >= ND: break
        g = G[a].sort_values("cs", ascending=False); rank = {c: i + 1 for i, c in enumerate(g.code)}
        keep = [c for c in held if rank.get(c, 1e9) <= 20][:n]
        stuck = [c for c in held if c not in keep and not (O[ie, CJ[c]] > 0)]
        new = []
        cand = g.head(20).assign(v=lambda z: z.vol20.fillna(np.inf)).sort_values(["v", "cs"], ascending=[True, False]).code.tolist() + g.code.iloc[20:].tolist()
        for c in cand:
            if len(keep) + len(stuck) + len(new) >= n: break
            if c in keep or c in stuck: continue
            j = CJ[c]
            if not (O[ie, j] > 0): continue
            thr = 0.095 if days[ie] >= pd.Timestamp("2015-06-01") else 0.065
            if pc[ie, j] > 0 and O[ie, j] / pc[ie, j] - 1 >= thr - 1e-9: continue
            if cap and np.isfinite(D["rawO"][ie, j]) and D["rawO"][ie, j] >= cap: continue
            new.append(c)
        sold = [c for c in held if c not in keep and c not in stuck]
        if not rows: w = {c: 1 / len(new) for c in new} if new else {}; to = 1.0
        else:
            tot = sum(val.values()) or 1.0; w0 = {c: v / tot for c, v in val.items()}
            sv = sum(w0.get(c, 0) for c in sold); w = {c: w0[c] for c in keep + stuck if c in w0}
            for c in new: w[c] = sv / len(new)
            to = sv
            if not new and sv > 0: w["_cash"] = sv
        over = [c for c in w if c != "_cash" and wcap is not None and w[c] > wcap]
        if over:
            ex = sum(w[c] - 0.25 for c in over); trims += len(over)
            for c in over: w[c] = 0.25
            oth = [c for c in w if c != "_cash" and c not in over]
            if oth:
                for c in oth: w[c] += ex / len(oth)
            else: w["_cash"] = w.get("_cash", 0) + ex
            to += ex
        rr = {}
        for c in [k for k in w if k != "_cash"]:
            j = CJ[c]; o = O[ie, j] if O[ie, j] > 0 else Cff[ie - 1, j]; exn = O[ix, j] if O[ix, j] > 0 else np.nan
            if buy == "close" and c in new:   # 第 81 輪：新買的改用當天收盤價；收盤漲停買不到 → 隔天開盤
                cr = D["Craw"][ie, j]; thr2 = 0.095 if days[ie] >= pd.Timestamp("2015-06-01") else 0.065
                if np.isfinite(cr) and cr > 0 and not (pc[ie, j] > 0 and cr / pc[ie, j] - 1 >= thr2 - 1e-9): o = cr
                elif ie + 1 < ND and O[ie + 1, j] > 0: o = O[ie + 1, j]; NB[0] += 1
            if not np.isfinite(exn): exn = Cff[ix, j] if np.isfinite(Cff[ix, j]) else Cff[ix - 1, j]
            rr[c] = (exn / o - 1) if (np.isfinite(exn) and o > 0) else 0.0
        R = sum(w[c] * (rr.get(c, 0.0) if c != "_cash" else 0.0) for c in w) * 100 - M.COST * to - (xcost(a, new, w) if xcost else 0.0)
        val = {c: w[c] * (1 + rr.get(c, 0.0)) for c in w if c != "_cash"}
        held = [c for c in w if c != "_cash"]
        rows.append({"date": a, "r": R, "b": (bO[ix] / bO[ie] - 1) * 100, "codes": ",".join(new + keep + stuck)})
    T = pd.DataFrame(rows).set_index("date"); T.index = pd.DatetimeIndex(T.index); return T, {"減碼次數": trims, "收盤漲停改隔天": NB[0]}


def run_at(D, dates, buy):
    rescore(D, feats=COMP, keep=NOTDR); D["F"] = D["F"][D["F"].date.isin(dates)]; D["FDS"] = sorted(D["F"].date.unique())
    T, info = sim_at(D, wcap=0.30, buy=buy, **KW); return T, info

if __name__ == "__main__":
    pk = sorted(glob.glob("/tmp/model_v2/vs0050*combo*extra.pkl"))[0]; print("快照", pk)
    res = {}; TT = {}
    for buy in ("open", "close"):
        D = load(pk); days = D["days"]; ds = pd.Series(days)
        dl = ds[ds.dt.day >= 10].groupby(ds.dt.to_period("M")).first(); ix = np.searchsorted(ds.values, dl.values) + 1
        dd = set(ds.iloc[ix[ix < len(ds)]]); T, info = run_at(D, dd, buy); TT[buy] = T
        s = summ(T); s.update(info); res[buy] = s; print(buy, json.dumps(s, ensure_ascii=False), flush=True); del D
    d = (TT["close"].r - TT["open"].r).dropna()
    yr = d.groupby(d.index.year).mean().round(2)
    res["差（收盤買 − 開盤買）"] = {"每期平均": round(float(d.mean()), 3), "t": round(float(d.mean() / d.std() * np.sqrt(len(d))), 2), "期數": int(len(d)),
        "勝率": round(float((d > 0).mean()), 2), "2011–2019": round(float(d[d.index < "2020"].mean()), 3), "2020–2024": round(float(d[(d.index >= "2020") & (d.index < "2025")].mean()), 3),
        "2025–2026": round(float(d[d.index >= "2025"].mean()), 3), "各年": {int(k): float(v) for k, v in yr.items()}}
    print(json.dumps(res["差（收盤買 − 開盤買）"], ensure_ascii=False))
    json.dump(res, open(f"{REPO}/research/results/combo81_timing.json", "w"), ensure_ascii=False, indent=1)
