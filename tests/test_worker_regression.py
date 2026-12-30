"""Regressao: garante que o botao Jogar passa a senha ao worker sem UnboundLocalError."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import main


class FakeThread:
    def __init__(self, target, args=(), daemon=None):
        self.target = target
        self.args = args

    def start(self):
        self.target(*self.args)


class PlayWorkerTests(unittest.TestCase):
    def test_play_passes_password_to_login(self):
        try:
            app = main.App()
        except Exception as exc:
            self.skipTest(f"Tkinter indisponivel: {exc}")
        self.addCleanup(app.destroy)

        acc = {
            "id": "fake-id",
            "name": "Conta Ficticia",
            "login": "usuario_ficticio",
            "save_password": True,
        }
        with (
            patch.object(main.accounts, "load_accounts", return_value=[acc]),
            patch.object(main.accounts, "get_account", return_value=acc),
            patch.object(main.credentials, "get_password", return_value="senha_ficticia"),
            patch.object(main.threading, "Thread", FakeThread),
            patch.object(main, "perform_login") as mock_login,
        ):
            app.selected_id = "fake-id"
            app._on_play()
            mock_login.assert_called_once()
            self.assertEqual(mock_login.call_args.args[0], "usuario_ficticio")
            self.assertEqual(mock_login.call_args.args[1], "senha_ficticia")

        items = []
        while True:
            try:
                items.append(app.status_queue.get_nowait())
            except Exception:
                break
        self.assertFalse(any(isinstance(i, tuple) and i[0] == "error" for i in items))

    def test_new_account_button_clears_selection_and_form(self):
        try:
            app = main.App()
        except Exception as exc:
            self.skipTest(f"Tkinter indisponivel: {exc}")
        self.addCleanup(app.destroy)

        acc = {
            "id": "fake-id",
            "name": "Conta Ficticia",
            "login": "usuario_ficticio",
            "save_password": True,
        }
        with patch.object(main.accounts, "load_accounts", return_value=[acc]):
            app._refresh_list(select_id=acc["id"])
        self.assertEqual(app.selected_id, acc["id"])
        self.assertEqual(app.save_btn.cget("text"), "Atualizar conta")

        app.new_btn.invoke()

        self.assertIsNone(app.selected_id)
        self.assertIsNone(app.editing_id)
        self.assertEqual(app.name_var.get(), "")
        self.assertEqual(app.login_var.get(), "")
        self.assertEqual(app.password_var.get(), "")
        self.assertEqual(app.save_btn.cget("text"), "Salvar conta")
        self.assertEqual(str(app.delete_btn.cget("state")), "disabled")
        self.assertIn("Nova conta", str(app.new_btn.cget("text")))


if __name__ == "__main__":
    unittest.main()
