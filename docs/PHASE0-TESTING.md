# Phase 0 測試指南 / Phase 0 Testing Guide

**繁體中文優先。English version follows.**

## 中文：你需要做的事

### 1. 更新項目

如果你已經 Clone 過倉庫，在 CMD 或 PowerShell 進入項目資料夾後執行：

```powershell
git pull origin main
```

如果尚未 Clone：

```powershell
git clone https://github.com/danvric/dorm-monitor.git
cd dorm-monitor
```

### 2. 啟動程序

在項目根目錄雙擊 `run_phase0.bat`。

首次啟動時，批次檔會：
1. 使用已安裝的 Python 3.14 建立項目專用的 `.venv` 虛擬環境。
2. 透過 pip 安裝 `sounddevice`、`webrtcvad-wheels`、NumPy 和 LiteRT。
3. 下載 Google 官方量化 YAMNet 模型及 AudioSet 521 類標籤，存放在本機 `.models/` 資料夾；此資料夾已加入 Git 忽略清單。
4. 使用 LiteRT 從模型位元組載入，執行一次靜音輸入推理，驗證模型格式與 521 維輸出。
5. 啟動自動聲音事件監測窗口。若 TFHub 模型下載或驗證失敗，會再嘗試 Kaggle 官方模型端點。

首次安裝依賴和下載模型需要互聯網連線；完成後，DormMonitor 的監測與分類均在本機執行，不發出網絡請求。若模型下載失敗，原有 VAD 監測仍可啟動。不要把 `.venv` 或 `.models` 提交到 Git。

如果 Windows 顯示麥克風隱私權提示，允許桌面應用程式使用麥克風。也可到「設定 → 隱私權與安全性 → 麥克風」檢查桌面應用程式權限。

### 3. 確認自動選擇的麥克風

- 先按「複製麥克風設備清單」，確認 Intel 內置麥克風陣列在設備列表中。
- 停止主監測後，按「比較麥克風輸入」。工具會依次測試 Intel WASAPI、MME、DirectSound、WDM-KS 等可用介面，每個介面約 4 秒；它只計算數值，不保留音訊。把報告貼回 ChatGPT，比較各介面的 DC 偏移、去 DC RMS、Peak 和削波數。
- 程式會依設備名稱與音訊介面自動選擇 Intel Smart Sound Technology 麥克風陣列的 Windows WASAPI 輸入，並顯示當前設備。設備索引可能隨 Windows 啟動而改變，因此程式按名稱和音訊介面匹配，不固定使用某個數字。
- 確認顯示的是 Intel 麥克風陣列 — Windows WASAPI，然後按「開始監測」。不需要手動選擇設備。若輸入比較結果顯示其他介面明顯更穩定，先把結果交給 ChatGPT，再決定是否調整預設介面。
- 「即時聲音狀態」會自動顯示：安靜、一般人聲、高音量人聲（疑似喊叫）、其他噪音或分析不可用。
- YAMNet 會並行顯示前列聲音分類分數，例如 Speech、Shout、Yell、Singing、Computer keyboard、Mechanical fan、Clicking。每個分數是模型輸出分數，尚未經宿舍環境校準，暫時只供觀察，不直接控制警報。
- 「自動事件時間線」會記錄每次狀態切換的開始時間、結束時間、持續秒數及訊號峰值。程式使用 WebRTC VAD Mode 2，提高連續人聲比例與時長門檻，並以峰值/RMS 差辨識短促敲擊型瞬態；高音量人聲需要更嚴格的連續性條件及較長的穩定確認時間。這些是初步啟發式規則，仍需真實宿舍環境驗證。
- 時間線每一列右側都有「實際情況」欄。雙擊最後一欄輸入「室友喊叫」「普通說話」「滑鼠重擊」「敲桌」「鍵盤」「遊戲音效」「音樂」「風扇」或「不確定」；按 Enter 保存，按 Esc 取消，點到其他位置也會保存。
- 可以在事件發生時即時標註，也可以稍後補填。複製測試報告時，標註會附在對應事件後面。標註只保留在本次執行記憶體中，關閉程序後清除。
- 程式會在分析前移除音訊直流偏移。測試報告會分開列出最新區塊偏移、全程平均偏移、平均絕對偏移、P95 絕對偏移及最大絕對偏移；P95 以 0.1% FS 分箱近似。
- 測試結束後按「複製自動事件報告」，把完整結果貼回 ChatGPT。報告會分開顯示最近 500ms 窗口的連續人聲、當前連續人聲、整次監測最長連續人聲，以及各事件期間的最長連續人聲。事件 Peak 表示該段事件期間出現過的最大瞬間峰值，並會列出削波樣本數。即使先按「停止監測」，本次視窗內的事件記錄仍可複製。

### 4. 做一次真實環境測試

- 在宿舍正常使用時，讓程式連續運行 10–15 分鐘。你無須守在電腦旁，也無須預測舍友什麼時候說話。
- 測試期間觀察事件時間線。對於已出現的事件，雙擊該列最後一欄填寫實際聲音；若聽到一個聲音但時間線沒有新增事件，可以使用「標記此刻」建立人工標記，再填寫實際情況。
- 在共享宿舍測試前，先告知同住者並取得同意。測試無須刻意誘發大喊或尖叫。
- 遊戲音效、影片、音樂可能被 VAD 誤判成人聲；YAMNet 也可能把相似聲音分錯類。測試時主要看旁邊舍友的大聲喊叫是否出現 Shout、Yell 或 Screaming 類別，以及風扇是否被分成 Mechanical fan。
- 不需要錄音，也不要將舍友聲音檔案傳給我。

### 5. 檢查資源消耗

窗口底部會顯示 DormMonitor 程序自己的 CPU 百分比及 RAM 工作集。另可打開 Windows 工作管理員，觀察 DormMonitor 的 Python 程序及整機 CPU 使用率。

建議先在安靜環境運行 5 分鐘：
- 記下 CPU 和 RAM 大致範圍。
- 留意筆記本風扇有沒有因啟動程序而明顯加速。
- 停止監測後，確認 CPU 使用率下降。

程序不會寫入音訊檔案。按「停止監測」會關閉麥克風串流；直接關閉窗口也會停止監測。

## 測試完成後請回報

按「複製自動事件報告」，直接把剪貼簿內容貼回這裡。報告會自動包含監測時長、狀態累計時間、每段事件的開始／結束時間、VAD 人聲活動比例、每段事件的 YAMNet 分數、最新分類結果、模型推理耗時、模型丟幀數、整段 DC 偏移統計、CPU、RAM 和錯誤提示。

請額外告訴我兩件事：實際有明顯說話或喊叫時，程式是否切換到人聲狀態；你觀察到安靜時，程式是否仍持續報成人聲或噪音。

## 重要說明

- dBFS 是數碼音訊相對電平，不是經聲壓計校準的 dB SPL。
- 此版本使用 WebRTC VAD 推測人聲活動，並以連續性、峰值/RMS 差及相對背景電平區分一般人聲、高音量人聲與敲擊型瞬態；這是初步聲學判斷，尚未經你的宿舍環境驗證。
- 「高音量人聲（疑似喊叫）」不代表程式已可靠識別尖叫。VAD 也可能把遊戲聲、電視或音樂誤判成人聲。
- 程式只在本機記錄事件時間與數值摘要，不錄音、不轉錄談話、不識別說話者、不上傳音訊。
- 麥克風只能估計聲音環境，不能判斷房間是否有人。

---

## English: What you need to do

### 1. Update the project

If you already cloned the repository, open CMD or PowerShell in the project folder and run:

```powershell
git pull origin main
```

If you have not cloned it yet:

```powershell
git clone https://github.com/danvric/dorm-monitor.git
cd dorm-monitor
```

### 2. Start the application

Double-click `run_phase0.bat` in the project root.

On first launch, the batch file will:
1. Create a project-local `.venv` using the installed Python 3.14.
2. Install `sounddevice`, `webrtcvad-wheels`, NumPy, and LiteRT with pip.
3. Download the official quantized Google YAMNet model and the AudioSet 521-class label map into the local `.models/` folder. This folder is ignored by Git.
4. Load the model from bytes through LiteRT and run a silent-input inference smoke test to validate the model and its 521-score output.
5. Launch the automatic audio-event monitoring window. If the TFHub download or validation fails, setup tries the official Kaggle model endpoint.

The first dependency installation and model download require internet access. After setup, monitoring and classification run locally without network requests. If model download fails, the original VAD monitor can still start. Do not commit `.venv` or `.models`.

If Windows displays a microphone privacy prompt, allow desktop apps to use the microphone. You can also check **Settings → Privacy & security → Microphone**.

### 3. Confirm the automatically selected microphone

- First click **Copy Microphone Device List** to confirm that the Intel built-in microphone array is listed.
- Stop the main monitor, then click **Compare Microphone Input**. It tests available Intel WASAPI, MME, DirectSound, WDM-KS, and other interfaces one by one for about four seconds each. It computes numeric measurements only and does not retain audio. Paste the report into ChatGPT to compare DC offset, AC RMS after DC removal, peak, and clipping counts.
- The app automatically selects the Intel Smart Sound Technology microphone array through Windows WASAPI by matching the device name and host API. The numeric device index may change between Windows sessions, so the app does not hard-code an index.
- Confirm that the displayed device is the Intel microphone array — Windows WASAPI, then click **Start Monitoring**. No manual device selection is required. If the interface comparison shows another API is clearly more stable, share the report before changing the default input.
- **Live Acoustic State** changes automatically between Quiet, Normal Speech, High-Volume Speech (possible shouting), Other Noise, and Analysis Unavailable.
- YAMNet runs alongside VAD and displays its top sound-class scores, such as Speech, Shout, Yell, Singing, Computer keyboard, Mechanical fan, and Clicking. These are model scores, not calibrated probabilities; they are for observation and do not control alerts yet.
- **Automatic Event Timeline** records each state transition with its start time, end time, duration, and peak level. WebRTC VAD Mode 2 is combined with stricter speech-continuity gates, peak/RMS-based transient rejection, and longer state confirmation to reduce false detections from short sounds such as mouse clicks. These are preliminary heuristics and still require validation in the real dormitory.
- Every event row has an **Actual sound** column. Double-click the last column to enter a label such as roommate shouting, normal speech, mouse click, desk knock, keyboard, game audio, music, fan, or unsure. Press Enter to save, Esc to cancel, or click elsewhere to save.
- You can annotate events live or fill them in later during the same run. Annotations are attached to the corresponding event in the copied report and remain in memory only until the app closes.
- The app removes audio DC offset before analysis. The report separates the latest-block value from full-session signed mean, mean absolute value, P95 absolute value, and maximum absolute value; P95 is approximated using 0.1% FS histogram bins.
- At the end, click **Copy Automatic Event Report** and paste it into ChatGPT. The report separates the latest 500 ms window, current, full-session maximum, and per-event maximum continuous VAD speech durations. Event Peak means the maximum instantaneous peak observed during that event; the report also lists the clipping sample count. You can stop monitoring first; this session's event history remains available in the window.

### 4. Test in the real environment

- Run the app continuously for 10–15 minutes during normal dorm use. You do not need to stay beside the laptop or anticipate when someone will speak.
- Watch the event timeline while monitoring. Double-click the last column of a detected event to enter what actually happened. If you hear a sound but no new event appears, click **Mark Now** to create a manual marker, then annotate that row.
- Inform housemates and obtain their consent before testing in the shared dormitory. Do not provoke shouting or screams for the test.
- Game effects, videos, and music may be mistaken for speech by VAD, and YAMNet may confuse acoustically similar sounds. Focus on whether your nearby roommate's shouting is associated with Shout, Yell, or Screaming, and whether the laptop fan is classified as Mechanical fan.
- No recording is needed. Do not send roommate audio files.

### 5. Check resource usage

The bottom of the window displays DormMonitor's own CPU percentage and RAM working set. You can also open Windows Task Manager and inspect the Python process and overall CPU usage.

Run it for about five minutes in a quiet environment:
- Note the approximate CPU and RAM range.
- Observe whether the laptop fan becomes noticeably louder after starting the application.
- Stop monitoring and confirm that CPU usage falls.

No audio file is written. Clicking **Stop Monitoring** closes the microphone stream. Closing the window also stops monitoring.

## Report back after testing

Click **Copy Automatic Event Report** and paste the clipboard contents here. It includes monitoring duration, state totals, event times, VAD activity, per-event YAMNet scores, the latest model output, inference time, dropped model frames, full-session DC-offset statistics, CPU, RAM, and warnings.

Also tell me two things: when clear speech or shouting actually happened, did the app switch to a speech state; while the room seemed quiet, did it keep reporting speech or noise?

## Important notes

- dBFS is a digital relative level, not calibrated dB SPL.
- This version uses WebRTC VAD Mode 2 to estimate speech activity, with continuity gates, peak/RMS-based transient checks, and comparison against the recent background level to flag high-volume speech. It also removes DC offset and tracks clipping. These are preliminary signal-processing measures and have not yet been validated in your dormitory.
- **High-Volume Speech (possible shouting)** does not mean the app can reliably identify screams. Game audio, television, and music may also be mistaken for speech.
- The app keeps only event timestamps and numerical summaries locally. It does not record audio, transcribe conversations, identify speakers, or upload audio.
- A microphone can estimate acoustic conditions; it cannot determine whether the room is occupied.
