# 開發路線與驗收標準 / Roadmap and Acceptance Criteria

**繁體中文優先。English version follows the Chinese documentation.**

## 中文

本路線採逐階段驗收。前一階段通過測試後，才開始下一階段。

## Phase 0 — 本機聲音監測與模型整合（目前階段）

**預算目標：0 元。**

- [x] 建立 Windows 本機監測原型。
- [x] 自動選擇 Intel WASAPI 麥克風陣列。
- [x] 顯示 RMS、Peak、dBFS、波形、DC 偏移及削波。
- [x] 顯示程序 CPU 與 RAM。
- [x] 使用短時記憶體緩衝，不建立錄音檔案。
- [x] 整合 WebRTC VAD 與連續人聲時長追蹤。
- [x] 自動建立聲音事件時間線，支援逐事件標註和「標記此刻」。
- [x] 整合量化 YAMNet 521 類聲音分類器，與 VAD 並行旁路觀察。
- [x] 加入 Intel 麥克風 Windows 音訊介面比較工具。
- [ ] 在實際 Windows 筆記本上確認 LiteRT / YAMNet 成功載入及模型推理。
- [ ] 比較 WASAPI、MME、DirectSound 等輸入路徑，確認 DC 偏移及輸入增益差異。
- [ ] 在實際宿舍環境測試喊叫、普通說話、唱歌、鍵盤、風扇及遊戲音效的 YAMNet 分數。
- [ ] 記錄 YAMNet CPU 推理耗時、RAM、丟幀及整機風扇變化。

**驗收標準：** 本機連續運行穩定；原始音訊不錄製、不保存、不上傳；YAMNet 分類、麥克風輸入品質及 CPU / RAM 負載均完成實機驗證。

## Phase 1 — YAMNet 宿舍校準與聲學穩定性

- [ ] 比較 Intel WASAPI、MME、DirectSound 等輸入路徑，選擇 DC 偏移較低、去 DC RMS 穩定且無削波的介面。
- [ ] 驗證旁邊舍友的大聲喊叫是否對應 YAMNet 的 Shout、Yell 或 Screaming 分數。
- [ ] 檢查普通說話、唱歌、鍵盤、滑鼠、敲桌、遊戲音效、風扇是否造成喊叫誤判。
- [ ] 測量模型在 i5-6300HQ 上的 CPU 耗時、RAM 和連續運行穩定性。
- [ ] 根據實測分數結合 VAD、人聲持續時間與相對聲音強度，設計警報條件。
- [ ] 加入低信心 unknown、時間平滑、遲滯及警報冷卻。

**驗收標準：** 在實際宿舍背景中區分旁邊舍友的大聲喊叫與普通說話、鍵盤、風扇及遊戲聲；有可量化的誤報和漏報紀錄；CPU 與 RAM 可長時間接受；模型分數在完成獨立評估前持續標記為未校準。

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

## Phase 0 — Local acoustic monitoring and model integration (current phase)

**Budget target: zero.**

- [x] Create a local Windows monitoring prototype.
- [x] Automatically select the Intel WASAPI microphone array.
- [x] Display RMS, peak, dBFS, waveform, DC offset, and clipping.
- [x] Display process CPU and RAM.
- [x] Use short in-memory buffers without creating audio recordings.
- [x] Integrate WebRTC VAD and continuous speech-run tracking.
- [x] Add an automatic event timeline, per-event annotations, and a Mark Now function.
- [x] Integrate quantized 521-class YAMNet inference alongside VAD in shadow mode.
- [x] Add a comparison tool for Windows audio interfaces exposed by the Intel microphone.
- [ ] Verify LiteRT / YAMNet model loading and inference on the actual Windows laptop.
- [ ] Compare WASAPI, MME, DirectSound, and other available input paths for DC offset and input-level differences.
- [ ] Test YAMNet scores for shouting, normal speech, singing, keyboard, fan, and game audio in the real dormitory.
- [ ] Record YAMNet CPU time, RAM, dropped frames, and whole-laptop fan behavior.

**Acceptance criteria:** Stable local operation; no raw-audio recording, storage, or upload; YAMNet classification, microphone input quality, and CPU / RAM use validated on the actual laptop.

## Phase 1 — Dormitory YAMNet calibration and acoustic reliability

- [ ] Compare Intel WASAPI, MME, DirectSound, and other available input paths; select the path with stable AC RMS, lower DC offset, and no clipping.
- [ ] Verify whether the nearby roommate's loud shouting is associated with YAMNet Shout, Yell, or Screaming scores.
- [ ] Check confusion between shouting and normal speech, singing, keyboard, mouse, desk knocks, game audio, and the laptop fan.
- [ ] Measure inference time, RAM, and continuous-run stability on the i5-6300HQ laptop.
- [ ] Combine observed YAMNet scores with VAD, speech duration, and relative sound level to design alert conditions.
- [ ] Add low-confidence unknown handling, temporal smoothing, hysteresis, and alert cooldown.

**Acceptance criteria:** Distinguish the nearby roommate's loud shouting from ordinary speech, keyboard, fan, and game audio in the real dormitory; measure false-positive and missed-event rates; maintain acceptable long-run CPU and RAM; clearly label model scores as uncalibrated until independently evaluated.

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
