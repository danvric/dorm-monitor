# 開發路線與驗收標準 / Roadmap and Acceptance Criteria

**繁體中文優先。English version follows the Chinese documentation.**

## 中文

本路線採逐階段驗收。前一階段通過測試後，才開始下一階段。

## Phase 0 — 本機聲音檢測基礎（已完成；現場準確度待驗證）

**預算目標：0 元。**

- [x] 建立 Windows 本機監測原型。
- [x] 自動選擇 Intel WASAPI 麥克風陣列。
- [x] 使用 WebRTC VAD 檢測人聲活動，並區分一般音量與持續高音量人聲。
- [x] 整合 YAMNet 作為本機輔助分析。
- [x] 確認筆記本可成功載入模型並完成推理；最新報告推理約 3.5 ms、丟幀 0。
- [x] 比較可用麥克風輸入介面，保留 Intel WASAPI 作為預設。
- [x] 加入連續安靜 5 分鐘後的「可以回宿舍」提示。
- [ ] 等室友回宿舍後，確認實際喊叫是否能穩定觸發吵鬧狀態，以及安靜時是否有誤報。

**驗收標準：** 本機聲音管線能穩定運作；只保留數值和事件時間，不錄音、不上傳音訊；安靜計時能在聲音狀態改變時重置。實際喊叫辨識準確度待真實宿舍環境驗證。

## Phase 1 — 真實宿舍使用驗證（等待室友回來）

- [ ] 正常使用情況下，確認安靜、一般人聲和吵鬧三種狀態符合實際感受。
- [ ] 確認短暫停頓不會過早顯示「可以回宿舍」。
- [ ] 確認環境持續安靜 5 分鐘後顯示「可以回宿舍」。
- [ ] 只根據實際誤報或漏報調整必要門檻。

**驗收標準：** 大聲喊叫能被及時提示；短暫安靜不會觸發回宿舍提示；長時間安靜時能可靠顯示提示；監測可長時間低負載運作。

## Phase 2 — 可選的宿舍專用模型調整

只有在 YAMNet 經宿舍測試仍無法可靠區分目標聲音時才進入此階段。

- [ ] 評估 YAMNet 的 AudioSet 類別是否足以覆蓋實際宿舍聲音。
- [ ] 必要時使用合適授權的公開資料或經同住者明確同意的非識別性資料，微調或增加分類器後處理。
- [ ] 將訓練與日常監測分離，不在筆記本上持續訓練。
- [ ] 使用獨立測試集測量每類 precision、recall、誤報率和漏報率。
- [ ] 校準信心分數，加入 unknown 及低信心處理。

**驗收標準：** 對目標喊叫的獨立測試表現有可量化提升；不識別說話者、不轉錄語音、不保存或上傳原始音訊。

## Phase 3 — 人體存在感測（可選）

聲音分類不能可靠證明房間是否有人。若確實需要存在狀態，再研究非成像感測器：

- PIR：便宜，但可能漏掉長時間靜坐的人。
- mmWave：可感測微小動作，但需要額外模組、供電、介面及現場調試。

工作項目：

- [ ] 先確認是否真的需要佔用狀態。
- [ ] 部署前告知同住者並取得同意。
- [ ] 比較模組價格、資料表、供電、介面及檢測範圍。
- [ ] 測試誤報、漏報及感測範圍。
- [ ] 感測器離線或結果不可靠時輸出 unknown。

**驗收標準：** 只輸出 occupied、no_presence_detected、unknown；不識別個人、不記錄舍友出入歷史；未檢測到人不等於確定空房。

## Phase 4 — 手機遠端狀態與通知（PostgreSQL RPC 程式已建立，待部署）

已選用上海 CloudBase 環境作為 HTTPS 中繼。筆記本與手機各自透過 HTTPS 呼叫 CloudBase PostgreSQL RPC，讀寫不同函數；整個流程不使用常駐雲函數。

- [x] 建立 CloudBase 環境。
- [x] 建立 PostgreSQL 狀態表與兩個受密鑰保護的 RPC 函數程式碼。
- [x] 建立手機靜態狀態頁面。
- [x] 本機監測程式加入背景狀態同步；只傳送狀態、安靜時長和時間戳。
- [x] 使用分離的寫入密鑰與讀取密鑰。
- [ ] 執行資料庫初始化工具並部署手機靜態頁。
- [ ] 在本機建立私有 `cloud_config.json` 並驗證上傳。
- [ ] 用手機移動數據打開狀態頁，驗證輪詢、離線判斷及 5 分鐘安靜提示。
- [ ] 確認校園網規則允許此類 HTTPS 出站通信。
- [ ] 再評估通知功能；目前先完成可靠的狀態查看。

**安全邊界：** 不開放筆記本入站端口，不使用端口映射、VPN 或內網穿透；不傳送音訊、波形、語音或舍友身份資料。

**驗收標準：** 雲端斷線時本機監測仍可工作；資料及憑證最小化；符合校園網規則。若政策不允許，就不啟用遠端同步。

## 全階段資源原則

- CPU：優先 DSP；只有需要時才執行輕量分類器。
- GPU：預設不使用獨立顯卡。
- RAM：只保留短時音訊緩衝及必要模型。
- 磁盤：不持續寫入音訊。
- 網絡：Phase 0–2 本機運行；Phase 4 才評估狀態同步。
- 任何階段都不秘密監測同住者；共享空間感測須先取得同意。

---

## English

This roadmap uses staged acceptance. A phase must pass its tests before the next phase begins.

## Phase 0 — Local sound detection foundation (complete; field accuracy pending)

**Budget target: zero.**

- [x] Create a local Windows monitor.
- [x] Automatically select the Intel WASAPI microphone array.
- [x] Use WebRTC VAD to detect speech activity and estimate normal vs sustained high-volume speech.
- [x] Integrate YAMNet as a local auxiliary analyzer.
- [x] Verify model loading and inference on the laptop; the latest report showed about 3.5 ms inference and zero dropped model frames.
- [x] Compare available microphone input paths and retain Intel WASAPI as the default.
- [x] Add a “return to dorm” hint after five continuous minutes of quiet.
- [ ] When the roommate returns, verify real shouting detection and false alerts during quiet periods.

**Acceptance criteria:** The local audio pipeline runs reliably; only numeric summaries and event times are retained; no audio is recorded or uploaded; the quiet timer resets when the detected acoustic state changes. Real shouting accuracy remains subject to dormitory validation.

## Phase 1 — Real dormitory use validation (waiting for roommate's return)

- [ ] Confirm that quiet, normal speech, and noisy states match actual room conditions.
- [ ] Ensure a short pause does not trigger the “return to dorm” hint.
- [ ] Confirm that five continuous quiet minutes trigger the hint.
- [ ] Adjust only the thresholds shown to cause real false alerts or missed events.

**Acceptance criteria:** Sustained loud shouting is surfaced promptly; brief pauses do not trigger the return hint; long quiet periods produce the hint reliably; monitoring remains lightweight over long runs.

## Phase 2 — Optional dorm-specific model adaptation

Enter this phase only if YAMNet still cannot reliably distinguish the target sounds after dormitory testing.

- [ ] Evaluate whether YAMNet's AudioSet classes cover the actual dormitory sound categories.
- [ ] If needed, fine-tune or add classifier post-processing using appropriately licensed public data or non-identifying acoustic examples collected with housemates' explicit consent.
- [ ] Keep training separate from everyday monitoring; never train continuously on the laptop.
- [ ] Measure per-class precision, recall, false-positive rates, and missed-event rates on held-out tests.
- [ ] Calibrate confidence scores and add unknown / low-confidence handling.

**Acceptance criteria:** Demonstrable improvement on independent tests for the target shouting events; no speaker identification, speech transcription, or raw-audio storage/upload.

## Phase 3 — Human-presence sensing (optional)

Audio classification cannot reliably prove whether a room is occupied. If occupancy is genuinely needed, investigate non-imaging sensors:

- PIR: inexpensive, but may miss a person sitting still for a long time.
- mmWave: can detect small movements, but requires a module, power, an interface, and room-specific testing.

Tasks:

- [ ] Confirm that occupancy information is actually needed.
- [ ] Inform housemates and obtain consent before deployment.
- [ ] Compare module price, datasheet, power, interface, and detection range.
- [ ] Test false positives, missed detections, and sensing range.
- [ ] Return unknown when the sensor is offline or unreliable.

**Acceptance criteria:** Output only occupied, no_presence_detected, or unknown. No personal identification or roommate movement history. No detection is not proof that the room is empty.

## Phase 4 — Remote phone status and notifications

The laptop uses the campus network, while the phone uses mobile data. If campus policy allows it, evaluate status sync through an external service that each device contacts independently over HTTPS.

- [x] Choose CloudBase PostgreSQL HTTP RPC to avoid a continuously running cloud function.
- [x] Add protected status-write and status-read database functions.
- [x] Add a static mobile status page and local background sync.
- [ ] Initialize the database and deploy the static page.
- [ ] Verify phone polling, offline detection, and the five-minute quiet hint.
- [ ] Confirm campus network policy allows outbound HTTPS requests.

**Acceptance criteria:** Local monitoring works when the cloud is unavailable; data and credentials are minimized; campus network rules are respected. Disable remote sync if policy does not allow it.

## Resource principles for all phases

- CPU: prioritize DSP; run a lightweight classifier only when needed.
- GPU: do not use the discrete GPU by default.
- RAM: retain only short audio buffers and the model required for inference.
- Disk: do not continuously write audio.
- Network: keep Phases 0–2 local; evaluate sync only in Phase 4.
- Never monitor housemates secretly. Obtain consent before sensing in shared space.
