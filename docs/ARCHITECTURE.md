# 系統架構 / System Architecture

**繁體中文優先。English version follows the Chinese documentation.**

## 中文

## 1. 系統目標

DormMonitor 分別回答兩個問題：

1. **環境現在是否吵鬧？** 由筆記本麥克風在本機分析聲音特徵。
2. **房間是否有人？** 只有在加入合適的存在感測器後，才能作有限度判斷。

兩個維度不可混為一談。聲音只作為環境狀態資訊，不是可靠的人體存在證據。

## 2. 分階段架構

### A. 零成本本機原型

    Windows 筆記本
    ┌─────────────────────────────────────────────┐
    │  內置麥克風                                  │
    │      │                                      │
    │      ▼                                      │
    │  音訊輸入（短暫記憶體緩衝）                  │
    │      │                                      │
    │      ├── RMS / Peak / DC / 削波診斷           │
    │      ├── WebRTC VAD（人聲活動線索）            │
    │      ├── 背景基線與時間平滑                    │
    │      ├── YAMNet 521 類聲音分類（旁路觀察）      │
    │      └── 自動事件分段與數值報告                │
    │              │                              │
    │              ▼                              │
    │        本機狀態判斷                          │
    │              │                              │
    │              ▼                              │
    │        終端 / 本機測試介面                    │
    └─────────────────────────────────────────────┘
                 不連網、不保存音訊

目前本機原型已整合 WebRTC VAD、自動事件時間線及量化 YAMNet 521 類聲音分類器。YAMNet 以獨立工作執行緒旁路分析，顯示分類分數、推理耗時和丟幀數；現階段不直接控制狀態或警報。另有麥克風輸入比較工具，可逐一比較 Intel 麥克風不同 Windows 音訊介面的 DC 偏移、去 DC RMS、Peak 和削波。所有音訊只在本機記憶體短暫處理，不建立伺服器、不建立帳戶、不呼叫外部 API。

### B. 加入存在感測器（可選）

    經同住者同意的非成像存在感測器
                  │
                  ▼
            Occupancy Adapter
                  │
                  ▼
            occupied / no_presence / unknown

候選方向是 mmWave 存在感測模組。選型前需確認供電、介面（USB/UART/GPIO）、檢測範圍、牆體穿透特性、韌體及價格，不可假定所有模組都能直接接入筆記本。

PIR 可作低價比較方案，但對長時間靜坐的人可能沒有持續觸發。若測試中不能可靠判斷有人，應回報 unknown，而不是自行推斷為空房。

### C. 跨網絡狀態同步（後期、可選）

    筆記本（校園網）
      └─ 產生最小化狀態摘要
            └─ 主動 HTTPS 出站
                  ▼
            外部狀態／通知服務
                  ▲
            手機主動 HTTPS 請求
      └─ 手機（移動數據）

這不是流量轉移、熱點共享或網絡橋接。兩端各自使用自己的網絡，透過外部服務交換少量狀態資料。雲端同步必須是可選模組；核心本機監測不能依賴互聯網才能工作。

## 3. 音訊分析流程

### 3.1 輸入與緩衝

- 依設備名稱與音訊介面自動選擇 Intel Smart Sound Technology 內置麥克風陣列的 WASAPI 輸入；設備索引不固定硬編碼。
- 以短區塊串流讀取音訊，在記憶體中即時處理；VAD 與 YAMNet 使用獨立分析流程。
- YAMNet 量化模型和 521 類標籤在首次啟動時下載到本機 `.models/`，不提交到 Git；後續監測不需要網絡。
- 不將原始音訊寫入檔案、資料庫、日誌或網絡；僅保留事件時間、分類分數與數值摘要。
- 輸入設備斷開、權限被拒絕或串流溢出時，狀態設為 unknown 並顯示錯誤。

### 3.2 音量特徵

先估計並移除每個短音訊區塊的直流偏移，再計算 AC RMS 與 peak，並可轉成 dBFS；同時統計達到 int16 上下限的削波樣本比例：

    dBFS = 20 × log10(RMS + ε)

這是數碼訊號相對滿刻度的電平，不是校準後的 dB SPL。Windows 麥克風增益、自動增益控制（AGC）、降噪、麥克風距離和方向都可能改變結果。因此閾值必須透過現場測試校準，不硬編碼「40 dB 就安靜」這類絕對標準。

### 3.3 語音活動檢測

目前原型使用 WebRTC VAD Mode 2。VAD 用於估計 20 ms 音訊片段是否像語音，並以連續窗口計算人聲活動比例；目前分類規則對一般人聲要求至少 200 ms 的連續 VAD 活動；高音量人聲要求至少 360 ms，並結合窗口人聲比例、相對背景電平及時間遲滯。短促敲擊另以峰值/RMS 特徵作啟發式過濾。這些規則仍需現場驗證。

VAD 只能給出「疑似人聲活動」線索，不識別語音內容或說話者。遊戲音效、電視、影片和音樂可能造成誤判。

### 3.4 自動事件分段

程序持續分析短音訊片段，經過短時平滑後自動產生狀態事件：

- 安靜：未檢測到明顯人聲活動或相對背景基線的聲音突增。
- 一般人聲：VAD 檢測到疑似語音活動。
- 高音量人聲（疑似喊叫）：VAD 檢測到人聲，且人聲電平明顯高於近期非人聲背景。
- 其他噪音：未檢測到足夠人聲活動，但聲音電平高於近期背景基線。
- 分析不可用：VAD、麥克風或音訊串流不可用。

每段事件只保存開始／結束時間、持續時間和數值摘要。高音量人聲不等於已確認尖叫；相關閾值仍須依真實環境校準。

### 3.5 聲音分類模型：YAMNet（已整合，旁路觀察）

目前使用 Google YAMNet 的量化 LiteRT 分類模型。它依 AudioSet 聲音本體輸出 521 類聲音事件分數，包含 Speech、Shout、Yell、Screaming、Singing、Computer keyboard、Clicking、Knock、Mechanical fan 和 Air conditioning 等類別。

- 輸入為 16 kHz 單聲道、0.975 秒、float32 波形；每約 0.48 秒更新一次分類窗口。
- 模型在本機 CPU 執行，使用獨立工作執行緒；推理時間和丟棄音訊幀數會列入報告。
- 模型分數尚未針對宿舍環境校準，也不是跨類別可直接比較的真實概率；現階段只顯示前列分數及事件期間的類別分數，不直接控制警報。
- 目前的主要驗證目標是旁邊舍友的大聲喊叫；同時觀察筆記本風扇、遊戲音效及其他房間聲音是否造成混淆。
- 麥克風輸入介面比較工具會量測 Intel WASAPI、MME、DirectSound 等可用路徑的 DC 偏移、AC RMS、Peak 和削波，協助定位 OBS 與會議軟件收音差異可能來自哪個輸入鏈路。
- 不識別說話者，不分析語音內容，不從零訓練大型模型。只有在 YAMNet 不足以區分目標聲音時，才評估微調或其他模型。

後續狀態引擎將結合 YAMNet 類別分數、VAD、人聲持續時間與相對聲音強度；在完成宿舍環境驗證及誤報／漏報評估前，不以單一模型分數觸發警報。

### 3.6 降低誤報

- 使用短時窗口計算特徵。
- 使用連續窗口／時間遲滯，避免一聲碰撞就觸發通知。
- 區分設備故障與環境安靜。
- 提供閾值校準流程。
- 保留 unknown 狀態，不以猜測填補缺失資料。

## 4. 狀態資料模型

建議內部狀態欄位：

| 欄位 | 用途 |
|---|---|
| timestamp | 狀態產生時間 |
| audio_state | quiet / speech_likely / loud_speech_likely / non_speech_noise / unknown |
| level_dbfs | 相對音量 |
| peak_dbfs | 短時峰值 |
| vad_active | VAD 是否判定為語音活動 |
| sound_class_scores | 可選的聲音類別分數／經校準概率 |
| occupancy_state | occupied / no_presence / unknown |
| device_online | 設備是否正常運行 |

這是狀態資料示意。正式版本只保留真正需要的欄位；若不需要歷史分析，就不長期保存時間序列。雲端若啟用，只傳送精簡狀態，不傳送原始波形、音訊片段、語音內容或說話者資訊。

## 5. 建議程式結構

第一版完成後，目標目錄可以整理為：

    dorm-monitor/
    ├── README.md
    ├── docs/
    │   ├── ARCHITECTURE.md
    │   ├── ROADMAP.md
    │   └── PRIVACY-NETWORK.md
    ├── src/
    │   └── dormmonitor/
    │       ├── audio/
    │       │   ├── device.py
    │       │   ├── capture.py
    │       │   ├── features.py
    │       │   └── vad.py
    │       ├── occupancy/
    │       │   └── base.py
    │       ├── status/
    │       │   └── engine.py
    │       └── app.py
    ├── tests/
    ├── requirements.txt
    └── .gitignore

這是預期結構，不代表這些程式檔案已經建立。早期原型可以先用少量檔案，避免過早拆分。GitHub 倉庫路徑目前仍是 dorm-monitor，Python 套件名稱規劃為 dormmonitor。

## 6. 可靠性原則

- 麥克風不可用時，不得顯示 quiet。
- 存在感測器未安裝時，occupancy 必須是 unknown。
- 雲端中斷時，本機監測仍需正常執行。
- 通知應有冷卻時間，避免連續轟炸手機。
- 狀態頁面必須顯示最後更新時間，避免把舊狀態誤認為即時狀態。

---

## English

## 1. System goals

DormMonitor addresses two separate questions:

1. **Is the environment noisy right now?** The laptop microphone analyzes audio features locally.
2. **Is anyone in the room?** This can only be estimated, with limitations, after an appropriate presence sensor is added.

These dimensions must remain separate. Audio is an environmental signal, not reliable proof of human presence.

## 2. Phased architecture

### A. Zero-cost local prototype

    Windows laptop
    ┌─────────────────────────────────────────────┐
    │  Built-in microphone                         │
    │      │                                      │
    │      ▼                                      │
    │  Audio input (short in-memory buffer)        │
    │      │                                      │
    │      ├── RMS / Peak / DC / clipping diagnostics│
    │      ├── WebRTC VAD (speech-activity cue)     │
    │      ├── Noise baseline and temporal smoothing│
    │      ├── YAMNet 521-class classifier (shadow)│
    │      └── Automatic events and numeric reports│
    │              ▼                              │
    │        Local state engine                    │
    │              │                              │
    │              ▼                              │
    │        Terminal / local diagnostic UI        │
    └─────────────────────────────────────────────┘
                 Offline; no audio storage

The local prototype integrates WebRTC VAD, an automatic event timeline, and quantized 521-class YAMNet. YAMNet runs in a separate worker in shadow mode and reports class scores, inference time, and dropped frames; it does not control states or alerts yet. A microphone comparison tool measures DC offset, AC RMS after DC removal, peak, and clipping across available Intel Windows audio interfaces. All audio is processed briefly in local memory. No server, account, or external API is used.

### B. Optional presence sensor

    Non-imaging presence sensor (with housemate consent)
                  │
                  ▼
            Occupancy Adapter
                  │
                  ▼
            occupied / no_presence / unknown

A mmWave presence module is a candidate. Before selecting one, verify its power requirements, interface (USB/UART/GPIO), detection range, wall interaction, firmware, and price. Do not assume every module can connect directly to a laptop.

PIR may be a cheaper comparison, but it may not continuously detect someone who remains still. If presence cannot be determined reliably, report unknown rather than inferring an empty room.

### C. Cross-network status sync (optional, later)

    Laptop (campus network)
      └─ Create a minimal status summary
            └─ Outbound HTTPS request
                  ▼
            External status / notification service
                  ▲
            Phone outbound HTTPS request
      └─ Phone (mobile data)

This is not traffic forwarding, hotspot sharing, or network bridging. Each device uses its own network and exchanges small status data through an external service. Cloud sync must remain optional; local monitoring must work without the internet.

## 3. Audio-analysis pipeline

### 3.1 Input and buffering

- Automatically select the built-in Intel Smart Sound Technology microphone array through WASAPI by matching its name and host API.
- Read short audio blocks in memory; VAD and YAMNet use separate analysis workflows.
- Download the quantized YAMNet model and 521-class label map to the local `.models/` folder during first setup; do not commit them to Git. Monitoring requires no network after setup.
- Never write raw audio to files, databases, logs, or network requests; retain only event times, class scores, and numeric summaries.
- If the device disconnects, permission is denied, or the stream overflows, set the state to unknown and show an error.

### 3.2 Level features

Calculate RMS and peak, optionally converting RMS to dBFS:

    dBFS = 20 × log10(RMS + ε)

This is a digital level relative to full scale, not calibrated dB SPL. Windows microphone gain, automatic gain control (AGC), noise suppression, microphone distance, and orientation can all affect the result. Thresholds must therefore be calibrated in the actual room; do not hard-code absolute claims such as “40 dB means quiet.”

### 3.3 Voice Activity Detection

The current prototype uses WebRTC VAD Mode 2. It estimates whether each 20 ms audio frame resembles speech and calculates speech activity over rolling windows. The current speech heuristic requires at least 200 ms of continuous VAD activity for normal speech and 360 ms for high-volume speech, together with window speech ratios, relative background level, and temporal hysteresis. Peak/RMS features provide a separate heuristic filter for short impacts. Higher VAD aggressiveness can reduce false positives but may also miss quieter speech, so field validation remains necessary.

VAD provides evidence of likely speech activity; it does not recognize speech content or identify speakers. Game effects, television, videos, and music may cause false positives.

### 3.4 Automatic event segmentation

The program continuously analyzes short audio frames and automatically creates state events after brief temporal smoothing:

- Quiet: no significant speech activity or sound-level increase relative to the recent background baseline.
- Normal speech: VAD detects likely speech activity.
- High-volume speech (possible shouting): VAD detects speech and its level is substantially above recent non-speech background.
- Other noise: speech activity is insufficient, but the sound level is above the recent background baseline.
- Analysis unavailable: VAD, microphone, or audio stream is unavailable.

Each event stores only its start/end times, duration, and numerical summaries. High-volume speech is not confirmed scream detection; thresholds still require calibration in the real environment.

### 3.5 Sound classification: YAMNet (integrated, shadow mode)

The current prototype uses Google's quantized YAMNet LiteRT classification model. It outputs scores for 521 AudioSet sound-event classes, including Speech, Shout, Yell, Screaming, Singing, Computer keyboard, Clicking, Knock, Mechanical fan, and Air conditioning.

- Input is a 16 kHz mono float32 waveform, 0.975 seconds per window, with a new classification window about every 0.48 seconds.
- Inference runs locally on the CPU in a separate worker thread; inference time and dropped model frames are included in the report.
- Scores are not calibrated for the dormitory and are not directly comparable as true cross-class probabilities. In the current stage they are displayed as top scores and per-event class scores only; they do not control alerts.
- The main validation target is the nearby roommate's loud shouting. The model must also be checked for confusion with the laptop fan, game audio, and other room sounds.
- The microphone comparison tool measures DC offset, AC RMS, peak, and clipping across available Intel WASAPI, MME, and DirectSound paths. This helps investigate why OBS and meeting apps may capture different levels.
- The model classifies sound events only. It does not identify speakers or analyze speech content. Do not train a large network from scratch. Consider fine-tuning or another model only if YAMNet cannot distinguish the target sounds.

The future state engine may combine YAMNet class scores, VAD, speech duration, and relative sound level. Do not trigger alerts from one model score before the dormitory-specific false-positive and missed-event rates have been evaluated.

### 3.6 False-positive reduction

- Calculate features over short windows.
- Use consecutive windows and temporal hysteresis so one impact does not trigger an alert.
- Distinguish device failure from a quiet environment.
- Provide threshold calibration.
- Preserve the unknown state instead of guessing when data is missing.

## 4. State data model

Suggested internal fields:

| Field | Purpose |
|---|---|
| timestamp | Time when the state was generated |
| audio_state | quiet / speech_likely / loud_speech_likely / non_speech_noise / unknown |
| level_dbfs | Relative audio level |
| peak_dbfs | Short-term peak |
| vad_active | Whether VAD detects speech activity |
| sound_class_scores | Optional sound-class scores / calibrated probabilities |
| occupancy_state | occupied / no_presence / unknown |
| device_online | Whether the device is operating |

This is illustrative only. The production version should retain only fields that are genuinely needed. If historical analysis is unnecessary, do not persist a time series. If cloud sync is enabled, send only compact state data—never raw waveforms, audio segments, speech content, or speaker information.

## 5. Proposed source layout

After the first prototype, the project may use this structure:

    dorm-monitor/
    ├── README.md
    ├── docs/
    │   ├── ARCHITECTURE.md
    │   ├── ROADMAP.md
    │   └── PRIVACY-NETWORK.md
    ├── src/
    │   └── dormmonitor/
    │       ├── audio/
    │       │   ├── device.py
    │       │   ├── capture.py
    │       │   ├── features.py
    │       │   └── vad.py
    │       ├── occupancy/
    │       │   └── base.py
    │       ├── status/
    │       │   └── engine.py
    │       └── app.py
    ├── tests/
    ├── requirements.txt
    └── .gitignore

This is a proposed layout; these source files have not been created yet. Keep the early prototype small rather than splitting it prematurely. The GitHub repository path remains dorm-monitor; the planned Python package name is dormmonitor.

## 6. Reliability principles

- Never report quiet when the microphone is unavailable.
- Set occupancy to unknown when no presence sensor is installed.
- Local monitoring must continue when cloud services are unavailable.
- Notifications need a cooldown to avoid repeated alerts.
- The status page must show the last update time so stale data is not mistaken for live data.
