from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np
from ai_edge_litert.interpreter import Interpreter


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / ".models" / "yamnet.tflite"
LABELS = ROOT / ".models" / "yamnet_class_map.csv"
WIN = 15600
HOP = 7680
TOP = 8


class Yamnet:
    """Small local wrapper for the quantized 521-class YAMNet model."""

    def __init__(self, threads: int = 2) -> None:
        if not MODEL.is_file() or not LABELS.is_file():
            raise FileNotFoundError(
                "YAMNet 模型未安裝。請執行 run_phase0.bat 完成首次下載。"
            )

        self.labels = self._load_labels(LABELS)
        self._model_data = MODEL.read_bytes()
        if len(self._model_data) < 1_000_000 or self._model_data[4:8] != b"TFL3":
            raise RuntimeError(
                "YAMNet 模型檔案無效或不完整。請刪除 .models/yamnet.tflite 後重新執行 run_phase0.bat。"
            )

        # Loading from bytes avoids Windows mmap/path issues, including
        # project folders whose names contain non-ASCII characters.
        self.interpreter: Any = Interpreter(
            model_content=self._model_data,
            num_threads=max(1, int(threads)),
        )

        inputs = self.interpreter.get_input_details()
        outputs = self.interpreter.get_output_details()
        if not inputs or not outputs:
            raise RuntimeError("YAMNet 模型沒有可用的輸入或輸出張量。")

        self.in_idx = int(inputs[0]["index"])
        self.out_idx = int(outputs[0]["index"])
        self.interpreter.resize_tensor_input(
            self.in_idx,
            [WIN],
            strict=True,
        )
        self.interpreter.allocate_tensors()

        shape = tuple(int(v) for v in self.interpreter.get_input_details()[0]["shape"])
        if shape != (WIN,):
            raise RuntimeError(f"YAMNet 輸入形狀不符：{shape}")
        out_shape = tuple(int(v) for v in self.interpreter.get_output_details()[0]["shape"])
        if out_shape not in ((1, 521), (521,)):
            raise RuntimeError(f"YAMNet 輸出形狀不符：{out_shape}")

    @staticmethod
    def _load_labels(path: Path) -> list[str]:
        labels = [""] * 521
        with path.open("r", encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                index = int(row["index"])
                if 0 <= index < len(labels):
                    labels[index] = row["display_name"].strip()

        if len(labels) != 521 or any(not item for item in labels):
            raise RuntimeError("YAMNet 分類標籤不完整，預期 521 個類別。")
        return labels

    def predict(self, audio: Any) -> list[tuple[str, float]]:
        wave = np.asarray(audio, dtype=np.float32)
        if wave.shape != (WIN,):
            raise ValueError(f"YAMNet 音訊長度應為 {WIN}，目前為 {wave.shape}")

        np.clip(wave, -1.0, 1.0, out=wave)
        self.interpreter.set_tensor(self.in_idx, wave)
        self.interpreter.invoke()
        scores = np.asarray(self.interpreter.get_tensor(self.out_idx)).reshape(-1)

        if scores.size != 521:
            raise RuntimeError(f"YAMNet 回傳 {scores.size} 個分數，預期 521。")

        indices = np.argsort(scores)[-TOP:][::-1]
        return [
            (self.labels[int(index)], float(scores[int(index)]))
            for index in indices
        ]
