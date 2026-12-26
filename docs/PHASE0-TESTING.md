# DormMonitor 使用與驗證指南 / Usage and Validation Guide

**繁體中文優先。English version follows.**

## 中文

### 1. 更新與啟動

已經 Clone 專案的話，在專案資料夾執行：

```powershell
git pull origin main
```

雙擊根目錄的 `run_phase0.bat`。首次啟動會安裝必要套件並下載本機 YAMNet 模型；之後監測與分析都在筆記本本機執行。

程式會自動選擇 Intel Smart Sound Technology 麥克風陣列的 Windows WASAPI 輸入。確認畫面顯示 Intel 麥克風陣列 — Windows WASAPI，然後按「開始監測」。

### 2. 看懂主畫面

主畫面直接呈現宿舍環境狀態：

| 畫面提示 | 意思 |
|---|---|
| 安靜觀察中 | 環境目前安靜，正在累積安靜時間 |
| 可以回宿舍 | 已連續安靜 5 分鐘 |
| 有人聲（一般音量） | 檢測到一般人聲 |
| 吵鬧（疑似大聲喊叫） | 檢測到持續高音量人聲 |
| 有較大聲音 | 檢測到明顯聲音活動 |
| 無法判斷 | 麥克風或音訊分析不可用 |

只要再次檢測到人聲或明顯聲音，安靜計時就會重新開始。麥克風分析故障時不會顯示「可以回宿舍」。

「可以回宿舍」只代表聲音環境已持續安靜 5 分鐘，不能證明房間無人。

### 3. 室友暫時不在時

目前可以先驗證安靜計時：

1. 啟動監測並保持宿舍安靜。
2. 讓程式持續運行 5 分鐘。
3. 確認主畫面從「安靜觀察中」變成「可以回宿舍」。

這一步只驗證狀態提示和計時流程。它無法驗證室友喊叫的識別準確度，因此目前不需要播放聲音資料集、研究 521 種聲音類別或逐條標註事件。

### 4. 室友回來後

在告知同住者並取得同意後，讓程式在正常宿舍使用期間運行 10–15 分鐘。無須刻意誘發喊叫，也無須一直守在電腦旁。

只需留意兩件事：

- 室友大聲喊叫時，畫面是否轉為「吵鬧（疑似大聲喊叫）」。
- 宿舍真正安靜後，安靜計時是否持續累積，並在 5 分鐘後顯示「可以回宿舍」。

如出現明顯誤判，按「複製自動事件報告」並把內容貼回 ChatGPT。平常使用無須逐條標註事件。

### 5. 隱私與運行

- 音訊只在本機記憶體中短暫處理，不錄音、不保存原始音訊、不轉錄談話、不識別說話者、不上傳音訊。
- YAMNet 只作為本機輔助分析；模型分類分數不直接決定「可以回宿舍」。
- dBFS 是數碼音訊相對電平，不是經聲壓計校準的分貝。
- 麥克風只能估計聲音環境，不能判斷房間是否有人。
- 按「停止監測」或關閉窗口都會停止麥克風串流。

---

## English

### 1. Update and start

If the repository is already cloned, run this in the project folder:

```powershell
git pull origin main
```

Double-click `run_phase0.bat` in the project root. On first launch, it installs the required packages and downloads the local YAMNet model. Monitoring and analysis then run on the laptop.

The app automatically selects the Intel Smart Sound Technology microphone array through Windows WASAPI. Confirm that the selected device is the Intel microphone array — Windows WASAPI, then click **Start Monitoring**.

### 2. Understand the main status

| Display | Meaning |
|---|---|
| Quiet observation | The room is currently quiet; the quiet timer is running |
| Ready to return | The room has remained quiet for five continuous minutes |
| Speech detected | Normal-volume speech was detected |
| Noisy / possible shouting | Sustained high-volume speech was detected |
| Noticeable sound | A significant sound event was detected |
| Unable to determine | The microphone or audio analysis is unavailable |

When speech or a noticeable sound is detected again, the quiet timer resets. If audio analysis fails, the app will not show the ready-to-return status.

“Ready to return” means only that the acoustic environment has remained quiet for five minutes. It does not prove that the room is unoccupied.

### 3. While the roommate is away

You can verify the quiet timer now:

1. Start monitoring and keep the dorm quiet.
2. Let the app run for five minutes.
3. Confirm that the status changes from **Quiet observation** to **Ready to return**.

This checks the status and timer flow only. It cannot validate shouting recognition. There is no need to play a sound dataset, inspect 521 sound classes, or annotate events one by one.

### 4. When the roommate returns

After informing housemates and obtaining their consent, run the app for 10–15 minutes during normal dorm use. Do not provoke shouting and do not stay beside the laptop.

Check only two things:

- When the roommate shouts loudly, does the app switch to **Noisy / possible shouting**?
- When the dorm becomes quiet, does the timer continue and show **Ready to return** after five minutes?

If a clear false alert or missed event occurs, click **Copy Automatic Event Report** and paste it into ChatGPT. Routine use does not require event-by-event annotation.

### 5. Privacy and operation

- Audio is processed briefly in local memory. The app does not record or store raw audio, transcribe conversations, identify speakers, or upload audio.
- YAMNet is only a local auxiliary analyzer. Its class scores do not directly decide whether the app shows **Ready to return**.
- dBFS is a digital relative level, not a sound-pressure level calibrated with a sound meter.
- A microphone estimates acoustic conditions; it cannot determine whether a room is occupied.
- Click **Stop Monitoring** or close the window to stop the microphone stream.
