"""網站上線前的健康檢查（12/01）：建好的頁面如果缺了主要功能，就不上線、保留上一版網站，並發 Telegram。

起因：12/01 有一個意外檔案讓月選、強勢排行、剛起漲全部被跳過，網站照樣上線，變成「月選 0 檔」。
重試解決不了這種問題；要在上線前檢查結果，壞了就不換頁面。
檢查（全部要過）：建站紀錄沒有「top20／today score／detect／t1b skipped」；股票數 ≥ 500；強勢排行前 20 剛好 20 檔；月選本期 ≥ 1 檔。
失敗時（12/01 使用者：保留舊頁面會讓人誤用舊資料）：照樣換成新頁面，但頁面最上面加紅色警示寫明哪裡壞、先不要照著下單；
  另發 Telegram（同一天只發一次）。資料照常存。
"""
import json, os, re, sys, datetime as dt
sys.path.insert(0, "tools")
LOG = sys.argv[1] if len(sys.argv) > 1 else "/tmp/build.log"
bad = []
log = open(LOG, encoding="utf-8", errors="replace").read() if os.path.exists(LOG) else ""
NAME = {"top20": "月選名單", "today score": "強勢排行", "detect": "剛起漲名單", "t1b": "前瞻帳戶", "checkpoints": "自動檢查點"}
for k in NAME:
    m = re.search(rf"{k} skipped: (.*)", log)
    if m: bad.append(f"{NAME[k]}沒算出來（{m.group(1)[:80]}）")
if "Traceback" in log: bad.append("建站程式中途出錯")
try:
    h = open("docs/index.html", encoding="utf-8").read()
    D = json.loads(re.search(r"const D=(\[.*?\]);", h, re.S).group(1))
    if len(D) < 500: bad.append(f"股票只有 {len(D)} 檔")
    n20 = sum(1 for s in D if s.get("tdr"))
    if n20 != 20: bad.append(f"強勢排行前 20 只有 {n20} 檔")
    if not any(s.get("m3") for s in D): bad.append("月選本期 0 檔")
except Exception as e:
    bad.append(f"讀不到新頁面：{e}")
if not bad:
    print("health: ok"); sys.exit(0)
print("health: 有問題，加警示上線 →", "；".join(bad))
try:
    h = open("docs/index.html", encoding="utf-8").read()
    msg = "<b>今天的更新有問題，這頁可能不完整</b>：" + "；".join(bad) + "。月選、強勢排行先不要照這頁下單，已通知修正。"
    h2 = h.replace('<div id="alert" hidden></div>', f'<div id="alert">{msg}</div>', 1)
    if h2 == h: h2 = h.replace("<body>", f'<body><div style="background:#d7322a;color:#fff;padding:10px 14px;font-size:13px">{msg}</div>', 1)
    open("docs/index.html", "w", encoding="utf-8").write(h2)
except Exception as e:
    print("health banner failed:", e)
try:
    import notify as nt
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).strftime("%Y-%m-%d")
    nt.send(f"health-{today}", "⚠️ 雷達今天的更新有問題，網站最上面已加紅色警示，先不要照網站下單：\n" + "\n".join("・" + b for b in bad))
except Exception as e:
    print("health notify failed:", e)
