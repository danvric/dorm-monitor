from __future__ import annotations

import array
import cmath
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk
from typing import Any

try:
    import sounddevice as sd
except ImportError as exc:
    raise SystemExit(
        "找不到 sounddevice。請使用 run_phase0.bat 啟動，讓程式自動安裝依賴。"
    ) from exc


APP_TITLE = "DormMonitor｜麥克風診斷"
BLOCK_SIZE = 2048
HISTORY_SIZE = 2048
QUEUE_SIZE = 4
UI_REFRESH_MS = 250
SPECTRUM_REFRESH_MS = 500


def to_dbfs(value: float) -> float:
    """Convert a normalized digital amplitude to dBFS."""
    return 20.0 * math.log10(max(value, 1e-8))


def calculate_spectrum(samples: list[float], sample_rate: int) -> list[tuple[float, float]]:
    """Return a small Hann-windowed radix-2 FFT spectrum without NumPy."""
    n = HISTORY_SIZE
    if len(samples) < n:
        return []

    data = [
        complex(
            samples[i] * (0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1))),
            0.0,
        )
        for i in range(n)
    ]

    # Bit-reversal permutation.
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            data[i], data[j] = data[j], data[i]

    # Iterative Cooley-Tukey FFT.
    size = 2
    while size <= n:
        half = size // 2
        step = cmath.exp(-2j * math.pi / size)
        for start in range(0, n, size):
            factor = 1.0 + 0.0j
            for offset in range(half):
                even = data[start + offset]
                odd = factor * data[start + offset + half]
                data[start + offset] = even + odd
                data[start + offset + half] = even - odd
                factor *= step
        size *= 2

    max_frequency = min(8000.0, sample_rate / 2.0)
    max_bin = min(n // 2, int(max_frequency * n / sample_rate))
    result: list[tuple[float, float]] = []

    for index in range(1, max_bin + 1):
        magnitude = abs(data[index]) / (n / 2.0)
        frequency = index * sample_rate / n
        result.append((frequency, to_dbfs(magnitude)))

    return result


class AudioMonitor:
    """In-memory microphone capture and lightweight signal measurement."""

    def __init__(self) -> None:
        self._audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=QUEUE_SIZE)
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._stream: Any = None
        self._lock = threading.Lock()
        self._history: deque[float] = deque(maxlen=HISTORY_SIZE)
        self._latest: dict[str, float] = {
            "rms": 0.0,
            "peak": 0.0,
            "dbfs": -160.0,
            "peak_dbfs": -160.0,
        }
        self._dropped_blocks = 0
        self.callback_warning = ""
        self.sample_rate = 0
        self.device_index: int | None = None
        self.started_at = 0.0
        self.running = False

    @staticmethod
    def list_input_devices() -> tuple[list[dict[str, Any]], int | None]:
        devices = sd.query_devices()
        host_apis = sd.query_hostapis()
        inputs: list[dict[str, Any]] = []

        for index, device in enumerate(devices):
            channels = int(device.get("max_input_channels", 0))
            if channels <= 0:
                continue

            host_index = int(device.get("hostapi", 0))
            host_name = str(host_apis[host_index]["name"]) if host_apis else "Unknown API"
            inputs.append(
                {
                    "index": index,
                    "name": str(device["name"]),
                    "hostapi": host_name,
                    "channels": channels,
                    "default_rate": int(round(float(device.get("default_samplerate", 48000)))),
                }
            )

        default_input: int | None = None
        try:
            default_device = sd.default.device
            candidate = default_device[0] if isinstance(default_device, (tuple, list)) else default_device
            if candidate is not None and int(candidate) >= 0:
                default_input = int(candidate)
        except Exception:
            pass

        return inputs, default_input

    def _audio_callback(self, indata: Any, frames: int, time_info: Any, status: Any) -> None:
        if status:
            self.callback_warning = str(status)

        payload = bytes(indata)
        try:
            self._audio_queue.put_nowait(payload)
        except queue.Full:
            self._dropped_blocks += 1
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._audio_queue.put_nowait(payload)
            except queue.Full:
                self._dropped_blocks += 1

    def _processing_loop(self) -> None:
        if array.array("h").itemsize != 2:
            self.callback_warning = "此 Python 環境的 16-bit audio buffer 格式不受支援。"
            return

        while not self._stop_event.is_set() or not self._audio_queue.empty():
            try:
                payload = self._audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            samples = array.array("h")
            try:
                samples.frombytes(payload)
                if sys.byteorder != "little":
                    samples.byteswap()
                if not samples:
                    continue

                count = len(samples)
                sum_squares = sum(int(value) * int(value) for value in samples)
                rms = math.sqrt(sum_squares / count) / 32768.0
                peak = max(abs(int(value)) for value in samples) / 32768.0
                normalized = (float(value) / 32768.0 for value in samples)

                with self._lock:
                    self._history.extend(normalized)
                    self._latest = {
                        "rms": rms,
                        "peak": peak,
                        "dbfs": to_dbfs(rms),
                        "peak_dbfs": to_dbfs(peak),
                    }
            except (ValueError, OverflowError) as exc:
                self.callback_warning = f"音訊區塊處理錯誤：{exc}"

    def start(self, device_index: int) -> int:
        if self.running:
            raise RuntimeError("麥克風監測已經啟動。")

        devices = sd.query_devices()
        device_info = devices[device_index]
        default_rate = int(round(float(device_info.get("default_samplerate", 48000))))
        candidate_rates = []
        for rate in (16000, default_rate, 44100, 48000):
            if rate > 0 and rate not in candidate_rates:
                candidate_rates.append(rate)

        selected_rate: int | None = None
        last_error: Exception | None = None
        for rate in candidate_rates:
            try:
                sd.check_input_settings(
                    device=device_index,
                    channels=1,
                    dtype="int16",
                    samplerate=rate,
                )
                selected_rate = rate
                break
            except Exception as exc:
                last_error = exc

        if selected_rate is None:
            raise RuntimeError(
                "無法為這個麥克風找到可用的單聲道取樣率。\n"
                f"最後一次錯誤：{last_error}"
            )

        self._stop_event.clear()
        self.callback_warning = ""
        self._dropped_blocks = 0
        self.device_index = device_index
        self.sample_rate = selected_rate
        with self._lock:
            self._history.clear()
            self._latest = {
                "rms": 0.0,
                "peak": 0.0,
                "dbfs": -160.0,
                "peak_dbfs": -160.0,
            }

        self._worker = threading.Thread(
            target=self._processing_loop,
            name="DormMonitorAudioProcessor",
            daemon=True,
        )
        self._worker.start()

        try:
            self._stream = sd.RawInputStream(
                device=device_index,
                samplerate=selected_rate,
                channels=1,
                dtype="int16",
                blocksize=BLOCK_SIZE,
                callback=self._audio_callback,
            )
            self._stream.start()
        except Exception:
            self._stop_event.set()
            if self._worker is not None:
                self._worker.join(timeout=1.0)
            self._worker = None
            self._stream = None
            raise

        self.started_at = time.monotonic()
        self.running = True
        return selected_rate

    def snapshot(self) -> tuple[dict[str, float], list[float], int]:
        with self._lock:
            metrics = dict(self._latest)
            samples = list(self._history)
        return metrics, samples, self._dropped_blocks

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
            except Exception:
                pass
            try:
                self._stream.close()
            except Exception:
                pass
            self._stream = None

        self._stop_event.set()
        if self._worker is not None:
            self._worker.join(timeout=1.5)
            self._worker = None

        self.running = False


class WindowsResourceSampler:
    """Read this process' CPU time and working set using built-in Win32 APIs."""

    def __init__(self) -> None:
        self._available = os.name == "nt"
        self._kernel32: Any = None
        self._psapi: Any = None
        self._handle: Any = None
        self._last_cpu: int | None = None
        self._last_wall: float | None = None

        if not self._available:
            return

        try:
            import ctypes
            from ctypes import wintypes

            class FILETIME(ctypes.Structure):
                _fields_ = [
                    ("dwLowDateTime", wintypes.DWORD),
                    ("dwHighDateTime", wintypes.DWORD),
                ]

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            self._filetime_type = FILETIME
            self._memory_type = PROCESS_MEMORY_COUNTERS
            self._ctypes = ctypes
            self._wintypes = wintypes
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._psapi = ctypes.WinDLL("psapi", use_last_error=True)
            self._kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            self._handle = self._kernel32.GetCurrentProcess()
            self._kernel32.GetProcessTimes.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
                ctypes.POINTER(FILETIME),
            ]
            self._kernel32.GetProcessTimes.restype = wintypes.BOOL
            self._psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            self._psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        except Exception:
            self._available = False

    @staticmethod
    def _filetime_value(filetime: Any) -> int:
        return (int(filetime.dwHighDateTime) << 32) | int(filetime.dwLowDateTime)

    def sample(self) -> tuple[float | None, float | None]:
        if not self._available:
            return None, None

        creation = self._filetime_type()
        exit_time = self._filetime_type()
        kernel = self._filetime_type()
        user = self._filetime_type()

        ok = self._kernel32.GetProcessTimes(
            self._handle,
            self._ctypes.byref(creation),
            self._ctypes.byref(exit_time),
            self._ctypes.byref(kernel),
            self._ctypes.byref(user),
        )
        if not ok:
            return None, None

        cpu_100ns = self._filetime_value(kernel) + self._filetime_value(user)
        wall_now = time.perf_counter()
        cpu_percent: float | None = None

        if self._last_cpu is not None and self._last_wall is not None:
            wall_delta = wall_now - self._last_wall
            if wall_delta > 0:
                cpu_seconds = (cpu_100ns - self._last_cpu) / 10_000_000.0
                cpu_percent = max(
                    0.0,
                    min(100.0, 100.0 * cpu_seconds / wall_delta / max(os.cpu_count() or 1, 1)),
                )

        self._last_cpu = cpu_100ns
        self._last_wall = wall_now

        memory = self._memory_type()
        memory.cb = self._ctypes.sizeof(memory)
        memory_mb: float | None = None
        if self._psapi.GetProcessMemoryInfo(
            self._handle,
            self._ctypes.byref(memory),
            memory.cb,
        ):
            memory_mb = float(memory.WorkingSetSize) / (1024.0 * 1024.0)

        return cpu_percent, memory_mb


class DormMonitorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.monitor = AudioMonitor()
        self.resource_sampler = WindowsResourceSampler()
        self.device_map: dict[str, int] = {}
        self._last_spectrum_update = 0.0
        self._last_resource_update = 0.0
        self._resource_text = "資源資訊：等待取樣"
        self._last_cpu: float | None = None
        self._last_memory: float | None = None
        self._quiet_sample: dict[str, float] | None = None
        self._speech_sample: dict[str, float] | None = None
        self._selected_device_name = ""

        self.root.title(APP_TITLE)
        self.root.geometry("940x770")
        self.root.minsize(820, 690)
        self.root.configure(bg="#eef2f6")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_ui()
        self.refresh_devices()
        self.refresh_ui()

    def _build_ui(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#eef2f6")
        style.configure("TLabel", background="#eef2f6", foreground="#17212b", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Metric.TLabel", font=("Segoe UI", 13, "bold"))
        style.configure("TButton", font=("Segoe UI", 10), padding=6)

        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)

        heading = ttk.Frame(outer)
        heading.pack(fill="x")
        ttk.Label(heading, text="DormMonitor", style="Title.TLabel").pack(side="left")
        ttk.Label(heading, text="Phase 0｜麥克風診斷", font=("Segoe UI", 11)).pack(
            side="right", pady=(6, 0)
        )

        ttk.Label(
            outer,
            text="本機即時分析 · 不錄音 · 不保存音訊 · 不使用網絡",
            foreground="#245b45",
        ).pack(anchor="w", pady=(4, 12))

        device_row = ttk.Frame(outer)
        device_row.pack(fill="x", pady=(0, 8))
        ttk.Label(device_row, text="輸入設備：").pack(side="left")
        self.device_combo = ttk.Combobox(device_row, state="readonly", width=70)
        self.device_combo.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ttk.Button(device_row, text="重新整理", command=self.refresh_devices).pack(side="left")

        device_diagnostic_row = ttk.Frame(outer)
        device_diagnostic_row.pack(fill="x", pady=(0, 8))
        ttk.Button(
            device_diagnostic_row,
            text="複製麥克風設備診斷",
            command=self.copy_device_diagnostics,
        ).pack(side="left")
        ttk.Label(
            device_diagnostic_row,
            text="列出所有輸入設備及可用取樣率；不會啟動麥克風或錄音。",
            foreground="#536273",
        ).pack(side="left", padx=(10, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(0, 8))
        self.start_button = ttk.Button(buttons, text="開始監測", command=self.start_monitoring)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(
            buttons, text="停止監測", command=self.stop_monitoring, state="disabled"
        )
        self.stop_button.pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="記錄安靜基線", command=self.record_quiet_sample).pack(side="left", padx=(12, 0))
        ttk.Button(buttons, text="記錄正常說話", command=self.record_speech_sample).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="複製測試報告", command=self.copy_test_report).pack(side="right")
        self.status_var = tk.StringVar(value="狀態：尚未開始")
        ttk.Label(buttons, textvariable=self.status_var, font=("Segoe UI", 10, "bold")).pack(
            side="left", padx=(16, 0)
        )

        metrics = ttk.LabelFrame(outer, text="即時訊號數值", padding=10)
        metrics.pack(fill="x", pady=(4, 10))
        self.rms_var = tk.StringVar(value="RMS：—")
        self.peak_var = tk.StringVar(value="Peak：—")
        self.rate_var = tk.StringVar(value="取樣率：—")
        self.drop_var = tk.StringVar(value="丟棄區塊：0")
        self.elapsed_var = tk.StringVar(value="監測時間：—")
        metric_row = ttk.Frame(metrics)
        metric_row.pack(fill="x")
        for variable in (self.rms_var, self.peak_var, self.rate_var, self.drop_var, self.elapsed_var):
            ttk.Label(metric_row, textvariable=variable, style="Metric.TLabel").pack(
                side="left", padx=(0, 20)
            )

        waveform_box = ttk.LabelFrame(outer, text="即時波形（最近 2048 個取樣點）", padding=8)
        waveform_box.pack(fill="x", pady=(0, 10))
        self.wave_canvas = tk.Canvas(
            waveform_box, height=140, bg="#101923", highlightthickness=0
        )
        self.wave_canvas.pack(fill="x")
        self.draw_empty_canvas(self.wave_canvas, "等待麥克風輸入")

        spectrum_box = ttk.LabelFrame(outer, text="頻譜（FFT；相對 dBFS）", padding=8)
        spectrum_box.pack(fill="both", expand=True)
        self.spectrum_canvas = tk.Canvas(
            spectrum_box, height=190, bg="#101923", highlightthickness=0
        )
        self.spectrum_canvas.pack(fill="both", expand=True)
        self.draw_empty_canvas(self.spectrum_canvas, "開始監測後顯示頻譜")

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(8, 0))
        self.resource_var = tk.StringVar(value=self._resource_text)
        ttk.Label(footer, textvariable=self.resource_var).pack(side="left")
        ttk.Label(
            footer,
            text="此版本只量測訊號，不判斷人聲類別或是否有人。",
            foreground="#536273",
        ).pack(side="right")

    @staticmethod
    def draw_empty_canvas(canvas: tk.Canvas, text: str) -> None:
        canvas.delete("all")
        width = max(canvas.winfo_width(), 300)
        height = max(canvas.winfo_height(), 80)
        canvas.create_text(
            width / 2,
            height / 2,
            text=text,
            fill="#9eacb9",
            font=("Segoe UI", 11),
        )

    def refresh_devices(self) -> None:
        try:
            devices, default_input = self.monitor.list_input_devices()
        except Exception as exc:
            self.device_map.clear()
            self.device_combo["values"] = []
            self.status_var.set("狀態：無法列出音訊設備")
            messagebox.showerror(
                "設備查詢失敗",
                f"無法讀取 Windows 音訊輸入設備。\n\n{exc}",
                parent=self.root,
            )
            return

        self.device_map = {}
        values: list[str] = []
        default_label: str | None = None
        for device in devices:
            label = (
                f"[{device['index']}] {device['name']} "
                f"— {device['hostapi']} — 最多 {device['channels']} 聲道"
            )
            self.device_map[label] = int(device["index"])
            values.append(label)
            if int(device["index"]) == default_input:
                default_label = label

        self.device_combo["values"] = values
        if default_label:
            self.device_combo.set(default_label)
        elif values:
            self.device_combo.current(0)
        else:
            self.device_combo.set("")
            self.status_var.set("狀態：找不到可用的麥克風輸入設備")

    def copy_device_diagnostics(self) -> None:
        """Copy a safe, non-capturing inventory of all input devices."""
        try:
            devices = sd.query_devices()
            host_apis = sd.query_hostapis()
            current_default = None
            try:
                default_setting = sd.default.device
                candidate = (
                    default_setting[0]
                    if isinstance(default_setting, (tuple, list))
                    else default_setting
                )
                if candidate is not None and int(candidate) >= 0:
                    current_default = int(candidate)
            except Exception:
                pass

            try:
                pa_version, pa_text = sd.get_portaudio_version()
                portaudio_text = f"{pa_text} ({pa_version})"
            except Exception:
                portaudio_text = "無法取得"

            lines = [
                "DormMonitor 麥克風設備診斷",
                "",
                f"Python：{sys.version.split()[0]}",
                f"sounddevice：{getattr(sd, '__version__', '未知')}",
                f"PortAudio：{portaudio_text}",
                f"目前 Windows/PortAudio 預設輸入索引：{current_default if current_default is not None else '未知'}",
                "",
                "說明：此診斷只列舉設備並檢查取樣率設定，不會啟動任何麥克風串流，也不會錄音。",
                "MME、Windows WASAPI、DirectSound、WDM-KS 是音訊介面；同一支實體麥克風可能以多個介面重複出現。",
                "Microsoft Sound Mapper / Primary Sound Capture Driver 通常是系統預設映射名稱，不是最明確的實體硬體名稱。",
                "",
                "各音訊介面預設輸入設備：",
            ]

            for api_index, api in enumerate(host_apis):
                api_default = api.get("default_input_device", -1)
                lines.append(
                    f"  [{api_index}] {api.get('name', 'Unknown')}："
                    f"預設輸入索引 {api_default}"
                )

            lines.extend(["", "輸入設備清單："])
            input_count = 0
            for index, device in enumerate(devices):
                channels = int(device.get("max_input_channels", 0))
                if channels <= 0:
                    continue

                input_count += 1
                host_index = int(device.get("hostapi", 0))
                host_name = (
                    str(host_apis[host_index].get("name", "Unknown API"))
                    if 0 <= host_index < len(host_apis)
                    else "Unknown API"
                )
                name = str(device.get("name", "Unknown device"))
                default_rate = int(round(float(device.get("default_samplerate", 0))))
                flags: list[str] = []
                if index == current_default:
                    flags.append("目前預設輸入")
                host_default_input = -1
                if 0 <= host_index < len(host_apis):
                    host_default_input = int(host_apis[host_index].get("default_input_device", -1))
                if host_default_input == index:
                    flags.append("該音訊介面的預設輸入")
                lowered_name = name.casefold()
                if any(
                    token in lowered_name
                    for token in (
                        "microsoft sound mapper",
                        "primary sound capture driver",
                        "default -",
                    )
                ):
                    flags.append("系統預設映射名稱")
                flag_text = "；".join(flags) if flags else "—"

                candidate_rates: list[int] = []
                for rate in (default_rate, 16000, 32000, 44100, 48000):
                    if rate > 0 and rate not in candidate_rates:
                        candidate_rates.append(rate)

                supported_rates: list[int] = []
                rate_errors: list[str] = []
                for rate in candidate_rates:
                    try:
                        sd.check_input_settings(
                            device=index,
                            channels=1,
                            dtype="int16",
                            samplerate=rate,
                        )
                        supported_rates.append(rate)
                    except Exception as exc:
                        rate_errors.append(f"{rate} Hz: {str(exc).splitlines()[0]}")

                lines.extend(
                    [
                        f"[{index}] {name}",
                        f"  音訊介面：{host_name}",
                        f"  最大輸入聲道：{channels}",
                        f"  設備預設取樣率：{default_rate if default_rate else '未知'} Hz",
                        f"  單聲道 int16 可用取樣率：{', '.join(str(rate) for rate in supported_rates) if supported_rates else '未通過檢查'}",
                        f"  標記：{flag_text}",
                    ]
                )
                if not supported_rates and rate_errors:
                    lines.append(f"  檢查訊息：{rate_errors[0]}")
                lines.append("")

            if input_count == 0:
                lines.append("沒有找到可用的音訊輸入設備。")

            report = "\n".join(lines)
            self.root.clipboard_clear()
            self.root.clipboard_append(report)
            self.root.update()
            self.status_var.set(f"設備診斷完成：找到 {input_count} 個輸入設備")
            messagebox.showinfo(
                "設備診斷已複製",
                f"已找到 {input_count} 個輸入設備，完整診斷清單已複製到剪貼簿。\n\n"
                "請回到 ChatGPT 直接貼上。這個檢查沒有啟動麥克風，也沒有錄音。",
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror(
                "設備診斷失敗",
                f"無法取得音訊設備清單：\\n\\n{exc}",
                parent=self.root,
            )

    def start_monitoring(self) -> None:
        selected = self.device_combo.get()
        if selected not in self.device_map:
            messagebox.showwarning("尚未選擇設備", "請先選擇一個麥克風輸入設備。", parent=self.root)
            return

        self.start_button.configure(state="disabled")
        self.device_combo.configure(state="disabled")
        try:
            rate = self.monitor.start(self.device_map[selected])
        except Exception as exc:
            self.start_button.configure(state="normal")
            self.device_combo.configure(state="readonly")
            messagebox.showerror(
                "無法啟動麥克風",
                "請確認 Windows 麥克風權限已開啟，並關閉正在獨佔使用麥克風的程式。\n\n"
                f"詳細錯誤：\n{exc}",
                parent=self.root,
            )
            return

        self.rate_var.set(f"取樣率：{rate:,} Hz")
        self._selected_device_name = selected
        self._quiet_sample = None
        self._speech_sample = None
        self.status_var.set("狀態：監測中（本機）")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

    def _record_sample(self, kind: str) -> None:
        if not self.monitor.running:
            messagebox.showinfo("尚未監測", "請先按「開始監測」。", parent=self.root)
            return
        metrics, _samples, _dropped = self.monitor.snapshot()
        sample = {"rms_dbfs": metrics["dbfs"], "peak_dbfs": metrics["peak_dbfs"]}
        if kind == "quiet":
            self._quiet_sample = sample
            message = f"已記錄安靜基線：RMS {sample['rms_dbfs']:.1f} dBFS，Peak {sample['peak_dbfs']:.1f} dBFS"
        else:
            self._speech_sample = sample
            message = f"已記錄正常說話：RMS {sample['rms_dbfs']:.1f} dBFS，Peak {sample['peak_dbfs']:.1f} dBFS"
        self.status_var.set(message)

    def record_quiet_sample(self) -> None:
        self._record_sample("quiet")

    def record_speech_sample(self) -> None:
        self._record_sample("speech")

    def copy_test_report(self) -> None:
        metrics, _samples, dropped = self.monitor.snapshot()
        elapsed = int(time.monotonic() - self.monitor.started_at) if self.monitor.started_at else 0
        quiet_rms = f"{self._quiet_sample['rms_dbfs']:.1f} dBFS" if self._quiet_sample else "未記錄"
        quiet_peak = f"{self._quiet_sample['peak_dbfs']:.1f} dBFS" if self._quiet_sample else "未記錄"
        speech_rms = f"{self._speech_sample['rms_dbfs']:.1f} dBFS" if self._speech_sample else "未記錄"
        speech_peak = f"{self._speech_sample['peak_dbfs']:.1f} dBFS" if self._speech_sample else "未記錄"
        cpu = f"{self._last_cpu:.1f}%" if self._last_cpu is not None else "不可用"
        memory = f"{self._last_memory:.1f} MB" if self._last_memory is not None else "不可用"
        sample_rate_text = f"{self.monitor.sample_rate:,} Hz" if self.monitor.sample_rate else "未啟動"
        report = (
            "DormMonitor Phase 0 測試回報\n\n"
            f"Python 版本：{sys.version.split()[0]}\n"
            f"麥克風設備名稱：{self._selected_device_name or '尚未選擇'}\n"
            f"取樣率：{sample_rate_text}"
        )
        report += (
            f"\n\n安靜時 RMS：{quiet_rms}\n安靜時 Peak：{quiet_peak}"
            f"\n正常說話時 RMS：{speech_rms}\n正常說話時 Peak：{speech_peak}"
            f"\n\n目前 RMS：{metrics['dbfs']:.1f} dBFS\n目前 Peak：{metrics['peak_dbfs']:.1f} dBFS"
            f"\n監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}"
            f"\n程序 CPU：{cpu}\n程序 RAM：{memory}"
            f"\n丟棄音訊區塊數：{dropped}"
            f"\n筆記本風扇變化：請自行填寫（沒有變化／稍微變大／明顯變大）"
            f"\n波形與頻譜觀察：請自行填寫"
            f"\n錯誤訊息：{self.monitor.callback_warning or '無'}"
            "\n\n補充："
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(report)
        self.root.update()
        messagebox.showinfo("測試報告已複製", "測試報告已複製到剪貼簿。現在可以直接在對話中貼上。", parent=self.root)

    def stop_monitoring(self) -> None:
        self.monitor.stop()
        self.status_var.set("狀態：已停止")
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.device_combo.configure(state="readonly")
        self.draw_empty_canvas(self.wave_canvas, "監測已停止")
        self.draw_empty_canvas(self.spectrum_canvas, "監測已停止")
        self.rms_var.set("RMS：—")
        self.peak_var.set("Peak：—")
        self.rate_var.set("取樣率：—")
        self.elapsed_var.set("監測時間：—")

    def draw_waveform(self, samples: list[float]) -> None:
        canvas = self.wave_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 300)
        height = max(canvas.winfo_height(), 80)
        mid = height / 2
        canvas.create_line(0, mid, width, mid, fill="#425363")
        canvas.create_line(0, height * 0.1, width, height * 0.1, fill="#253440")
        canvas.create_line(0, height * 0.9, width, height * 0.9, fill="#253440")

        if len(samples) < 2:
            canvas.create_text(
                width / 2, mid, text="等待麥克風輸入", fill="#9eacb9"
            )
            return

        # Keep the display lightweight by plotting at most 512 points.
        display_samples = samples[-512:]
        points: list[float] = []
        usable_width = width - 12
        usable_height = height * 0.82
        for index, value in enumerate(display_samples):
            x = 6 + index * usable_width / (len(display_samples) - 1)
            y = mid - value * usable_height / 2
            points.extend((x, y))
        canvas.create_line(*points, fill="#5dd6a0", width=1.5, smooth=False)

    def draw_spectrum(self, samples: list[float]) -> None:
        canvas = self.spectrum_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 300)
        height = max(canvas.winfo_height(), 100)

        for db in (-20, -40, -60, -80):
            y = 8 + (-db / 80.0) * (height - 28)
            canvas.create_line(36, y, width - 8, y, fill="#253440")
            canvas.create_text(28, y, text=str(db), fill="#9eacb9", anchor="e")

        if len(samples) < HISTORY_SIZE or self.monitor.sample_rate <= 0:
            canvas.create_text(
                width / 2,
                height / 2,
                text="累積音訊樣本中……",
                fill="#9eacb9",
            )
            return

        spectrum = calculate_spectrum(samples, self.monitor.sample_rate)
        if not spectrum:
            return

        max_frequency = max(frequency for frequency, _ in spectrum)
        plot_left = 40
        plot_width = max(width - plot_left - 10, 1)
        plot_top = 8
        plot_height = max(height - 28, 1)
        points: list[float] = []

        for frequency, dbfs in spectrum:
            x = plot_left + (frequency / max_frequency) * plot_width
            clipped_db = max(-80.0, min(0.0, dbfs))
            y = plot_top + ((0.0 - clipped_db) / 80.0) * plot_height
            points.extend((x, y))

        if len(points) >= 4:
            canvas.create_line(*points, fill="#62b7ff", width=1.5)
        canvas.create_text(
            plot_left,
            height - 5,
            text="0 Hz",
            fill="#9eacb9",
            anchor="sw",
        )
        canvas.create_text(
            width - 10,
            height - 5,
            text=f"{max_frequency:.0f} Hz",
            fill="#9eacb9",
            anchor="se",
        )

    def refresh_ui(self) -> None:
        now = time.monotonic()

        if self.monitor.running:
            metrics, samples, dropped = self.monitor.snapshot()
            self.rms_var.set(
                f"RMS：{metrics['dbfs']:.1f} dBFS"
            )
            self.peak_var.set(
                f"Peak：{metrics['peak_dbfs']:.1f} dBFS"
            )
            self.drop_var.set(f"丟棄區塊：{dropped}")
            elapsed = max(0, int(now - self.monitor.started_at))
            self.elapsed_var.set(
                f"監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}"
            )
            self.draw_waveform(samples)

            if (now - self._last_spectrum_update) * 1000 >= SPECTRUM_REFRESH_MS:
                self.draw_spectrum(samples)
                self._last_spectrum_update = now

            if self.monitor.callback_warning:
                self.status_var.set(f"狀態：監測中（提示：{self.monitor.callback_warning}）")
            elif dropped > 0:
                self.status_var.set("狀態：監測中（系統曾丟棄音訊區塊）")
            else:
                self.status_var.set("狀態：監測中（本機）")

        if (now - self._last_resource_update) >= 2.0:
            cpu, memory = self.resource_sampler.sample()
            if cpu is not None and memory is not None:
                self._last_cpu = cpu
                self._last_memory = memory
                self._resource_text = f"程序資源：CPU {cpu:.1f}%  |  RAM {memory:.1f} MB"
            else:
                self._resource_text = "程序資源：Windows 計數器不可用"
            self.resource_var.set(self._resource_text)
            self._last_resource_update = now

        self.root.after(UI_REFRESH_MS, self.refresh_ui)

    def on_close(self) -> None:
        self.monitor.stop()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DormMonitorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
