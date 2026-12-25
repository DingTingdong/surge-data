# P1-A｜研究資料快取與分級組裝

以 P0 分支的 `7599336` 為起點，P1 分支為 `perf/research-cache-p1`。測試用 P0 固定資料 `4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b`。相對該版，工作時檢查的 `main` `c79de50` 只有資料與網站產物差異。測試快照仍沿用 P0，方便比較。

## 研究入口

目前接入既有 `research/backtest.py`，各項優化分別以參數開啟。其他研究程式之後可重用 `research.radar_inputs` 的同一介面。

```sh
python research/backtest.py \
  --cache-dir /path/to/shared/research-cache \
  --pack-tiers \
  --gather-returns \
  --output-dir /path/to/this-run
```

- 快取對應全期 `load_prices()` 的正規化結果。以年度和當年來源的檔案內容、順序、原 loader、依賴版本和格式版本建立 key。資料寫入同目錄的獨立暫存檔，完成後原子替換。每個 key 用 Linux 檔案鎖序列化冷寫入，讀取採頁 checksum 及 manifest 驗證。來源變動時中止當次載入，後續以新 key 建置。讀取損毀的快取會由原 CSV 重建。
- 分級在數值、單層、唯一且對齊的矩陣上先篩合格列，再一次擷取原始順序。其他矩陣走原 Pandas 路徑。共用的分級、排名、交易和統計仍透過既有函式執行。
- `--gather-returns` 直接以入選日期與代號擷取原報酬及鎖單矩陣，遇到未匹配或不同型別時走原合併路徑。用完的特徵、行情與回報矩陣會釋放。
- 測試或回滾可移除這些參數。網站使用既有預設呼叫。研究快取、報表、逐筆驗收 Parquet 都放在各次實驗的 scratch 空間。原始行情與報告各自保留。
- Python 版本與依賴沿用 [P0 requirements](requirements.txt)。快取採 Linux `fcntl`。

## 重跑與驗收

```sh
python -m unittest discover -s tests -p test_research_radar_inputs.py
python perf/p1_replay.py /path/to/new-scratch
```

完整重跑順序為原版、冷快取、暖快取，再交替跑原版與暖快取兩輪，最後三次以暖快取加列值擷取重跑。每次用獨立程序量測，固定 BLAS／OMP 為單執行緒並保留 PyArrow 預設，保留逐筆 Parquet、週報、摘要及耗時。逐筆採 DataFrame 全欄精確比對，週報、摘要比較檔案指紋。快取的建立成本及分級與市場條件不從結果中刪去。重跑使用本機可信行情的固定快照。

後續優先拆月選的候選排序。先固定候選日期、各組的排序規則和同分順序，工作位置以 P0 的月選 profile、`research/mp_exec.py`、`research/review7.py` 為準。可先用同一輸入矩陣跑 review7 的原 ten-variant 批次，對照候選代號順序、名次、各期持倉代號、報酬與基準，不同風險參數組只重用同版候選。Rust 仍依實測熱點佔比安排。
