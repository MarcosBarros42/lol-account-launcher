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
