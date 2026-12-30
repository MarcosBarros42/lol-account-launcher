"""Testes da interface em cards, modo de edicao, senha e status por etapas."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import main

FAKE_ACCOUNTS = [
    {"id": "id-1", "name": "Conta Ficticia 1", "login": "usuario_ficticio_1", "save_password": True},
    {"id": "id-2", "name": "Conta Ficticia 2", "login": "usuario_ficticio_2", "save_password": False},
]


def fake_get_account(acc_id):
    return next((a for a in FAKE_ACCOUNTS if a["id"] == acc_id), None)


def make_app(test):
    try:
        app = main.App()
    except Exception as exc:
        test.skipTest(f"Tkinter indisponivel: {exc}")
    test.addCleanup(app.destroy)
    p_load = patch.object(main.accounts, "load_accounts", return_value=FAKE_ACCOUNTS)
    p_get = patch.object(main.accounts, "get_account", side_effect=fake_get_account)
    p_load.start()
    p_get.start()
    test.addCleanup(p_get.stop)
    test.addCleanup(p_load.stop)
    app._refresh_list()
    return app


class MainUITests(unittest.TestCase):
    def test_cards_render_name_login_and_mode_badge(self):
        app = make_app(self)
        self.assertEqual(set(app.card_frames), {"id-1", "id-2"})
        self.assertEqual(set(app.card_play_buttons), {"id-1", "id-2"})
        def collect(widget):
            out = []
            if "text" in widget.keys():
                out.append(str(widget.cget("text")))
            for child in widget.winfo_children():
                out.extend(collect(child))
            return out

        texts = " ".join(
            t for frame in app.card_frames.values() for t in collect(frame)
        )
        self.assertIn("Conta Ficticia 1", texts)
        self.assertIn("usuario_ficticio_1", texts)
        self.assertIn("senha salva", texts)
        self.assertIn("pedir senha", texts)

    def test_select_card_enters_explicit_edit_mode(self):
        app = make_app(self)
        app._select_account("id-2")
        self.assertEqual(app.selected_id, "id-2")
        self.assertEqual(app.editing_id, "id-2")
        self.assertEqual(app.save_btn.cget("text"), "Atualizar conta")
        self.assertEqual(app.form_title_var.get(), "Editando: Conta Ficticia 2")
        self.assertIn("Cancelar", str(app.cancel_edit_btn.cget("text")))
        self.assertEqual(app.cancel_edit_btn.winfo_manager(), "pack")
        self.assertEqual(app.pw_hint_row.winfo_manager(), "pack")
        self.assertEqual(str(app.delete_btn.cget("state")), "normal")

    def test_cancel_edit_and_new_account_hide_edit_controls(self):
        app = make_app(self)
        app._select_account("id-1")
        app.password_var.set("senha_ficticia")
        app._toggle_password()
        self.assertEqual(str(app.password_entry.cget("show")), "")

        app.cancel_edit_btn.invoke()

        self.assertIsNone(app.selected_id)
        self.assertIsNone(app.editing_id)
        self.assertEqual(app.form_title_var.get(), "Cadastrar nova conta")
        self.assertEqual(app.save_btn.cget("text"), "Salvar conta")
        self.assertEqual(app.cancel_edit_btn.winfo_manager(), "")
        self.assertEqual(app.pw_hint_row.winfo_manager(), "")
        self.assertEqual(app.password_var.get(), "")
        self.assertEqual(str(app.password_entry.cget("show")), "•")
        self.assertEqual(str(app.delete_btn.cget("state")), "disabled")

    def test_password_toggle_shows_and_hides(self):
        app = make_app(self)
        self.assertEqual(str(app.password_entry.cget("show")), "•")
        app._toggle_password()
        self.assertEqual(str(app.password_entry.cget("show")), "")
        self.assertEqual(app.eye_btn.cget("text"), "Ocultar")
        app._toggle_password()
        self.assertEqual(str(app.password_entry.cget("show")), "•")
        self.assertEqual(app.eye_btn.cget("text"), "Mostrar")

    def test_double_click_or_card_play_button_starts_login(self):
        app = make_app(self)
        with (
            patch.object(main, "messagebox") as mock_msg,
            patch.object(main.App, "_get_password_for", return_value="senha_ficticia"),
            patch.object(main, "perform_login") as mock_login,
        ):
            app.card_play_buttons["id-2"].invoke()
            mock_login.assert_called_once()
            self.assertEqual(mock_login.call_args.args[0], "usuario_ficticio_2")
            self.assertEqual(app.selected_id, "id-2")
            self.assertFalse(mock_msg.showerror.called)

    def test_status_stages_and_colors(self):
        app = make_app(self)
        app._set_status("Saindo da conta atual...")
        self.assertEqual(app.step_var.get(), "Etapa 1 de 4")
        self.assertEqual(app.progress["value"], 25)
        self.assertEqual(str(app.status_label.cget("fg")), main.ACCENT)

        app._set_status("Preenchendo senha...")
        self.assertEqual(app.step_var.get(), "Etapa 2 de 4")
        self.assertEqual(app.progress["value"], 50)

        app._set_status("Aguardando entrada no LoL...")
        self.assertEqual(app.step_var.get(), "Etapa 3 de 4")
        self.assertEqual(app.progress["value"], 75)

        app._set_status("Pronto! Seu LoL esta aberto.", "success")
        self.assertEqual(app.step_var.get(), "Etapa 4 de 4")
        self.assertEqual(app.progress["value"], 100)
        self.assertEqual(str(app.status_label.cget("fg")), main.SUCCESS)

        app._set_status("Falha", "error")
        self.assertEqual(str(app.status_label.cget("fg")), main.DANGER)

    def test_busy_disables_card_actions(self):
        app = make_app(self)
        app._set_busy(True)
        self.assertEqual(str(app.play_btn.cget("state")), "disabled")
        self.assertEqual(str(app.new_btn.cget("state")), "disabled")
        for btn in app.card_play_buttons.values():
            self.assertEqual(str(btn.cget("state")), "disabled")
        app._set_busy(False)
        for btn in app.card_play_buttons.values():
            self.assertEqual(str(btn.cget("state")), "normal")

    def test_cards_fill_canvas_width(self):
        app = make_app(self)
        app.update_idletasks()
        self.assertGreater(app.cards_frame.winfo_width(), 300)
        self.assertEqual(app.cards_canvas.itemcget(app._canvas_item, "width"),
                         str(app.cards_canvas.winfo_width()))

    def test_window_size_and_shortcuts(self):
        app = make_app(self)
        self.assertEqual(app.geometry().split("+")[0], "560x700")
        app._select_account("id-1")
        with patch.object(main.accounts, "load_accounts", return_value=FAKE_ACCOUNTS):
            app._on_escape()
        self.assertIsNone(app.selected_id)
        with patch.object(app, "_save_account") as mock_save:
            with patch.object(app, "focus_get", return_value=app.name_entry):
                app._on_return()
            mock_save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
