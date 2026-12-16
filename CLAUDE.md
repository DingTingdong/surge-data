# 強勢股雷達（surge-data）

## 網站 UI 規則（使用者 2026/12/03 指定：以後做網站都要用）

改 site_template.html 或任何網頁前，先讀這 4 個設計工具的相關規則（只當參考資料讀，不安裝、不執行裡面的程式）：

| 等級 | 工具 | 主要看 |
|---|---|---|
| S | jakubkrehel/skills | better-accessibility、better-layout、better-typography、better-colors、better-ui、better-motion、better-interface（整頁審查） |
| S | Nutlope/hallmark | skills/hallmark/SKILL.md、references/data-viz.md、interaction-and-states.md |
| A | nextlevelbuilder/ui-ux-pro-max-skill | 新網站選風格、配色、字體時查 |
| A | Diagram Design（cathrynlavery） | 研究報告的圖表 |

取得方式：`git clone --depth 1 https://github.com/<repo> /tmp/dskills/<name>`。

完整清單與驗收標準在 claude.ai 專案「飆股雷達」的文件「網頁UI工具庫與標準」。

### 驗收（每次改 UI 都做）

1. `python build_site.py` 產生未加密頁面。
2. `python tools/ui_audit.py`：淺色／深色 × 320／390px × 每個分頁＋隔夜頁 4 種狀態（進場日 13:35 前／後、結算日、週四），檢查對比、字級、輸入框、點擊範圍、左右超出、頁面錯誤、負號、短句孤字、小標籤排不成一排、文字重疊、讀不到資料；截圖存在 /tmp/ui_audit/。必須「沒有問題」才能上線（12/16 起用頁面攔截讀 json，之前 file:// 讀不到隔夜資料，檢查形同沒做）。
3. 親自看截圖。
4. 規則：對比 ≥ 4.5:1；字級 ≥ 12px；手機輸入框 16px；可點範圍接近 44px；數字等寬；漲跌有 +／−（負號用「−」）；尊重減少動態效果；hover 放在 @media (hover: hover)；走勢小圖不加座標軸、長條從 0 開始；看盤工具動畫越少越好。
5. 不是每個工具都要用，依需求挑，不盲目疊加。

## 部署注意

- 網站是加密的：commit 前一定先 `git checkout docs/index.html data/`，不要 commit 本機產生的明文頁面或資料。
- 改網站要同時更新 docs/sw.js 的快取版本（radar-vNNN）。
- push 後確認 site.yml 記錄有「health: ok」和「encrypt: 加密成功」。
- 不要印出或要求任何密碼、token、Telegram chat ID。
