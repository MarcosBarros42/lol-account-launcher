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

    def test_playing_state_recognized_as_ready(self):
        words = [
            client.Word("JOGANDO", "JOGANDO", 208, 741, 135, 30),
            client.Word("TSUNDERE", "TSUNDERE", 1289, 62, 78, 12),
        ]
        state = client.interpret_screen(words, 1552)
        self.assertEqual(state.kind, "ready")

    def test_signout_menu_word_detected(self):
        words = [
            client.Word("Detalhes", "DETALHES", 1018, 188, 58, 10),
            client.Word("Encerrar", "ENCERRAR", 1018, 308, 56, 9),
            client.Word("sessão", client.normalize("sessão"), 1080, 308, 46, 9),
        ]
        found = client._find_signout_word(words)
        self.assertIsNotNone(found)
        self.assertEqual(found.norm, "ENCERRAR")

    def test_signout_confirmation_dialog_detected(self):
        # Palavras lidas da caixa 'SAIR AGORA?' do LoL
        words = [
            client.Word("SAIR", "SAIR", 723, 396, 53, 16),
            client.Word("AGORA?", "AGORA?", 784, 394, 94, 16),
            client.Word("Deseja", "DESEJA", 614, 434, 46, 13),
            client.Word("encerrar", "ENCERRAR", 922, 436, 57, 9),
            client.Word("SAIR", "SAIR", 666, 504, 42, 12),
            client.Word("ENCERRAR", "ENCERRAR", 764, 504, 97, 12),
            client.Word("SESSÃO", client.normalize("SESSÃO"), 868, 500, 68, 16),
        ]
        self.assertTrue(client._is_signout_dialog(words))
        button = client._find_confirm_signout_word(words)
        self.assertIsNotNone(button)
        self.assertEqual(button.x, 764)
        self.assertEqual(button.y, 504)

    def test_close_league_window_confirms_signout_dialog(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 160, 70

        class FakeWin:
            handle = 12345

            def rectangle(self):
                return FakeRect()

            def set_focus(self):
                pass

        words = [
            client.Word("SAIR", "SAIR", 723, 396, 53, 16),
            client.Word("AGORA?", "AGORA?", 784, 394, 94, 16),
            client.Word("encerrar", "ENCERRAR", 922, 436, 57, 9),
            client.Word("ENCERRAR", "ENCERRAR", 762, 506, 97, 13),
            client.Word("SESSÃO", client.normalize("SESSÃO"), 866, 503, 68, 15),
        ]
        windows = [FakeWin(), FakeWin(), None]
        with (
            patch.object(client, "find_league_window", side_effect=lambda: windows.pop(0) if windows else None),
            patch.object(client._user32, "PostMessageW"),
            patch.object(client, "capture_words", return_value=words),
            patch.object(client, "click_screen") as mock_click,
            patch.object(client.time, "sleep"),
        ):
            client.close_league_window()
            mock_click.assert_called_once_with(160 + 810, 70 + 512)

    def test_sign_out_if_logged_in_clicks_profile_and_signout(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 10, 20

            def width(self):
                return 1552

            def height(self):
                return 872

        class FakeWin:
            def rectangle(self):
                return FakeRect()

            def set_focus(self):
                pass

        home = [client.Word("Jogar", "JOGAR", 202, 740, 89, 30)]
        menu = [client.Word("Encerrar", "ENCERRAR", 1018, 308, 56, 9)]
        login = [
            client.Word("NOME", "NOME", 80, 258, 33, 8),
            client.Word("DE", "DE", 117, 259, 14, 7),
            client.Word("USUÁRIO", client.normalize("USUÁRIO"), 135, 258, 51, 8),
            client.Word("SENHA", "SENHA", 80, 322, 39, 8),
        ]
        captures = [home, menu, login]

        with (
            patch.object(client, "league_is_running", return_value=False),
            patch.object(client, "find_client_window", return_value=FakeWin()),
            patch.object(client, "capture_words", side_effect=lambda _w: captures.pop(0)),
            patch.object(client, "click_screen") as mock_click,
            patch.object(client.time, "sleep"),
        ):
            result = client.sign_out_if_logged_in()
            self.assertTrue(result)
            self.assertEqual(mock_click.call_count, 2)
            ax, ay = mock_click.call_args_list[0].args
            self.assertAlmostEqual(ax, 10 + int(1552 * client.PROFILE_X_RATIO), delta=2)
            self.assertAlmostEqual(ay, 20 + int(872 * client.PROFILE_Y_RATIO), delta=2)
            self.assertEqual(mock_click.call_args_list[1].args, (10 + 1046, 20 + 312))

    def test_sign_out_skipped_on_login_screen(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 0, 0

            def width(self):
                return 1552

        class FakeWin:
            def rectangle(self):
                return FakeRect()

            def set_focus(self):
                pass

        login = [
            client.Word("USERNAME", "USERNAME", 80, 258, 70, 10),
            client.Word("PASSWORD", "PASSWORD", 80, 322, 65, 10),
        ]
        with (
            patch.object(client, "league_is_running", return_value=False),
            patch.object(client, "find_client_window", return_value=FakeWin()),
            patch.object(client, "capture_words", return_value=login),
            patch.object(client, "click_screen") as mock_click,
            patch.object(client.time, "sleep"),
        ):
            self.assertFalse(client.sign_out_if_logged_in())
            mock_click.assert_not_called()

    def test_perform_login_signs_out_before_typing(self):
        from unittest.mock import patch

        class FakeRect:
            left, top = 0, 0

        class FakeWin:
            def rectangle(self):
                return FakeRect()

        login_state = client.ScreenState(
            "login", username_point=(100, 260), password_point=(100, 325)
        )
        fake_win = FakeWin()
        order = []

        with (
            patch.object(client, "ensure_client_running"),
            patch.object(client, "sign_out_if_logged_in", side_effect=lambda **kw: order.append("logout")),
            patch.object(client, "wait_for_login_screen", return_value=(fake_win, login_state)),
            patch.object(client, "wait_for_login_success"),
            patch.object(client, "click_screen", side_effect=lambda *a: order.append("click")),
            patch.object(client, "select_all_and_clear"),
            patch.object(client, "type_secure_text"),
            patch.object(client, "press_enter"),
            patch.object(client.time, "sleep"),
        ):
            client.perform_login("usuario_ficticio", "senha_ficticia")
            self.assertEqual(order[0], "logout")
            self.assertIn("click", order)

    def test_invalid_path_rejected(self):
        self.assertFalse(settings.is_valid_client_path(None))
        self.assertFalse(settings.is_valid_client_path("C:\\Windows\\notepad.exe"))
        self.assertFalse(settings.is_valid_client_path("C:\\NAO_EXISTE\\RiotClientServices.exe"))


if __name__ == "__main__":
    unittest.main()
