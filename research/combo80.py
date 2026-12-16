"""第 80 輪（12/16）：輸出月選現行規則每期報酬，給「月選＋隔夜」合併風險用
重建：vs0050.py 以 FD_RULE=deadline FD_TAG=combo（準時換股日快照）；規則同 review8.run（5 檔、排除 TDR、單檔上限 30%、成本 0.6%）
輸出：research/results/combo80_monthly.csv（換股日、策略 r%、0050 b%、持股）
"""
import glob, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.argv = sys.argv[:1]
from review8 import load, run
from review7 import summ
if __name__ == "__main__":
    pk = sorted(glob.glob("/tmp/model_v2/vs0050*combo*extra.pkl"))[0]; print("快照", pk)
    D = load(pk); days = D["days"]; ds = pd.Series(days)
    dl = ds[ds.dt.day >= 10].groupby(ds.dt.to_period("M")).first(); ix = np.searchsorted(ds.values, dl.values) + 1
    dd = set(ds.iloc[ix[ix < len(ds)]]); T = run(D, dates=dd)
    print(json.dumps(summ(T), ensure_ascii=False))
    out = T[["r", "b"] + (["codes"] if "codes" in T else [])].copy(); out.index.name = "date"
    out.to_csv(f"{REPO}/research/results/combo80_monthly.csv"); print(out.tail(5))
