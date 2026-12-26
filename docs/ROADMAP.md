# 開發路線與驗收標準 / Roadmap and Acceptance Criteria

**繁體中文優先。English version follows the Chinese documentation.**

## 中文

本路線採逐階段驗收。前一階段通過測試後，才開始下一階段。

## Phase 0 — 內置麥克風診斷（目前階段）

**預算目標：0 元。**

- [x] 建立 Windows 本機診斷原型。
- [x] 列出並選擇音訊輸入設備。
- [x] 顯示 RMS、Peak、dBFS、波形及 FFT 頻譜。
- [x] 顯示程序 CPU 與 RAM。
- [x] 使用短時記憶體緩衝，不建立錄音檔案。
- [x] 整合初步 WebRTC VAD，連續估計人聲活動。
- [x] 自動建立安靜、一般人聲、高音量人聲及其他噪音的事件時間線。
- [x] 自動統計各狀態持續時間，支援複製數值報告。
- [ ] 在實際 Windows 筆記本上確認內置麥克風收音及事件時間線。
- [ ] 在實際宿舍聲學環境中測試漏報、誤報及高音量人聲判斷。
- [ ] 觀察 CPU、RAM、丟棄區塊及風扇變化。

**驗收標準：** 能連續自動記錄聲音狀態，不依賴使用者即時按鍵；在真實宿舍環境中具有可接受的事件檢出表現；資源消耗可接受；不錄音、不保存或上傳原始音訊。

## Phase 1 — 聲學判斷校準與穩定性

- [ ] 根據實測資料校準背景噪聲基線及高音量判斷閾值。
- [ ] 改善一般人聲與高音量人聲的區分。
- [ ] 測試遊戲音效、音樂、影片及風扇造成的誤報。
- [ ] 調整時間平滑與遲滯，兼顧即時性及誤報控制。
- [ ] 完善低置信度、設備錯誤及丟失音訊區塊的 unknown 狀態。

**驗收標準：** 本機可穩定輸出安靜、疑似人聲、高音量人聲、其他噪音及未知狀態；狀態時間線能反映實際環境變化；不識別說話者、不轉錄語音；不保存或上傳原始音訊。

## Phase 2 — 輕量機器學習聲音分類

只有在 Phase 1 不足以區分所需聲音類別時才進入此階段。

預計類別包括：

- Quiet（安靜）
- Normal Speech（普通說話）
- Loud Speech（大聲說話）
- Shouting（喊叫）
- Mechanical Noise（機械／電器噪聲）
- Other Noise（其他噪聲）
- Unknown（不確定）

工作項目：

- [ ] 先評估現有輕量預訓練聲音分類模型。
- [ ] 比較模型大小、CPU 推理速度、記憶體需求及授權。
- [ ] 如有必要，使用授權合適的公開資料或經明確同意收集的非識別性樣本微調。
- [ ] 將訓練與日常監測分離；訓練不在筆記本背景常駐執行。
- [ ] 對模型輸出做獨立測試及概率校準。
- [ ] 加入時間平滑及低置信度 unknown 處理。

**驗收標準：** 在實際宿舍背景聲中有可量化的分類表現；推理資源消耗符合低負載目標；顯示的是經校準或明確標記為未校準的信心分數，而不是虛假的真實概率。不得做說話者識別或秘密錄音。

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

## Phase 4 — 手機遠端狀態與通知

筆記本使用校園網、手機使用移動數據。未來如校園網政策允許，可評估雙方分別主動連接外部服務的 HTTPS 狀態同步。

- [ ] 先確認校園網使用規則。
- [ ] 評估可從校園網和移動網絡訪問的服務。
- [ ] 只傳送必要狀態摘要，不傳送音訊或波形。
- [ ] 不開放筆記本入站端口，不使用端口映射、VPN 或內網穿透。
- [ ] 加入手機狀態頁、最後更新時間、離線提示及通知冷卻時間。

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

## Phase 0 — Built-in microphone diagnostics (current phase)

**Budget target: zero.**

- [x] Create a local Windows diagnostic prototype.
- [x] List and select audio input devices.
- [x] Display RMS, peak, dBFS, waveform, and FFT spectrum.
- [x] Display process CPU and RAM usage.
- [x] Use short in-memory buffers without creating audio recordings.
- [x] Integrate preliminary WebRTC VAD for continuous speech-activity estimation.
- [x] Automatically segment quiet, normal speech, high-volume speech, and other-noise events.
- [x] Track time spent in each state and copy a numerical event report.
- [ ] Verify microphone capture and the event timeline on the actual Windows laptop.
- [ ] Test missed events, false positives, and high-volume speech estimates in the real dormitory environment.
- [ ] Observe CPU, RAM, dropped blocks, and fan behavior.

**Acceptance criteria:** Automatically track acoustic states without requiring the user to mark events in real time; achieve acceptable event-detection performance in the real dormitory environment; maintain acceptable resource use; never record, store, or upload raw audio.

## Phase 1 — Acoustic calibration and reliability

- [ ] Calibrate the background-noise baseline and high-volume thresholds using observed conditions.
- [ ] Improve the distinction between ordinary and high-volume speech.
- [ ] Test false positives caused by game effects, music, videos, and fans.
- [ ] Tune temporal smoothing and hysteresis to balance responsiveness and false alarms.
- [ ] Improve unknown states for low confidence, device errors, and dropped audio blocks.

**Acceptance criteria:** Stable local states for quiet, likely speech, high-volume speech, other noise, and unknown; an event timeline that reflects real environmental changes; no speaker identification or transcription; no raw-audio storage or upload.

## Phase 2 — Lightweight machine-learning sound classification

Start this phase only if Phase 1 cannot distinguish the sound categories the project actually needs.

Expected categories:

- Quiet
- Normal Speech
- Loud Speech
- Shouting
- Mechanical Noise
- Other Noise
- Unknown

Tasks:

- [ ] Evaluate existing lightweight pretrained audio-classification models.
- [ ] Compare model size, CPU inference speed, memory requirements, and license.
- [ ] If necessary, fine-tune using appropriately licensed public data or non-identifying samples collected with explicit consent.
- [ ] Separate training from everyday monitoring; model training must not run continuously in the laptop background.
- [ ] Evaluate on held-out data and calibrate model probabilities.
- [ ] Add temporal smoothing and an unknown state for low-confidence results.

**Acceptance criteria:** Measurable classification performance in realistic dormitory background audio; inference resource use meets the low-load target; outputs are calibrated probabilities or clearly labeled uncalibrated confidence scores. No speaker identification or secret recording.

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

- [ ] Check campus network rules first.
- [ ] Evaluate a service reachable from both campus and mobile networks.
- [ ] Send only necessary status summaries, never audio or waveforms.
- [ ] Do not expose an inbound laptop port or use port forwarding, VPNs, or tunneling.
- [ ] Add a mobile status page, last-update time, offline indication, and notification cooldown.

**Acceptance criteria:** Local monitoring works when the cloud is unavailable; data and credentials are minimized; campus network rules are respected. Disable remote sync if policy does not allow it.

## Resource principles for all phases

- CPU: prioritize DSP; run a lightweight classifier only when needed.
- GPU: do not use the discrete GPU by default.
- RAM: retain only short audio buffers and the model required for inference.
- Disk: do not continuously write audio.
- Network: keep Phases 0–2 local; evaluate sync only in Phase 4.
- Never monitor housemates secretly. Obtain consent before sensing in shared space.
