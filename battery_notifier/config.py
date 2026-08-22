"""Carrega os limiares e intervalos do config.toml (thresholds/intervals)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "config.default.toml"
USER_CONFIG_PATH = Path.home() / ".config" / "battery-notifier" / "config.toml"


@dataclass(frozen=True)
class Config:
    low_battery_percent: float
    critical_battery_percent: float
    normal_interval_s: int
    low_interval_s: int
    sound_enabled: bool = True
    success_grace_s: int = 120

    @staticmethod
    def from_dict(data: dict) -> "Config":
        thresholds = data.get("thresholds", {})
        intervals = data.get("intervals", {})
        sound = data.get("sound", {})
        success = data.get("success", {})
        return Config(
            low_battery_percent=float(thresholds.get("low_battery_percent", 20)),
            critical_battery_percent=float(thresholds.get("critical_battery_percent", 10)),
            normal_interval_s=int(intervals.get("normal_seconds", 600)),
            low_interval_s=int(intervals.get("low_seconds", 120)),
            sound_enabled=bool(sound.get("enabled", True)),
            success_grace_s=int(success.get("grace_seconds", 120)),
        )


def load_config(path: Optional[Path] = None) -> Config:
    """Usa ~/.config/battery-notifier/config.toml se existir; senão o default embutido."""
    candidate = path or (USER_CONFIG_PATH if USER_CONFIG_PATH.exists() else DEFAULT_CONFIG_PATH)
    with open(candidate, "rb") as f:
        data = tomllib.load(f)
    return Config.from_dict(data)
