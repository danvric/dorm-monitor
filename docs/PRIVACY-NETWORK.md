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
6. 啟用遠端查看後，只允許手機讀取狀態、安靜時長和時間戳；不向外傳送音訊或音訊分類細節。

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

### 6.1 連線方式

宿舍電腦連校園網，手機使用 4G／5G。兩者不在同一個區域網路，因此使用 cpolar 建立一條受控的 HTTP 隧道：

- DormMonitor 在電腦本機啟動 HTTP 狀態服務，只監聽 `127.0.0.1:8765`。
- cpolar 將外部 HTTPS 請求轉發到這個本機埠。
- 手機打開隧道 HTTPS 網址，輸入本機生成的讀取碼，再讀取目前狀態。
- 程式只返回監測狀態、安靜時長和時間戳。

不需要資料庫、雲端狀態同步函數、路由器端口映射或手機熱點。

### 6.2 暴露範圍與安全

- cpolar 只應映射 `8765` 的 DormMonitor 狀態服務。絕不可映射 cpolar 管理介面 `9200`、Windows 遠端桌面或其他本機服務。
- 狀態 API 使用本機生成的高強度讀取碼；讀取碼保存在根目錄 `remote_key.txt`，並由 Git 忽略。
- API 為唯讀，只返回有限狀態欄位；不提供控制監測程式、讀取檔案或執行命令的接口。
- 原始音訊與 YAMNet 推理始終留在本機；不錄音、不上傳音訊、波形、語音或說話者資料。
- cpolar 會承載手機與電腦之間的隧道流量，因此狀態請求會經過其網絡服務；應使用 HTTPS 網址並妥善保管讀取碼。

### 6.3 校園網規則

內網穿透會建立從外部訪問宿舍電腦本機服務的通道。使用前需要確認校園網規則是否允許這類連線。不得藉此規避校園網認證、安全策略或存取限制；若校方政策不允許，就停用 cpolar 隧道，繼續使用本機監測。

## 7. 決策紀錄

### DEC-001：先測內置麥克風，不先買硬件

理由：目前尚不知道內置麥克風的收音距離、底噪及自動增益表現。先做零成本測試，避免不必要支出。

### DEC-002：不用攝像頭

理由：本項目只需要有限的環境狀態，不需要影像；攝像頭會增加共享空間的隱私風險。

### DEC-003：聲音和人體存在分開判斷

理由：安靜不代表空房；有聲音也不代表有人。只有專門的存在感測器才能提供額外的佔用資訊，而且也有誤差。

### DEC-004：先本機，再開放單一狀態入口

理由：聲音分析始終在本機進行；遠端功能只提供經讀取碼保護的唯讀狀態頁。

### DEC-005：只映射 DormMonitor 專用埠

理由：將暴露範圍限制在 `127.0.0.1:8765`，不公開管理介面、桌面或其他本機服務；仍須服從校方網絡規則。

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
6. When remote access is enabled, the phone can read only the current state, quiet duration, and timestamp. Audio and detailed audio classifications are never sent.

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

### 6.1 Connection method

The dormitory laptop uses the campus network; the phone uses 4G/5G. They are not on the same LAN, so cpolar provides a controlled HTTP tunnel:

- DormMonitor starts a local HTTP status service bound only to `127.0.0.1:8765`.
- cpolar forwards external HTTPS requests to that local port.
- The phone opens the tunnel's HTTPS URL, enters the locally generated read key, and retrieves the current status.
- The service returns only the monitoring state, quiet duration, and timestamp.

No database, cloud status-sync function, router port forwarding, or phone hotspot is required.

### 6.2 Exposure and security boundary

- cpolar should expose only the DormMonitor service on port `8765`. Never expose the cpolar management interface on `9200`, Windows Remote Desktop, or any other local service.
- The status API requires a strong locally generated read key. It is stored in the repository root as `remote_key.txt` and ignored by Git.
- The API is read-only and returns a small set of status fields. It cannot control the monitor, read files, or execute commands.
- Raw audio and YAMNet inference remain local. No audio, waveform, speech, or speaker data is recorded or uploaded.
- cpolar carries the tunnel traffic between the phone and laptop. Use the HTTPS URL and keep the read key private.

### 6.3 Campus network policy

An inbound tunnel makes a local laptop service reachable from outside the campus network. Confirm that campus policy permits this type of connection before enabling it. Do not use the tunnel to bypass campus authentication, security policies, or access restrictions. If campus policy does not allow it, disable the cpolar tunnel and continue using local monitoring.

## 7. Decision records

### DEC-001: Test the built-in microphone before buying hardware

Reason: Its effective range, noise floor, and automatic gain behavior are not yet known. A zero-cost test avoids unnecessary spending.

### DEC-002: Do not use cameras

Reason: The project needs limited environmental state, not imagery. A camera would add privacy risk in a shared living space.

### DEC-003: Keep audio state and human presence separate

Reason: Quiet does not mean empty, and sound does not prove someone is present. A dedicated presence sensor can provide an additional occupancy signal, but it can also be wrong.

### DEC-004: Local monitoring first, one remote status endpoint second

Reason: Audio analysis remains local; remote access exposes only a read-only status page protected by a local read key.

### DEC-005: Expose only the dedicated DormMonitor port

Reason: Limit exposure to `127.0.0.1:8765`; do not publish the management interface, desktop, or other local services. Campus network policy still applies.
