"""Testes da captura do Riot ID (Nome#TAG) pelo card de nivel do LoL."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import accounts
import client
import main

# Palavras lidas do print do card de conta do LoL (1600x899)
CARD_WORDS = [
    client.Word("Exibir", "EXIBIR", 1437, 45, 34, 11),
    client.Word("perfil", "PERFIL", 1475, 45, 31, 14),
    client.Word("ZéPeroka", client.normalize("ZéPeroka"), 1021, 185, 98, 16),
    client.Word("#brl", "#BRL", 1022, 211, 31, 11),
    client.Word("Diamante", "DIAMANTE", 1052, 248, 66, 10),
    client.Word("IV", "IV", 1124, 248, 13, 10),
    client.Word("ouro", "OURO", 1052, 273, 33, 10),
]


class RiotIdTests(unittest.TestCase):
    def test_parse_riot_id_from_separate_words(self):
        self.assertEqual(client.parse_riot_id(CARD_WORDS), "ZéPeroka#brl")

    def test_parse_riot_id_combined_word_with_accents(self):
        words = [client.Word("ZéPeroka#brl", client.normalize("ZéPeroka#brl"), 1021, 185, 130, 16)]
        self.assertEqual(client.parse_riot_id(words), "ZéPeroka#brl")

    def test_parse_riot_id_ignores_ui_words_and_invalid_tags(self):
        words = [
            client.Word("Exibir", "EXIBIR", 1437, 45, 34, 11),
            client.Word("#!!!", "#!!!", 1022, 211, 31, 11),
            client.Word("Diamante", "DIAMANTE", 1052, 248, 66, 10),
        ]
        self.assertIsNone(client.parse_riot_id(words))

    def test_region_from_riot_id(self):
        self.assertEqual(accounts.region_from_riot_id("ZéPeroka#brl"), "br")
        self.assertEqual(accounts.region_from_riot_id("Jogador#na1"), "na")
        self.assertEqual(accounts.region_from_riot_id("Jogador#euw1"), "euw")
        self.assertEqual(accounts.region_from_riot_id("Jogador"), "")

    def test_detect_riot_id_hovers_account_card_and_restores_cursor(self):
        class FakeRect:
            left, top = 100, 50

            def width(self):
                return 1600

            def height(self):
                return 899

        class FakeWin:
            handle = 42

            def process_id(self):
                return 777

            def window_text(self):
                return "League of Legends"

            def set_focus(self):
                pass

            def rectangle(self):
                return FakeRect()

        win = FakeWin()
        cursor_log = []

        def fake_move(x, y):
            cursor_log.append((x, y))

        with (
            patch.object(client, "find_league_window", return_value=win),
            patch.object(client, "process_name", return_value=client.LEAGUE_PROCESS),
            patch.object(client, "get_cursor_pos", return_value=(500, 600)),
            patch.object(client, "move_cursor", side_effect=fake_move),
            patch.object(client, "_ocr_capture", return_value=CARD_WORDS),
            patch.object(client.time, "sleep"),
        ):
            result = client.detect_riot_id(timeout=3.0)

        self.assertEqual(result, "ZéPeroka#brl")
        hx = 100 + int(1600 * client.RIOT_ID_HOVER_X_RATIO)
        hy = 50 + int(899 * client.RIOT_ID_HOVER_Y_RATIO)
        self.assertEqual(cursor_log[0], (hx, hy))
        self.assertEqual(cursor_log[-1], (500, 600))

    def test_detect_riot_id_rejects_wrong_process(self):
        class FakeWin:
            def process_id(self):
                return 777

            def window_text(self):
                return "League of Legends"

            def set_focus(self):
                pass

        with (
            patch.object(client, "find_league_window", return_value=FakeWin()),
            patch.object(client, "process_name", return_value="notepad.exe"),
            patch.object(client, "move_cursor") as mock_move,
        ):
            self.assertIsNone(client.detect_riot_id())
            mock_move.assert_not_called()

    def test_perform_login_calls_riot_id_cb_after_login(self):
        class FakeRect:
            left, top = 0, 0

        class FakeWin:
            def rectangle(self):
                return FakeRect()

        login_state = client.ScreenState(
            "login", username_point=(100, 260), password_point=(100, 325)
        )
        order = []
        with (
            patch.object(client, "ensure_client_running"),
            patch.object(client, "sign_out_if_logged_in"),
            patch.object(client, "wait_for_login_screen", return_value=(FakeWin(), login_state)),
            patch.object(client, "wait_for_login_success", side_effect=lambda **kw: order.append("login")),
            patch.object(client, "detect_riot_id", side_effect=lambda: order.append("riot_id") or "ZéPeroka#brl"),
            patch.object(client, "click_screen"),
            patch.object(client, "select_all_and_clear"),
            patch.object(client, "type_secure_text"),
            patch.object(client, "press_enter"),
            patch.object(client.time, "sleep"),
        ):
            client.perform_login("usuario_ficticio", "senha_ficticia", riot_id_cb=order.append)
        self.assertEqual(order[-2:], ["riot_id", "ZéPeroka#brl"])


class RiotIdUITests(unittest.TestCase):
    def make_app(self, acc):
        try:
            app = main.App()
        except Exception as exc:
            self.skipTest(f"Tkinter indisponivel: {exc}")
        self.addCleanup(app.destroy)
        p_load = patch.object(main.accounts, "load_accounts", return_value=[acc])
        p_get = patch.object(main.accounts, "get_account", return_value=acc)
        p_upsert = patch.object(main.accounts, "upsert_account", return_value=[acc])
        p_load.start()
        p_get.start()
        mock_upsert = p_upsert.start()
        self.addCleanup(p_upsert.stop)
        self.addCleanup(p_get.stop)
        self.addCleanup(p_load.stop)
        app._refresh_list(select_id=acc["id"])
        return app, mock_upsert

    def test_first_login_sets_full_riot_id_as_nickname(self):
        acc = {"id": "a1", "name": "usuario_ficticio", "login": "usuario_ficticio", "save_password": True}
        app, p_upsert = self.make_app(acc)
        app._apply_riot_id("a1", "ZéPeroka#brl")

        self.assertEqual(acc["name"], "ZéPeroka#brl")
        self.assertEqual(acc["riot_id"], "ZéPeroka#brl")
        self.assertEqual(acc["region"], "br")
        self.assertEqual(app.name_var.get(), "ZéPeroka#brl")
        self.assertTrue(p_upsert.called)
        self.assertIn("Riot ID detectado: ZéPeroka#brl", app.status_var.get())

    def test_manual_nickname_is_not_overwritten(self):
        acc = {"id": "a2", "name": "Meu Apelido", "login": "usuario_ficticio", "save_password": True}
        app, _ = self.make_app(acc)
        app._apply_riot_id("a2", "ZéPeroka#brl")

        self.assertEqual(acc["name"], "Meu Apelido")
        self.assertEqual(acc["riot_id"], "ZéPeroka#brl")
        self.assertEqual(app.status_var.get(), "Riot ID detectado: ZéPeroka#brl")

    def test_second_login_does_not_request_riot_id_detection(self):
        acc = {
            "id": "a3", "name": "ZéPeroka#brl", "login": "usuario_ficticio",
            "save_password": True, "riot_id": "ZéPeroka#brl", "region": "br",
        }
        app, _ = self.make_app(acc)
        with (
            patch.object(main, "messagebox"),
            patch.object(main.App, "_get_password_for", return_value="senha_ficticia"),
            patch.object(main, "perform_login") as mock_login,
            patch.object(main.threading, "Thread") as mock_thread,
        ):
            mock_thread.return_value.start.side_effect = lambda: mock_thread.call_args.kwargs["target"](
                *mock_thread.call_args.kwargs["args"]
            )
            app._on_play()
        self.assertIsNone(mock_login.call_args.kwargs.get("riot_id_cb"))

    def test_first_login_passes_riot_id_callback_to_worker(self):
        acc = {"id": "a4", "name": "usuario_ficticio", "login": "usuario_ficticio", "save_password": True}
        app, _ = self.make_app(acc)
        with (
            patch.object(main, "messagebox"),
            patch.object(main.App, "_get_password_for", return_value="senha_ficticia"),
            patch.object(main, "perform_login") as mock_login,
            patch.object(main.threading, "Thread") as mock_thread,
        ):
            def run(target, args=(), daemon=None):
                target(*args)
                return unittest.mock.Mock()

            mock_thread.side_effect = run
            app._on_play()
        cb = mock_login.call_args.kwargs.get("riot_id_cb")
        self.assertTrue(callable(cb))
        cb("ZéPeroka#brl")
        app._poll_status()
        self.assertEqual(acc["name"], "ZéPeroka#brl")
        self.assertEqual(acc["riot_id"], "ZéPeroka#brl")


if __name__ == "__main__":
    unittest.main()
