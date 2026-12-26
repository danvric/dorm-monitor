from __future__ import annotations

import csv
import os
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable

import numpy as np
from ai_edge_litert.interpreter import Interpreter


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".models"
MODEL = DEST / "yamnet.tflite"
LABELS = DEST / "yamnet_class_map.csv"
WIN = 15600
OUT = 521

MODEL_URLS = (
    "https://tfhub.dev/google/lite-model/yamnet/classification/tflite/1?lite-format=tflite",
    "https://www.kaggle.com/api/v1/models/google/yamnet/tfLite/classification-tflite/1/download",
)
LABEL_URL = (
    "https://raw.githubusercontent.com/tensorflow/models/master/"
    "research/audioset/yamnet/yamnet_class_map.csv"
)


def validate_labels(path: Path) -> None:
    with path.open("r", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    if len(rows) != OUT:
        raise RuntimeError(f"YAMNet 標籤數量錯誤：{len(rows)}，預期 {OUT}。")

    ids = {int(row["index"]) for row in rows}
    if ids != set(range(OUT)) or any(not row.get("display_name", "").strip() for row in rows):
        raise RuntimeError("YAMNet 標籤索引或名稱不完整。")


def validate_model(path: Path) -> None:
    data = path.read_bytes()
    size = len(data)
    if size < 1_000_000 or size > 20_000_000:
        raise RuntimeError(f"YAMNet 模型大小異常：{size:,} bytes")
    if data[4:8] != b"TFL3":
        raise RuntimeError("檔案標頭不是 TFL3，下載內容不是有效的 TensorFlow Lite 模型。")

    # Read bytes instead of using model_path. This also avoids Windows mmap
    # failures when the project directory contains non-ASCII characters.
    interpreter = Interpreter(model_content=data, num_threads=2)
    inputs = interpreter.get_input_details()
    outputs = interpreter.get_output_details()
    if len(inputs) != 1 or len(outputs) != 1:
        raise RuntimeError("YAMNet 預期只有一個輸入及一個輸出。")

    in_idx = int(inputs[0]["index"])
    out_idx = int(outputs[0]["index"])
    interpreter.resize_tensor_input(in_idx, [WIN], strict=True)
    interpreter.allocate_tensors()

    in_info = interpreter.get_input_details()[0]
    out_info = interpreter.get_output_details()[0]
    if tuple(int(x) for x in in_info["shape"]) != (WIN,):
        raise RuntimeError(f"YAMNet 輸入形狀錯誤：{in_info['shape']}")
    if np.dtype(in_info["dtype"]) != np.dtype(np.float32):
        raise RuntimeError(f"YAMNet 輸入類型錯誤：{in_info['dtype']}")
    if tuple(int(x) for x in out_info["shape"]) not in ((1, OUT), (OUT,)):
        raise RuntimeError(f"YAMNet 輸出形狀錯誤：{out_info['shape']}")

    # A full one-shot smoke test catches invalid/incomplete models at setup.
    interpreter.set_tensor(in_idx, np.zeros((WIN,), dtype=np.float32))
    interpreter.invoke()
    scores = np.asarray(interpreter.get_tensor(out_idx)).reshape(-1)
    if scores.size != OUT or not np.isfinite(scores).all():
        raise RuntimeError("YAMNet 空白音訊推理測試失敗。")


def download(url: str, target: Path, validator: Callable[[Path], None]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="dm_", suffix=".tmp", dir=str(target.parent))
    os.close(fd)
    temp = Path(temp_name)
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "DormMonitor/1.1"},
        )
        with urllib.request.urlopen(request, timeout=90) as response, temp.open("wb") as file:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                file.write(block)

        validator(temp)
        size = temp.stat().st_size
        os.replace(temp, target)
        print(f"完成：{target.relative_to(ROOT)}（{size:,} bytes）")
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def ensure_model() -> None:
    if MODEL.exists():
        try:
            validate_model(MODEL)
            print(f"YAMNet 模型已驗證（{MODEL.stat().st_size:,} bytes）。")
            return
        except Exception as exc:
            print(f"現有 YAMNet 模型未通過檢查：{exc}")
            MODEL.unlink(missing_ok=True)

    errors: list[str] = []
    for url in MODEL_URLS:
        try:
            print(f"下載 YAMNet 模型：{url.split('/')[2]} ……")
            download(url, MODEL, validate_model)
            return
        except Exception as exc:
            errors.append(f"{url.split('/')[2]}：{exc}")
            MODEL.unlink(missing_ok=True)

    raise RuntimeError("所有官方模型來源均失敗：\n" + "\n".join(errors))


def ensure_labels() -> None:
    if LABELS.exists():
        try:
            validate_labels(LABELS)
            print("YAMNet 521 類標籤已驗證。")
            return
        except Exception as exc:
            print(f"現有 YAMNet 標籤未通過檢查：{exc}")
            LABELS.unlink(missing_ok=True)

    download(LABEL_URL, LABELS, validate_labels)


def main() -> int:
    try:
        DEST.mkdir(parents=True, exist_ok=True)
        ensure_model()
        ensure_labels()
        print("YAMNet 模型、分類標籤及空白音訊推理測試全部通過。")
        return 0
    except Exception as exc:
        print(f"YAMNet 準備失敗：{exc}")
        print("DormMonitor 仍可使用原有 VAD 監測；修正模型問題後可重新執行 run_phase0.bat。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
