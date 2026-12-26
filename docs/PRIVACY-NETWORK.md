# 隱私與網絡設計決策 / Privacy and Network Decisions

**繁體中文優先。English version follows the Chinese documentation.**

## 中文

## 1. 隱私原則

DormMonitor 的目的是幫助使用者了解宿舍環境是否適合工作，不是監視或識別舍友。

共享宿舍是他人也生活其中的空間。即使程式不保存錄音，麥克風即時分析仍然屬於環境感測。部署前必須清楚告知同住者監測內容、感測器位置、處理方式與用途，並取得同意；若有人反對，不應在共享空間部署該感測器。

## 2. 明確禁止的功能

- 隱藏攝像頭或紅外攝像頭監控。
- 偷偷錄音、保存或上傳音訊。
- 語音轉文字、語音內容分析或說話者識別。
- 追蹤特定舍友的身份、行蹤、作息或回宿舍時間。
- 透過 Wi-Fi 探測、抓包或其他方式識別舍友的個人設備。
- 規避校園網認證、安全策略或存取限制。

## 3. 音訊資料最小化

預設流程：

1. 音訊由筆記本內置麥克風輸入。
2. 只在本機記憶體中短暫處理。
3. 計算 RMS、peak、VAD 結果及 YAMNet 521 類聲音分類分數。
4. 原始音訊窗口只在記憶體中短暫保留，供 VAD 與本機 YAMNet 推理使用；推理後不寫入檔案、不放入日誌。事件時間、分類分數和數值摘要只保留在本次程序的記憶體中。
5. 使用者主動複製報告時，才將數值摘要與事件時間放入剪貼簿；程序關閉後不保留本機歷史檔案。
6. 若未來啟用雲端，只傳送必要的分類狀態與時間戳。

預設測試不錄音。任何例外測試若需要錄製樣本，必須另行取得涉及人員的明確同意，並設置清楚的保存和刪除期限。

## 4. 聲音判斷的限制

- RMS／peak 反映數碼訊號大小，不等於校準後的真實聲壓。
- 自動增益控制、降噪、麥克風位置及驅動設定會影響讀值。
- VAD 判斷的是語音活動可能性，不是說話者身份，也不是內容識別。
- 電視、影片、隔壁房間聲音等可能被 VAD 判斷為 speech_likely。
- YAMNet 的 AudioSet 類別分數尚未針對宿舍環境校準；遊戲音效、唱歌、鍵盤和風扇也可能被分錯類。

因此系統必須顯示不確定性，不能給使用者虛假的「有人／沒人」保證。

## 5. 人體存在感測

若未來加入 mmWave 或 PIR：

- 部署前告知同住者並取得同意。
- 僅檢測空間存在狀態，不推斷個人身份。
- 不記錄個別舍友的出入時間或長期作息。
- 傳感器未檢測到人只表示 no_presence_detected，不代表絕對空房。
- 感測器位置與範圍要避免超出宿舍範圍。

## 6. 校園網與手機流量

### 6.1 不是流量轉移

電腦使用校園網，手機使用移動數據。兩台設備分別連接互聯網服務：

- 電腦主動發出 HTTPS 請求。
- 手機主動發出 HTTPS 請求。
- 外部服務交換少量狀態資料。

不使用手機熱點、不建立網絡橋接，也不把手機流量「轉」給電腦。HTTPS 請求只會消耗各自當前網絡的少量流量。

### 6.2 不代表校園網必然允許

普通 HTTPS 出站通信是常見網絡方式，但不能據此斷言學校不會限制或記錄連線。校園網的實際規則、出口策略與可訪問服務尚未核實。

因此：

- 在確認校園網使用規則前，保持 Phase 0／Phase 1 離線本機模式。
- 不打開入站端口，不提供外網直接連入筆記本的功能。
- 不使用 VPN、端口映射、反向隧道或內網穿透。
- 不繞過校園網登入、流量或安全管制。
- 若校方規定不允許自動化外部通信，停用雲端同步。

### 6.3 雲端資料最小化

雲端方案確定後，預期只傳送：

- 隨機設備識別碼（非學號、姓名或電腦名稱）。
- 聲音狀態分類。
- 可選的音量相對值。
- 可選的存在狀態（僅在感測器獲准並部署後）。
- 時間戳及設備在線狀態。

不得傳送原始音訊、波形、文字轉錄或舍友身份資料。憑證放在本機環境變數或安全設定中，不提交到 Git。

## 7. 決策紀錄

### DEC-001：先測內置麥克風，不先買硬件

理由：目前尚不知道內置麥克風的收音距離、底噪及自動增益表現。先做零成本測試，避免不必要支出。

### DEC-002：不用攝像頭

理由：本項目只需要有限的環境狀態，不需要影像；攝像頭會增加共享空間的隱私風險。

### DEC-003：聲音和人體存在分開判斷

理由：安靜不代表空房；有聲音也不代表有人。只有專門的存在感測器才能提供額外的佔用資訊，而且也有誤差。

### DEC-004：先本機，後雲端

理由：校園網規則和外部服務可用性尚未確認。先確保離線本機功能可用，雲端只作可選擴展。

### DEC-005：只考慮普通 HTTPS 出站通信

理由：不要求外部直接連入宿舍筆記本，也不需要調整校園網設備。此設計仍須服從校方規則，不代表獲得校方許可。

---

## English

## 1. Privacy principles

DormMonitor exists to help the user understand whether the dormitory environment is suitable for focused work. It is not intended to watch or identify roommates.

A shared dormitory is also other people's living space. Even when no recording is saved, real-time microphone analysis is still environmental sensing. Before deployment, housemates must be clearly informed about what is sensed, sensor placement, processing, and purpose, and must consent. If someone objects, do not deploy that sensor in the shared space.

## 2. Explicitly prohibited features

- Hidden camera or infrared-camera surveillance.
- Secretly recording, storing, or uploading audio.
- Speech transcription, speech-content analysis, or speaker identification.
- Tracking a particular roommate's identity, movements, routine, or return times.
- Identifying roommates' personal devices through Wi-Fi probing, packet capture, or similar methods.
- Bypassing campus authentication, security policies, or access restrictions.

## 3. Audio data minimization

Default workflow:

1. Audio comes from the laptop's built-in microphone.
2. It is processed briefly in local memory only.
3. RMS, peak, VAD output, and YAMNet 521-class sound-event scores are calculated.
4. Short raw-audio windows remain only briefly in memory for VAD and local YAMNet inference. They are not written to files or logs; event timestamps, class scores, and numeric summaries remain only in the current process memory.
5. The user must explicitly copy a report before numerical summaries and event timestamps are placed on the clipboard. No local history file remains after the process closes.
6. If cloud sync is enabled in the future, only necessary state classifications and timestamps are sent.

Default testing does not record audio. Any exceptional test that requires sample recordings needs separate explicit consent from everyone involved, along with a clear retention and deletion period.

## 4. Limits of audio classification

- RMS/peak measure digital signal level, not calibrated sound pressure.
- Automatic gain control, noise suppression, microphone placement, and driver settings affect readings.
- VAD estimates speech activity; it does not identify speakers or interpret content.
- TV, videos, and sounds from another room may be classified as speech_likely by VAD.
- YAMNet AudioSet class scores are not yet calibrated for the dormitory; game audio, singing, keyboard sounds, and fan noise may also be misclassified.

The application must expose uncertainty and must not give a false guarantee that someone is or is not in the room.

## 5. Human-presence sensing

If mmWave or PIR is added later:

- Inform housemates and obtain consent before deployment.
- Detect room-level presence only; do not infer personal identity.
- Do not record individual roommates' entry/exit times or long-term routines.
- A sensor reporting no detection means no_presence_detected, not absolute proof that the room is empty.
- Keep sensor placement and range within the dormitory area.

## 6. Campus network and mobile data

### 6.1 This is not traffic forwarding

The laptop uses the campus network, while the phone uses mobile data. Each device independently connects to an internet service:

- The laptop sends outbound HTTPS requests.
- The phone sends its own HTTPS requests.
- An external service exchanges small status updates.

No phone hotspot or network bridge is used, and mobile data is not forwarded to the laptop. Each HTTPS request consumes a small amount of data on the network currently used by that device.

### 6.2 This does not guarantee campus-network permission

Outbound HTTPS is common, but that does not prove that a school will permit or refrain from logging a connection. The actual campus network rules, egress policies, and reachable services have not yet been verified.

Therefore:

- Keep Phases 0 and 1 fully local and offline until campus network rules are confirmed.
- Do not open inbound ports or allow direct external connections to the laptop.
- Do not use VPNs, port forwarding, reverse tunnels, or tunneling.
- Do not bypass campus login, traffic, or security controls.
- Disable cloud sync if campus policy does not permit automated external communication.

### 6.3 Cloud data minimization

Once a cloud provider is selected, the intended payload contains only:

- A random device identifier (not a student ID, name, or computer name).
- Audio-state classification.
- Optional relative audio level.
- Optional occupancy state, only after an approved sensor is deployed.
- Timestamp and device-online status.

Never send raw audio, waveforms, transcripts, or roommate identity data. Store credentials in local environment variables or secure settings; never commit them to Git.

## 7. Decision records

### DEC-001: Test the built-in microphone before buying hardware

Reason: Its effective range, noise floor, and automatic gain behavior are not yet known. A zero-cost test avoids unnecessary spending.

### DEC-002: Do not use cameras

Reason: The project needs limited environmental state, not imagery. A camera would add privacy risk in a shared living space.

### DEC-003: Keep audio state and human presence separate

Reason: Quiet does not mean empty, and sound does not prove someone is present. A dedicated presence sensor can provide an additional occupancy signal, but it can also be wrong.

### DEC-004: Local first, cloud later

Reason: Campus network rules and external-service availability have not been verified. Make offline local monitoring work first; cloud sync remains an optional extension.

### DEC-005: Consider outbound HTTPS only

Reason: The design does not require external devices to connect directly to the dormitory laptop or require changes to campus network equipment. This design must still comply with campus policy and does not imply campus approval.
