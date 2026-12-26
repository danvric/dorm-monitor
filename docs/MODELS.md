# 聲音模型 / Sound Models

**繁體中文優先。English follows.**

## YAMNet

### 用途

DormMonitor 使用 Google 預訓練的 YAMNet AudioSet 聲音事件分類模型，辨識房間內的聲音類型。模型輸出 521 個類別的分數，包括：

- Speech、Conversation
- Shout、Bellow、Yell、Screaming
- Singing
- Computer keyboard、Typing、Clicking
- Knock、Tap、Bang
- Mechanical fan、Air conditioning
- Music、Television 等

YAMNet 只分類音訊事件，不識別說話者、不判斷聲音屬於哪一位舍友，也不轉錄語音。

### 官方來源

- 模型頁面：https://www.kaggle.com/models/google/yamnet/tfLite/classification-tflite
- 模型下載端點：https://tfhub.dev/google/lite-model/yamnet/classification/tflite/1?lite-format=tflite
- 521 類標籤：https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv
- 標籤原始檔：https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv
- YAMNet 說明：https://github.com/tensorflow/models/tree/master/research/audioset/yamnet

模型卡標示 Apache 2.0。重新分發模型或修改相關材料時，應保留上游授權及來源資訊。

### 輸入與輸出規格

| 項目 | 規格 |
|---|---|
| 類別數 | 521 |
| 輸入 | 單聲道 float32 波形 |
| 取樣率 | 16,000 Hz |
| 每次窗口 | 15,600 samples（0.975 秒） |
| 更新步長 | 7,680 samples（0.48 秒） |
| 輸出 | 形狀約為 1 × 521 的 float32 類別分數 |
| 模型檔案 | 約 4.13 MB |
| 推理執行 | 本機 CPU，獨立工作執行緒，2 個 LiteRT 執行緒 |

程式以短時記憶體緩衝將麥克風輸入轉成 16 kHz 單聲道波形，交給模型推理。Windows 端透過 LiteRT 的 `model_content` 介面從檔案位元組載入模型，避免專案路徑包含非 ASCII 字元時的檔案映射問題。首次啟動還會先完成模型載入及零值音訊推理測試，再啟動監測；TFHub 下載端點失敗時會嘗試 Google 官方 Kaggle 模型下載端點。推理分數、耗時及丟棄模型幀數會進入本次測試報告。

### 分數如何解讀

模型回傳的是類別分數。它們尚未針對 DormMonitor 的宿舍環境校準，也不是可以直接當成真實概率的數值。尤其不同聲音類別之間的分數不保證可直接比較。

目前模型以**旁路觀察模式**運作：

- 介面顯示前列類別與分數。
- 事件報告記錄事件期間各類別的最高分數。
- YAMNet 暫時不直接改變 VAD 狀態，也不直接觸發警報。
- 完成真實宿舍測試、誤報與漏報統計後，才決定是否把類別分數納入警報規則。

本項目的主要目標是辨認旁邊舍友的大聲喊叫，並觀察普通說話、唱歌、鍵盤、風扇和遊戲音效是否造成混淆。

### 本機檔案與隱私

首次執行 `run_phase0.bat` 時，程式會下載模型及標籤到專案根目錄的 `.models/`。該目錄已加入 `.gitignore`，不提交到 Git。

原始音訊只在記憶體中短暫處理，不建立錄音檔、不上傳音訊、不呼叫雲端推理服務。模型檔案會留在本機，後續監測無須再次下載。

## English

YAMNet is Google's pretrained AudioSet audio-event classifier. DormMonitor uses the quantized LiteRT classification model to produce scores for 521 sound classes, including speech, shouting/yelling/screaming, singing, keyboard typing, clicking, knocks, mechanical fans, air conditioning, music, and television.

YAMNet classifies sound events only. It does not identify speakers, determine which roommate produced a sound, or transcribe speech.

### Official sources

- Model page: https://www.kaggle.com/models/google/yamnet/tfLite/classification-tflite
- Model download endpoint: https://tfhub.dev/google/lite-model/yamnet/classification/tflite/1?lite-format=tflite
- Class map: https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv
- Raw class map: https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv
- YAMNet documentation: https://github.com/tensorflow/models/tree/master/research/audioset/yamnet

The model card lists Apache 2.0. Preserve upstream license and attribution information when redistributing the model or adapted materials.

### Input and output

| Item | Specification |
|---|---|
| Classes | 521 |
| Input | Mono float32 waveform |
| Sample rate | 16,000 Hz |
| Window | 15,600 samples (0.975 seconds) |
| Hop | 7,680 samples (0.48 seconds) |
| Output | Float32 class-score vector, approximately 1 × 521 |
| Model file | About 4.13 MB |
| Runtime | Local CPU, separate worker, 2 LiteRT threads |

DormMonitor uses a short in-memory audio buffer to prepare 16 kHz mono input. On Windows, the model is loaded from file bytes through LiteRT's `model_content` interface instead of memory-mapping the project path; this avoids path-opening failures when the project folder contains non-ASCII characters. First-run setup also loads the model and runs a zero-audio inference smoke test before the monitor starts. If the TFHub download endpoint fails, setup tries the official Kaggle model download endpoint. Class scores, inference time, and dropped model frames are included in the current test report.

### Score interpretation

The model returns class scores. They have not been calibrated for this dormitory and must not be interpreted as true probabilities. Scores across different classes are not guaranteed to be directly comparable.

YAMNet currently runs in **shadow mode**. It displays the top classes and records event-level scores, but it does not change VAD states or trigger alerts. Only after dormitory tests and false-positive / missed-event evaluation will its scores be considered for alert logic.

### Local files and privacy

On first launch, `run_phase0.bat` downloads the model and labels into the local `.models/` folder. This folder is ignored by Git. Raw audio remains in short-lived memory buffers only; no recordings are created, no audio is uploaded, and no cloud inference is used.
