from __future__ import annotations

import json
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "cloud_config.json"
SEND_EVERY = 30.0


class CloudSync:
    """Send only the latest room state to CloudBase PostgreSQL RPC."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._busy = False
        self._last_send = 0.0
        self._status = "未設定"
        self._error = ""
        self._config = self._load_config()

    @staticmethod
    def _load_config() -> dict[str, str] | None:
        if not CONFIG.exists():
            return None
        try:
            data: Any = json.loads(CONFIG.read_text(encoding="utf-8"))
            url = str(data.get("push_url", "")).strip()
            api_key = str(data.get("api_key", "")).strip()
            write_key = str(data.get("write_key", "")).strip()
            if not url.startswith("https://") or len(api_key) < 20 or len(write_key) < 32:
                return None
            return {"url": url, "api_key": api_key, "write_key": write_key}
        except Exception:
            return None

    @staticmethod
    def _map_state(state: str) -> str:
        return {
            "安靜": "quiet",
            "一般人聲": "speech",
            "高音量人聲（疑似喊叫）": "loud",
            "其他噪音": "noise",
            "分析不可用": "unavailable",
        }.get(state, "unavailable")

    def update(self, state: str, duration: float) -> None:
        if not self._config:
            return
        now = time.monotonic()
        with self._lock:
            if self._busy or now - self._last_send < SEND_EVERY:
                return
            self._busy = True
            self._last_send = now

        payload = {
            "p_key": self._config["write_key"],
            "p_state": self._map_state(state),
            "p_quiet_seconds": int(max(0.0, duration)) if state == "安靜" else 0,
            "p_client_time": datetime.now(timezone.utc).isoformat(),
        }
        thread = threading.Thread(
            target=self._send,
            args=(payload,),
            name="CloudStatusSync",
            daemon=True,
        )
        thread.start()

    def _send(self, payload: dict[str, Any]) -> None:
        try:
            assert self._config is not None
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            request = urllib.request.Request(
                self._config["url"],
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + self._config["api_key"],
                },
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=8) as response:
                result = json.loads(response.read(4096).decode("utf-8"))
                if response.status != 200 or not result.get("ok"):
                    raise RuntimeError("CloudBase rejected the status update")
            with self._lock:
                self._status = "同步正常"
                self._error = ""
        except Exception as exc:
            with self._lock:
                self._status = "同步失敗"
                self._error = str(exc)[:180]
        finally:
            with self._lock:
                self._busy = False

    def snapshot(self) -> tuple[str, str]:
        with self._lock:
            if not self._config:
                return "未設定", "請執行 tools/setup_cloud.py"
            return self._status, self._error
