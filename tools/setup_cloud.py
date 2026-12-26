from __future__ import annotations

import json
import re
import secrets
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_ID = "dorm-monitor-d5g5uw9v9e01a4c4e"
API = f"https://{ENV_ID}.api.tcloudbasegateway.com/v1/rdb/rest/rpc"
CFG = ROOT / "cloud_config.json"
WEB = ROOT / "web"
SCHEMA = ROOT / "cloud" / "schema.sql"


def run_sql(sql: str, step: int, total: int) -> None:
    print(f"\n[{step}/{total}] 正在配置資料庫…")
    try:
        result = subprocess.run(
            ["tcb", "db", "execute", "-e", ENV_ID, "--sql", sql],
            check=False,
            text=True,
            encoding="utf-8",
        )
    except FileNotFoundError as exc:
        raise SystemExit("找不到 tcb。請先安裝 CloudBase CLI 並執行 tcb login。") from exc
    if result.returncode != 0:
        raise SystemExit(
            f"\n資料庫設定在第 {step} 步停止。請把終端機錯誤完整貼回來；"
            "已完成的前置步驟可安全重跑。"
        )


def main() -> None:
    print("DormMonitor CloudBase 資料庫初始化")
    print("環境：", ENV_ID)
    print("本工具只建立兩張表和兩個受密鑰保護的資料庫函數。")
    print("請從 CloudBase 控制台取得 Publishable Key（公開金鑰）。")
    api_key = input("\nPublishable Key：").strip()
    if len(api_key) < 20:
        raise SystemExit("Publishable Key 看起來不完整。")

    write_key = secrets.token_urlsafe(32)
    read_key = secrets.token_urlsafe(32)

    raw = SCHEMA.read_text(encoding="utf-8")
    raw = raw.replace("__WRITE_KEY__", write_key).replace("__READ_KEY__", read_key)
    parts = re.split(r"(?m)^-- STEP \d+\s*$", raw)
    statements = [part.strip() for part in parts if part.strip() and not part.lstrip().startswith("--")]
    if len(statements) != 13:
        raise SystemExit(f"SQL 步驟數異常：預期 13，實際 {len(statements)}。")

    for index, sql in enumerate(statements, start=1):
        run_sql(sql, index, len(statements))

    WEB.mkdir(parents=True, exist_ok=True)
    config = {
        "push_url": API + "/dm_push",
        "get_url": API + "/dm_get",
        "api_key": api_key,
        "write_key": write_key,
        "read_key": read_key,
    }
    CFG.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    js = {
        "url": API + "/dm_get",
        "api_key": api_key,
    }
    (WEB / "config.js").write_text(
        "window.DM_CONFIG = Object.freeze("
        + json.dumps(js, ensure_ascii=False)
        + ");\n",
        encoding="utf-8",
    )

    print("\n資料庫初始化完成。")
    print("本機同步設定：cloud_config.json（已加入 .gitignore）")
    print("手機讀取碼已保存在 cloud_config.json 的 read_key 欄位。")
    print("\n下一步：部署手機狀態頁")
    print(f"  tcb hosting deploy web -e {ENV_ID}")
    print("部署後用手機打開 CloudBase 提供的 HTTPS 網址，輸入 read_key。")
    print("切勿把 cloud_config.json 或 read_key 發佈到網上。")


if __name__ == "__main__":
    main()
