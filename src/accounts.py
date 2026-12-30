"""Indice local de contas. NUNCA armazena senhas."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

DEFAULT_DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "LoLLauncher"
DATA_DIR = Path(os.environ.get("LOL_LAUNCHER_DATA_DIR", DEFAULT_DATA_DIR))
ACCOUNTS_FILE = DATA_DIR / "accounts.json"

VERSION = 1

TAG_REGIONS = {
    "brl": "br", "br1": "br", "na1": "na", "na2": "na",
    "euw1": "euw", "eun1": "eun", "jp1": "jp", "kr": "kr",
    "la1": "la", "la2": "la", "oc1": "oc", "ru": "ru",
    "tr1": "tr", "ph2": "ph", "sg2": "sg", "th2": "th",
    "tw2": "tw", "vn2": "vn",
}
KNOWN_REGIONS = {"br", "na", "eu", "kr", "jp", "cn", "tw", "ru", "tr", "oc", "la", "sg", "ph", "vn", "th", "id", "my"}


def region_from_riot_id(riot_id: str) -> str:
    """Deduz o prefixo de regiao a partir da tag do Riot ID (sem rede)."""
    if "#" not in riot_id:
        return ""
    tag = riot_id.rsplit("#", 1)[1].lower().strip()
    if tag in TAG_REGIONS:
        return TAG_REGIONS[tag]
    return tag[:2] if tag[:2] in KNOWN_REGIONS else tag


def _path() -> Path:
    base = Path(os.environ.get("LOL_LAUNCHER_DATA_DIR", DATA_DIR))
    return base / "accounts.json"


def load_accounts() -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("accounts", []) if isinstance(data, dict) else []
        return [a for a in items if isinstance(a, dict) and a.get("id") and a.get("login")]
    except (OSError, ValueError):
        return []


def save_accounts(accounts: list[dict]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": VERSION, "accounts": accounts}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def new_account(name: str, login: str, save_password: bool = True) -> dict:
    return {
        "id": uuid.uuid4().hex,
        "name": name.strip() or login.strip(),
        "login": login.strip(),
        "save_password": bool(save_password),
    }


def get_account(account_id: str) -> dict | None:
    for acc in load_accounts():
        if acc["id"] == account_id:
            return acc
    return None


def upsert_account(account: dict) -> list[dict]:
    accounts = load_accounts()
    for i, existing in enumerate(accounts):
        if existing["id"] == account["id"]:
            accounts[i] = account
            break
    else:
        accounts.append(account)
    save_accounts(accounts)
    return accounts


def delete_account(account_id: str) -> list[dict]:
    accounts = [a for a in load_accounts() if a["id"] != account_id]
    save_accounts(accounts)
    return accounts
