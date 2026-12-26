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

try:
    import webrtcvad
except ImportError:
    webrtcvad = None


APP_TITLE = "DormMonitor｜自動聲音事件監測"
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
    """Continuous in-memory audio analysis with VAD-based event segmentation."""

    FRAME_DURATION_MS = 20
    ANALYSIS_EVERY_FRAMES = 5
    EVENT_HISTORY_LIMIT = 3000

    def __init__(self) -> None:
        self._audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=QUEUE_SIZE)
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._stream: Any = None
        self._lock = threading.Lock()
        self._history: deque[float] = deque(maxlen=HISTORY_SIZE)
        self._recent_frames: deque[dict[str, Any]] = deque(maxlen=25)
        self._noise_levels: deque[float] = deque(maxlen=1500)
        self._events: deque[dict[str, Any]] = deque(maxlen=self.EVENT_HISTORY_LIMIT)
        self._totals: dict[str, float] = {
            "安靜": 0.0,
            "一般人聲": 0.0,
            "高音量人聲（疑似喊叫）": 0.0,
            "其他噪音": 0.0,
            "分析不可用": 0.0,
        }
        self._current_state = "分析中"
        self._candidate_state = "分析中"
        self._candidate_count = 0
        self._current_event: dict[str, Any] | None = None
        self._analysis_counter = 0
        self._speech_ratio = 0.0
        self._noise_floor_dbfs: float | None = None
        self._latest: dict[str, float] = {
            "rms": 0.0,
            "peak": 0.0,
            "dbfs": -160.0,
            "peak_dbfs": -160.0,
            "speech_ratio": 0.0,
            "noise_floor_dbfs": -160.0,
            "voice_dbfs": -160.0,
        }
        self._dropped_blocks = 0
        self.callback_warning = ""
        self.sample_rate = 0
        self.device_index: int | None = None
        self.started_at = 0.0
        self.running = False
        self.vad_available = False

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

    @staticmethod
    def _median(values: list[float]) -> float:
        if not values:
            return -160.0
        ordered = sorted(values)
        middle = len(ordered) // 2
        if len(ordered) % 2:
            return ordered[middle]
        return (ordered[middle - 1] + ordered[middle]) / 2.0

    def _process_vad_frame(self, frame_bytes: bytes, vad: Any) -> None:
        frame_samples = array.array("h")
        frame_samples.frombytes(frame_bytes)
        if sys.byteorder != "little":
            frame_samples.byteswap()
        if not frame_samples:
            return

        count = len(frame_samples)
        sum_squares = sum(int(value) * int(value) for value in frame_samples)
        rms = math.sqrt(sum_squares / count) / 32768.0
        peak = max(abs(int(value)) for value in frame_samples) / 32768.0
        rms_dbfs = to_dbfs(rms)
        peak_dbfs = to_dbfs(peak)

        try:
            speech = bool(vad.is_speech(frame_bytes, self.sample_rate))
        except Exception as exc:
            self.callback_warning = f"VAD 分析失敗：{exc}"
            return

        now = time.monotonic()
        with self._lock:
            self._recent_frames.append(
                {
                    "speech": speech,
                    "rms_dbfs": rms_dbfs,
                    "peak_dbfs": peak_dbfs,
                    "time": now,
                }
            )
            if not speech:
                self._noise_levels.append(rms_dbfs)

            self._analysis_counter += 1
            if self._analysis_counter % self.ANALYSIS_EVERY_FRAMES == 0:
                self._classify_recent_window_locked(now)

    def _classify_recent_window_locked(self, now: float) -> None:
        frames = list(self._recent_frames)
        if len(frames) < 5:
            return

        speech_frames = [frame for frame in frames if frame["speech"]]
        speech_ratio = len(speech_frames) / len(frames)
        all_levels = [float(frame["rms_dbfs"]) for frame in frames]
        window_level = self._median(all_levels)
        noise_values = list(self._noise_levels)
        noise_floor = self._median(noise_values[-500:]) if len(noise_values) >= 10 else None
        voice_level = (
            self._median([float(frame["rms_dbfs"]) for frame in speech_frames])
            if speech_frames
            else -160.0
        )

        self._speech_ratio = speech_ratio
        self._noise_floor_dbfs = noise_floor

        if webrtcvad is None or not self.vad_available:
            state = "分析不可用"
        elif speech_ratio >= 0.16:
            if noise_floor is not None and voice_level >= noise_floor + 12.0:
                state = "高音量人聲（疑似喊叫）"
            else:
                state = "一般人聲"
        elif noise_floor is not None and window_level >= noise_floor + 8.0:
            state = "其他噪音"
        else:
            state = "安靜"

        self._latest["speech_ratio"] = speech_ratio
        self._latest["noise_floor_dbfs"] = noise_floor if noise_floor is not None else -160.0
        self._latest["voice_dbfs"] = voice_level

        if state != self._candidate_state:
            self._candidate_state = state
            self._candidate_count = 1
        else:
            self._candidate_count += 1

        # Loud vocal events are allowed to register faster; quieter states
        # require a little more persistence to avoid flickering.
        required_count = 2 if state == "高音量人聲（疑似喊叫）" else 3
        if state != self._current_state and self._candidate_count >= required_count:
            self._close_current_event_locked(now)
            self._current_state = state
            self._current_event = {
                "state": state,
                "start_clock": time.strftime("%H:%M:%S"),
                "end_clock": "進行中",
                "start_monotonic": now,
                "duration": 0.0,
                "max_rms_dbfs": window_level,
                "max_peak_dbfs": max(float(frame["peak_dbfs"]) for frame in frames),
                "max_speech_ratio": speech_ratio,
                "closed": False,
            }
            self._events.append(self._current_event)
        elif self._current_event is not None:
            self._current_event["duration"] = max(
                0.0, now - float(self._current_event["start_monotonic"])
            )
            self._current_event["max_rms_dbfs"] = max(
                float(self._current_event["max_rms_dbfs"]), window_level
            )
            self._current_event["max_peak_dbfs"] = max(
                float(self._current_event["max_peak_dbfs"]),
                max(float(frame["peak_dbfs"]) for frame in frames),
            )
            self._current_event["max_speech_ratio"] = max(
                float(self._current_event["max_speech_ratio"]), speech_ratio
            )

    def _close_current_event_locked(self, now: float) -> None:
        if self._current_event is None or self._current_event.get("closed"):
            return

        duration = max(0.0, now - float(self._current_event["start_monotonic"]))
        self._current_event["duration"] = duration
        self._current_event["end_clock"] = time.strftime("%H:%M:%S")
        self._current_event["closed"] = True
        state = str(self._current_event["state"])
        self._totals[state] = self._totals.get(state, 0.0) + duration
        self._current_event = None

    def start(self, device_index: int) -> int:
        if self.running:
            raise RuntimeError("麥克風監測已經啟動。")

        devices = sd.query_devices()
        device_info = devices[device_index]
        default_rate = int(round(float(device_info.get("default_samplerate", 48000))))
        candidate_rates: list[int] = []
        # Prefer VAD-native rates; keep a device's 48 kHz default when available.
        for rate in (48000, 32000, 16000, 8000, default_rate, 44100):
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

        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

        self._stop_event.clear()
        self.callback_warning = ""
        self._dropped_blocks = 0
        self.device_index = device_index
        self.sample_rate = selected_rate
        self.vad_available = False
        self._recent_frames.clear()
        self._noise_levels.clear()
        self._events.clear()
        self._totals = {
            "安靜": 0.0,
            "一般人聲": 0.0,
            "高音量人聲（疑似喊叫）": 0.0,
            "其他噪音": 0.0,
            "分析不可用": 0.0,
        }
        self._current_state = "分析中"
        self._candidate_state = "分析中"
        self._candidate_count = 0
        self._current_event = None
        self._analysis_counter = 0
        self._speech_ratio = 0.0
        self._noise_floor_dbfs = None
        with self._lock:
            self._history.clear()
            self._latest = {
                "rms": 0.0,
                "peak": 0.0,
                "dbfs": -160.0,
                "peak_dbfs": -160.0,
                "speech_ratio": 0.0,
                "noise_floor_dbfs": -160.0,
                "voice_dbfs": -160.0,
            }

        self.started_at = time.monotonic()
        self.running = True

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
            self.running = False
            raise

        return selected_rate

    def _processing_loop(self) -> None:
        if array.array("h").itemsize != 2:
            self.callback_warning = "此 Python 環境的 16-bit audio buffer 格式不受支援。"
            return

        vad = None
        if webrtcvad is not None and self.sample_rate in (8000, 16000, 32000, 48000):
            try:
                vad = webrtcvad.Vad(1)
                self.vad_available = True
            except Exception as exc:
                self.callback_warning = f"無法初始化 WebRTC VAD：{exc}"
        else:
            self.callback_warning = (
                f"取樣率 {self.sample_rate} Hz 無法使用 WebRTC VAD；"
                "請選擇支援 8/16/32/48 kHz 的麥克風輸入。"
            )

        frame_sample_count = self.sample_rate * self.FRAME_DURATION_MS // 1000
        frame_byte_count = frame_sample_count * 2
        frame_buffer = bytearray()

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
                    self._latest["rms"] = rms
                    self._latest["peak"] = peak
                    self._latest["dbfs"] = to_dbfs(rms)
                    self._latest["peak_dbfs"] = to_dbfs(peak)

                frame_buffer.extend(payload)
                while len(frame_buffer) >= frame_byte_count:
                    frame_bytes = bytes(frame_buffer[:frame_byte_count])
                    del frame_buffer[:frame_byte_count]
                    if vad is not None:
                        self._process_vad_frame(frame_bytes, vad)
                    else:
                        with self._lock:
                            self._classify_unavailable_locked(time.monotonic())
            except (ValueError, OverflowError) as exc:
                self.callback_warning = f"音訊區塊處理錯誤：{exc}"

    def _classify_unavailable_locked(self, now: float) -> None:
        self._candidate_state = "分析不可用"
        self._candidate_count += 1
        if self._current_state != "分析不可用":
            self._close_current_event_locked(now)
            self._current_state = "分析不可用"
            self._current_event = {
                "state": "分析不可用",
                "start_clock": time.strftime("%H:%M:%S"),
                "end_clock": "進行中",
                "start_monotonic": now,
                "duration": 0.0,
                "max_rms_dbfs": -160.0,
                "max_peak_dbfs": -160.0,
                "max_speech_ratio": 0.0,
                "closed": False,
            }
            self._events.append(self._current_event)

    def snapshot(self) -> tuple[dict[str, float], list[float], int]:
        with self._lock:
            metrics = dict(self._latest)
            samples = list(self._history)
        return metrics, samples, self._dropped_blocks

    def event_snapshot(
        self,
    ) -> tuple[str, float, list[dict[str, Any]], dict[str, float]]:
        now = time.monotonic()
        with self._lock:
            current_state = self._current_state
            events = [dict(event) for event in self._events]
            totals = dict(self._totals)
            current_duration = 0.0
            if self._current_event is not None:
                current_duration = max(
                    0.0, now - float(self._current_event["start_monotonic"])
                )
                if events:
                    events[-1]["duration"] = current_duration
                    events[-1]["end_clock"] = "進行中"
                totals[current_state] = totals.get(current_state, 0.0) + current_duration
            return current_state, current_duration, events, totals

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

        with self._lock:
            self._close_current_event_locked(time.monotonic())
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
        self._selected_device_name = ""
        self._last_event_render_signature = ""

        self.root.title(APP_TITLE)
        self.root.geometry("960x780")
        self.root.minsize(880, 700)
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
        ttk.Button(buttons, text="複製自動事件報告", command=self.copy_test_report).pack(side="right")
        self.status_var = tk.StringVar(value="狀態：尚未開始")
        ttk.Label(buttons, textvariable=self.status_var, font=("Segoe UI", 10, "bold")).pack(
            side="left", padx=(16, 0)
        )

        state_box = ttk.LabelFrame(outer, text="即時聲音狀態", padding=10)
        state_box.pack(fill="x", pady=(4, 8))
        self.state_var = tk.StringVar(value="等待開始")
        self.state_detail_var = tk.StringVar(value="開始後自動分析，不需要手動標記說話或安靜。")
        ttk.Label(state_box, textvariable=self.state_var, font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(state_box, textvariable=self.state_detail_var, foreground="#536273").pack(
            anchor="w", pady=(3, 0)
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

        events_box = ttk.LabelFrame(outer, text="自動事件時間線（最近 30 段；自動記錄狀態切換）", padding=8)
        events_box.pack(fill="both", expand=True, pady=(0, 8))
        event_frame = ttk.Frame(events_box)
        event_frame.pack(fill="both", expand=True)
        self.event_text = tk.Text(
            event_frame,
            height=9,
            wrap="none",
            state="disabled",
            font=("Consolas", 9),
            bg="#101923",
            fg="#dce6ef",
            insertbackground="#ffffff",
            relief="flat",
        )
        self.event_text.pack(side="left", fill="both", expand=True)
        event_scroll = ttk.Scrollbar(event_frame, orient="vertical", command=self.event_text.yview)
        event_scroll.pack(side="right", fill="y")
        self.event_text.configure(yscrollcommand=event_scroll.set)

        waveform_box = ttk.LabelFrame(outer, text="即時波形（最近 2048 個取樣點）", padding=8)
        waveform_box.pack(fill="x", pady=(0, 4))
        self.wave_canvas = tk.Canvas(
            waveform_box, height=90, bg="#101923", highlightthickness=0
        )
        self.wave_canvas.pack(fill="x")
        self.draw_empty_canvas(self.wave_canvas, "等待麥克風輸入")

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(8, 0))
        self.resource_var = tk.StringVar(value=self._resource_text)
        ttk.Label(footer, textvariable=self.resource_var).pack(side="left")
        ttk.Label(
            footer,
            text="VAD 只判斷疑似人聲活動；高音量標記不等於已確認尖叫，也不代表有人在場。",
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
        self._last_event_render_signature = ""
        self.state_var.set("分析中")
        self.state_detail_var.set("正在建立背景噪聲基線並自動分析人聲活動。")
        self._render_event_log()
        self.status_var.set("狀態：自動監測中（本機）")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

    def _render_event_log(self) -> None:
        _state, _duration, events, _totals = self.monitor.event_snapshot()
        lines: list[str] = []
        for event in events[-30:]:
            duration = float(event.get("duration", 0.0))
            end_clock = str(event.get("end_clock", ""))
            state = str(event.get("state", ""))
            lines.append(
                f"{event.get('start_clock', '--:--:--')}  {end_clock:>8}  "
                f"{duration:6.1f}s  {state:<22}  "
                f"峰值 {float(event.get('max_peak_dbfs', -160.0)):6.1f} dBFS"
            )
        if not lines:
            lines = ["尚未產生事件。開始監測後，程式會自動記錄安靜、人聲及噪音狀態。"]

        content = "\n".join(lines)
        signature = content
        if signature == self._last_event_render_signature:
            return

        self.event_text.configure(state="normal")
        self.event_text.delete("1.0", "end")
        self.event_text.insert("1.0", content)
        self.event_text.see("end")
        self.event_text.configure(state="disabled")
        self._last_event_render_signature = signature

    def copy_test_report(self) -> None:
        metrics, _samples, dropped = self.monitor.snapshot()
        state, current_duration, events, totals = self.monitor.event_snapshot()
        elapsed = int(time.monotonic() - self.monitor.started_at) if self.monitor.started_at else 0
        cpu = f"{self._last_cpu:.1f}%" if self._last_cpu is not None else "不可用"
        memory = f"{self._last_memory:.1f} MB" if self._last_memory is not None else "不可用"
        sample_rate_text = f"{self.monitor.sample_rate:,} Hz" if self.monitor.sample_rate else "未啟動"

        total_classified = sum(totals.values())
        summary_lines = []
        for label in (
            "安靜",
            "一般人聲",
            "高音量人聲（疑似喊叫）",
            "其他噪音",
            "分析不可用",
        ):
            seconds = totals.get(label, 0.0)
            percentage = (100.0 * seconds / total_classified) if total_classified > 0 else 0.0
            summary_lines.append(f"{label}：{seconds:.1f} 秒（{percentage:.1f}%）")

        event_lines = []
        for event in events[-300:]:
            event_lines.append(
                f"{event.get('start_clock', '--:--:--')} - {event.get('end_clock', '')} | "
                f"{event.get('state', '')} | {float(event.get('duration', 0.0)):.1f} 秒 | "
                f"Peak {float(event.get('max_peak_dbfs', -160.0)):.1f} dBFS | "
                f"人聲比例最高 {float(event.get('max_speech_ratio', 0.0)) * 100:.0f}%"
            )

        report = [
            "DormMonitor 自動聲音事件測試報告",
            "",
            f"Python 版本：{sys.version.split()[0]}",
            f"VAD：{'WebRTC VAD 可用' if self.monitor.vad_available else '不可用'}",
            f"麥克風設備：{self._selected_device_name or '尚未選擇'}",
            f"取樣率：{sample_rate_text}",
            f"監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}",
            f"目前狀態：{state}（本狀態已持續 {current_duration:.1f} 秒）",
            f"目前 RMS：{metrics['dbfs']:.1f} dBFS",
            f"目前 Peak：{metrics['peak_dbfs']:.1f} dBFS",
            f"目前 VAD 人聲比例：{metrics.get('speech_ratio', 0.0) * 100:.1f}%",
            f"估計背景噪聲基線：{metrics.get('noise_floor_dbfs', -160.0):.1f} dBFS",
            f"程序 CPU：{cpu}",
            f"程序 RAM：{memory}",
            f"丟棄音訊區塊數：{dropped}",
            f"錯誤／提示：{self.monitor.callback_warning or '無'}",
            "",
            "各狀態累計時間：",
            *summary_lines,
            "",
            "自動事件明細（最近最多 300 段）：",
            *(event_lines if event_lines else ["尚未產生事件。"]),
            "",
            "判讀限制：一般人聲由 WebRTC VAD 推測；高音量人聲依人聲活動與相對背景電平推測。",
            "此版本無法確認尖叫、說話者身分或房間是否有人；遊戲音效、電視及音樂可能造成誤判。",
            "只保存本次運行中的數值摘要與事件時間，不保存原始音訊、不轉錄語音、不上傳音訊。",
        ]
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(report))
        self.root.update()
        messagebox.showinfo(
            "自動事件報告已複製",
            "完整事件時間線與統計已複製到剪貼簿。回到 ChatGPT 直接貼上即可。",
            parent=self.root,
        )

    def stop_monitoring(self) -> None:
        self.monitor.stop()
        self.status_var.set("狀態：已停止")
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.device_combo.configure(state="readonly")
        self.state_var.set("已停止")
        self.state_detail_var.set("自動事件已保留在本次視窗中，可複製測試報告。")
        self.draw_empty_canvas(self.wave_canvas, "監測已停止")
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
            state, state_duration, _events, _totals = self.monitor.event_snapshot()
            self.state_var.set(state)
            noise_floor = metrics.get("noise_floor_dbfs", -160.0)
            speech_ratio = metrics.get("speech_ratio", 0.0) * 100.0
            self.state_detail_var.set(
                f"本狀態持續 {state_duration:.1f} 秒  |  "
                f"VAD 人聲活動 {speech_ratio:.0f}%  |  "
                f"背景基線 {noise_floor:.1f} dBFS"
            )
            self.rms_var.set(f"RMS：{metrics['dbfs']:.1f} dBFS")
            self.peak_var.set(f"Peak：{metrics['peak_dbfs']:.1f} dBFS")
            self.drop_var.set(f"丟棄區塊：{dropped}")
            elapsed = max(0, int(now - self.monitor.started_at))
            self.elapsed_var.set(f"監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}")
            self.draw_waveform(samples)
            self._render_event_log()

            if self.monitor.callback_warning:
                self.status_var.set(f"狀態：監測中（提示：{self.monitor.callback_warning}）")
            elif dropped > 0:
                self.status_var.set("狀態：監測中（系統曾丟棄音訊區塊）")
            else:
                self.status_var.set("狀態：自動監測中")
        else:
            self._render_event_log()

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
