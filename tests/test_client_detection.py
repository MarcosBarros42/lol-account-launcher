"""Testes de interpretacao da tela do Riot Client e deteccao portatil."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import client
import settings


class ScreenDetectionTests(unittest.TestCase):
    def test_portuguese_login_screen(self):
        words = [
            client.Word("NOME", "NOME", 80, 258, 33, 8),
            client.Word("DE", "DE", 117, 259, 14, 7),
            client.Word("USUÁRIO", client.normalize("USUÁRIO"), 135, 258, 51, 8),
            client.Word("SENHA", "SENHA", 80, 322, 39, 8),
            client.Word("Manter", "MANTER", 89, 429, 48, 10),
        ]
        state = client.interpret_screen(words, 1552)
        self.assertEqual(state.kind, "login")
        self.assertIsNotNone(state.username_point)
        self.assertIsNotNone(state.password_point)
        self.assertTrue(0 < state.username_point[0] < 400)
        self.assertTrue(0 < state.password_point[0] < 400)

    def test_english_login_screen(self):
        words = [
            client.Word("USERNAME", "USERNAME", 80, 258, 70, 10),
            client.Word("PASSWORD", "PASSWORD", 80, 322, 65, 10),
        ]
        state = client.interpret_screen(words, 1552)
        self.assertEqual(state.kind, "login")

    def test_captcha_blocks_automation(self):
        words = [
            client.Word("SENHA", "SENHA", 80, 322, 39, 8),
            client.Word("hCaptcha", "HCAPTCHA", 279, 813, 66, 8),
        ]
        state = client.interpret_screen(words, 1552)
        self.assertEqual(state.kind, "blocked")

    def test_auth_error_detected(self):
        words = [
            client.Word("Suas", "SUAS", 100, 116, 35, 10),
            client.Word("credenciais", "CREDENCIAIS", 140, 116, 80, 10),
            client.Word("coincidem", "COINCIDEM", 100, 142, 75, 10),
        ]
        state = client.interpret_screen(words, 1552)
        self.assertEqual(state.kind, "auth_error")

    def test_perform_login_when_already_logged_in(self):
        from unittest.mock import patch

        with (
            patch.object(client, "ensure_client_running"),
            patch.object(client, "wait_for_login_screen", return_value=(None, client.ScreenState("ready"))),
            patch.object(client, "click_screen") as mock_click,
        ):
            client.perform_login("usuario_ficticio", "senha_ficticia")
            mock_click.assert_not_called()

    def test_invalid_path_rejected(self):
        self.assertFalse(settings.is_valid_client_path(None))
        self.assertFalse(settings.is_valid_client_path("C:\\Windows\\notepad.exe"))
        self.assertFalse(settings.is_valid_client_path("C:\\NAO_EXISTE\\RiotClientServices.exe"))


if __name__ == "__main__":
    unittest.main()
