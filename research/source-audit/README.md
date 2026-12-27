# 強勢股雷達資料來源稽核

以正式分支 `b7ddd4b6e0b397c520b4431ca249ea7e59bf278e` 為基準。官方探查、歷史重試及 Client 重取共 20 次低量 GET，時間為台北 2026/12/28 00:59–01:05。此修訂只新增研究檔案。未更動正式抓取、排程、歷史資料或網站，也未付費。

## 排名與結論

| 排名 | 評級 | 來源／改造 | 實測與採用範圍 |
|---|---|---|---|
| 1 | 值得整合 | TWSE `t187ap05_L` ＋ TPEx `mopsfin_t187ap05_O` 月營收 | 11 月官方 1,990 檔、倉庫 1,996 檔，共同 1,989 檔的當月營收全同。官方有 1 檔倉庫沒有（2314），倉庫也有 7 檔 JSON 沒有（4565、7801、7843、7861、7872、7874、7901）。採雙市場最新月旁路、月別與齊全門檻、補空與差異報告。保留歷史 HTML，把首收時間獨立欄位。這批不能整月取代歷史檔。 |
| 2 | 值得整合 | TPEx `tpex_mainboard_margin_balance`、`tpex_3insti_daily_trading` | 12/24 資券餘額 814 檔兩欄全同；法人 756 檔四欄全同，股數除 1,000 後與本庫「張」一致。供缺欄核對與同交易日備援；先檢查回傳日期。12/21、12/22 歷史資券日誌雖有失敗，重新核對各 813 檔兩欄均已在庫且同值，毋須回填。12/17 法人舊報先逾時，低頻重試成功，767 檔總量全同。 |
| 3 | 值得繼續研究 | 一般業季損益 `t187ap06_L_ci`／`mopsfin_t187ap06_O_ci` | 2026 Q3 營業收入，上市共同 1,052 檔全同，上櫃 891 檔只有 8421 不同。舊季檔 986,460，JSON 1,014,856；12/07 起的既有點時快照也為 1,014,856，11/30 舊版仍是 986,460。兩個值有快照支持，發布或更正的精確時間未核。適合偵測差異，保留所有歷史版本；金融、保險等其他業別與資產負債表仍需另驗。 |
| 4 | 值得繼續研究 | 有授權的歷史盤中成交 | 現庫 2026/11/23–12/24 的 24 個現貨交易日，只存 23 個盤中檔，缺 12/03；現有檔是盤中事件標記，不能視為全市場完整歷史分鐘線。證交所另有歷史成交／揭示商品，先列缺失與研究價值，採購、再散布與權限待明。 |
| 5 | 不值得使用 | 最新 OHLC API 取代現在的收盤與日 K 主源 | 一次對照 12/24，TWSE 1,087、TPEx 871 個重疊收盤價全同。TWSE 官方快照另有 8 個缺收盤值、兩邊另各有 8 個異集合；櫃買官方另有 29 個空白收盤。現有 2026 上市櫃各有 237 個收盤日，無必要因這次樣本全同就更換主源。可在收盤異常時用於抽查。 |
| 6 | 不值得使用 | 把當前快照回填過去，或為缺舊分鐘去找需要收費或登入的隱藏來源 | 最新 OpenAPI 無歷史參數，回傳日期會晚於欲回填期間。11 月營收出表日 12/17，但測試時伺服器 Last-Modified 已變動；兩者皆不提供個股首次發布時間。保留未知。 |

## 實測口徑與更新時效

- 費用按每次讀取實測為零、未帶 API key。參照 [TWSE OpenAPI](https://openapi.twse.com.tw/) 和 [TPEx OpenAPI](https://www.tpex.org.tw/openapi/)。相關 Swagger 沒列出數字額度，實測回應沒限流標頭。本輪沒有做壓力測試，無法保證流量上限。探查每來源逐筆間隔至少 3.2 秒，遇禁止或限流停止該來源，沒有重放站點登入狀態。Client 不自動重試；回傳錯誤與 Retry-After 由呼叫端決定。
- 首輪 TWSE／TPEx 月營收 0.87／5.77 秒，約 612／503 KB；四份現行 MOPS HTML 在這個執行環境各回 307，沒有拿到表格，也無法比較成功時的下載速度。原程式一個月問四頁，三個月共十二頁，固定等待至少 24 秒，另有退避。JSON 只對最新月減少或補足部分請求，現行回補月份仍需歷史來源。證交所 JSON 用新 Client 約五分鐘後重取 1.01 秒，1,090 檔、位元指紋未變。
- 櫃買法人／資券首次讀取 4.82／2.66 秒。資券約五分鐘後用 Client 再取 0.90 秒，交易日仍為 12/24，四碼個股仍是 814 檔，位元指紋也未變。12/21 與 12/22 日報 7.56／1.56 秒；12/17 法人重試約 20.71 秒。這些是單環境、少次量測，不能據此排 SLA。法人為日資料；資券需等授信機構彙整，規則為次一營業日開市前公告。這輪未觀察到新交易日的發布先後。 [櫃買法人](https://data.gov.tw/dataset/11856) · [櫃買資券](https://data.gov.tw/dataset/11387) · [證交所發布備註](https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=html) · [規範](https://twse-regulation.twse.com.tw/TW/law/DOC01.aspx?FLCODE=FL007018&FLNO=7)
- 一般業財報 1.48／24.13 秒。來源回 1057／896 列，這次只有 Q3。財報的季度規律與正式產品說明參見 [上市一般業綜合損益](https://data.gov.tw/dataset/91998)。月營收 JSON 回傳 11511 單一月份，倉庫保留 2019–2026 主要月檔、分置的舊資料更早。來源內容「出表日期」一欄不當作公告時間。 [上市月營收資料](https://data.gov.tw/dataset/18420) · [上櫃月營收資料](https://data.gov.tw/dataset/56510)
- TWSE 單股 `STOCK_DAY` 測 2330 2026/12 得 18 筆交易日日 K（12/01–12/24），查 2009/01 得 307，僅能說本次沒有可對帳資料。原倉庫另有 2005–2026 的年別日線，舊上櫃起點有缺口。未測全市場最早年份，也無以現有日線推算歷史分鐘。
- 稽核連線證據保存請求資料日、收到時間、伺服器標頭、原始位元指紋與欄位，重播資料在本機暫存。沒有使用取得失敗或範圍對不上的結果補值。

## 現有來源和執行路徑

| 類別 | 資料供應與程式 | 寫入／使用範圍 |
|---|---|---|
| 上市／上櫃每日 OHLCV | TWSE `/exchangeReport/MI_INDEX`、TPEx `afterTrading/otc` 與舊版收盤備援。根目錄 `fetch_prices.py`、`fetch_history.py`、`merge_history.py`；歷史分置由 old-era 系列與 merge jobs 管理 | `data/prices.csv`、`data/history/` 和 `data/old*/history/`。網站每天使用近年資料，舊年檔供研究。|
| 盤中行情與試撮 | TWSE MIS `getStockInfo.jsp`，`intraday_collect.py` 及網站前端 `live()`。盤中工作流程可由 cron-job.org 觸發 | `data/intraday/`、`data/preopen/`、通知紀錄、網站當時顯示。約三分鐘事件觀察，非所有股票的分鐘檔。|
| 除權息、減資、處置 | TWSE TWT49U、TWTAUU、punish；TPEx exDailyQ、revivt、disposal。 `fetch_adjust.py`、`fetch_disposal.py` | `data/adjust.csv`、`data/disposal.csv`，由 `radar_core.py` 用於價格調整與名單。|
| ETF 價格與基準 | TWSE `STOCK_DAY`，`fetch_etf.py` 和舊年輔助腳本 | `data/etf.csv` 與舊年檔。0050 含息對照另外用除權息調整。|
| 三大法人、資券 | TWSE T86、MI_MARGN；TPEx dailyTrade、margin/balance，早期輔助用 TPEx 舊報。 `fetch_chips.py`、old-era／chips-history | `data/chips/` 與古早分段。每日最近三個交易日重抓，多源失敗時可能保留已存欄位；追加的失敗日誌不能直接當未補清單。|
| 外資持股、融券借券、當沖、委託量 | TWSE MI_QFIIS、TWT93U、TWTB4U、MI_INDEX；TPEx qfii、margin_sbl、日報與當沖歷史。 `tools/fetch_extra.py`、`fetch_sbl*`、`fetch_daytrade.py`、`fetch_bidvol*` | `data/extra/`、`data/sbl/`、`data/daytrade/`、`data/bidvol/`，分日用於網站或研究。|
| 產業分類、股本 | TWSE `t187ap03_L`、TPEx `mopsfin_t187ap03_O`；`fetch_industry.py` 已使用官方 JSON | `data/industry.csv`。屬現行公司分類；如研究歷史產業輪動，需不同日期的版控，不能把最新分類當歷史。這輪未重測端點。|
| 月營收 | MOPS `nas/t21`（上市／櫃與國內／外國四頁）。`fetch_revenue.py` | `data/revenue/`、`data/old*/revenue/`、`data/revenue_seen.csv`。近三月規則；任何一頁 HTTP 200 就可把 ok 設真，主程式會用該月收集結果整月替換。傳輸或解析一部分失敗時有資料退化風險，未證明已造成上述 7 檔落差。|
| 季財報 | MOPS `t163sb04` 損益、`t163sb05` 資產負債 `tools/fetch_fin.py` | `data/fin/` 2013Q1 起，`data/fin_pit/` 本次檢得 22 份 2026/11/22–12/21 快照，後者供研究保留修正。|
| 集保持股分散 | TDCC 開放資料 `1-5` 兩個官方主機，`fetch_tdcc.py`；FinMind 與 TDCC 網頁屬早期探索 | `data/tdcc/` 自 11/20 累積，官方免費檔覆蓋最新週。歷史 FinMind 已有須付費的舊研究，不重買、不重測。|
| 公告、庫藏股、內部人、可轉債 | MOPS `t05st02`、`t35sc09`、`t56sb12` 與櫃買 `bond_ISSBD5_data`。 `tools/fetch_mopsnews*`、`fetch_buyback.py`、`fetch_insider.py`、`fetch_cb_*` | `data/mopsnews/`、`data/buyback/`、`data/insider/`、`data/cb/`。TIP 指數網站只出現在研究探針，未設定正式資料依賴。|
| 期貨、選擇權、台灣交易日曆 | TAIFEX futDataDown、pcRatioDown、callsAndPutsDateDown、optDataDown、largeTraderFutDown、MIS；TWSE `holidaySchedule`。 `tools/fetch_night.py`、`overnight.py`、`fetch_opt_inst.py`、`iv.py`、`large_trader.py`、`taifex_live.py` | `docs/night.json`、`docs/overnight.json`、`data/taifex/`、`data/iv_daily.csv`、`data/twse_holidays.json`。C02 在另一個私庫另處理券商微台／小台行情，不在這次改造。|
| 排程、匯總、輸出 | `.github/workflows/update.yml`、`intraday.yml`、`night.yml`、`overnight.yml` 與手動歷史 jobs。網站建置依本地資料、抓取與資料健康檢查；Telegram 屬通知輸出 | 正站流程與資料均維持現行。此次稽核未觸發各正式工作流程。|

## Skill、Client 和重做方式

- 隔離環境的 Codex `skills/list` 顯示 `reverse-api-engineer` 啟用，CLI 為 0.19.0、Node 24.22.3。CLI `list` 和 public Swagger 目標的 headless dry-run 通過，SDK 提示未提供模型 API key。沒有啟動模型或取流量，因排名前兩項已由官方文件與公開 GET 驗證，盤中歷史另有需要授權的官方商品。固定上游版本及檢查結果見 [工具證據](evidence/rae.json)。[技能原始碼](https://github.com/kalil0321/reverse-api-engineer/tree/main/skills/reverse-api-engineer) · [證交所歷史交易資料](https://eshop.twse.com.tw/zh/category/sub/8)
- [唯讀 Python Client](official_client.py) 驗月別／季別／交易日、四碼代號、數值、重複鍵和異常回應；有原檔指紋，不自動重試、不寫資料。提供比較後僅填空的函式，既有值若不一致回傳差異。八項單元測試通過，六個 JSON 回應都曾重播進 Client 並得到預期資料。對兩個來源使用新 Client 實際重取，與首輪指紋相同。
- [原始請求證據](evidence/probe.json)、[逐類對帳](evidence/compare.json)、[歷史逾時重試](evidence/tpex-inst-retry.json)、[新 Client 實測](evidence/client-live.json) 均附可查的日期、執行時間或資料指紋。原始來源會更新，因此未來重抓的快照可能不同。對帳腳本要求的是本稽核的 2026/11、Q3 和 12/24，不應以未來的最新檔覆寫舊比對。

```bash
python -m unittest discover -s research/source-audit -v
python research/source-audit/probe_sources.py /path/to/audit-output
python research/source-audit/compare_snapshots.py . /path/to/audit-output/raw
```
