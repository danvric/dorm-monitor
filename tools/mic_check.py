from __future__ import annotations

import array
import math
import os
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

try:
    import sounddevice as sd
except ImportError as exc:
    raise SystemExit("找不到 sounddevice。請先執行 run_phase0.bat。") from exc


APP = "DormMonitor｜麥克風輸入比較"
DUR = 4.0
RATES = (48000, 32000, 16000, 44100)
BINS = 1001


def dbfs(value: float) -> float:
    return 20.0 * math.log10(max(value, 1e-8))


def is_intel_array(device: dict[str, Any]) -> bool:
    name = str(device.get("name", "")).casefold()
    arr = "麥克風陣列" in name or "麦克风阵列" in name or "microphone array" in name
    intel = "intel" in name or "英特爾" in name or "英特尔" in name or "智音技術" in name
    return arr and intel


def capture(device: dict[str, Any]) -> dict[str, Any]:
    index = int(device["index"])
    rate = int(device["rate"])
    stat: dict[str, Any] = {
        "samples": 0,
        "blocks": 0,
        "sum": 0.0,
        "abs_dc": 0.0,
        "max_dc": 0.0,
        "hist": [0] * BINS,
        "raw_sq": 0.0,
        "ac_sq": 0.0,
        "peak": 0,
        "clip": 0,
        "warning": "",
    }

    def cb(indata: Any, frames: int, time_info: Any, status: Any) -> None:
        if status:
            stat["warning"] = str(status)
        raw = array.array("h")
        raw.frombytes(bytes(indata))
        if not raw:
            return

        n = len(raw)
        total = sum(int(v) for v in raw)
        mean = total / n
        abs_mean = abs(mean) / 32768.0 * 100.0
        bucket = min(BINS - 1, int(abs_mean * 10.0))
        stat["samples"] += n
        stat["blocks"] += 1
        stat["sum"] += total
        stat["abs_dc"] += abs_mean
        stat["max_dc"] = max(stat["max_dc"], abs_mean)
        stat["hist"][bucket] += 1
        stat["raw_sq"] += sum(int(v) * int(v) for v in raw)
        stat["ac_sq"] += sum((int(v) - mean) ** 2 for v in raw)
        stat["peak"] = max(stat["peak"], max(abs(int(v)) for v in raw))
        stat["clip"] += sum(1 for v in raw if int(v) >= 32767 or int(v) <= -32768)

    started = time.monotonic()
    stream = sd.RawInputStream(
        device=index,
        samplerate=rate,
        channels=1,
        dtype="int16",
        blocksize=2048,
        callback=cb,
    )
    try:
        stream.start()
        time.sleep(DUR)
    finally:
        try:
            stream.stop()
        finally:
            stream.close()

    n = int(stat["samples"])
    blocks = int(stat["blocks"])
    if n <= 0 or blocks <= 0:
        raise RuntimeError("未收到有效音訊區塊")

    mean = float(stat["sum"]) / n
    raw_rms = math.sqrt(float(stat["raw_sq"]) / n) / 32768.0
    ac_rms = math.sqrt(float(stat["ac_sq"]) / n) / 32768.0
    target = math.ceil(blocks * 0.95)
    seen = 0
    p95 = 0.0
    for i, count in enumerate(stat["hist"]):
        seen += count
        if seen >= target:
            p95 = (i + 0.5) / 10.0
            break

    return {
        "index": index,
        "name": str(device["name"]),
        "api": str(device["api"]),
        "rate": rate,
        "seconds": time.monotonic() - started,
        "samples": n,
        "blocks": blocks,
        "dc_signed": mean / 32768.0 * 100.0,
        "dc_abs": float(stat["abs_dc"]) / blocks,
        "dc_p95": p95,
        "dc_max": float(stat["max_dc"]),
        "raw_rms": dbfs(raw_rms),
        "ac_rms": dbfs(ac_rms),
        "peak": dbfs(int(stat["peak"]) / 32768.0),
        "clip": int(stat["clip"]),
        "warning": str(stat["warning"]),
    }


def find_devices() -> list[dict[str, Any]]:
    devices = sd.query_devices()
    apis = sd.query_hostapis()
    found: list[dict[str, Any]] = []
    for index, info in enumerate(devices):
        if int(info.get("max_input_channels", 0)) <= 0:
            continue
        name = str(info.get("name", ""))
        api_index = int(info.get("hostapi", 0))
        api = str(apis[api_index].get("name", "Unknown")) if 0 <= api_index < len(apis) else "Unknown"
        item = {"index": index, "name": name, "api": api}
        if not is_intel_array(item):
            continue

        default_rate = int(round(float(info.get("default_samplerate", 48000))))
        rate = None
        for candidate in RATES:
            try:
                sd.check_input_settings(
                    device=index,
                    channels=1,
                    dtype="int16",
                    samplerate=candidate,
                )
                rate = candidate
                break
            except Exception:
                pass
        if rate is None:
            continue
        item["rate"] = rate
        item["default_rate"] = default_rate
        found.append(item)

    # Keep one test per audio interface to avoid duplicate aliases.
    unique: dict[str, dict[str, Any]] = {}
    for item in found:
        unique.setdefault(str(item["api"]).casefold(), item)
    return list(unique.values())


class MicCheck:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.results: list[dict[str, Any]] = []
        self.report = ""
        self.running = False

        root.title(APP)
        root.geometry("900x610")
        root.minsize(760, 500)
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        outer = ttk.Frame(root, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer,
            text="逐一測試 Intel 內置麥克風的 Windows 音訊介面",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="每個介面收集 4 秒數值；不保存音訊。請在各介面測試期間保持環境大致相同。",
        ).pack(anchor="w", pady=(4, 10))

        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(0, 8))
        self.start_btn = ttk.Button(bar, text="開始比較", command=self.start)
        self.start_btn.pack(side="left")
        self.copy_btn = ttk.Button(bar, text="複製診斷報告", command=self.copy, state="disabled")
        self.copy_btn.pack(side="left", padx=(8, 0))
        self.status = tk.StringVar(value="尚未開始")
        ttk.Label(bar, textvariable=self.status).pack(side="left", padx=12)

        cols = ("api", "rate", "dc", "p95", "rms", "ac", "peak", "clip", "ok")
        self.tree = ttk.Treeview(outer, columns=cols, show="headings", height=12)
        heads = {
            "api": ("音訊介面", 130),
            "rate": ("取樣率", 75),
            "dc": ("DC 平均", 90),
            "p95": ("DC P95", 85),
            "rms": ("原始 RMS", 90),
            "ac": ("去 DC RMS", 90),
            "peak": ("Peak", 85),
            "clip": ("削波數", 70),
            "ok": ("結果", 120),
        }
        for col, (title, width) in heads.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=55, anchor="center")
        self.tree.pack(fill="both", expand=True)

        self.detail = tk.Text(outer, height=9, wrap="word", font=("Consolas", 9))
        self.detail.pack(fill="both", expand=True, pady=(8, 0))
        self.detail.insert(
            "1.0",
            "重點：比較各介面的 DC 偏移、去除 DC 後的 RMS 及 Peak。若不同介面的 DC 差異很大，問題較可能在特定音訊處理鏈路；若各介面都相近，則需繼續檢查驅動或硬體。"
        )
        self.detail.configure(state="disabled")

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        self.start_btn.configure(state="disabled")
        self.copy_btn.configure(state="disabled")
        self.results = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.status.set("正在讀取設備……")
        threading.Thread(target=self.worker, daemon=True).start()

    def worker(self) -> None:
        try:
            devices = find_devices()
            if not devices:
                raise RuntimeError("找不到可測試的 Intel 麥克風陣列輸入介面。")

            for pos, device in enumerate(devices, start=1):
                self.root.after(
                    0,
                    self.status.set,
                    f"正在測試 {device['api']}（{pos}/{len(devices)}），請保持環境穩定……",
                )
                result = capture(device)
                self.results.append(result)
                self.root.after(0, self.add_result, result)

            self.report = self.make_report()
            self.root.after(0, self.finish)
        except Exception as exc:
            self.root.after(0, self.fail, str(exc))

    def add_result(self, result: dict[str, Any]) -> None:
        ok = result["warning"] or "完成"
        self.tree.insert(
            "",
            "end",
            values=(
                result["api"],
                f"{result['rate']:,} Hz",
                f"{result['dc_signed']:.2f}% FS",
                f"{result['dc_p95']:.2f}% FS",
                f"{result['raw_rms']:.1f} dBFS",
                f"{result['ac_rms']:.1f} dBFS",
                f"{result['peak']:.1f} dBFS",
                result["clip"],
                ok,
            ),
        )

    def make_report(self) -> str:
        lines = [
            "DormMonitor 麥克風輸入介面比較報告",
            f"Python：{__import__('sys').version.split()[0]}",
            f"測試時間：每個音訊介面 {DUR:.1f} 秒",
            "原始音訊只在記憶體中即時計算；不保存、不上傳。",
            "",
        ]
        for item in self.results:
            lines.extend([
                f"[{item['api']}] [{item['index']}] {item['name']}",
                f"取樣率：{item['rate']} Hz",
                f"樣本數：{item['samples']:,}；區塊數：{item['blocks']}",
                f"DC 平均（帶符號）：{item['dc_signed']:.3f}% FS",
                f"平均絕對 DC：{item['dc_abs']:.3f}% FS",
                f"DC P95：{item['dc_p95']:.3f}% FS",
                f"最大絕對 DC：{item['dc_max']:.3f}% FS",
                f"原始 RMS：{item['raw_rms']:.1f} dBFS",
                f"去 DC RMS：{item['ac_rms']:.1f} dBFS",
                f"Peak：{item['peak']:.1f} dBFS",
                f"削波樣本：{item['clip']}",
                f"音訊提示：{item['warning'] or '無'}",
                "",
            ])
        lines.extend([
            "判讀：DC 值用於檢查輸入偏移；去 DC RMS 反映扣除平均偏移後的環境訊號強度。",
            "各介面測試依次進行，現場聲音可能略有變化；這是輸入鏈路診斷，不是聲壓計或精確麥克風靈敏度校準。",
        ])
        return "\n".join(lines)

    def finish(self) -> None:
        self.running = False
        self.start_btn.configure(state="normal")
        self.copy_btn.configure(state="normal")
        self.status.set(f"完成：{len(self.results)} 個音訊介面")
        self.show_report()

    def fail(self, error: str) -> None:
        self.running = False
        self.start_btn.configure(state="normal")
        self.status.set("測試中止")
        messagebox.showerror("麥克風比較失敗", error, parent=self.root)

    def show_report(self) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", self.report)
        self.detail.configure(state="disabled")

    def copy(self) -> None:
        if not self.report:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.report)
        self.root.update()
        messagebox.showinfo("已複製", "麥克風輸入比較報告已複製。", parent=self.root)


def main() -> None:
    root = tk.Tk()
    MicCheck(root)
    root.mainloop()


if __name__ == "__main__":
    main()
