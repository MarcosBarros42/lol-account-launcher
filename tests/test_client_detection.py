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

    def test_post_login_home_screen_has_play_point(self):
        # Palavras lidas da tela inicial do Riot Client apos o login (1536x877)
        words = [
            client.Word(">", ">", 162, 742, 22, 24),
            client.Word("Jogar", "JOGAR", 202, 740, 89, 30),
            client.Word("TSUNDERE", "TSUNDERE", 1283, 62, 78, 12),
            client.Word("Online", "ONLINE", 1283, 83, 38, 10),
        ]
        state = client.interpret_screen(words, 1536)
        self.assertEqual(state.kind, "home")
        self.assertIsNotNone(state.play_point)
        x, y = state.play_point
        self.assertAlmostEqual(x, 246, delta=5)
        self.assertAlmostEqual(y, 755, delta=5)

    def test_pass_home_screen_clicks_play_and_waits_for_lol(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 100, 50

        class FakeWin:
            def rectangle(self):
                return FakeRect()

            def set_focus(self):
                pass

        state = client.ScreenState("home", play_point=(246, 755))
        with (
            patch.object(client, "league_is_running", return_value=True),
            patch.object(client, "click_screen") as mock_click,
        ):
            client.pass_home_screen(FakeWin(), state)
            mock_click.assert_called_once_with(346, 805)

    def test_wait_for_login_success_passes_home_screen(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 0, 0
            width = 1536

        class FakeWin:
            def rectangle(self):
                return FakeRect()

            def set_focus(self):
                pass

        words = [
            client.Word("Jogar", "JOGAR", 202, 740, 89, 30),
            client.Word("Online", "ONLINE", 1283, 83, 38, 10),
        ]
        running = {"value": False}

        def fake_click(x, y):
            running["value"] = True

        with (
            patch.object(client, "league_is_running", side_effect=lambda: running["value"]),
            patch.object(client, "find_client_window", return_value=FakeWin()),
            patch.object(client, "capture_words", return_value=words),
            patch.object(client, "click_screen", side_effect=fake_click) as mock_click,
            patch.object(client.time, "sleep"),
        ):
            client.wait_for_login_success(timeout=5.0)
            mock_click.assert_called_once_with(246, 755)

    def test_perform_login_when_already_logged_in(self):
        from unittest.mock import patch

        with (
            patch.object(client, "ensure_client_running"),
            patch.object(client, "wait_for_login_screen", return_value=(None, client.ScreenState("ready"))),
            patch.object(client, "click_screen") as mock_click,
        ):
            client.perform_login("usuario_ficticio", "senha_ficticia")
            mock_click.assert_not_called()

    def test_perform_login_clicks_play_on_home_screen(self):
        from unittest.mock import patch

        state = client.ScreenState("home", play_point=(246, 755))
        fake_win = object()
        with (
            patch.object(client, "ensure_client_running"),
            patch.object(client, "wait_for_login_screen", return_value=(fake_win, state)),
            patch.object(client, "pass_home_screen") as mock_pass,
            patch.object(client, "click_screen") as mock_click,
        ):
            client.perform_login("usuario_ficticio", "senha_ficticia")
            mock_pass.assert_called_once()
            self.assertIs(mock_pass.call_args.args[0], fake_win)
            self.assertEqual(mock_pass.call_args.args[1], state)
            mock_click.assert_not_called()

    def test_invalid_path_rejected(self):
        self.assertFalse(settings.is_valid_client_path(None))
        self.assertFalse(settings.is_valid_client_path("C:\\Windows\\notepad.exe"))
        self.assertFalse(settings.is_valid_client_path("C:\\NAO_EXISTE\\RiotClientServices.exe"))


if __name__ == "__main__":
    unittest.main()
