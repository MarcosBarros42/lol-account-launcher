"""Trava de seguranca: falha o build se aparecer rede, clipboard ou vazamento de senha."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

FORBIDDEN_MODULES = {
    "urllib", "requests", "http", "socket", "httpx", "aiohttp", "websocket",
    "websockets", "smtplib", "ftplib", "telnetlib", "xmlrpc", "paramiko",
    "pyperclip", "win32clipboard", "webbrowser", "pyautogui",
}
FORBIDDEN_CALLS = {
    "clipboard_append", "clipboard_clear", "OpenClipboard", "SetClipboardData",
    "GetClipboardData", "copy", "paste",
}
FORBIDDEN_SHELL_TOKENS = {
    "invoke-webrequest", "invoke-restmethod", "downloadstring", "downloadfile",
    "curl", "wget", "bitsadmin", "start-bitstransfer",
}
SECRET_NAMES = {"password", "senha", "passwd", "credential", "cred", "token"}
FORBIDDEN_REQUIREMENTS = {
    "requests", "httpx", "aiohttp", "urllib3", "pyperclip", "pyautogui", "pyperclip3",
}


def source_files():
    return sorted(SRC.glob("*.py"))


class SecurityGuardTests(unittest.TestCase):
    def test_no_network_or_clipboard_imports(self):
        for path in source_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0].lower()
                        self.assertNotIn(root, FORBIDDEN_MODULES, f"{path.name}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0].lower()
                    self.assertNotIn(root, FORBIDDEN_MODULES, f"{path.name}: from {node.module}")

    def test_no_clipboard_or_url_literals(self):
        for path in source_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    name = func.attr if isinstance(func, ast.Attribute) else (
                        func.id if isinstance(func, ast.Name) else ""
                    )
                    self.assertNotIn(name, FORBIDDEN_CALLS, f"{path.name}: chamada {name}")
                    if name == "run" or name == "Popen":
                        args_text = " ".join(
                            str(n.value).lower() for n in ast.walk(node)
                            if isinstance(n, ast.Constant) and isinstance(n.value, str)
                        )
                        for token in FORBIDDEN_SHELL_TOKENS:
                            self.assertNotIn(token, args_text, f"{path.name}: comando suspeito")
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    low = node.value.lower()
                    self.assertFalse(
                        low.startswith(("http://", "https://", "ws://", "wss://", "ftp://")),
                        f"{path.name}: URL literal no codigo",
                    )

    def test_no_secret_in_output_or_persistence(self):
        for path in source_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else (
                    func.id if isinstance(func, ast.Name) else ""
                )
                if name in {"print", "debug", "info", "warning", "error", "exception", "set"}:
                    for arg in node.args:
                        for sub in ast.walk(arg):
                            if isinstance(sub, ast.Name) and sub.id.lower() in SECRET_NAMES:
                                self.fail(f"{path.name}: possivel vazamento de credencial em {name}()")

    def test_requirements_minimal(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        packages = {
            line.strip().lower().split("==")[0].split(">=")[0]
            for line in req.splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        self.assertTrue(packages)
        self.assertFalse(packages & FORBIDDEN_REQUIREMENTS, "Dependencia de rede/clipboard detectada")
        self.assertLessEqual(packages, {"pywinauto", "pyinstaller", "pillow"})

    def test_gitignore_covers_secrets(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").lower()
        for pattern in ("accounts.json", "settings.json", ".env", "*.log", "dist/", "build/"):
            self.assertIn(pattern, ignore, f".gitignore nao cobre {pattern}")


if __name__ == "__main__":
    unittest.main()
