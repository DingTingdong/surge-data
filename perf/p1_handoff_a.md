# P1-A 交接給 A

交接時點為 2026-12-25 13:56 台北。工作分支 `perf/research-cache-p1`，草稿 PR #2 疊在 P0。量測沿用 P0 行情快照 `4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b`、Python 3.12 與 `perf/requirements.txt`。接手請在自己獨立 worktree 或分支。

## 已做到

- 已接上既有 `research/backtest.py` 的 `--cache-dir` 和 `--pack-tiers`。這兩項可獨立開啟，保有原研究規則與預設路徑。
- 原版第一輪 113.38 秒、2919 MiB。冷快取第一輪 83.55 秒、3099 MiB，暖快取第一輪 68.88 秒、3328 MiB。原版第二輪 117.38 秒、2943 MiB。已完成的 cold-1、warm-1、original-2 各自與 original-1 的逐筆 Parquet、週報與摘要做位元組比較，全部一致。第一輪暖快取有記憶體上升，勿將這組數字解讀成節省 RAM。
- 已新增獨立參數 `--gather-returns`。按入選 `date/code` 取既有報酬與鎖單矩陣的值，避開全表展開與兩次合併，並提早釋放不用的資料。快取讀寫、並行、失效、分級順序及報酬取值的五項回歸測試通過。額外完成一輪全歷史取值試跑，逐筆 Parquet、週報、摘要與原版完全相同。這次試跑與其他程序重疊，未納入正式效能統計。
- 正式網站、排程、策略門檻與已發布結果保持原版。Rust 本輪仍只保留設計。

## A 接手順序

1. 如可讀先核原工作區 `/workspace/surge-p1-results/`。原版與暖快取的剩餘輪次，以及暖快取加 `--gather-returns` 的三次對照已排入本機程序。交接時尚未確認都能在本輪結束後繼續運行。以 `timing.json`、完整輸出及程序成功為準。只有部分資料或無法存取時，在新 scratch 從本分支重跑。
2. 執行 `python -m unittest discover -s tests -p test_research_radar_inputs.py`。若十個輸出目錄齊全，用 `python perf/p1_replay.py /workspace/surge-p1-results --verify-only`。否則用 `python perf/p1_replay.py /path/to/new-scratch`。保留逐筆 Parquet 在 scratch，只提交比較摘要與量測。P1-A 以三次中位數比較整段時間與峰值 RSS，並跑逐筆精確和報表指紋驗收。
3. P1-A 數字補齊後，在 [ABC 串](https://github.com/DingTingdong/surge-forward-validation/pull/7) 更新。優先接著測月選同一候選池和同分順序的排序重用，與 `review7` 原批次逐期對照。保留 `mp_exec` 的可變 K、既有停牌／價格／成本、權重和各變體行為。C 目前只需知道本次是研究端且可在不同 worktree 驗證。

[執行與重跑](p1_research.md)／[P1 草稿 PR](https://github.com/DingTingdong/surge-data/pull/2)

已依相同快照完成十次回放及逐筆驗收。見 [P1-A 同機正式量測](p1_measurement_a.md)。

月選 11 組各 191 期已完成固定交接版對照，完整結果與重跑方式見 [月選候選排序](p1_research.md#月選候選排序)。
