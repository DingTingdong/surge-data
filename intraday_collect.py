"""盤中背景收集（不發任何提醒）：每 3 分鐘掃一次全部上市櫃四碼股票（證交所即時報價），
記下每檔「第一次」漲到 +5%、+7%、漲停的時間、價格、累計量，以及開盤價。收盤後存 data/intraday/YYYY-MM-DD.csv。
11/23 加：每 15 分鐘把全部股票最新價寫到 docs/live.json 推上去，網站盤中顯示（收盤後由每日更新換成正式資料）。
之後用來研究：盤中提早買，會不會比隔天開盤買好。
由 .github/workflows/intraday.yml 每個交易日早上啟動，13:35 左右自己結束；非交易日（報價日期不是今天）直接結束。
"""
import csv, json, os, subprocess, sys, time, datetime as dt, requests

TZ = dt.timezone(dt.timedelta(hours=8))
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://mis.twse.com.tw/stock/index.jsp"}
LEVELS = [("5", 0.05), ("7", 0.07)]
COLS = ["date", "code", "name", "market", "prev", "open", "level", "time", "price", "vol"]  # time＝掃描到的時間（誤差 3 分鐘內），price＝那時最新成交價

def now(): return dt.datetime.now(TZ)
def num(x):
    try: return float(x)
    except (TypeError, ValueError): return None

def codes():
    out = []
    with open("data/industry.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f): out.append(("tse" if r["market"] == "TWSE" else "otc") + f"_{r['code']}.tw")
    return out

def fetch(s, ex):
    for k in range(3):
        try:
            u = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch={'|'.join(ex)}&json=1&delay=0&_={int(time.time() * 1000)}"
            return s.get(u, headers=H, timeout=20).json().get("msgArray", [])
        except Exception: time.sleep(3 * (k + 1))
    return []

def save(day, rows):
    os.makedirs("data/intraday", exist_ok=True)
    with open(f"data/intraday/{day}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(COLS); w.writerows(sorted(rows.values(), key=lambda r: (r[7], r[1])))

PUB = {"ovn": False}
def publish(day, latest):
    """盤中把最新報價寫到 docs/live.json 並推上去（網站每幾分鐘讀一次）。
    12/16：當天 09:05 之後一次同步卡住（rebase 中斷、HEAD 脫離、檔案留下衝突標記），整天沒再推、中午提醒也讀不到 overnight.json。
    改成：推不上去就放棄這次 rebase、重設到遠端最新、重寫 live.json 再推；overnight.json 只在第一次推（暫估），之後交給下午流程。"""
    os.makedirs("docs", exist_ok=True)
    def write():
        with open("docs/live.json", "w", encoding="utf-8") as f:
            json.dump({"d": day, "t": now().strftime("%H:%M"), "q": latest}, f, ensure_ascii=False, separators=(",", ":"))
    sh = lambda *a: subprocess.run(list(a), capture_output=True, text=True)
    def stage():
        write(); sh("git", "add", "docs/live.json")
        if os.path.exists("docs/tonight.json"): sh("git", "add", "docs/tonight.json")   # 12/16 今晚恐慌程度
        if not PUB["ovn"] and os.path.exists("docs/overnight.json"): sh("git", "add", "docs/overnight.json")   # 12/08 隔夜微台暫估（只推第一次）
        if sh("git", "diff", "--cached", "--quiet").returncode == 0: return False
        sh("git", "commit", "-q", "-m", f"live {day} {now().strftime('%H:%M')}"); return True
    if not stage(): return
    for k in range(4):
        p = sh("git", "pull", "--rebase", "-X", "theirs", "--autostash", "-q", "origin", "main")
        if p.returncode == 0:
            q = sh("git", "push", "-q", "origin", "HEAD:main")
            if q.returncode == 0: PUB["ovn"] = True; return
            print("publish push failed", q.stderr.strip()[:200], flush=True)
        else:
            print("publish pull failed", (p.stderr or p.stdout).strip()[:200], flush=True)
        sh("git", "rebase", "--abort"); sh("git", "fetch", "-q", "origin", "main")
        keep = open("docs/tonight.json", encoding="utf-8").read() if os.path.exists("docs/tonight.json") else None
        sh("git", "checkout", "-q", "-B", "main", "origin/main"); sh("git", "reset", "-q", "--hard", "origin/main")
        if keep is not None and keep.find('"d":"%s"' % day) >= 0: open("docs/tonight.json", "w", encoding="utf-8").write(keep)
        PUB["ovn"] = True
        stage(); time.sleep(10)

def ovn_json():
    """讀 docs/overnight.json；本機檔案壞掉（例如同步衝突）就改讀遠端版本。"""
    try: return json.load(open("docs/overnight.json", encoding="utf-8"))
    except Exception:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], capture_output=True)
        r = subprocess.run(["git", "show", "origin/main:docs/overnight.json"], capture_output=True, text=True)
        return json.loads(r.stdout)

def ovn_remind(nt, day, stage):
    """12/07 隔夜微台提醒搭在盤中流程（GitHub 新排程沒跑、週一早上原本沒有通知）。
    12/08 使用者：只在快收盤時提醒一次 → 只用 noon：進場日 13:10～13:35 提醒 13:40 前買；結算日同一時間提醒不要買。"""
    try:
        J = ovn_json()
        if day < J["start"]: return
        c0 = next((c for c in J["cal"] if c["d"] == day), None)
        if not c0 or not nt: return
        site = "\nhttps://dingtingdong.github.io/surge-data/"
        if stage == "am":
            if f"ovn-am-{day}" in nt._sent("data/notify_log.csv"): return
            if c0["a"] == "進場":
                nt.send(f"ovn-am-{day}", f"【隔夜微台】今天（{c0['w']}）要做：收盤前（13:40 前）買 1 口微台 {c0['c']}（市價），買到後掛預約單（賣出、平倉、市價、IOC），{c0['x'][5:].replace('-', '/')} 開盤賣。" + site, log="data/notify_log_live.csv")
            elif "結算日" in c0.get("why", ""):
                nt.send(f"ovn-am-{day}", f"【隔夜微台】⚠ 今天（{c0['w']}）是結算日：不要買。" + site, log="data/notify_log_live.csv")
        elif stage == "noon" and "結算日" in c0.get("why", ""):
            nt.send(f"ovn-noon-{day}", f"【隔夜微台】⚠ 今天是結算日：不要買。" + site, log="data/notify_log_live.csv")
        elif stage == "noon" and c0["a"] == "進場":
            nt.send(f"ovn-noon-{day}", f"【隔夜微台】今天收盤前買 1 口微台 {c0['c']}（市價；13:30 之後、13:40 前下單最好），買到後掛預約單明天開盤賣（賣出、平倉、市價、IOC）。" + site, log="data/notify_log_live.csv")
    except Exception as e:
        print("ovn remind failed", type(e).__name__, e, flush=True)

def preopen(s, nt, day):
    """12/14：換股日 08:56 抓本期要買的股票和候補的試撮價，比前收漲 ≥ 9.5% 的就換下一個候補，用 Telegram 告訴使用者。
    每個交易日都把本期持股的原始報價欄位存到 data/preopen/日期.json（確認試撮價在哪個欄位用）。"""
    try:
        F = json.load(open("data/notify_flags.json", encoding="utf-8")); pre = F.get("pre") or {}
        ex = {}
        with open("data/industry.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f): ex[r["code"]] = ("tse" if r["market"] == "TWSE" else "otc") + f"_{r['code']}.tw"
        entry = pre.get("date") == day
        cs = (pre.get("buy", []) + pre.get("keep", []) + pre.get("cand", [])[:10]) if entry else list((F.get("hold") or {}).keys())
        cs = [c for c in cs if c in ex]
        if not cs: return
        while now().strftime("%H%M") < "0856": time.sleep(10)
        raw = fetch(s, [ex[c] for c in cs]); Q = {a.get("c"): a for a in raw}
        os.makedirs("data/preopen", exist_ok=True)
        json.dump({"t": now().strftime("%H:%M:%S"), "q": raw}, open(f"data/preopen/{day}.json", "w", encoding="utf-8"), ensure_ascii=False)
        sh = lambda *a: subprocess.run(list(a), capture_output=True, text=True)
        sh("git", "add", f"data/preopen/{day}.json")
        if sh("git", "diff", "--cached", "--quiet").returncode != 0:
            sh("git", "commit", "-q", "-m", f"preopen {day}")
            for k in range(3):
                if sh("git", "pull", "--rebase", "-X", "theirs", "--autostash", "-q", "origin", "main").returncode == 0 and sh("git", "push", "-q", "origin", "HEAD:main").returncode == 0: break
                sh("git", "rebase", "--abort")
                time.sleep(10)
        if not entry or not nt: return
        def tp(c):
            a = Q.get(c) or {}; y = num(a.get("y"))
            # 12/15 實測：試撮價在 pz；沒有試撮成交時 pz＝"-"，改用最佳買價判斷（買價已經在漲停附近＝開盤大概買不到），並標明不是試撮價
            px = num(a.get("pz")); est = False
            if not px:
                px = num(str(a.get("b", "")).split("_")[0]); est = True
            return px, y, (round((px / y - 1) * 100, 2) if px and y else None), est
        def lim(y):  # 昨收 ×1.094，往下取到合法升降單位
            v = y * 1.094; t = 0.01 if v < 10 else 0.05 if v < 50 else 0.1 if v < 100 else 0.5 if v < 500 else 1 if v < 1000 else 5
            return round(int(v / t + 1e-9) * t, 2)
        nm = pre.get("name", {}); lines, bad, cand = [], [], list(pre.get("cand", []))
        for c in pre.get("buy", []):
            px, y, pc, est = tp(c); lab = "最佳買價" if est else "試撮"
            if pc is None: lines.append(f"・{nm.get(c, c)}（{c}）抓不到試撮價，請自己看"); continue
            if pc >= 9.5: bad.append(c); lines.append(f"・{nm.get(c, c)}（{c}）{lab} {px}（+{pc:.1f}%）✗ 漲 9.5% 以上，不買")
            else: lines.append(f"・{nm.get(c, c)}（{c}）{lab} {px}（{'+' if pc >= 0 else '−'}{abs(pc):.1f}%）✓ 照買，限價 {lim(y)}" + ("（還沒有試撮成交）" if est else ""))
        rep = []
        for c in bad:
            while cand:
                k = cand.pop(0); px, y, pc, est = tp(k)
                if pc is not None and pc < 9.5: rep.append(f"・改買 {nm.get(k, k)}（{k}）{'最佳買價' if est else '試撮'} {px}（{'+' if pc >= 0 else '−'}{abs(pc):.1f}%），限價 {lim(y)}"); break
        keep = [f"{nm.get(c, c)}" for c in pre.get("keep", [])]
        msg = f"【月選開盤前】{now().strftime('%H:%M')} 試撮價\n" + "\n".join(lines) + ("\n" + "\n".join(rep) if rep else "") + (f"\n續抱不動：{'、'.join(keep)}" if keep else "")
        msg += "\n試撮價 08:59 前還會變，下單前請在券商軟體再看一次。\nhttps://dingtingdong.github.io/surge-data/"
        nt.send(f"preopen-{day}", msg, log="data/notify_log_live.csv")
    except Exception as e:
        print("preopen failed", type(e).__name__, e)

def tonight(s, day, latest):
    """12/16：收盤後（13:31 起）算「今晚恐慌程度」給網站隔夜頁參考：今天跌停家數、13:30 後期貨比現貨（和前 10 個交易日中位數比）。
    研究：跌停 ≥20 家的晚上平均 +60 bps、期貨比平常便宜 15 bps 以上 +32 bps（其他 +7）；起伏也更大，只當參考、不改規則。"""
    try:
        J = json.load(open("docs/tonight.json", encoding="utf-8")) if os.path.exists("docs/tonight.json") else {}
        hist = [h for h in J.get("hist", []) if h.get("d") != day]
        ld = sum(1 for v in latest.values() if v[1] is not None and v[1] <= -9.5)
        out = {"d": day, "t": now().strftime("%H:%M"), "ld": ld}
        idx = fetch(s, ["tse_t00.tw"]); S = num(idx[0].get("z")) if idx else None
        sys.path.insert(0, "tools"); import taifex_live as tl
        q = [x for x in tl.quotes("TX") if str(x.get("SymbolID", "")).endswith("-F") and "/" not in str(x.get("DispCName", "")) and tl.num(x.get("CLastPrice"))]
        q.sort(key=lambda x: -(tl.num(x.get("CTotalVolume")) or 0))
        Fp = tl.num(q[0]["CLastPrice"]) if q else None
        if S and Fp:
            b = round((Fp / S - 1) * 1e4, 1); prev = [h["b"] for h in hist[-10:]]
            out.update({"S": S, "F": Fp, "b": b, "pts": round(Fp - S)})
            if len(prev) >= 5:
                prev.sort(); m = len(prev) // 2; med = prev[m] if len(prev) % 2 else (prev[m - 1] + prev[m]) / 2
                out["b10"] = round(b - med, 1); out["ptsx"] = round((b - med) / 1e4 * S)
            hist.append({"d": day, "b": b})
        out["hist"] = hist[-15:]
        json.dump(out, open("docs/tonight.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print("tonight", {k: v for k, v in out.items() if k != "hist"})
    except Exception as e:
        print("tonight failed", type(e).__name__, e)

def main():
    s = requests.Session()
    try: s.get("https://mis.twse.com.tw/stock/index.jsp", headers=H, timeout=20)
    except Exception: pass
    all_codes = codes(); today = now().strftime("%Y%m%d"); day = now().strftime("%Y-%m-%d")
    try:
        sys.path.insert(0, "tools"); import notify as _nt0
    except Exception: _nt0 = None
    if now().strftime("%H%M") < "0858": preopen(s, _nt0, day)
    while now().strftime("%H%M") < "0901": time.sleep(20)
    probe = fetch(s, ["tse_2330.tw"])
    if not probe or probe[0].get("d") != today:
        print("not a trading day", probe[0].get("d") if probe else None); return
    rows, seen, opens, latest = {}, set(), {}, {}
    try:  # 盤中通知：前一天收盤時「營收強＋分數高」、借券不多、前 10 天沒漲停過的股票，今天第一次碰到漲停就通知
        import sys; sys.path.insert(0, "tools"); import notify as nt
        _flj = json.load(open("data/notify_flags.json", encoding="utf-8"))
        FL = _flj.get("codes", {}) if os.environ.get("NOTIFY_PK") == "1" else {}  # 11/24 起預設不發今日發動通知
        HOLD = _flj.get("hold", {})  # 月選本期買：盤中碰跌停提醒
    except Exception:
        nt, FL, HOLD = None, {}, {}
    last_save = time.time(); last_pub = 0
    ovn_noon = False
    try: subprocess.run(["python", "tools/overnight.py", "est"], timeout=240)   # 12/08 開盤後暫估昨晚隔夜結果（不發通知）
    except Exception as e: print("overnight est failed", type(e).__name__)
    while now().strftime("%H%M") <= "1333":
        t0 = time.time()
        for i in range(0, len(all_codes), 150):
            for a in fetch(s, all_codes[i:i + 150]):
                c, y, z, u, o, v, h = (a.get("c"), num(a.get("y")), num(a.get("z")), num(a.get("u")), num(a.get("o")), num(a.get("v")), num(a.get("h")))
                if not c or not y: continue
                if o and c not in opens: opens[c] = o
                px = z if z is not None else (latest.get(c, [None])[0])
                if px is None:  # 剛開盤還沒成交或漲停鎖住時 z 可能是「-」：用最佳買價
                    bb = str(a.get("b", "")).split("_")[0]; px = num(bb)
                if px: latest[c] = [px, round((px / y - 1) * 100, 2), v, 1 if (u and px >= u) else 0]
                lo_ = num(a.get("l")); dn = num(a.get("w"))
                if nt and c in HOLD and dn and lo_ is not None and lo_ <= dn and (c, "ld") not in seen:
                    seen.add((c, "ld")); nt.send(f"live-ld-{day}-{c}", f"【持股注意】月選持股 {HOLD[c] or a.get('n', '')}（{c}）{now().strftime('%H:%M')} 碰到跌停 {dn}。\n回測裡月中停損沒有幫助；如果是公司爆雷，請先查公開資訊觀測站重大訊息再決定。\nhttps://dingtingdong.github.io/surge-data/", log="data/notify_log_live.csv")
                hi = max([x for x in (z, h) if x is not None], default=None)  # 用當日最高價判斷「碰到」（兩次掃描之間碰到也算）
                if hi is None: continue
                hits = [k for k, th in LEVELS if hi >= y * (1 + th)] + (["limit"] if u and hi >= u else [])
                for k in hits:
                    if (c, k) in seen: continue
                    seen.add((c, k))
                    if k == "limit" and nt and c in FL:
                        nt.send(f"live-pk-{day}-{c}", f"【盤中今日發動】{FL[c] or a.get('n', '')}（{c}）{now().strftime('%H:%M')} 碰到漲停 {u}\n營收強＋分數高、前 10 天沒漲停過（回測參考，還沒達標）\nhttps://dingtingdong.github.io/surge-data/", log="data/notify_log_live.csv")
                    rows[(c, k)] = [day, c, a.get("n", ""), a.get("ex", ""), y, opens.get(c, ""), k, now().strftime("%H:%M"), z if z is not None else "", v]
            time.sleep(0.5)
        if not ovn_noon and "1310" <= now().strftime("%H%M") <= "1335": ovn_remind(nt, day, "noon"); ovn_noon = True
        if time.time() - last_save > 1800: save(day, rows); last_save = time.time()
        if time.time() - last_pub > 900: publish(day, latest); last_pub = time.time()
        time.sleep(max(5, 180 - (time.time() - t0)))
    save(day, rows); tonight(s, day, latest); publish(day, latest); print("saved", len(rows), "events")

if __name__ == "__main__":
    main()
