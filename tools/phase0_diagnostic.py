from __future__ import annotations

import array
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime, timezone
from remote_server import RemoteStatusServer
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


APP_TITLE = "DormMonitor｜宿舍環境監測"
BLOCK_SIZE = 2048
HISTORY_SIZE = 2048
QUEUE_SIZE = 4
UI_REFRESH_MS = 250
QUIET_RETURN_SECONDS = 300.0


def to_dbfs(value: float) -> float:
    """Convert a normalized digital amplitude to dBFS."""
    return 20.0 * math.log10(max(value, 1e-8))


class AudioMonitor:
    """Continuous in-memory audio analysis with VAD-based event segmentation."""

    FRAME_DURATION_MS = 20
    ANALYSIS_EVERY_FRAMES = 5
    EVENT_HISTORY_LIMIT = 3000
    DC_HIST_BINS = 1001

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
        self._next_event_id = 1
        self._sound_queue: queue.Queue[tuple[bytes, float, int, int]] = queue.Queue(maxsize=100)
        self._sound_stop = threading.Event()
        self._sound_thread: threading.Thread | None = None
        self._sound_status = "尚未啟動"
        self._sound_top: list[tuple[str, float]] = []
        self._sound_ms = 0.0
        self._sound_at = 0.0
        self._sound_dropped = 0
        self._sound_frame_seq = 0
        self._sound_generation = 0
        self._totals: dict[str, float] = {
            "安靜": 0.0,
            "一般人聲": 0.0,
            "高音量人聲（疑似喊叫）": 0.0,
            "其他噪音": 0.0,
            "分析不可用": 0.0,
        }
        self._clip_samples = 0
        self._total_samples = 0
        self._dc_blocks = 0
        self._dc_sum_fs = 0.0
        self._dc_abs_sum_fs = 0.0
        self._dc_abs_max_fs = 0.0
        self._dc_hist = [0] * self.DC_HIST_BINS
        self._current_state = "分析中"
        self._candidate_state = "分析中"
        self._candidate_count = 0
        self._current_event: dict[str, Any] | None = None
        self._analysis_counter = 0
        self._speech_run_frames = 0
        self._session_max_speech_run_frames = 0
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
            "dc_latest_fs": 0.0,
            "clip_ratio": 0.0,
            "window_speech_run_ms": 0.0,
            "speech_run_current_ms": 0.0,
            "speech_run_max_ms": 0.0,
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
        raw = array.array("h")
        raw.frombytes(frame_bytes)
        if sys.byteorder != "little":
            raw.byteswap()
        if not raw:
            return

        count = len(raw)
        dc_offset = sum(int(value) for value in raw) / count
        centered = array.array(
            "h",
            (
                max(-32768, min(32767, int(round(int(value) - dc_offset))))
                for value in raw
            ),
        )
        rms = math.sqrt(
            sum(int(value) * int(value) for value in centered) / count
        ) / 32768.0
        peak = max(abs(int(value)) for value in centered) / 32768.0
        rms_dbfs = to_dbfs(rms)
        peak_dbfs = to_dbfs(peak)

        # VAD expects signed 16-bit little-endian PCM. Remove DC offset first.
        if sys.byteorder != "little":
            centered.byteswap()
        vad_bytes = centered.tobytes()

        try:
            speech = bool(vad.is_speech(vad_bytes, self.sample_rate))
        except Exception as exc:
            self.callback_warning = f"VAD 分析失敗：{exc}"
            return

        now = time.monotonic()
        self._queue_model_frame(centered, now)
        with self._lock:
            if speech:
                self._speech_run_frames += 1
                self._session_max_speech_run_frames = max(
                    self._session_max_speech_run_frames,
                    self._speech_run_frames,
                )
            else:
                self._speech_run_frames = 0

            current_run_ms = self._speech_run_frames * self.FRAME_DURATION_MS
            session_max_run_ms = (
                self._session_max_speech_run_frames * self.FRAME_DURATION_MS
            )
            self._latest["speech_run_current_ms"] = current_run_ms
            self._latest["speech_run_max_ms"] = session_max_run_ms
            if self._current_event is not None:
                self._current_event["max_continuous_speech_ms"] = max(
                    float(self._current_event.get("max_continuous_speech_ms", 0.0)),
                    current_run_ms,
                )

            self._recent_frames.append(
                {
                    "speech": speech,
                    "rms_dbfs": rms_dbfs,
                    "peak_dbfs": peak_dbfs,
                    "crest_db": peak_dbfs - rms_dbfs,
                    "dc_offset_fs": (dc_offset / 32768.0) * 100.0,
                    "time": now,
                }
            )
            if not speech:
                self._noise_levels.append(rms_dbfs)

            self._analysis_counter += 1
            if self._analysis_counter % self.ANALYSIS_EVERY_FRAMES == 0:
                self._classify_recent_window_locked(now)

    def _queue_model_frame(self, centered: array.array, now: float) -> None:
        # Do not fill the bounded queue while the model is loading or unavailable.
        if self._sound_status != "已就緒":
            return
        rate = self.sample_rate
        if rate not in (16000, 32000, 48000):
            return
        # Queue the original-rate samples. The YAMNet worker performs one
        # anti-aliased conversion to 16 kHz before framing model windows.
        samples = array.array("f", (int(value) / 32768.0 for value in centered))
        self._sound_frame_seq += 1
        try:
            self._sound_queue.put_nowait(
                (samples.tobytes(), now, rate, self._sound_frame_seq)
            )
        except queue.Full:
            self._sound_dropped += 1

    def _save_sound_scores(
        self,
        scores: list[tuple[str, float]],
        frame_time: float,
        infer_ms: float,
        generation: int,
    ) -> None:
        with self._lock:
            if generation != self._sound_generation:
                return
            self._sound_top = list(scores)
            self._sound_ms = infer_ms
            self._sound_at = frame_time

            for event in reversed(self._events):
                start = float(event.get("start_monotonic", 0.0))
                end = float(event.get("end_monotonic", time.monotonic()))
                if start <= frame_time <= end:
                    score_map = event.setdefault("sound_scores", {})
                    for label, score in scores:
                        score_map[label] = max(
                            float(score_map.get(label, 0.0)),
                            float(score),
                        )
                    break

    def _sound_loop(
        self,
        audio_queue: queue.Queue[tuple[bytes, float, int, int]],
        stop_event: threading.Event,
        generation: int,
    ) -> None:
        try:
            from yamnet_model import HOP, WIN, Yamnet
            import numpy as np

            model = Yamnet(threads=2)
            with self._lock:
                if generation == self._sound_generation:
                    self._sound_status = "已就緒"
            raw_buffer = array.array("f")
            active_rate = 0
            hop = 0
            frame_size = 0
            last_frame_time = 0.0
            last_seq = 0
            kernel_cache: dict[int, Any] = {}

            while not stop_event.is_set() or not audio_queue.empty():
                try:
                    payload, frame_time, rate, frame_seq = audio_queue.get(timeout=0.1)
                except queue.Empty:
                    continue

                if rate not in (16000, 32000, 48000):
                    continue
                if rate != active_rate:
                    raw_buffer.clear()
                    active_rate = rate
                    factor = rate // 16000
                    frame_size = WIN * factor
                    hop = HOP * factor
                    last_frame_time = 0.0
                    last_seq = 0

                # Never join audio across a capture gap or a dropped input frame.
                if (
                    (last_seq and frame_seq != last_seq + 1)
                    or (last_frame_time and frame_time - last_frame_time > 0.06)
                ):
                    raw_buffer.clear()
                last_seq = frame_seq
                last_frame_time = frame_time

                block = array.array("f")
                block.frombytes(payload)
                raw_buffer.extend(block)

                while len(raw_buffer) >= frame_size:
                    raw = np.asarray(raw_buffer[:frame_size], dtype=np.float32)
                    factor = active_rate // 16000
                    if factor == 1:
                        wave = raw
                    else:
                        kernel = kernel_cache.get(active_rate)
                        if kernel is None:
                            positions = np.arange(31, dtype=np.float32) - 15.0
                            cutoff = 7500.0 / float(active_rate)
                            scale = 2.0 * cutoff
                            kernel = scale * np.sinc(scale * positions) * np.hamming(31)
                            kernel = kernel / np.sum(kernel)
                            kernel_cache[active_rate] = kernel
                        wave = np.convolve(raw, kernel, mode="same")[::factor]

                    if wave.size > WIN:
                        wave = wave[:WIN]
                    elif wave.size < WIN:
                        wave = np.pad(wave, (0, WIN - wave.size))

                    started = time.perf_counter()
                    scores = model.predict(wave)
                    infer_ms = (time.perf_counter() - started) * 1000.0
                    self._save_sound_scores(
                        scores,
                        frame_time,
                        infer_ms,
                        generation,
                    )
                    del raw_buffer[:hop]

        except Exception as exc:
            with self._lock:
                if generation == self._sound_generation:
                    self._sound_status = f"不可用：{exc}"

    def sound_snapshot(
        self,
    ) -> tuple[str, list[tuple[str, float]], float, int]:
        with self._lock:
            return (
                self._sound_status,
                list(self._sound_top),
                self._sound_ms,
                self._sound_dropped,
            )

    def _classify_recent_window_locked(self, now: float) -> None:
        frames = list(self._recent_frames)
        if len(frames) < 10:
            return

        speech_frames = [frame for frame in frames if frame["speech"]]
        speech_count = len(speech_frames)
        speech_ratio = speech_count / len(frames)

        # Mouse clicks often activate VAD for only one or two 20 ms frames.
        # Require a sustained run and enough positive frames before calling it speech.
        max_speech_run = 0
        run = 0
        for frame in frames:
            if frame["speech"]:
                run += 1
                max_speech_run = max(max_speech_run, run)
            else:
                run = 0

        all_levels = [float(frame["rms_dbfs"]) for frame in frames]
        window_level = self._median(all_levels)
        noise_values = list(self._noise_levels)
        noise_floor = self._median(noise_values[-500:]) if len(noise_values) >= 10 else None
        voice_level = (
            self._median([float(frame["rms_dbfs"]) for frame in speech_frames])
            if speech_frames
            else -160.0
        )

        noise_frames = [frame for frame in frames if not frame["speech"]]
        loud_noise_count = 0
        loud_noise_peak = -160.0
        if noise_floor is not None and noise_frames:
            loud_noise_count = sum(
                float(frame["rms_dbfs"]) >= noise_floor + 8.0
                for frame in noise_frames
            )
            loud_noise_peak = max(float(frame["rms_dbfs"]) for frame in noise_frames)

        voice_delta = voice_level - noise_floor if noise_floor is not None else 0.0
        speech_crest = [
            float(frame.get("crest_db", 0.0))
            for frame in speech_frames
        ]
        median_speech_crest = self._median(speech_crest)
        impulse_frames = [
            frame for frame in speech_frames
            if float(frame.get("crest_db", 0.0)) >= 18.0
        ]
        impulse_ratio = len(impulse_frames) / len(speech_frames) if speech_frames else 0.0
        impulse_peak = (
            max(float(frame["peak_dbfs"]) for frame in impulse_frames)
            if impulse_frames else -160.0
        )

        # High crest in most VAD-positive frames suggests an impact/click,
        # even when the room makes the transient ring for several frames.
        impulse_like = (
            speech_count >= 4
            and median_speech_crest >= 18.0
            and impulse_ratio >= 0.60
        )
        impulse_loud = (
            impulse_like
            and (
                noise_floor is None
                or impulse_peak >= noise_floor + 10.0
            )
        )

        # Require sustained speech activity; a tap or desk knock should not pass as speech.
        voice_active = (
            not impulse_like
            and speech_count >= 10
            and speech_ratio >= 0.40
            and max_speech_run >= 10
        )
        shout_delta_gate = 5.0 if self._current_state == "高音量人聲（疑似喊叫）" else 8.0
        shout_active = (
            not impulse_like
            and speech_count >= 17
            and speech_ratio >= 0.68
            and max_speech_run >= 18
            and voice_delta >= shout_delta_gate
        )

        self._speech_ratio = speech_ratio
        self._noise_floor_dbfs = noise_floor

        if webrtcvad is None or not self.vad_available:
            state = "分析不可用"
        elif shout_active:
            # This remains a high-volume speech estimate, not verified shouting.
            state = "高音量人聲（疑似喊叫）"
        elif voice_active:
            state = "一般人聲"
        elif impulse_loud:
            state = "其他噪音"
        elif (
            noise_floor is not None
            and loud_noise_count >= 3
            and loud_noise_peak >= noise_floor + 10.0
        ):
            state = "其他噪音"
        else:
            state = "安靜"

        self._latest["speech_ratio"] = speech_ratio
        self._latest["noise_floor_dbfs"] = noise_floor if noise_floor is not None else -160.0
        self._latest["voice_dbfs"] = voice_level
        self._latest["speech_crest_db"] = median_speech_crest
        self._latest["impulse_ratio"] = impulse_ratio
        self._latest["window_speech_run_ms"] = max_speech_run * self.FRAME_DURATION_MS

        if state != self._candidate_state:
            self._candidate_state = state
            self._candidate_count = 1
        else:
            self._candidate_count += 1

        # Require persistence across overlapping windows to prevent flicker.
        required_count = {
            "高音量人聲（疑似喊叫）": 6,
            "一般人聲": 5,
            "其他噪音": 4,
            "安靜": 5,
            "分析不可用": 2,
        }.get(state, 5)
        if state != self._current_state and self._candidate_count >= required_count:
            self._close_current_event_locked(now)
            self._current_state = state
            self._current_event = {
                "id": self._next_event_id,
                "annotation": "",
                "sound_scores": {},
                "state": state,
                "start_clock": time.strftime("%H:%M:%S"),
                "end_clock": "進行中",
                "start_monotonic": now,
                "duration": 0.0,
                "max_rms_dbfs": window_level,
                "max_peak_dbfs": max(float(frame["peak_dbfs"]) for frame in frames),
                "max_speech_ratio": speech_ratio,
                "max_speech_run_ms": max_speech_run * self.FRAME_DURATION_MS,
                "max_continuous_speech_ms": (
                    self._speech_run_frames * self.FRAME_DURATION_MS
                ),
                "max_speech_crest_db": median_speech_crest,
                "max_impulse_ratio": impulse_ratio,
                "closed": False,
            }
            self._events.append(self._current_event)
            self._next_event_id += 1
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
            self._current_event["max_speech_run_ms"] = max(
                float(self._current_event.get("max_speech_run_ms", 0.0)),
                max_speech_run * self.FRAME_DURATION_MS,
            )
            self._current_event["max_continuous_speech_ms"] = max(
                float(self._current_event.get("max_continuous_speech_ms", 0.0)),
                self._speech_run_frames * self.FRAME_DURATION_MS,
            )
            self._current_event["max_speech_crest_db"] = max(
                float(self._current_event.get("max_speech_crest_db", 0.0)),
                median_speech_crest,
            )
            self._current_event["max_impulse_ratio"] = max(
                float(self._current_event.get("max_impulse_ratio", 0.0)),
                impulse_ratio,
            )

    def _close_current_event_locked(self, now: float) -> None:
        if self._current_event is None or self._current_event.get("closed"):
            return

        duration = max(0.0, now - float(self._current_event["start_monotonic"]))
        self._current_event["duration"] = duration
        self._current_event["end_clock"] = time.strftime("%H:%M:%S")
        self._current_event["end_monotonic"] = now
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
        self._clip_samples = 0
        self._total_samples = 0
        self.device_index = device_index
        self.sample_rate = selected_rate
        self.vad_available = False
        self._recent_frames.clear()
        self._noise_levels.clear()
        self._events.clear()
        self._next_event_id = 1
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
        self._sound_generation += 1
        sound_generation = self._sound_generation
        self._sound_queue = queue.Queue(maxsize=100)
        self._sound_stop = threading.Event()
        self._sound_status = "正在載入模型"
        self._sound_top = []
        self._sound_ms = 0.0
        self._sound_at = 0.0
        self._sound_dropped = 0
        self._sound_frame_seq = 0
        self._speech_run_frames = 0
        self._session_max_speech_run_frames = 0
        self._speech_ratio = 0.0
        self._noise_floor_dbfs = None
        with self._lock:
            self._history.clear()
            self._dc_blocks = 0
            self._dc_sum_fs = 0.0
            self._dc_abs_sum_fs = 0.0
            self._dc_abs_max_fs = 0.0
            self._dc_hist = [0] * self.DC_HIST_BINS
            self._latest = {
                "rms": 0.0,
                "peak": 0.0,
                "dbfs": -160.0,
                "peak_dbfs": -160.0,
                "speech_ratio": 0.0,
                "noise_floor_dbfs": -160.0,
                "voice_dbfs": -160.0,
                "speech_crest_db": 0.0,
                "impulse_ratio": 0.0,
                "window_speech_run_ms": 0.0,
                "speech_run_current_ms": 0.0,
                "speech_run_max_ms": 0.0,
                "dc_latest_fs": 0.0,
                "clip_ratio": 0.0,
            }

        self.started_at = time.monotonic()
        self.running = True

        self._sound_thread = threading.Thread(
            target=self._sound_loop,
            args=(self._sound_queue, self._sound_stop, sound_generation),
            name="DormMonitorYAMNet",
            daemon=True,
        )
        self._sound_thread.start()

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
            self._sound_stop.set()
            if self._sound_thread is not None:
                self._sound_thread.join(timeout=1.0)
                self._sound_thread = None
            self.running = False
            raise

        return selected_rate

    def _processing_loop(self) -> None:
        if array.array("h").itemsize != 2:
            self.callback_warning = "此 Python 環境的 16-bit audio buffer 格式不受支援。"
            return

        vad = None
        if webrtcvad is None:
            self.callback_warning = (
                "找不到 WebRTC VAD 依賴。請關閉程序並重新執行 run_phase0.bat 安裝依賴。"
            )
        elif self.sample_rate not in (8000, 16000, 32000, 48000):
            self.callback_warning = (
                f"取樣率 {self.sample_rate} Hz 無法使用 WebRTC VAD；"
                "請選擇支援 8/16/32/48 kHz 的麥克風輸入。"
            )
        else:
            try:
                vad = webrtcvad.Vad(2)
                self.vad_available = True
            except Exception as exc:
                self.callback_warning = f"無法初始化 WebRTC VAD：{exc}"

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
                dc_offset = sum(int(value) for value in samples) / count
                clipped = sum(
                    1 for value in samples
                    if int(value) >= 32767 or int(value) <= -32768
                )
                centered = array.array(
                    "h",
                    (
                        max(-32768, min(32767, int(round(int(value) - dc_offset))))
                        for value in samples
                    ),
                )
                rms = math.sqrt(
                    sum(int(value) * int(value) for value in centered) / count
                ) / 32768.0
                peak = max(abs(int(value)) for value in centered) / 32768.0
                normalized = (float(value) / 32768.0 for value in centered)

                self._clip_samples += clipped
                self._total_samples += count
                dc_offset_fs = (dc_offset / 32768.0) * 100.0
                abs_dc_offset_fs = abs(dc_offset_fs)
                dc_bucket = min(
                    self.DC_HIST_BINS - 1,
                    int(abs_dc_offset_fs * 10.0),
                )
                clip_ratio = (
                    100.0 * self._clip_samples / self._total_samples
                    if self._total_samples else 0.0
                )

                with self._lock:
                    self._history.extend(normalized)
                    self._latest["rms"] = rms
                    self._latest["peak"] = peak
                    self._latest["dbfs"] = to_dbfs(rms)
                    self._latest["peak_dbfs"] = to_dbfs(peak)
                    self._latest["dc_latest_fs"] = dc_offset_fs
                    self._latest["clip_ratio"] = clip_ratio
                    self._dc_blocks += 1
                    self._dc_sum_fs += dc_offset_fs
                    self._dc_abs_sum_fs += abs_dc_offset_fs
                    self._dc_abs_max_fs = max(self._dc_abs_max_fs, abs_dc_offset_fs)
                    self._dc_hist[dc_bucket] += 1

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
                "id": self._next_event_id,
                "annotation": "",
                "sound_scores": {},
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
            self._next_event_id += 1

    def _dc_summary_locked(self) -> dict[str, float]:
        blocks = self._dc_blocks
        if blocks <= 0:
            return {
                "dc_mean_fs": 0.0,
                "dc_mean_abs_fs": 0.0,
                "dc_p95_abs_fs": 0.0,
                "dc_max_abs_fs": 0.0,
                "dc_blocks": 0.0,
            }

        target = math.ceil(blocks * 0.95)
        seen = 0
        p95 = 0.0
        for index, count in enumerate(self._dc_hist):
            seen += count
            if seen >= target:
                # The histogram uses 0.1% FS-wide bins; return the bin midpoint.
                p95 = (index + 0.5) / 10.0
                break

        return {
            "dc_mean_fs": self._dc_sum_fs / blocks,
            "dc_mean_abs_fs": self._dc_abs_sum_fs / blocks,
            "dc_p95_abs_fs": p95,
            "dc_max_abs_fs": self._dc_abs_max_fs,
            "dc_blocks": float(blocks),
        }

    def snapshot(self) -> tuple[dict[str, float], list[float], int]:
        with self._lock:
            metrics = dict(self._latest)
            metrics.update(self._dc_summary_locked())
            metrics["clip_samples"] = float(self._clip_samples)
            metrics["total_samples"] = float(self._total_samples)
            samples = list(self._history)
        return metrics, samples, self._dropped_blocks

    def set_event_annotation(self, event_id: int, annotation: str) -> bool:
        """Attach a user-provided note to one event in the current session."""
        with self._lock:
            for event in self._events:
                if int(event.get("id", -1)) == event_id:
                    event["annotation"] = annotation.strip()
                    return True
        return False

    def add_manual_marker(self) -> int:
        """Insert a timestamped marker without changing acoustic state totals."""
        now = time.monotonic()
        with self._lock:
            event_id = self._next_event_id
            self._next_event_id += 1
            event = {
                "id": event_id,
                "annotation": "",
                "sound_scores": {},
                "state": "手動標記",
                "start_clock": time.strftime("%H:%M:%S"),
                "end_clock": "手動",
                "start_monotonic": now,
                "duration": 0.0,
                "max_rms_dbfs": float(self._latest.get("dbfs", -160.0)),
                "max_peak_dbfs": float(self._latest.get("peak_dbfs", -160.0)),
                "max_speech_ratio": float(self._latest.get("speech_ratio", 0.0)),
                "max_speech_run_ms": float(self._latest.get("window_speech_run_ms", 0.0)),
                "max_continuous_speech_ms": float(self._latest.get("speech_run_current_ms", 0.0)),
                "max_speech_crest_db": float(self._latest.get("speech_crest_db", 0.0)),
                "max_impulse_ratio": float(self._latest.get("impulse_ratio", 0.0)),
                "manual": True,
                "closed": True,
            }
            self._events.append(event)
            return event_id

    def event_snapshot(
        self,
    ) -> tuple[str, float, list[dict[str, Any]], dict[str, float]]:
        now = time.monotonic()
        with self._lock:
            current_state = self._current_state
            events = [
                dict(
                    event,
                    sound_scores=dict(event.get("sound_scores", {})),
                )
                for event in self._events
            ]
            totals = dict(self._totals)
            current_duration = 0.0
            if self._current_event is not None:
                current_duration = max(
                    0.0, now - float(self._current_event["start_monotonic"])
                )
                for event in events:
                    if int(event.get("id", -1)) == int(self._current_event.get("id", -2)):
                        event["duration"] = current_duration
                        event["end_clock"] = "進行中"
                        break
                totals[current_state] = totals.get(current_state, 0.0) + current_duration
            return current_state, current_duration, events, totals

    def status_snapshot(self) -> tuple[str, float]:
        now = time.monotonic()
        with self._lock:
            current_state = self._current_state
            current_duration = 0.0
            if self._current_event is not None:
                current_duration = max(
                    0.0, now - float(self._current_event["start_monotonic"])
                )
            return current_state, current_duration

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
        self._sound_stop.set()
        if self._sound_thread is not None:
            self._sound_thread.join(timeout=3.0)
            self._sound_thread = None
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
        self.remote_server = RemoteStatusServer(self._remote_status)
        self.remote_server.start()
        self.resource_sampler = WindowsResourceSampler()
        self.selected_device_index: int | None = None
        self.selected_device_label = ""
        self._last_resource_update = 0.0
        self._resource_text = "資源資訊：等待取樣"
        self._last_cpu: float | None = None
        self._last_memory: float | None = None
        self._selected_device_name = ""
        self._last_event_render_signature = ""
        self._note_editor: ttk.Entry | None = None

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
        ttk.Label(heading, text="安靜狀態與回宿舍提示", font=("Segoe UI", 11)).pack(
            side="right", pady=(6, 0)
        )

        ttk.Label(
            outer,
            text="本機即時分析 · 不錄音 · 不保存音訊 · 遠端僅提供授權狀態查詢",
            foreground="#245b45",
        ).pack(anchor="w", pady=(4, 4))
        remote_text = (
            f"手機服務：{self.remote_server.url}  |  讀取碼：{self.remote_server.key_path.name}"
            if self.remote_server.running
            else f"手機服務未啟動：{self.remote_server.error or '未知錯誤'}"
        )
        ttk.Label(outer, text=remote_text, foreground="#52616f").pack(anchor="w", pady=(0, 12))

        device_row = ttk.Frame(outer)
        device_row.pack(fill="x", pady=(0, 8))
        self.device_var = tk.StringVar(value="正在自動選擇內置麥克風……")
        ttk.Label(device_row, text="自動選擇設備：").pack(side="left")
        ttk.Label(
            device_row,
            textvariable=self.device_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", fill="x", expand=True, padx=(6, 8))
        ttk.Button(device_row, text="重新偵測", command=self.refresh_devices).pack(side="left")

        device_diagnostic_row = ttk.Frame(outer)
        device_diagnostic_row.pack(fill="x", pady=(0, 8))
        ttk.Button(
            device_diagnostic_row,
            text="複製麥克風設備清單",
            command=self.copy_device_diagnostics,
        ).pack(side="left")
        ttk.Button(
            device_diagnostic_row,
            text="比較麥克風輸入",
            command=self.open_mic_check,
        ).pack(side="left", padx=(8, 0))
        ttk.Label(
            device_diagnostic_row,
            text="比較 Intel WASAPI / MME / DirectSound 等介面的 DC、底噪與削波；不保存音訊。",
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

        state_box = ttk.LabelFrame(outer, text="宿舍環境狀態", padding=10)
        state_box.pack(fill="x", pady=(4, 8))
        self.state_var = tk.StringVar(value="等待開始")
        self.state_detail_var = tk.StringVar(value="開始後自動分析，不需要手動標記說話或安靜。")
        self.sound_var = tk.StringVar(value="輔助分析：等待開始")
        ttk.Label(state_box, textvariable=self.state_var, font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(state_box, textvariable=self.state_detail_var, foreground="#536273").pack(
            anchor="w", pady=(3, 0)
        )
        ttk.Label(state_box, textvariable=self.sound_var, foreground="#245b45").pack(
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

        events_box = ttk.LabelFrame(
            outer,
            text="聲音變化記錄（診斷用；日常使用無需操作）",
            padding=8,
        )
        events_box.pack(fill="both", expand=True, pady=(0, 8))
        event_tools = ttk.Frame(events_box)
        event_tools.pack(fill="x", pady=(0, 5))
        ttk.Button(
            event_tools,
            text="標記此刻",
            command=self.mark_now,
        ).pack(side="left")
        ttk.Label(
            event_tools,
            text="僅供排查漏記：可手動補標事件；日常使用無需操作。",
            foreground="#536273",
        ).pack(side="left", padx=(8, 0))
        event_frame = ttk.Frame(events_box)
        event_frame.pack(fill="both", expand=True)
        cols = ("start", "end", "duration", "state", "peak", "note")
        self.event_tree = ttk.Treeview(
            event_frame,
            columns=cols,
            show="headings",
            height=9,
            selectmode="browse",
        )
        heads = {
            "start": ("開始", 76, "center"),
            "end": ("結束", 76, "center"),
            "duration": ("時長", 62, "center"),
            "state": ("自動判斷", 180, "w"),
            "peak": ("事件最大 Peak", 112, "center"),
            "note": ("實際情況（雙擊填寫）", 330, "w"),
        }
        for col, (title, width, anchor) in heads.items():
            self.event_tree.heading(col, text=title)
            self.event_tree.column(col, width=width, minwidth=55, anchor=anchor, stretch=(col == "note"))
        self.event_tree.pack(side="left", fill="both", expand=True)
        event_scroll = ttk.Scrollbar(
            event_frame,
            orient="vertical",
            command=self.event_tree.yview,
        )
        event_scroll.pack(side="right", fill="y")
        self.event_tree.configure(yscrollcommand=event_scroll.set)
        self.event_tree.bind("<Double-1>", self._edit_event_note)
        ttk.Label(
            events_box,
            text="需要排查誤判時，可雙擊事件填寫實際情況；日常使用無需標註。",
            foreground="#536273",
        ).pack(anchor="w", pady=(5, 0))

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

    @staticmethod
    def _is_intel_array(device: dict[str, Any]) -> bool:
        name = str(device.get("name", "")).casefold()
        is_array = (
            "麥克風陣列" in name
            or "麦克风阵列" in name
            or "microphone array" in name
        )
        is_intel = (
            "英特爾" in name
            or "英特尔" in name
            or "intel" in name
            or "智音技術" in name
        )
        return is_array and is_intel

    def refresh_devices(self) -> None:
        try:
            devices, default_input = self.monitor.list_input_devices()
        except Exception as exc:
            self.selected_device_index = None
            self.selected_device_label = ""
            self.device_var.set("無法讀取設備")
            self.start_button.configure(state="disabled")
            self.status_var.set("狀態：無法列出音訊設備")
            messagebox.showerror(
                "設備查詢失敗",
                f"無法讀取 Windows 音訊輸入設備。\\n\\n{exc}",
                parent=self.root,
            )
            return

        # Match by device name and host API: numeric indices change across sessions.
        intel_arrays = [
            device for device in devices if self._is_intel_array(device)
        ]
        wasapi_arrays = [
            device for device in intel_arrays
            if "wasapi" in str(device.get("hostapi", "")).casefold()
        ]

        selected = None
        note = "首選 Intel WASAPI"
        if wasapi_arrays:
            selected = wasapi_arrays[0]
        elif intel_arrays:
            rank = {"mme": 0, "directsound": 1, "wdm-ks": 2}
            selected = sorted(
                intel_arrays,
                key=lambda item: min(
                    (
                        value for key, value in rank.items()
                        if key in str(item.get("hostapi", "")).casefold()
                    ),
                    default=99,
                ),
            )[0]
            note = "Intel WASAPI 不可用，使用其他 Intel 麥克風介面"
        else:
            usable = [
                device for device in devices
                if not any(
                    token in str(device.get("name", "")).casefold()
                    for token in (
                        "sound mapper",
                        "primary sound capture",
                        "立體聲混音",
                        "stereo mix",
                    )
                )
            ]
            wasapi_usable = [
                device for device in usable
                if "wasapi" in str(device.get("hostapi", "")).casefold()
            ]
            if wasapi_usable:
                selected = wasapi_usable[0]
            elif default_input is not None:
                selected = next(
                    (
                        device for device in usable
                        if int(device["index"]) == default_input
                    ),
                    None,
                )
            if selected is not None:
                note = "找不到 Intel 陣列，使用可用輸入設備作備選"

        if selected is None:
            self.selected_device_index = None
            self.selected_device_label = ""
            self.device_var.set("找不到可用的內置麥克風")
            self.start_button.configure(state="disabled")
            self.status_var.set("狀態：沒有可自動選擇的設備")
            return

        self.selected_device_index = int(selected["index"])
        self.selected_device_label = (
            f"[{selected['index']}] {selected['name']} — {selected['hostapi']}（{note}）"
        )
        self.device_var.set(self.selected_device_label)
        self.start_button.configure(state="normal")
        self.status_var.set("狀態：麥克風已自動選擇")

    def open_mic_check(self) -> None:
        if self.monitor.running:
            messagebox.showwarning(
                "請先停止監測",
                "比較音訊介面前，請先按「停止監測」，避免兩個程序同時打開麥克風。",
                parent=self.root,
            )
            return

        path = os.path.join(os.path.dirname(__file__), "mic_check.py")
        try:
            subprocess.Popen(
                [sys.executable, path],
                cwd=os.path.dirname(os.path.dirname(__file__)),
            )
            self.status_var.set("已開啟麥克風輸入比較工具")
        except Exception as exc:
            messagebox.showerror(
                "無法開啟比較工具",
                f"啟動麥克風比較工具失敗：\n\n{exc}",
                parent=self.root,
            )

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
        if self.selected_device_index is None:
            messagebox.showwarning("找不到麥克風", "目前沒有可自動選擇的內置麥克風。請按「重新偵測」。", parent=self.root)
            return

        selected = self.selected_device_label
        self.start_button.configure(state="disabled")
        try:
            rate = self.monitor.start(self.selected_device_index)
        except Exception as exc:
            self.start_button.configure(state="normal")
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
        for item in self.event_tree.get_children():
            self.event_tree.delete(item)
        self.state_var.set("分析中")
        self.state_detail_var.set("正在建立背景噪聲基線並自動分析人聲活動。")
        self._render_event_log()
        self.status_var.set("狀態：自動監測中（本機）")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

    def mark_now(self) -> None:
        if not self.monitor.running:
            messagebox.showinfo(
                "尚未開始監測",
                "請先開始監測，再於聲音發生時按「標記此刻」。",
                parent=self.root,
            )
            return

        self.monitor.add_manual_marker()
        self._render_event_log()
        items = self.event_tree.get_children()
        if items:
            self.event_tree.see(items[-1])
        self.status_var.set("已新增人工標記：雙擊該列最後一欄填寫實際情況")

    def _edit_event_note(self, event: Any) -> None:
        item = self.event_tree.identify_row(event.y)
        column = self.event_tree.identify_column(event.x)
        if not item or column != "#6":
            return

        box = self.event_tree.bbox(item, column)
        if not box:
            return
        x, y, width, height = box
        current = self.event_tree.set(item, "note")
        if current == "雙擊輸入實際情況":
            current = ""

        if self._note_editor is not None:
            try:
                self._note_editor.destroy()
            except tk.TclError:
                pass

        editor = ttk.Entry(self.event_tree)
        self._note_editor = editor
        editor.insert(0, current)
        editor.select_range(0, "end")
        editor.place(x=x, y=y, width=width, height=height)
        editor.focus_set()

        finished = False

        def finish(save: bool = True) -> None:
            nonlocal finished
            if finished:
                return
            finished = True
            value = editor.get().strip()
            try:
                editor.destroy()
            except tk.TclError:
                pass
            self._note_editor = None
            if not save:
                return
            event_id = int(item)
            self.monitor.set_event_annotation(event_id, value)
            self.event_tree.set(
                item,
                "note",
                value if value else "雙擊輸入實際情況",
            )
            self.status_var.set("標註已加入本次測試報告")

        editor.bind("<Return>", lambda _e: finish(True))
        editor.bind("<Escape>", lambda _e: finish(False))
        editor.bind("<FocusOut>", lambda _e: finish(True))

    def _render_event_log(self) -> None:
        _state, _duration, events, _totals = self.monitor.event_snapshot()
        visible = events[-30:]
        wanted: set[str] = set()
        added = False

        for event in visible:
            event_id = int(event.get("id", 0))
            item = str(event_id)
            wanted.add(item)
            values = (
                str(event.get("start_clock", "--:--:--")),
                str(event.get("end_clock", "")),
                f"{float(event.get('duration', 0.0)):.1f}s",
                str(event.get("state", "")),
                f"{float(event.get('max_peak_dbfs', -160.0)):.1f} dBFS",
                str(event.get("annotation", "")) or "雙擊輸入實際情況",
            )
            if self.event_tree.exists(item):
                self.event_tree.item(item, values=values)
            else:
                self.event_tree.insert("", "end", iid=item, values=values)
                added = True

        for item in self.event_tree.get_children():
            if item not in wanted:
                self.event_tree.delete(item)

        if added and visible:
            self.event_tree.see(str(int(visible[-1].get("id", 0))))

    def copy_test_report(self) -> None:
        metrics, _samples, dropped = self.monitor.snapshot()
        state, current_duration, events, totals = self.monitor.event_snapshot()
        display_state, display_detail = self._status_display(state, current_duration)
        sound_status, sound_top, sound_ms, sound_dropped = self.monitor.sound_snapshot()
        sound_text = ", ".join(f"{name} {score:.2f}" for name, score in sound_top) or "暫無分類結果"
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
            class_map = event.get("sound_scores", {})
            class_text = ", ".join(
                f"{name} {float(score):.2f}"
                for name, score in sorted(
                    class_map.items(),
                    key=lambda item: float(item[1]),
                    reverse=True,
                )[:5]
            ) or "無"
            event_lines.append(
                f"{event.get('start_clock', '--:--:--')} - {event.get('end_clock', '')} | "
                f"{event.get('state', '')} | {float(event.get('duration', 0.0)):.1f} 秒 | "
                f"事件內最大瞬間 Peak {float(event.get('max_peak_dbfs', -160.0)):.1f} dBFS | "
                f"人聲比例最高 {float(event.get('max_speech_ratio', 0.0)) * 100:.0f}% | "
                f"窗口內最長連續人聲 {float(event.get('max_speech_run_ms', 0.0)):.0f} ms | "
                f"事件內最長連續人聲 {float(event.get('max_continuous_speech_ms', 0.0)):.0f} ms | "
                f"Crest {float(event.get('max_speech_crest_db', 0.0)):.1f} dB | "
                f"疑似瞬態幀 {float(event.get('max_impulse_ratio', 0.0)) * 100:.0f}% | "
                f"YAMNet 分數：{class_text} | "
                f"實際情況：{str(event.get('annotation', '')).strip() or '未標註'}"
            )

        report = [
            "DormMonitor 自動聲音事件測試報告",
            "",
            f"Python 版本：{sys.version.split()[0]}",
            f"VAD：{'WebRTC VAD Mode 2 可用' if self.monitor.vad_available else '不可用'}",
            f"YAMNet：{sound_status}",
            f"YAMNet 最近分類分數（未校準，非概率）：{sound_text}",
            f"YAMNet 丟棄音訊幀：{sound_dropped}",
            f"YAMNet 最近一次推理耗時：{sound_ms:.1f} ms",
            f"麥克風設備：{self._selected_device_name or '尚未選擇'}",
            f"取樣率：{sample_rate_text}",
            f"監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}",
            f"目前狀態：{state}（本狀態已持續 {current_duration:.1f} 秒）",
            f"回宿舍提示：{display_state}",
            f"回宿舍判斷：{display_detail}",
            f"目前 RMS：{metrics['dbfs']:.1f} dBFS",
            f"目前 Peak：{metrics['peak_dbfs']:.1f} dBFS",
            f"目前 VAD 人聲比例：{metrics.get('speech_ratio', 0.0) * 100:.1f}%",
            f"最近 500ms 窗口內最長連續 VAD 人聲：{metrics.get('window_speech_run_ms', 0.0):.0f} ms",
            f"目前連續 VAD 人聲：{metrics.get('speech_run_current_ms', 0.0):.0f} ms",
            f"本次監測最長連續 VAD 人聲：{metrics.get('speech_run_max_ms', 0.0):.0f} ms",
            f"VAD 人聲幀峰值/RMS 差中位數：{metrics.get('speech_crest_db', 0.0):.1f} dB",
            f"疑似瞬態人聲幀比例：{metrics.get('impulse_ratio', 0.0) * 100:.1f}%",
            f"估計背景噪聲基線：{metrics.get('noise_floor_dbfs', -160.0):.1f} dBFS",
            "DC 偏移統計（整次監測；按輸入音訊區塊計算）：",
            f"最新區塊 DC 偏移：{metrics.get('dc_latest_fs', 0.0):.3f}% FS",
            f"全程平均 DC 偏移（帶符號）：{metrics.get('dc_mean_fs', 0.0):.3f}% FS",
            f"全程平均絕對 DC 偏移：{metrics.get('dc_mean_abs_fs', 0.0):.3f}% FS",
            f"全程 P95 絕對 DC 偏移：約 {metrics.get('dc_p95_abs_fs', 0.0):.3f}% FS",
            f"全程最大絕對 DC 偏移：{metrics.get('dc_max_abs_fs', 0.0):.3f}% FS",
            f"DC 統計區塊數：{int(metrics.get('dc_blocks', 0.0))}",
            f"削波樣本比例：{metrics.get('clip_ratio', 0.0):.5f}%",
            f"削波樣本數：{int(metrics.get('clip_samples', 0.0))} / {int(metrics.get('total_samples', 0.0))}",
            f"峰值與 RMS 差：{metrics['peak_dbfs'] - metrics['dbfs']:.1f} dB",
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
            "判讀限制：提高連續人聲比例與時長門檻，並使用峰值/RMS 差辨識短促敲擊型瞬態；這是啟發式過濾，仍需真實環境驗證。",
            "高音量人聲需更長、更連續的人聲活動，並加入音量遲滯與狀態穩定確認；仍無法可靠確認尖叫，遊戲音效、電視及音樂可能造成誤判。",
            "DC 偏移已在訊號分析前去除；報告中的 P95 使用 0.1% FS 寬度的直方圖分箱近似。削波比例與削波樣本數用於檢查輸入是否接近數碼滿刻度。事件 Peak 是該事件期間出現過的最大瞬間值。",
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

    @staticmethod
    def _format_duration(seconds: float) -> str:
        value = max(0, int(seconds))
        return f"{value // 60:02d}:{value % 60:02d}"

    @classmethod
    def _status_display(cls, state: str, duration: float) -> tuple[str, str]:
        """Translate diagnostic states into the dormitory decision the user needs."""
        if state == "安靜":
            elapsed = max(0.0, duration)
            elapsed_text = cls._format_duration(elapsed)
            if elapsed >= QUIET_RETURN_SECONDS:
                return (
                    "可以回宿舍",
                    f"環境已連續安靜 {elapsed_text}，達到 05:00 安靜確認時間。",
                )
            left = QUIET_RETURN_SECONDS - elapsed
            return (
                "安靜觀察中",
                f"已連續安靜 {elapsed_text} / 05:00；再安靜 {cls._format_duration(left)} 即可提示回宿舍。",
            )
        if state == "一般人聲":
            return "有人聲（一般音量）", "已檢測到人聲，安靜計時已重置。"
        if state == "高音量人聲（疑似喊叫）":
            return "吵鬧（疑似大聲喊叫）", "已檢測到持續高音量人聲，安靜計時已重置。"
        if state == "其他噪音":
            return "有較大聲音", "已檢測到明顯聲音，安靜計時已重置。"
        if state == "分析不可用":
            return "無法判斷", "音訊分析不可用；請檢查麥克風和監測狀態。"
        return "正在分析", "正在建立背景基線並分析聲音狀態。"

    def _remote_status(self) -> dict[str, Any]:
        updated_at = datetime.now(timezone.utc).isoformat()
        if not self.monitor.running:
            return {
                "monitoring": False,
                "state": "unavailable",
                "label": "監測未啟動",
                "detail": "電腦程式在線；請在 DormMonitor 按下開始監測。",
                "quiet_seconds": 0,
                "updated_at": updated_at,
            }

        state, duration = self.monitor.status_snapshot()
        state_key = {
            "安靜": "quiet",
            "一般人聲": "speech",
            "高音量人聲（疑似喊叫）": "loud",
            "其他噪音": "noise",
            "分析不可用": "unavailable",
        }.get(state, "unavailable")
        label, detail = self._status_display(state, duration)
        return {
            "monitoring": True,
            "state": state_key,
            "label": label,
            "detail": detail,
            "quiet_seconds": round(duration, 1) if state == "安靜" else 0,
            "updated_at": updated_at,
        }

    def refresh_ui(self) -> None:
        now = time.monotonic()

        if self.monitor.running:
            metrics, samples, dropped = self.monitor.snapshot()
            state, state_duration, _events, _totals = self.monitor.event_snapshot()
            display_state, display_detail = self._status_display(state, state_duration)
            self.state_var.set(display_state)
            sound_status, _sound_top, sound_ms, sound_dropped = self.monitor.sound_snapshot()
            if sound_status == "已就緒":
                self.sound_var.set(
                    f"輔助分析：正常運作 | 本機推理 {sound_ms:.1f} ms | 丟幀 {sound_dropped}"
                )
            elif sound_status == "正在載入模型":
                self.sound_var.set("輔助分析：模型正在啟動")
            else:
                self.sound_var.set(f"輔助分析：{sound_status}")
            self.state_detail_var.set(display_detail)
            self.rms_var.set(f"RMS：{metrics['dbfs']:.1f} dBFS")
            self.peak_var.set(f"Peak：{metrics['peak_dbfs']:.1f} dBFS")
            self.drop_var.set(f"丟棄區塊：{dropped}")
            elapsed = max(0, int(now - self.monitor.started_at))
            self.elapsed_var.set(f"監測時間：{elapsed // 60:02d}:{elapsed % 60:02d}")
            self.draw_waveform(samples)
            self._render_event_log()

            if self.monitor.callback_warning:
                self.status_var.set(
                    f"狀態：監測中（提示：{self.monitor.callback_warning}）"
                )
            elif dropped > 0:
                self.status_var.set("狀態：監測中（系統曾丟棄音訊區塊）")
            else:
                self.status_var.set("狀態：自動監測中")
        else:
            self._render_event_log()
            sound_status, sound_top, sound_ms, sound_dropped = self.monitor.sound_snapshot()
            self.sound_var.set(f"輔助分析：{sound_status}")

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
        self.remote_server.stop()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DormMonitorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
