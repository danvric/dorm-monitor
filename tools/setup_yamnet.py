from __future__ import annotations

import csv
import os
import tempfile
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".models"
MODEL = DEST / "yamnet.tflite"
LABELS = DEST / "yamnet_class_map.csv"

MODEL_URL = (
    "https://tfhub.dev/google/lite-model/yamnet/classification/tflite/1"
    "?lite-format=tflite"
)
LABEL_URL = (
    "https://raw.githubusercontent.com/tensorflow/models/master/"
    "research/audioset/yamnet/yamnet_class_map.csv"
)


def download(url: str, target: Path, check_model: bool = False) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="dm_", suffix=".tmp", dir=str(target.parent))
    os.close(fd)
    temp = Path(temp_name)
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "DormMonitor/1.0"},
        )
        with urllib.request.urlopen(request, timeout=60) as response, temp.open("wb") as file:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                file.write(block)

        size = temp.stat().st_size
        if check_model:
            if size < 1_000_000 or size > 20_000_000:
                raise RuntimeError(f"YAMNet 模型大小異常：{size:,} bytes")
            with temp.open("rb") as file:
                file.seek(4)
                magic = file.read(4)
            if magic != b"TFL3":
                raise RuntimeError("下載內容不是有效的 TensorFlow Lite 模型。")
        else:
            with temp.open("r", encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            if len(rows) != 521:
                raise RuntimeError(f"YAMNet 標籤數量錯誤：{len(rows)}，預期 521。")
            if rows[0].get("index") != "0" or rows[-1].get("index") != "520":
                raise RuntimeError("YAMNet 標籤索引不完整。")

        os.replace(temp, target)
        print(f"完成：{target.relative_to(ROOT)}（{size:,} bytes）")
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> int:
    try:
        if not MODEL.exists():
            print("下載 Google 官方量化 YAMNet 模型……")
            download(MODEL_URL, MODEL, check_model=True)
        else:
            print("YAMNet 模型已存在。")

        if not LABELS.exists():
            print("下載 AudioSet 521 類標籤……")
            download(LABEL_URL, LABELS)
        else:
            print("YAMNet 標籤已存在。")

        print("YAMNet 資產準備完成。")
        return 0
    except Exception as exc:
        print(f"YAMNet 資產下載失敗：{exc}")
        print("DormMonitor 仍可使用原有聲音監測；之後可重新執行 run_phase0.bat。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
