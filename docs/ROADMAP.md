# 開發路線與驗收標準 / Roadmap and Acceptance Criteria

**本文件屬於 DormMonitor 專案。繁體中文優先；English version follows the Chinese documentation.**

**This document is part of the DormMonitor project. Traditional Chinese is the default; the English version follows.**

## 中文

本文件將工作切成可獨立測試的小步驟。只有前一階段通過驗收，才進入下一階段。Phase 0 程式第一版已提交；目前等待實際筆記本測試。

## Phase 0 — 內置麥克風測試

**成本目標：0 元。**

### 工作項目

- [ ] 檢查 Windows Python 版本。
- [ ] 列出可用錄音設備名稱、通道數與取樣率。
- [ ] 確認內置麥克風並讓使用者選擇設備。
- [ ] 顯示即時 RMS、peak、dBFS。
- [ ] 顯示短時波形與 FFT 頻譜。
- [ ] 處理沒有輸入設備、權限不足、設備忙碌及串流錯誤。
- [ ] 確認原始音訊只在記憶體短暫存在，不寫檔、不上傳。

### 現場測試場景

測試共享空間的聲音前，須先告知同住者並取得同意。測試場景：

1. 房間安靜時的底噪。
2. 使用者在筆記本旁正常說話。
3. 在預期收音距離說話。
4. 以正常音量測試風扇或其他持續噪聲。
5. 測試較大聲的聲音是否造成削波（clipping）。

測試結果以相對電平與頻譜觀察為主，不把軟件讀值宣稱為校準 dB SPL。

### 驗收標準

- 可以選擇正確的內置麥克風。
- 即時讀值連續穩定，沒有持續爆音或大量丟幀。
- 說話與安靜環境之間有可觀察的訊號差異。
- 能看到持續底噪與突然聲音的差異。
- 關閉程序後沒有留下音訊檔案。
- 在本階段不需要網絡連線。

若內置麥克風收音距離不足，先研究 Windows 麥克風設定及筆記本擺放位置；只有證實不足才考慮外接麥克風。

## Phase 1 — 聲音分類

### 工作項目

- [ ] 評估並加入 WebRTC VAD。
- [ ] 使用頻譜特徵輔助標記穩定電流嗡聲。
- [ ] 加入可調閾值與背景底噪校準。
- [ ] 加入連續窗口和遲滯，降低誤報。
- [ ] 提供 unknown 狀態及設備錯誤狀態。
- [ ] 測試語音、風扇、固定嗡聲、敲擊聲等不同輸入。

### 驗收標準

- 可在本機即時輸出 quiet、speech_likely、non_speech_noise、unknown。
- 不將 VAD 結果描述為語音內容或說話者識別。
- 文件能說明已知誤判情況。
- 不保存、不上傳原始音訊。

## Phase 2 — 人體存在感測研究（可選）

此階段不是必做，也不應在未取得同住者知情同意前部署。

### 候選方案

- PIR：成本低、接線簡單，但可能漏掉靜止坐著的人。
- mmWave：可檢測微小動作，但需額外模組、供電與介面，且需要現場調試。

### 工作項目

- [ ] 先確認是否確實需要「有人／未檢測到人」資訊。
- [ ] 確認同住者知情並同意感測器位置及用途。
- [ ] 比較模組價格、技術文件、介面、供電與退貨條件。
- [ ] 只有購買後才做實際檢測範圍與誤報測試。
- [ ] 未檢測到人不等同於百分之百確認空房。

### 驗收標準

- 系統可輸出 occupied、no_presence、unknown。
- 感測器離線或結果不穩時顯示 unknown。
- 不使用影像、不識別個人、不產生舍友行蹤檔案。

## Phase 3 — 跨網絡狀態同步

### 設計

筆記本在校園網，手機在移動網絡。兩端各自主動向外部 HTTPS 服務通信，由外部服務交換狀態摘要。這不是流量轉移；筆記本不需要手機熱點，手機也不需要加入校園 Wi-Fi。

### 工作項目

- [ ] 先確認學校校園網使用規則。
- [ ] 確認候選服務可從校園網與手機網絡訪問。
- [ ] 評估免費額度、可用性、資料保存與隱私政策。
- [ ] 使用環境變數保存 token，不把密鑰提交到 Git。
- [ ] 只同步狀態摘要，不同步音訊。
- [ ] 加入斷線重試、請求超時及最後更新時間。

### 網絡限制

- 只考慮普通 HTTPS 出站連線。
- 不開放筆記本入站端口。
- 不配置端口映射、VPN、反向隧道或內網穿透。
- 不嘗試規避校園網認證、監控或存取限制。
- 即使通信量很小，也必須遵守校方規定；若政策不允許，就不啟用同步。

## Phase 4 — 手機狀態頁面與通知

### 工作項目

- [ ] 手機可查看最新聲音狀態。
- [ ] 如存在感測器已通過測試，獨立顯示存在狀態。
- [ ] 顯示最後同步時間及設備離線提示。
- [ ] 安靜或吵鬧狀態持續達設定時間才通知。
- [ ] 加入通知冷卻時間與免打擾設定。
- [ ] 雲端不可用時不影響本機監測。

### 最終使用情境

使用者在宿舍外用手機查看聲音狀態、語音活動跡象、（如有）存在感測器狀態，以及數據是否新鮮。系統只提供決策參考，不承諾百分之百預測舍友何時回來。

---

## English

This roadmap divides the work into independently testable steps. A phase should pass its acceptance criteria before the project moves to the next phase. The first Phase 0 implementation has been committed and is awaiting testing on the actual laptop.

## Phase 0 — Built-in microphone test

**Target cost: zero.**

### Tasks

- [ ] Check the installed Python version on Windows.
- [ ] List available recording devices, channel counts, and sample rates.
- [ ] Identify the built-in microphone and allow the user to select it.
- [ ] Display live RMS, peak, and dBFS.
- [ ] Display a short waveform and FFT spectrum.
- [ ] Handle missing input devices, permission errors, busy devices, and stream errors.
- [ ] Verify that raw audio exists only briefly in memory and is never written or uploaded.

### Real-world test scenarios

Before testing sounds in a shared room, inform housemates and obtain their consent. Test:

1. The room's background noise while quiet.
2. The user speaking near the laptop.
3. Speech at the expected microphone distance.
4. Fan or other continuous background noise at a normal level.
5. Whether louder sounds cause clipping.

Use relative levels and spectrum inspection. Do not describe software readings as calibrated dB SPL.

### Acceptance criteria

- The correct built-in microphone can be selected.
- Live readings remain stable without persistent distortion or excessive dropped frames.
- Speech and silence show an observable signal difference.
- Continuous background noise can be distinguished visually from sudden sounds.
- No audio file remains after the program exits.
- No network connection is needed in this phase.

If the built-in microphone's range is insufficient, first test Windows input settings and laptop placement. Consider an external microphone only after the limitation is demonstrated.

## Phase 1 — Audio classification

### Tasks

- [ ] Evaluate and integrate WebRTC VAD.
- [ ] Use spectral features to help flag stable electrical hum.
- [ ] Add adjustable thresholds and background-noise calibration.
- [ ] Add consecutive windows and hysteresis to reduce false alerts.
- [ ] Provide an unknown state and clear device-error states.
- [ ] Test speech, fan noise, stable hum, impacts, and other inputs.

### Acceptance criteria

- The local application can output quiet, speech_likely, non_speech_noise, and unknown in real time.
- VAD output is never described as speech transcription or speaker identification.
- Known failure cases are documented.
- Raw audio is neither stored nor uploaded.

## Phase 2 — Human-presence sensor research (optional)

This phase is not mandatory. Do not deploy a sensor in shared space without housemates' informed consent.

### Candidates

- PIR: low cost and simple wiring, but may miss a person sitting still.
- mmWave: can detect small movements, but requires an additional module, power, an interface, and room-specific testing.

### Tasks

- [ ] Confirm that an occupancy signal is actually needed.
- [ ] Obtain housemates' agreement on sensor placement and purpose.
- [ ] Compare module price, documentation, interface, power, and return policy.
- [ ] Test real detection range and false positives only after a purchase is justified.
- [ ] Treat no detection as something other than proof of an empty room.

### Acceptance criteria

- The system can output occupied, no_presence, and unknown.
- An offline or unreliable sensor produces unknown.
- No imagery, personal identification, or roommate movement history is created.

## Phase 3 — Cross-network status sync

### Design

The laptop uses the campus network and the phone uses mobile data. Each device independently communicates with an external HTTPS service, which relays status summaries. This is not traffic forwarding: the laptop does not need the phone's hotspot, and the phone does not need to join campus Wi-Fi.

### Tasks

- [ ] Check campus network usage rules first.
- [ ] Confirm that a candidate service is reachable from both the campus network and mobile data.
- [ ] Review free-tier limits, availability, retention, and privacy terms.
- [ ] Store tokens in environment variables; never commit secrets to Git.
- [ ] Sync status summaries only, never audio.
- [ ] Add reconnect handling, request timeouts, and a last-update timestamp.

### Network restrictions

- Consider outbound HTTPS only.
- Do not expose an inbound laptop port.
- Do not configure port forwarding, VPNs, reverse tunnels, or tunneling.
- Do not attempt to bypass campus authentication, monitoring, or access controls.
- Even low-volume traffic must comply with campus rules. Disable sync if policy does not allow it.

## Phase 4 — Mobile status page and notifications

### Tasks

- [ ] View the latest audio state on a phone.
- [ ] Show occupancy separately only if a sensor has passed testing.
- [ ] Show last-sync time and device-offline warnings.
- [ ] Notify only after a quiet or noisy state persists for a configured duration.
- [ ] Add notification cooldown and do-not-disturb settings.
- [ ] Keep local monitoring functional when the cloud is unavailable.

### Final user scenario

While away from the dormitory, the user can check the current audio state, likely speech activity, an approved presence sensor's state if installed, and whether the data is fresh. The system provides decision support; it does not promise to predict exactly when a roommate will return.
