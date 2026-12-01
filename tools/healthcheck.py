"""網站上線前的健康檢查（12/01）：建好的頁面如果缺了主要功能，就不上線、保留上一版網站，並發 Telegram。

起因：12/01 有一個意外檔案讓月選、今日分數、觀察池全部被跳過，網站照樣上線，變成「月選 0 檔」。
重試解決不了這種問題；要在上線前檢查結果，壞了就不換頁面。
檢查（全部要過）：建站紀錄沒有「top20／today score／detect／t1b skipped」；股票數 ≥ 500；今日分數前 20 剛好 20 檔；月選本期 ≥ 1 檔。
失敗時：git checkout docs/index.html（還原成上一版已加密的頁面）、發 Telegram（同一天只發一次），流程照常把資料存起來。
"""
import json, os, re, subprocess, sys, datetime as dt
sys.path.insert(0, "tools")
LOG = sys.argv[1] if len(sys.argv) > 1 else "/tmp/build.log"
bad = []
log = open(LOG, encoding="utf-8", errors="replace").read() if os.path.exists(LOG) else ""
for k in ("top20", "today score", "detect", "t1b", "checkpoints"):
    m = re.search(rf"{k} skipped: (.*)", log)
    if m: bad.append(f"{k}：{m.group(1)[:120]}")
if "Traceback" in log: bad.append("建站程式中途出錯")
try:
    h = open("docs/index.html", encoding="utf-8").read()
    D = json.loads(re.search(r"const D=(\[.*?\]);", h, re.S).group(1))
    if len(D) < 500: bad.append(f"股票只有 {len(D)} 檔")
    n20 = sum(1 for s in D if s.get("tdr"))
    if n20 != 20: bad.append(f"今日分數前 20 只有 {n20} 檔")
    if not any(s.get("m3") for s in D): bad.append("月選本期 0 檔")
except Exception as e:
    bad.append(f"讀不到新頁面：{e}")
if not bad:
    print("health: ok"); sys.exit(0)
print("health: 不上線 →", "；".join(bad))
subprocess.run(["git", "checkout", "docs/index.html"], check=False)
try:
    import notify as nt
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).strftime("%Y-%m-%d")
    nt.send(f"health-{today}", "⚠️ 雷達更新有問題，網站先維持上一版（資料照常存）：\n" + "\n".join("・" + b for b in bad))
except Exception as e:
    print("health notify failed:", e)
