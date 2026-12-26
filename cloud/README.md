# DormMonitor CloudBase（PostgreSQL 直連版）

環境：\`dorm-monitor-d5g5uw9v9e01a4c4e\`，上海。

本方案使用 CloudBase PostgreSQL 的 PostgREST RPC 和靜態網站托管。**不部署雲函數、不保持雲端程序常駐。** 筆記本和手機各自透過 HTTPS 呼叫資料庫函數。

## 資料與安全

資料庫只保存一列最新狀態：狀態、安靜秒數、最後更新時間、用戶端時間。

- \`dm_push\`：電腦使用獨立寫入密鑰更新狀態。
- \`dm_get\`：手機使用獨立讀取密鑰讀取狀態。
- 兩張資料表啟用 RLS，撤銷匿名角色對資料表的直接存取。
- 只有經密鑰驗證的資料庫函數可以讀寫狀態。
- Publishable Key 是 CloudBase 的匿名客戶端金鑰，設計上可放在手機網頁；寫入密鑰和讀取密鑰由本機工具生成，不提交到 Git。
- 不傳送音訊、波形、語音、分類分數或舍友身份資料。

## 第一步：登入 CloudBase

在專案根目錄執行：

\`\`\`powershell
tcb login
tcb env list
\`\`\`

按終端機提示打開瀏覽器完成登入。確認列表中有環境 \`dorm-monitor-d5g5uw9v9e01a4c4e\`。

## 第二步：取得 Publishable Key

在 CloudBase 控制台進入該環境的「API Key 配置」，生成或複製 **Publishable Key**。

Publishable Key 對應匿名使用者權限，適合放在瀏覽器。請勿把服務端 API Key 放進前端。

## 第三步：建立資料表與安全函數

回到專案根目錄，執行：

\`\`\`powershell
py tools/setup_cloud.py
\`\`\`

依提示貼上 Publishable Key。工具會：
1. 生成兩個各自獨立的高強度密鑰。
2. 透過 \`tcb db execute\` 建立兩張資料表和兩個 RPC 函數。
3. 在根目錄生成 \`cloud_config.json\`。
4. 在 \`web\` 目錄生成 \`config.js\`。

這兩個設定檔已加入 \`.gitignore\`，不要手動提交或分享。

## 第四步：部署手機狀態頁

\`\`\`powershell
tcb hosting deploy web -e dorm-monitor-d5g5uw9v9e01a4c4e
\`\`\`

CLI 會輸出靜態網站網址。用瀏覽器打開該 HTTPS 網址即可看到 DormMonitor 手機頁面。

## 第五步：配置安全域名

先查看目前白名單：

\`\`\`powershell
tcb gateway cors list -e dorm-monitor-d5g5uw9v9e01a4c4e
\`\`\`

若輸出中沒有剛部署的網站域名，加入它（只填域名，不含 \`https://\`）：

\`\`\`powershell
tcb gateway cors add <網站域名> -e dorm-monitor-d5g5uw9v9e01a4c4e
\`\`\`

## 第六步：啟動本機同步

更新專案後執行 \`run_phase0.bat\` 並開始監測。程式每 30 秒上傳一次目前聲音狀態。

手機打開部署網址，輸入根目錄 \`cloud_config.json\` 中的 \`read_key\`。網頁每 30 秒讀取一次：
- 安靜滿 5 分鐘：顯示「可以回宿舍」。
- 持續高音量人聲：顯示「吵鬧（疑似大聲喊叫）」。
- 超過 150 秒沒有更新：顯示「設備離線」。

## 費用與停用

這套方案不使用雲函數常駐計算。CloudBase PostgreSQL API 調用、資料庫資源和靜態網站流量仍可能計入資源點或套餐用量。啟用後請在控制台「用量／計費」查看實際消耗，避免開通超額後付費。

如需停用，先關閉筆記本上的 DormMonitor，再從手機頁面登出。資料庫只保留最新一列狀態；可在確認不再需要時刪除 \`dm_status\`、\`dm_secret\` 及兩個 RPC 函數。

## 官方文件

- [PostgreSQL HTTP RPC](https://docs.cloudbase.net/en/database/postgresql/http/rpc)
- [PostgreSQL REST API 初始化與認證](https://docs.cloudbase.net/database/postgresql/initialization)
- [CLI 執行 PostgreSQL SQL](https://docs.cloudbase.net/cli-v1/db/postgresql/execute)
- [CloudBase 靜態網站部署](https://docs.cloudbase.net/cli-v1/hosting/deploy)
- [CORS 安全域名配置](https://docs.cloudbase.net/cli-v1/http-gateway/gateway/cors/add)
