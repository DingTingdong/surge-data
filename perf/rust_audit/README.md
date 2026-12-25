# 移動停損 Rust 對照

B 的 P0 分支 `759933665a0c4e9c215fca237c008ada83f1afa7` 提供移動停損介面、Numba 基準及換用 Rust 的驗收門檻。本目錄按該規格做單執行緒 `cdylib` 驗證，透過 `ctypes` 直接借用原本的 NumPy 緩衝區，把跨語言呼叫和驗證成本一起計入。全段回放沿用 P1 的暖行情快取和精簡分級輸入，只切換移動停損迴圈的實作。

資料使用 `4d2c12b60cb93f98f79cc0f63ec6dd0b6fc9118b` 的原始行情快照。`git ls-tree -r <commit> data` 的 SHA-256 為 `80e4eb6718cb49f969c1b6234d886cc07b66a2d47c2a7e26af4beebacba5bbf6`。底座為 P1 `648aa6b61eda4c415ab140908a2ae3420e1006fb`，原始行為由原 Python 迴圈和 P0 產出驗證。

量測對象為 `research/vs0050.py` 的 `build()`，涵蓋程序啟動、暖行情快取讀取、面板、特徵與分級、停損和輸出兩份 pickle。峰值 RSS 為 Linux `wait4` 回報的單次程序高水位。每個版本各跑兩次，順序為 Numba、Rust、Rust、Numba。Rust 編譯獨立量測，暖機核心量測各七次，過程均核對兩欄回報。網站的 `site.yml` 與 `update.yml` 執行 `build_site.py`，本次整段量測對應的是研究工作流，網站建置速度仍待另測。

## 實測結果

| 指標 | P1 Python + Numba | P1 Python + Rust 核心 |
|---|---:|---:|
| 暖機後完整停損核心，中位數 | 11.34 ms | 15.75 ms |
| 研究程序整段時間，中位數 | 78.50 s | 83.09 s |
| 研究程序整段時間，兩次原值 | 78.73、78.27 s | 90.60、75.58 s |
| 研究程序峰值 RSS，中位數 | 7,279.4 MiB | 7,272.6 MiB |

43,526 筆歷史事件與 12 組邊界案例的個股及 0050 基準報酬均逐筆一致。四次回放各自的兩份輸出均位元組一致。回比 P0 原始產出時，主表 pickle 的檔案雜湊一致，附表 pickle 的檔案雜湊有差異，但解開後逐一核對索引、欄位、陣列、型別和值均一致。四次 P1 附表的共同 SHA-256 為 `87806c53eacba805e20cdc2a3801f09cf1f565879aba7cf80331715bfb3be2eb`。原始 P0 雜湊與每次量測見 [comparison.json](comparison.json)。

Rust 暖機核心耗時增加約 39%。整段中位數多 4.59 秒，Rust 的兩次整段量測差約 15 秒，足以跨過 Python 的落點，所以這組數據只能判定未量到穩定加速。Rust 峰值少 6.8 MiB（0.09%）。Numba 的程序內停損計時含從磁碟讀取已編譯快取，兩次耗時 0.36、0.39 秒。即使省下整段核心時間，改善上限仍不到 0.5%。此原型未達 P0 所訂核心 2 倍且代表流程 1.2 倍，或峰值 RSS 下降 20% 的驗收門檻。正式網站維持既有 Python 路徑。

## 重跑

沿用 `perf/requirements.txt` 和 Git 資料快照。`P0_DIR` 指向已有 `root_all/`、`vs0050.pkl` 與 `vs0050_extra.pkl` 的 P0 scratch。可由 `perf/benchmark.py cold` 建立，或使用既有 P0 重跑產物。確認 `root_all` 是凍結資料整理後的版本，若有下載失敗標記，先核實來源快照完整性。將 `AUDIT_DIR` 設為儲存編譯和輸出的外部目錄。

```bash
mkdir -p "$AUDIT_DIR"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMBA_NUM_THREADS=1 PYTHONHASHSEED=0 TZ=UTC
export NUMBA_CACHE_DIR="$AUDIT_DIR/numba-cache"
unset FD_OFFSETS FD_TAG INCLUDE_OLDEST OLDEST_ONLY FD_RULE FD_DLOFF RADAR_MIN_AMT
rustc --edition=2021 --crate-type=cdylib -C opt-level=3 \
  perf/rust_audit/trailing.rs -o "$AUDIT_DIR/libtrailing.so"
python perf/rust_audit/run.py "$P0_DIR" "$AUDIT_DIR/libtrailing.so" "$AUDIT_DIR/results"
```

實測環境為 Intel Xeon Platinum 8370C、16 GiB cgroup 記憶體上限、Python 3.12.14、NumPy 2.3.5、pandas 2.2.3、PyArrow 27、Numba 0.68.1 與 Rust 1.85.1（LLVM 19.1.7）。Rust 編譯用時 0.262 秒，編譯程序峰值 RSS 135.9 MiB。
