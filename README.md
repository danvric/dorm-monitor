# DormMonitor｜宿舍環境狀態監測

**預設語言：繁體中文。本文同時提供完整英文版本。**
**Default language: Traditional Chinese. A complete English version follows.**

DormMonitor 是一個低成本、自行製作的宿舍環境狀態監測項目。目標是在離開宿舍工作時，透過手機了解房間是否安靜；若未來加入經同住者知情同意的適當存在感測器，再輔助判斷房間是否有人。

**核心原則：先用現有 Windows 筆記本完成零成本驗證，再決定是否購買硬件。**

## 中文文件

### 已確定的方向

- 平台：Windows 筆記本。
- 第一個輸入設備：筆記本內置麥克風。
- 第一階段不買硬件、不使用雲端、不需要網絡。
- 麥克風音訊只在本機即時分析；不錄音、不保存原始音訊、不把音訊傳到網絡。
- 不使用攝像頭或紅外攝像頭。
- 聲音狀態與人體存在狀態是兩個獨立維度；安靜不代表宿舍沒有人。
- 只有技術測試通過、同住者知情同意，並確認校園網規則後，才考慮額外感測器或雲端通知。

### 項目狀態

**Phase 0 第一版已提交，等待在 Windows 筆記本上實測。**

已提供內置麥克風診斷窗口、即時 RMS／Peak、波形、FFT 頻譜及程序 CPU／RAM 讀值。尚未加入 VAD、機器學習分類、人體存在感測或雲端同步。

### 開發階段

#### Phase 0 — 麥克風可行性測試（零成本）

建立 Windows 本機測試程序：

1. 列出可用音訊輸入設備，確認筆記本內置麥克風。
2. 顯示即時音量、峰值、相對底噪與波形。
3. 顯示頻譜，觀察固定頻率嗡聲、風扇聲與人聲的差異。
4. 測試安靜環境、正常說話、預期距離的人聲及持續背景噪聲。
5. 不保存或上傳任何音訊。

讀值使用數碼音訊相對電平（例如 dBFS），不是經校準的真實聲壓 dB SPL。Windows 自動增益控制、降噪、麥克風位置及驅動程式都會影響數值。

#### Phase 1 — 聲音狀態判斷

只有在 Phase 0 確認收音足夠後才加入 RMS／峰值、頻譜特徵、語音活動檢測（VAD）、時間平滑與遲滯。VAD 只判斷片段是否「像語音」，不識別說話者或語音內容，也不能保證把人聲與所有電器噪聲準確分開。判斷不可靠時必須保留「未知」狀態。

#### Phase 2 — 人體存在判斷（可選，先不購買）

聲音無法可靠判斷房間是否有人。若後續確實需要存在狀態，先研究非成像感測器，例如 mmWave 毫米波存在感測器。PIR 紅外線人體感應器通常較便宜，但可能漏掉長時間坐著不動的人；mmWave 也需要現場測試。

**共享宿舍的任何存在感測或聲音監測，都必須透明告知同住者並取得同意。不得秘密安裝或用來識別、追蹤特定舍友。** 攝像頭不屬於本項目的預設方案。

#### Phase 3 — 手機查看與通知

筆記本使用校園網、手機使用移動數據，兩者不在同一局域網。後期可評估設備各自主動連接外部 HTTPS 服務的雲端中轉方式。筆記本只上傳低頻率、低流量的狀態摘要；手機透過自己的移動網絡讀取狀態或接收通知。不需要手機熱點，不開放筆記本入站端口，不做端口映射、VPN 或內網穿透，也不傳送音訊或波形。

雲端服務尚未選定。實作前必須先確認校園網規定、服務可達性、服務條款及資料保存政策。普通 HTTPS 出站連線不代表自動獲得校方許可。

#### Phase 4 — 儀表板與自啟動

後續可能加入手機友好的狀態頁面、最近更新時間、設備連線狀態、聲音狀態、（如有獲准的存在感測器）獨立存在狀態，以及 Windows 登入後自動啟動。

### 狀態定義

| 維度 | 狀態 | 含義 |
|---|---|---|
| 聲音 | Quiet | 在目前校準條件下較安靜 |
| 聲音 | Speech likely | VAD 判斷片段可能含語音 |
| 聲音 | Non-speech noise | 有明顯聲音，但不像語音 |
| 聲音 | Unknown | 設備不可用或判斷不可靠 |
| 存在 | Occupied | 存在感測器檢測到有人 |
| 存在 | No presence detected | 感測器目前未檢測到人，不等於百分之百無人 |
| 存在 | Unknown | 尚未安裝感測器、感測器離線或結果不可靠 |

沒有存在感測器時，系統不得顯示「確定空宿舍」。

### 預期技術選型

- Python：Windows 本機程序。
- sounddevice / PortAudio：讀取麥克風輸入。
- NumPy：音訊數值與 RMS 計算。
- SciPy：需要時作頻譜分析。
- WebRTC VAD：Phase 1 評估語音活動檢測。
- 本機 Web UI：核心功能穩定後再選擇輕量方案。

第一階段不引入資料庫、Docker、雲端伺服器或外接硬件。

### 預算原則

- Phase 0、Phase 1：目標成本 0 元。
- 只有測試證明內置麥克風不足，才評估廉價 USB 麥克風。
- 只有聲音狀態無法滿足需求，且同住者同意後，才評估存在感測器。
- 雲端服務優先評估免費方案，但不假設免費服務永久可用。

### 隱私與網絡底線

1. 不錄製、不保存、不上傳原始音訊。
2. 不進行語音轉文字、說話者識別或個人追蹤。
3. 不秘密監測同住者；共享空間部署前先告知並取得同意。
4. 網絡階段只傳送必要的狀態摘要，使用 HTTPS。
5. 不在程式碼庫提交 API Token、密碼或個人憑證。
6. 校園網規則未確認前，不部署雲端同步或任何穿透方案。

### 文件

- [系統架構與技術細節](docs/ARCHITECTURE.md)
- [開發路線與驗收標準](docs/ROADMAP.md)
- [Phase 0 測試指南](docs/PHASE0-TESTING.md)
- [隱私與網絡設計決策](docs/PRIVACY-NETWORK.md)

---

## English Documentation

DormMonitor is a low-cost, do-it-yourself dormitory environment monitoring project. Its goal is to let the user check whether the room is quiet while working elsewhere. A separate occupancy signal may be added later through an appropriate sensor, transparently deployed with the consent of housemates.

**Core principle: validate the idea with the existing Windows laptop at zero cost before buying hardware.**

### Confirmed decisions

- Platform: Windows laptop.
- First input device: the laptop's built-in microphone.
- Phase 0 requires no hardware purchases, cloud services, or network access.
- Audio is analyzed locally in real time. Raw audio is not recorded, stored, or transmitted.
- No camera or infrared camera is planned.
- Audio state and human-presence state are separate dimensions. A quiet room does not prove that the room is empty.
- Additional sensors or cloud notifications will only be considered after technical validation, informed consent from housemates, and a review of campus network rules.

### Project status

**The first Phase 0 prototype has been committed and is awaiting a real test on the Windows laptop.**

It provides a built-in microphone diagnostic window, live RMS/peak levels, waveform, FFT spectrum, and process CPU/RAM readings. VAD, machine-learning classification, occupancy sensing, and cloud sync have not been added.

### Development phases

#### Phase 0 — Microphone feasibility test (zero cost)

Build a local Windows diagnostic tool that lists available audio input devices, identifies the built-in microphone, displays live level/peak/noise floor/waveform/spectrum, and tests silence, normal speech, speech at the expected distance, and continuous background noise. It must not save or upload audio.

Measurements will use digital relative levels such as dBFS, not calibrated sound-pressure level (dB SPL). Windows automatic gain control, noise suppression, microphone placement, and drivers can affect readings.

#### Phase 1 — Audio-state classification

Only after Phase 0 confirms adequate capture, add RMS/peak levels, spectral features, Voice Activity Detection (VAD), temporal smoothing, and hysteresis. VAD estimates whether a segment resembles speech; it does not identify speakers or understand speech content. Unreliable results must remain unknown.

#### Phase 2 — Human-presence detection (optional; no purchase yet)

Audio alone cannot reliably determine whether a room is occupied. If occupancy information is still needed, investigate non-imaging sensors such as mmWave presence sensors. PIR infrared motion sensors are generally cheaper but may miss someone sitting still for a long time. mmWave also needs real-room testing.

**Any audio or presence sensing in a shared dormitory must be disclosed to housemates and used only with their consent. It must not be hidden or used to identify or track a particular roommate.** Cameras are not part of the default design.

#### Phase 3 — Phone access and notifications

The laptop uses the campus network while the phone uses mobile data, so they are not on the same local network. A later option is a cloud relay where each device independently makes outbound HTTPS requests. The laptop uploads only small, infrequent status summaries; the phone reads the status or receives notifications over its own mobile connection. No phone hotspot, inbound laptop port, port forwarding, VPN, or tunneling is required. Audio and waveforms are never transmitted.

No cloud provider has been selected. Before implementation, campus network rules, service reachability, terms, and data-retention policies must be checked. Ordinary outbound HTTPS does not automatically mean campus approval.

#### Phase 4 — Dashboard and startup

Potential later features include a mobile-friendly status page, last-update time, device connection status, audio state, a separate occupancy state if an approved sensor is installed, and Windows startup.

### State definitions

| Dimension | State | Meaning |
|---|---|---|
| Audio | Quiet | Relatively quiet under the current calibration |
| Audio | Speech likely | VAD estimates that the segment may contain speech |
| Audio | Non-speech noise | Audible activity that does not resemble speech |
| Audio | Unknown | Device unavailable or result unreliable |
| Occupancy | Occupied | The presence sensor detected a person |
| Occupancy | No presence detected | The sensor did not detect a person; this is not proof of an empty room |
| Occupancy | Unknown | No sensor installed, sensor offline, or unreliable result |

Without an occupancy sensor, the application must never claim that the dormitory is definitely empty.

### Planned technology

Python, sounddevice / PortAudio, NumPy, optional SciPy, WebRTC VAD for Phase 1, and a lightweight local web UI after the core is stable. No database, Docker, cloud server, or external hardware is introduced in Phase 0.

### Budget principles

- Target cost for Phases 0 and 1: zero.
- Consider an inexpensive USB microphone only if testing proves the built-in microphone is inadequate.
- Consider an occupancy sensor only if audio state is insufficient and housemates consent.
- Prefer free cloud tiers later, without assuming that free services will remain free or available forever.

### Privacy and network boundaries

Never record, store, or upload raw audio; do not transcribe speech, identify speakers, or track people; disclose sensing and obtain consent before deployment in shared space; send only necessary status summaries over HTTPS; never commit secrets to Git; and do not enable cloud sync or tunneling before campus network rules are confirmed.

### Documentation

- [System architecture and technical details](docs/ARCHITECTURE.md)
- [Development roadmap and acceptance criteria](docs/ROADMAP.md)
- [Phase 0 testing guide](docs/PHASE0-TESTING.md)
- [Privacy and network decisions](docs/PRIVACY-NETWORK.md)

---

**Repository note / 倉庫名稱說明：** The project name is **DormMonitor**. The existing GitHub repository URL remains **danvric/dorm-monitor**; the project branding and documentation are updated, but the repository slug itself has not been renamed.  
**項目名稱為 DormMonitor。現有 GitHub 倉庫網址仍是 danvric/dorm-monitor；本次更新項目品牌和文件，不更改倉庫 slug。**
