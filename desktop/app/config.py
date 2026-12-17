"""配置持久化：JSON 透传 + 原子写 + 损坏恢复 + schema 版本迁移钩子。
前端 Settings 持有唯一字段模型；Python 端不重复定义字段，避免双端漂移。
"""
from __future__ import annotations

import json
import os
from typing import Any

from . import paths

SCHEMA_VERSION = 2


def load_raw() -> str | None:
    p = paths.config_file()
    if not p.exists():
        return None
    try:
        raw = p.read_text(encoding="utf-8")
    except Exception as e:
        paths.log(f"读取配置失败: {e}")
        return None
    if not raw.strip():
        return None
    try:
        value = json.loads(raw)
    except Exception as e:
        paths.log(f"配置损坏: {e}")
        return None
    current = int(value.get("schemaVersion", 0) or 0)
    if current < SCHEMA_VERSION:
        migrate(value, current)
        value["schemaVersion"] = SCHEMA_VERSION
        out = json.dumps(value, ensure_ascii=False, indent=2)
        write_raw(out)
        return out
    return raw


def write_raw(raw: str) -> bool:
    try:
        json.loads(raw)  # 校验
    except Exception:
        return False
    p = paths.config_file()
    tmp = str(p) + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(raw)
        os.replace(tmp, p)
        return True
    except Exception as e:
        paths.log(f"写配置失败: {e}")
        return False


def migrate(value: dict, from_version: int) -> None:
    if from_version < 1 and "schemaVersion" not in value:
        value["schemaVersion"] = 1
    # v1 -> v2：默认截图键 Ctrl+Shift+A -> F1（仅在旧默认值时升级）
    if from_version < 2:
        hk = (value.get("control") or {}).get("hotkeys") or {}
        if hk.get("region", "Ctrl+Shift+A") == "Ctrl+Shift+A":
            hk["region"] = "F1"
            value.setdefault("control", {})["hotkeys"] = hk


def get_json() -> dict:
    raw = load_raw()
    if raw is None:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def set_field(path: str, value: Any) -> dict:
    """按点分路径设置字段（兼容前端 updateSetting）。"""
    data = get_json()
    cur = data
    keys = path.split(".")
    for k in keys[:-1]:
        if not isinstance(cur.get(k), dict):
            cur[k] = {}
        cur = cur[k]
    cur[keys[-1]] = value
    write_raw(json.dumps(data, ensure_ascii=False))
    return data
