"""開高走低盤：收漲停 vs 開高翻黑，差在哪？能不能開盤前鎖定（第 76 輪；2026/12/03 01:20 登錄，看結果前寫下，看到結果後不修改）

起因：使用者 12/03 問，12/02 這種開高走低盤（0050 開 +2.1%、收 −0.6%），有些股票能鎖漲停或打開再鎖回，
  有些開高後多空交戰、最後下跌甚至翻黑；型態、量價差在哪、為什麼，能不能事先鎖定會鎖漲停的股票。

資料：2011–2026 日線（上市＋上櫃普通股，排除 0 開頭、91xx TDR），除權息還原（older／old／根目錄 adjust 合併）。
  日線看不出「打開又鎖回」，只能分「收在漲停」和「碰到漲停但收盤沒鎖」；data/intraday 只有 11/24 起的「第一次碰到」時間，只用來描述 12/02。
股票範圍：前 20 日平均成交值 ≥ 1,000 萬（＝雷達分析範圍的流動性）。
開高走低日：0050 開盤比前一天收盤 ≥ +0.5%，且收盤比開盤 ≤ −1.0%。
樣本：這些日子裡開盤比前收漲 ≥ 3% 的股票（開高股）；排除開盤就漲停（≥ 9.5%／2015/6 前 6.5%，買不到）。
結果分組（當天收盤）：
  L 收漲停（收盤漲 ≥ 9.5%／6.5%，且收盤＝最高）
  O 碰過漲停但沒鎖住（最高漲 ≥ 9.5%／6.5%，收盤 < 最高）
  K 開高、收紅但沒碰漲停
  F 翻黑（收盤 < 前一天收盤）
開盤前（或開盤當下）就知道的特性：
  前一天漲幅、前一天是否收漲停、前 5／20／60 日漲幅、距 250 日最高、前一天量比（成交值 ÷ 前 20 日均）、20 日波動、
  前 20 日平均成交值（大小）、股價、前一天收盤在當天高低區間的位置、開盤跳空幅度、同產業今天開高 ≥ 3% 的家數（不含自己）、
  上市前一天當沖比重（2014 起）。
當天才知道（只描述原因，不能事先用）：當天成交值 ÷ 前 20 日均。

第一部分（描述）：四組各特性中位數；各特性五等分的收漲停比例與翻黑比例。平常日（非開高走低）同樣做一次對照。
第二部分（預測，事先登錄）：用開盤前特性（上面全部，當沖比重除外，因為上櫃沒有）做邏輯迴歸（每天百分位化），
  2011–2019 訓練、2020–2026 驗證，樣本＝所有開高股（全部日子，資料較多），驗證期另報只看開高走低日。
  報 AUC、預測前 10% 的收漲停比例 vs 全體比例（倍數）、翻黑比例。
第三部分（交易，事先登錄的判斷）：驗證期，開高走低日（主要）與全部日子，買預測前 10%（每天最多 5 檔、等權），開盤買：
  T1 當天收盤賣（成本 0.45%）；T2 隔天收盤賣（成本 0.6%）；減 0050 同期（開盤 → 收盤）。
  通過＝每筆平均 > 0、月份 NW t（落後 3）≥ 2.5、2020–23 與 2024–26 都 > 0、成本 1.1% 仍 > 0。（2 規則 × 2 樣本 = 4 組）
  通過 → 網站加「開盤鎖漲停機率」觀察欄並前瞻記錄，不直接當買點；不通過 → 只寫結論。
結果（12/03 01:40）：
  開高走低日 61 天、開高股 4,484：收漲停 8.3%、碰漲停沒鎖 8.3%、收紅 53.6%、翻黑 29.7%（其他日子 21.0／10.3／54.7／14.1）。
  最能分的是開盤跳空（五等分 收漲停 4.1→18.3%、翻黑 35.8→20.4%）和當天量比（當天才知道，3.1→16.8%）；同產業開高家數最多的一組收漲停最低（5.8%）；
  前 5 日漲幅、20 日波動越高，收漲停和翻黑都變多（波動最高組翻黑 46.8%）。
  預測：驗證期 AUC 0.68；開高走低日前 10% 收漲停 20.4%（全體 8.7%）、翻黑 21.6%（29.7%）。
  交易：4 組都不通過（開高走低日 開盤買當天收 −1.78、t −2.84；全部日子 −2.03、t −12.8；隔天收 −1.77／−1.39）。
  12/02：開高股 230，收漲停 8、碰沒鎖 15、收紅 30、翻黑 177；收漲停的 8 檔中 7 檔前一天已漲停、多為非半導體題材；翻黑以半導體 64、電子零組件 50 為主，前 60 日 −22%、距一年高點 −46%。
"""
import glob, json, os, sys
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.path.insert(0, REPO); sys.argv = sys.argv[:1]
from mp_exec import E50
from vs0050 import nw_t

if __name__ == "__main__":
    os.chdir(REPO)
    fs = sorted(glob.glob("data/older/history/*.csv.gz") + glob.glob("data/old/history/*.csv.gz") + glob.glob("data/history/*.csv.gz"))
    p = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "open", "high", "low", "close", "volume", "amount", "market"]) for f in fs] +
                  [pd.read_csv("data/prices.csv", dtype={"code": str}, usecols=["date", "code", "open", "high", "low", "close", "volume", "amount", "market"])], ignore_index=True)
    p = p[~p.code.str.startswith("0") & ~p.code.str.match(r"^91\d\d$")].drop_duplicates(["date", "code"], keep="last"); p["date"] = pd.to_datetime(p.date)
    tw = set(p.loc[p.market == "TWSE", "date"]); p = p[(p.market == "TWSE") | p.date.isin(tw)]
    mk = p.drop_duplicates("code", keep="last").set_index("code").market
    pv = lambda c: p.pivot(index="date", columns="code", values=c).sort_index()
    C, O, H, L, A, V = pv("close"), pv("open"), pv("high"), pv("low"), pv("amount"), pv("volume")
    ADJ = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in ("data/older/adjust.csv", "data/old/adjust.csv", "data/adjust.csv") if os.path.exists(f)], ignore_index=True).drop_duplicates()
    adj = ADJ.copy(); adj["date"] = pd.to_datetime(adj.date)
    adj = adj[adj.code.isin(C.columns) & adj.date.isin(C.index) & (adj.ratio > 0.05) & (adj.ratio < 20)]
    fac = adj.groupby(["date", "code"]).ratio.prod().unstack().reindex(index=C.index, columns=C.columns).fillna(1.0)
    Mx = fac.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    Ca, Oa, Ha, La = C * Mx, O * Mx, H * Mx, L * Mx
    days = C.index; N = len(days)
    lim = pd.Series(np.where(days >= pd.Timestamp("2015-06-01"), 0.095, 0.065), index=days)
    pc = Ca.shift(1)
    gap = Oa / pc - 1; ret = Ca / pc - 1; hret = Ha / pc - 1
    a20 = A.shift(1).rolling(20, min_periods=20).mean()
    feats = {
        "前一天漲幅": ret.shift(1),
        "前一天收漲停": (ret.shift(1).ge(lim, axis=0) & (Ca.shift(1) >= Ha.shift(1) - 1e-9)).astype(float),
        "前5日漲幅": Ca.shift(1) / Ca.shift(6) - 1,
        "前20日漲幅": Ca.shift(1) / Ca.shift(21) - 1,
        "前60日漲幅": Ca.shift(1) / Ca.shift(61) - 1,
        "距250日最高": Ca.shift(1) / Ca.shift(1).rolling(250, min_periods=200).max() - 1,
        "前一天量比": A.shift(1) / A.shift(2).rolling(20, min_periods=20).mean(),
        "20日波動": ret.shift(1).rolling(20, min_periods=15).std(),
        "前20日均額": np.log(a20),
        "股價": np.log(C.shift(1)),
        "前一天收盤位置": ((Ca - La) / (Ha - La)).shift(1),
        "開盤跳空": gap,
    }
    ind = pd.read_csv("data/industry.csv", dtype={"code": str, "ind": str}).set_index("code").ind
    indc = pd.Series([ind.get(c) for c in C.columns], index=C.columns)
    # 當沖比重（上市，2014 起）
    dtf = sorted(glob.glob("data/daytrade/*.csv.gz"))
    DT = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "dt_shares"]) for f in dtf]); DT["date"] = pd.to_datetime(DT.date)
    DT = DT.drop_duplicates(["date", "code"]).pivot(index="date", columns="code", values="dt_shares").reindex(index=days, columns=C.columns)
    dtr = (DT / V).shift(1)
    e5 = E50.reindex(days); g50 = (e5.open / e5.close.shift(1) - 1).values; oc50 = (e5.close / e5.open - 1).values
    fade_day = (g50 >= 0.005) & (oc50 <= -0.010)
    # 樣本
    elig = (a20 >= 1e7) & gap.ge(0.03) & gap.lt(lim, axis=0) & Ca.notna() & pc.notna()
    elig.loc[:pd.Timestamp("2010-12-31")] = False
    ti, ji = np.nonzero(elig.values)
    df = pd.DataFrame({"t": ti, "j": ji})
    df["date"] = days[ti]; df["code"] = C.columns[ji].values
    for k, X in feats.items(): df[k] = X.values[ti, ji]
    df["上市前一天當沖比重"] = np.where(mk.reindex(C.columns).values[ji] == "TWSE", dtr.values[ti, ji], np.nan)
    df["當天量比(當天才知道)"] = (A / a20).values[ti, ji]
    gi = pd.Series(indc.values[ji]); key = pd.Series(ti).astype(str) + "|" + gi.astype(str)
    cnt = key.map(key.value_counts()); df["同產業開高家數"] = np.where(gi.notna(), cnt - 1, 0)
    r, hr, cl, hi = ret.values[ti, ji], hret.values[ti, ji], Ca.values[ti, ji], Ha.values[ti, ji]
    lm = lim.values[ti]
    df["grp"] = np.select([(r >= lm) & (cl >= hi - 1e-9), hr >= lm, r >= 0], ["L 收漲停", "O 碰漲停沒鎖", "K 收紅沒碰漲停"], "F 翻黑")
    df["fade_day"] = fade_day[ti]
    # 交易報酬（開盤 → 當天收盤／隔天收盤，減 0050 同期）
    o = Oa.values[ti, ji]
    df["x1"] = (cl / o - 1) * 100 - oc50[ti] * 100
    t2 = np.minimum(ti + 1, N - 1); c2 = Ca.values[t2, ji]
    df["x2"] = np.where(ti + 1 < N, (c2 / o - 1) * 100 - (e5.close.values[t2] / e5.open.values[ti] - 1) * 100, np.nan)
    G = ["L 收漲停", "O 碰漲停沒鎖", "K 收紅沒碰漲停", "F 翻黑"]
    FN = list(feats) + ["同產業開高家數", "上市前一天當沖比重", "當天量比(當天才知道)"]
    out = {"12/02": {"0050開盤": round(float(g50[-1] * 100), 2), "0050開到收": round(float(oc50[-1] * 100), 2)}}
    # 第一部分
    for lab, z in (("開高走低日", df[df.fade_day]), ("其他日子", df[~df.fade_day])):
        d = {"天數": int(z.date.nunique()), "開高股": len(z), "分組%": (z.grp.value_counts(normalize=True) * 100).round(1).reindex(G).to_dict()}
        d["中位數"] = z.groupby("grp")[FN].median().reindex(G).round(3).T.to_dict()
        q = {}
        for f in FN:
            y = z.dropna(subset=[f])
            if len(y) < 500: continue
            b = pd.qcut(y[f].rank(method="first"), 5, labels=False)
            q[f] = {"收漲停%": (y.grp.eq("L 收漲停").groupby(b).mean() * 100).round(1).tolist(), "翻黑%": (y.grp.eq("F 翻黑").groupby(b).mean() * 100).round(1).tolist()}
        d["五等分(低→高)"] = q; out[lab] = d
        print("==", lab, json.dumps({k: d[k] for k in ("天數", "開高股", "分組%")}, ensure_ascii=False))
        print(pd.DataFrame(d["中位數"]).T.to_string())
        for f, v in q.items(): print(f"  {f}: 收漲停 {v['收漲停%']} ｜翻黑 {v['翻黑%']}")
    # 第二部分
    PF = list(feats) + ["同產業開高家數"]
    X = df[PF].copy()
    X = X.groupby(df.date).rank(pct=True).fillna(0.5)
    yL = df.grp.eq("L 收漲停").astype(int)
    tr = df.date < pd.Timestamp("2020-01-01"); te = ~tr
    m = LogisticRegression(max_iter=1000).fit(X[tr], yL[tr]); df["p"] = m.predict_proba(X)[:, 1]
    coef = dict(zip(PF, np.round(m.coef_[0], 2)))
    pred = {"係數(百分位化)": coef}
    for lab, s in (("驗證期全部", te), ("驗證期開高走低日", te & df.fade_day)):
        z = df[s]; top = z.p >= z.p.quantile(0.9)
        pred[lab] = {"AUC": round(float(roc_auc_score(z.grp.eq("L 收漲停"), z.p)), 3), "全體收漲停%": round(float(z.grp.eq("L 收漲停").mean() * 100), 1),
                     "前10%收漲停%": round(float(z[top].grp.eq("L 收漲停").mean() * 100), 1), "全體翻黑%": round(float(z.grp.eq("F 翻黑").mean() * 100), 1),
                     "前10%翻黑%": round(float(z[top].grp.eq("F 翻黑").mean() * 100), 1)}
    out["預測"] = pred; print(json.dumps(pred, ensure_ascii=False, indent=1))
    # 第三部分
    trade = {}
    for lab, s in (("開高走低日", te & df.fade_day), ("全部日子", te)):
        z = df[s].copy(); z["rk"] = z.groupby("date").p.rank(ascending=False, pct=True); z["n"] = z.groupby("date").p.rank(ascending=False, method="first")
        z = z[(z.rk <= 0.10) & (z.n <= 5)]
        for col, cost in (("x1", 0.45), ("x2", 0.6)):
            y = z.dropna(subset=[col]); x = y[col] - cost; x11 = y[col] - 1.1
            mo = x.groupby(y.date.dt.to_period("M")).mean()
            s2 = [round(float(x[(y.date >= a) & (y.date < b)].mean()), 2) for a, b in (("2020-01-01", "2024-01-01"), ("2024-01-01", "2027-01-01"))]
            d = {"筆數": len(y), "天數": int(y.date.nunique()), "每筆平均": round(float(x.mean()), 2), "中位數": round(float(x.median()), 2),
                 "勝率%": round(float((x > 0).mean() * 100)), "月份t": round(nw_t(mo.reset_index(drop=True), 3), 2), "2020-23/2024-26": s2, "成本1.1%": round(float(x11.mean()), 2)}
            d["通過"] = bool(d["每筆平均"] > 0 and d["月份t"] >= 2.5 and min(s2) > 0 and d["成本1.1%"] > 0)
            trade[f"{lab} {'T1當天收' if col == 'x1' else 'T2隔天收'}"] = d
    out["交易"] = trade; print(json.dumps(trade, ensure_ascii=False, indent=1))
    # 12/02 描述
    z = df[df.date == days[-1]]
    out["12/02分組"] = z.grp.value_counts().reindex(G).fillna(0).astype(int).to_dict()
    out["12/02中位數"] = z.groupby("grp")[FN].median().reindex(G).round(3).T.to_dict()
    print("12/02", out["12/02分組"]); print(pd.DataFrame(out["12/02中位數"]).T.to_string())
    z[["code", "grp", "開盤跳空", "前一天漲幅", "前20日漲幅", "距250日最高", "同產業開高家數", "當天量比(當天才知道)", "p"]].to_csv("/tmp/lock_1202.csv", index=False)
    json.dump(out, open("research/results/lock_vs_fade.json", "w"), ensure_ascii=False, indent=1, default=str)
