"""Deteccao portatil do Riot Client (sem caminhos fixos no codigo)."""

from __future__ import annotations

import json
import os
import string
from pathlib import Path

DEFAULT_DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "LoLLauncher"
DATA_DIR = Path(os.environ.get("LOL_LAUNCHER_DATA_DIR", DEFAULT_DATA_DIR))
SETTINGS_FILE = DATA_DIR / "settings.json"

EXECUTABLE = "RiotClientServices.exe"
RELATIVE_CANDIDATES = (
    Path("Riot Games") / "Riot Client" / EXECUTABLE,
    Path("Program Files") / "Riot Games" / "Riot Client" / EXECUTABLE,
    Path("Program Files (x86)") / "Riot Games" / "Riot Client" / EXECUTABLE,
)


def _settings_path() -> Path:
    return Path(os.environ.get("LOL_LAUNCHER_DATA_DIR", DATA_DIR)) / "settings.json"


def load_settings() -> dict:
    path = _settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings: dict) -> None:
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")


def is_valid_client_path(path: str | os.PathLike | None) -> bool:
    if not path:
        return False
    p = Path(path)
    return p.is_file() and p.name.lower() == EXECUTABLE.lower()


def _registry_candidates() -> list[Path]:
    import winreg

    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Riot Games, Inc.\RiotClient"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Riot Games, Inc.\RiotClient"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Riot Games, Inc.\RiotClient"),
    )
    found: list[Path] = []
    for root, key_path in roots:
        try:
            with winreg.OpenKey(root, key_path) as key:
                for value_name in ("InstallPath", "installPath", "Path"):
                    try:
                        value, _ = winreg.QueryValueEx(key, value_name)
                        if isinstance(value, str) and value.strip():
                            found.append(Path(value.strip()) / EXECUTABLE)
                    except FileNotFoundError:
                        continue
        except OSError:
            continue
    return found


def _drive_candidates() -> list[Path]:
    candidates: list[Path] = []
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:\\")
        if not root.exists():
            continue
        for rel in RELATIVE_CANDIDATES:
            candidates.append(root / rel)
    return candidates


def find_riot_client() -> str | None:
    """Retorna o caminho do RiotClientServices.exe ou None."""
    override = load_settings().get("riot_client_path")
    if is_valid_client_path(override):
        return str(Path(override).resolve())

    candidates = _registry_candidates() + _drive_candidates()
    for candidate in candidates:
        if is_valid_client_path(candidate):
            return str(candidate.resolve())
    return None
