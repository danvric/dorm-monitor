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
2. 透過 pip 安裝 `sounddevice` 及其必要依賴。
3. 啟動麥克風診斷窗口。

首次安裝依賴需要互聯網連線；依賴安裝完成後，DormMonitor Phase 0 本身不會發出網絡請求。不要把 `.venv` 提交到 Git。

如果 Windows 顯示麥克風隱私權提示，允許桌面應用程式使用麥克風。也可到「設定 → 隱私權與安全性 → 麥克風」檢查桌面應用程式權限。

### 3. 檢查並選擇麥克風

- 先按「複製麥克風設備診斷」，再把剪貼簿內容貼回 ChatGPT。程式會列出全部輸入設備、音訊介面、預設設備及可用取樣率。
- 這項診斷只查詢設備與檢查格式，不會啟動麥克風串流，也不會錄音。
- 根據診斷結果，再選擇筆記本的實體內置麥克風。像 Microsoft Sound Mapper 或 Primary Sound Capture Driver 這類名稱通常是系統預設映射；同一支實體麥克風也可能因 MME、WASAPI 等音訊介面而出現多次。
- 確認設備後，按「開始監測」。
- 房間安靜時，保持約 20–30 秒，再按「記錄安靜基線」。
- 正常音量說話約 20–30 秒，再按「記錄正常說話」。按鈕會記下當下的 RMS / Peak 讀值。
- 測試完成後按「複製測試報告」，程式會把設備、取樣率、兩組讀值、CPU、RAM、監測時間及錯誤狀態整理好並複製到剪貼簿。直接回到 ChatGPT 貼上即可。
- 不需要開始錄音；程序只在記憶體中處理短音訊區塊。

### 4. 做四組測試

每組約 20–30 秒即可。先測自己的聲音，不需要刻意錄製舍友聲音；在共享空間測試環境聲音前，先告知同住者並取得同意。

1. **安靜基線**：房間相對安靜時，觀察 RMS、Peak 和頻譜。
2. **近距離人聲**：在筆記本旁正常說幾句話，觀察讀值變化。
3. **距離測試**：在預計筆記本擺放位置與常見說話距離測試正常音量。
4. **背景噪聲**：觀察筆記本風扇或其他持續噪聲是否形成穩定頻譜峰值。

不需要大喊，也不需要故意製造極端噪音。

### 5. 檢查資源消耗

窗口底部會顯示 DormMonitor 程序自己的 CPU 百分比及 RAM 工作集。另可打開 Windows 工作管理員，觀察 DormMonitor 的 Python 程序及整機 CPU 使用率。

建議先在安靜環境運行 5 分鐘：
- 記下 CPU 和 RAM 大致範圍。
- 留意筆記本風扇有沒有因啟動程序而明顯加速。
- 停止監測後，確認 CPU 使用率下降。

程序不會寫入音訊檔案。按「停止監測」會關閉麥克風串流；直接關閉窗口也會停止監測。

## 測試完成後請回報

不用整理成文章，直接複製下面的模板，填入窗口顯示的數值後傳回即可。Python 版本已知，已預填。

~~~text
DormMonitor Phase 0 測試回報

Python 版本：3.14.8
麥克風設備名稱：
取樣率：

安靜時 RMS（約略範圍）：
正常說話時 RMS（約略範圍）：
正常說話時 Peak（約略範圍）：

監測 5 分鐘後的程序 CPU：
監測 5 分鐘後的程序 RAM：
筆記本風扇變化（沒有變化／稍微變大／明顯變大）：

丟棄音訊區塊數：
波形與頻譜觀察：
錯誤訊息（沒有請填「無」）：

補充：
~~~

**怎樣填：**「安靜時」和「正常說話時」各觀察約 20–30 秒，填入大致上下限即可。CPU 和 RAM 看程序窗口底部；風扇變化以啟動前後的主觀差異記錄即可。若方便，可以附上 DormMonitor 窗口截圖，但不要提供音訊檔案。

不需要提供音訊檔案，也不要把任何舍友錄音上傳到 GitHub。

## 重要說明

- dBFS 是數碼音訊相對電平，不是經聲壓計校準的 dB SPL。
- 此版本只做音訊訊號量測、波形與頻譜顯示；**沒有 VAD、機器學習分類或人體存在判斷**。
- 頻譜只作初步觀察，不足以單獨判斷聲音來源。
- Phase 0 的目的是確認麥克風可用性和程序資源成本，不是判斷舍友是否在場。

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
2. Install `sounddevice` and its required dependencies with pip.
3. Launch the microphone diagnostic window.

The first dependency installation requires internet access. After installation, DormMonitor Phase 0 itself makes no network requests. Do not commit the `.venv` folder.

If Windows displays a microphone privacy prompt, allow desktop apps to use the microphone. You can also check **Settings → Privacy & security → Microphone**.

### 3. Inspect and select the microphone

- First click **Copy Microphone Device Diagnostics**, then paste the clipboard contents into ChatGPT. The report lists all input devices, host APIs, default devices, and supported sample rates.
- This diagnostic only queries devices and checks supported formats. It does not open a microphone stream or record audio.
- Use the report to identify the laptop's physical built-in microphone. Names such as Microsoft Sound Mapper or Primary Sound Capture Driver are usually system-default mappings. The same physical microphone may also appear more than once through MME, WASAPI, or other host APIs.
- After identifying the device, select it and click **Start Monitoring**.
- In a quiet room, wait 20–30 seconds and click **Record Quiet Baseline**.
- Speak at a normal volume for 20–30 seconds, then click **Record Normal Speech**. Each button captures the current RMS / peak reading.
- When finished, click **Copy Test Report**. The app copies the device, sample rate, recorded readings, CPU, RAM, elapsed time, and error status to the clipboard. Paste it into ChatGPT.
- This is not an audio recorder. Short audio blocks are processed in memory only.

### 4. Run four tests

Each test can last about 20–30 seconds. Start with your own voice; do not deliberately record roommates. Inform housemates and obtain consent before testing environmental sounds in the shared room.

1. **Quiet baseline:** inspect RMS, peak, and spectrum while the room is relatively quiet.
2. **Nearby speech:** say a few normal sentences near the laptop and observe the change.
3. **Distance test:** speak normally from the expected laptop placement and typical speaking distance.
4. **Background noise:** inspect whether the laptop fan or another continuous noise creates stable spectral peaks.

There is no need to shout or generate extreme noise.

### 5. Check resource usage

The bottom of the window displays DormMonitor's own CPU percentage and RAM working set. You can also open Windows Task Manager and inspect the Python process and overall CPU usage.

Run it for about five minutes in a quiet environment:
- Note the approximate CPU and RAM range.
- Observe whether the laptop fan becomes noticeably louder after starting the application.
- Stop monitoring and confirm that CPU usage falls.

No audio file is written. Clicking **Stop Monitoring** closes the microphone stream. Closing the window also stops monitoring.

## Report back after testing

Please provide:

- Selected microphone device name.
- Displayed sample rate.
- Approximate RMS dBFS range in a quiet room.
- Approximate RMS / peak range during normal speech.
- Approximate application CPU and RAM usage.
- Whether the laptop fan became noticeably louder.
- Any error message or screenshot.

Do not provide audio files, and do not upload roommate recordings to GitHub.

## Important notes

- dBFS is a digital relative level, not calibrated dB SPL.
- This version measures audio signals and displays a waveform and spectrum. **It does not include VAD, machine-learning classification, or human-presence detection.**
- The spectrum is for initial inspection and cannot independently identify a sound source.
- Phase 0 validates microphone feasibility and application resource usage. It does not determine whether a roommate is present.
