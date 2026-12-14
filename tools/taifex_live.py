"""12/08：期交所即時行情（mis.taifex.com.tw）抓微台近月今天日盤的開盤價，給隔夜微台「暫估」用。
期交所下午公布正式每日行情後，tools/overnight.py 會用正式資料覆蓋。
用法：python tools/taifex_live.py probe → 把回應摘要存到 data/taifex_live_probe.json（第一次確認格式用）"""
import json, sys, datetime as dt
import requests

URL = "https://mis.taifex.com.tw/futures/api/getQuoteList"
H = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json", "Origin": "https://mis.taifex.com.tw",
     "Referer": "https://mis.taifex.com.tw/futures/RegularSession/EquityIndices/FuturesDomestic/"}


def quotes(cid="TMF", session="0"):
    body = {"MarketType": session, "SymbolType": "F", "KindID": "1", "CID": cid, "ExpireMonth": "", "RowSize": "全部",
            "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    r = requests.post(URL, data=json.dumps(body), headers=H, timeout=20)
    r.raise_for_status()
    return r.json().get("RtData", {}).get("QuoteList", []) or []


def num(x):
    try:
        v = float(str(x).replace(",", ""))
        return v if v > 0 else None
    except Exception:
        return None


def day_open(cid="TMF", month=None):
    """指定月份（如 "202612"）契約今天日盤開盤價；沒指定就用成交量最大的月份。抓不到回傳 None。"""
    try:
        q = [x for x in quotes(cid) if num(x.get("COpenPrice")) and str(x.get("SymbolID", "")).endswith("-F") and "/" not in str(x.get("DispCName", ""))]
        if month:
            sym = f"{cid}{'ABCDEFGHIJKL'[int(month[4:]) - 1]}{int(month[3])}-F"   # 例：202612 → TMFL6-F
            q = [x for x in q if x.get("SymbolID") == sym]
        if not q: return None
        q.sort(key=lambda x: -(num(x.get("CTotalVolume")) or 0))
        x = q[0]
        return {"open": num(x["COpenPrice"]), "last": num(x.get("CLastPrice")), "name": x.get("DispCName"), "sym": x.get("SymbolID"),
                "date": x.get("CDate"), "time": x.get("CTime"), "ref": num(x.get("CRefPrice"))}
    except Exception as e:
        print("taifex live failed", type(e).__name__)
        return None


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "probe":
    out = {"t": (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")}
    try:
        q = quotes()
        out["n"] = len(q); out["keys"] = sorted(q[0].keys()) if q else []
        out["rows"] = [{k: x.get(k) for k in ("SymbolID", "DispCName", "CDate", "CTime", "COpenPrice", "CLastPrice", "CTotalVolume", "CRefPrice")} for x in q[:8]]
    except Exception as e:
        out["err"] = f"{type(e).__name__}: {str(e)[:200]}"
    out["pick"] = day_open()
    json.dump(out, open("data/taifex_live_probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False)[:1500])
