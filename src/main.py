"""Interface grafica do Launcher de contas do LoL.

Nenhuma credencial e exibida, gravada em arquivo ou enviada pela rede.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import accounts
import credentials
from client import LoginError, perform_login
from settings import find_riot_client, is_valid_client_path, load_settings, save_settings

VERSION = "1"

BG = "#0f1923"
PANEL = "#162331"
ENTRY_BG = "#1f3042"
FG = "#ece8e1"
MUTED = "#93a3b1"
ACCENT = "#0ac8b9"
DANGER = "#e84057"


class PasswordDialog(simpledialog.Dialog):
    def __init__(self, parent, title: str, prompt: str):
        self.prompt_text = prompt
        self.value = ""
        super().__init__(parent, title=title)

    def body(self, master):
        tk.Label(master, text=self.prompt_text, bg=PANEL, fg=FG).pack(anchor="w", pady=(8, 4))
        self.entry = tk.Entry(master, show="•", bg=ENTRY_BG, fg=FG, insertbackground=FG, width=34)
        self.entry.pack(fill="x", pady=(0, 8))
        self.entry.focus_set()
        return self.entry

    def apply(self):
        self.value = self.entry.get()
        self.entry.delete(0, "end")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Launcher de contas do LoL — v{VERSION}")
        self.geometry("520x620")
        self.minsize(480, 580)
        self.configure(bg=BG)
        self.resizable(False, False)

        self.account_list = accounts.load_accounts()
        self.selected_id: str | None = None
        self.status_queue: queue.Queue = queue.Queue()
        self.busy = False
        self.editing_id: str | None = None

        self._build_ui()
        self._refresh_list()
        self.after(100, self._poll_status)

    # --- UI ----------------------------------------------------------------

    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=20, pady=(18, 10))
        tk.Label(header, text="LAUNCHER DE CONTAS DO LOL", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(header, text=f"Versão {VERSION} — Abra o Riot Client e entre na conta escolhida",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

        list_frame = tk.LabelFrame(self, text=" Contas salvas ", bg=PANEL, fg=FG,
                                   font=("Segoe UI", 10, "bold"), padx=10, pady=8)
        list_frame.pack(fill="both", expand=True, padx=20, pady=6)

        list_bar = tk.Frame(list_frame, bg=PANEL)
        list_bar.pack(fill="x", pady=(0, 6))
        self.new_btn = tk.Button(
            list_bar, text="＋  Nova conta", command=self._start_new_account,
            bg=ENTRY_BG, fg=ACCENT, relief="flat", font=("Segoe UI", 9, "bold"),
            cursor="hand2", padx=12, pady=4,
        )
        self.new_btn.pack(side="left")

        self.listbox = tk.Listbox(list_frame, bg=ENTRY_BG, fg=FG, selectbackground=ACCENT,
                                  selectforeground=BG, relief="flat", height=6,
                                  font=("Segoe UI", 10), activestyle="none")
        self.listbox.pack(fill="both", expand=True, side="left")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scroll.pack(fill="y", side="right")
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        form = tk.LabelFrame(self, text=" Nova conta / editar ", bg=PANEL, fg=FG,
                             font=("Segoe UI", 10, "bold"), padx=12, pady=10)
        form.pack(fill="x", padx=20, pady=6)

        tk.Label(form, text="Apelido (opcional)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_entry = self._entry(form, self.name_var)

        tk.Label(form, text="Nome de usuário (login Riot)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
        self.login_var = tk.StringVar()
        self._entry(form, self.login_var)

        tk.Label(form, text="Senha", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
        self.password_var = tk.StringVar()
        self.password_entry = tk.Entry(form, textvariable=self.password_var, show="•",
                                       bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat")
        self.password_entry.pack(fill="x", ipady=5)

        self.save_pw_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            form, text="Salvar senha criptografada no Windows (Gerenciador de Credenciais)",
            variable=self.save_pw_var, bg=PANEL, fg=FG, selectcolor=ENTRY_BG,
            activebackground=PANEL, activeforeground=FG, anchor="w",
            font=("Segoe UI", 9),
        ).pack(fill="x", pady=(10, 2), ipady=2)

        actions = tk.Frame(form, bg=PANEL)
        actions.pack(fill="x", pady=(6, 0))
        self.save_btn = tk.Button(actions, text="Salvar conta", command=self._save_account,
                                  bg=ACCENT, fg=BG, relief="flat", font=("Segoe UI", 10, "bold"),
                                  cursor="hand2", padx=14, pady=6)
        self.save_btn.pack(side="left")
        self.delete_btn = tk.Button(actions, text="Excluir", command=self._delete_account,
                                    bg=DANGER, fg="#ffffff", relief="flat", font=("Segoe UI", 10),
                                    cursor="hand2", padx=14, pady=6, state="disabled")
        self.delete_btn.pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Configurações", command=self._open_settings,
                  bg=ENTRY_BG, fg=FG, relief="flat", font=("Segoe UI", 9),
                  cursor="hand2", padx=10, pady=6).pack(side="right")
        tk.Button(actions, text="Limpar campos", command=self._clear_form,
                  bg=PANEL, fg=MUTED, relief="flat", font=("Segoe UI", 9),
                  cursor="hand2").pack(side="right", padx=(0, 8))

        self.play_btn = tk.Button(self, text="▶  JOGAR", command=self._on_play,
                                  bg=ACCENT, fg=BG, relief="flat",
                                  font=("Segoe UI", 14, "bold"), cursor="hand2", pady=10)
        self.play_btn.pack(fill="x", padx=20, pady=(10, 4))

        self.status_var = tk.StringVar(value="Selecione uma conta ou cadastre uma nova.")
        tk.Label(self, textvariable=self.status_var, bg=BG, fg=FG,
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=20)

        tk.Label(
            self,
            text="Segurança: senhas ficam só no Gerenciador de Credenciais do Windows. "
                 "Nada é enviado pela internet nem salvo em arquivo de texto.",
            bg=BG, fg=MUTED, font=("Segoe UI", 8), justify="left", wraplength=480,
        ).pack(fill="x", padx=20, pady=(8, 12))

    def _entry(self, parent, var):
        e = tk.Entry(parent, textvariable=var, bg=ENTRY_BG, fg=FG,
                     insertbackground=FG, relief="flat")
        e.pack(fill="x", ipady=5)
        return e

    # --- Lista e formulario -------------------------------------------------

    def _refresh_list(self, select_id: str | None = None):
        self.listbox.delete(0, "end")
        self.account_list = accounts.load_accounts()
        for acc in self.account_list:
            mode = "senha salva" if acc.get("save_password") else "pedir senha"
            self.listbox.insert("end", f"{acc['name']}  ({acc['login']}) — {mode}")
        if select_id:
            for i, acc in enumerate(self.account_list):
                if acc["id"] == select_id:
                    self.listbox.selection_clear(0, "end")
                    self.listbox.selection_set(i)
                    self.listbox.see(i)
                    self._on_select()
                    break

    def _on_select(self, _event=None):
        idx = self.listbox.curselection()
        if not idx:
            return
        acc = self.account_list[idx[0]]
        self.selected_id = acc["id"]
        self.editing_id = acc["id"]
        self.name_var.set(acc["name"])
        self.login_var.set(acc["login"])
        self.save_pw_var.set(bool(acc.get("save_password", True)))
        self.password_var.set("")
        self.delete_btn.configure(state="normal")
        self.save_btn.configure(text="Atualizar conta")
        self.status_var.set("Conta selecionada.")

    def _start_new_account(self):
        """Prepara o formulario para cadastrar uma conta nova (sem editar a selecionada)."""
        self._clear_form()
        self.name_entry.focus_set()

    def _clear_form(self):
        self.selected_id = None
        self.editing_id = None
        self.name_var.set("")
        self.login_var.set("")
        self.password_var.set("")
        self.save_pw_var.set(True)
        self.listbox.selection_clear(0, "end")
        self.delete_btn.configure(state="disabled")
        self.save_btn.configure(text="Salvar conta")
        self.status_var.set("Pronto para cadastrar uma nova conta.")

    def _save_account(self):
        login = self.login_var.get().strip()
        name = self.name_var.get().strip() or login
        if not login:
            messagebox.showwarning("Dados incompletos", "Informe o nome de usuário (login Riot).")
            return
        save_pw = self.save_pw_var.get()
        typed_pw = self.password_var.get()

        if self.editing_id:
            acc = accounts.get_account(self.editing_id) or accounts.new_account(name, login, save_pw)
            acc.update({"name": name, "login": login, "save_password": save_pw})
        else:
            acc = accounts.new_account(name, login, save_pw)

        if save_pw:
            if typed_pw:
                try:
                    credentials.save_password(acc["id"], typed_pw)
                except OSError as exc:
                    messagebox.showerror("Erro", str(exc))
                    return
            elif not credentials.has_password(acc["id"]):
                prompt = PasswordDialog(self, "Salvar senha", f"Digite a senha de {login}:")
                if not prompt.value:
                    return
                try:
                    credentials.save_password(acc["id"], prompt.value)
                except OSError as exc:
                    messagebox.showerror("Erro", str(exc))
                    return
        else:
            try:
                credentials.delete_password(acc["id"])
            except OSError:
                pass

        accounts.upsert_account(acc)
        self.password_var.set("")
        self._refresh_list(select_id=acc["id"])
        self.status_var.set("Conta salva com sucesso.")

    def _delete_account(self):
        if not self.selected_id:
            return
        acc = accounts.get_account(self.selected_id)
        if not acc:
            return
        if not messagebox.askyesno("Excluir conta", f"Remover a conta '{acc['name']}' e sua senha salva?"):
            return
        try:
            credentials.delete_password(acc["id"])
        except OSError:
            pass
        accounts.delete_account(acc["id"])
        self._clear_form()
        self._refresh_list()
        self.status_var.set("Conta excluída.")

    def _open_settings(self):
        current = load_settings().get("riot_client_path", "") or find_riot_client() or ""
        answer = simpledialog.askstring(
            "Caminho do Riot Client",
            "Caminho de RiotClientServices.exe (deixe em branco para detectar automaticamente):",
            initialvalue=current,
            parent=self,
        )
        if answer is None:
            return
        answer = answer.strip().strip('"')
        if not answer:
            settings = load_settings()
            settings.pop("riot_client_path", None)
            save_settings(settings)
            found = find_riot_client()
            messagebox.showinfo("Configurações", f"Detecção automática: {found or 'não encontrada'}")
        elif is_valid_client_path(answer):
            settings = load_settings()
            settings["riot_client_path"] = answer
            save_settings(settings)
            messagebox.showinfo("Configurações", "Caminho salvo.")
        else:
            messagebox.showerror("Configurações", "Arquivo inválido. Informe o caminho de RiotClientServices.exe.")

    # --- Jogar --------------------------------------------------------------

    def _get_password_for(self, acc: dict) -> str | None:
        if acc.get("save_password"):
            saved = credentials.get_password(acc["id"])
            if saved is not None:
                return saved
            prompt = PasswordDialog(self, "Senha da conta", f"Digite a senha de {acc['login']} (será salva):")
            pw = prompt.value
            if not pw:
                return None
            try:
                credentials.save_password(acc["id"], pw)
            except OSError as exc:
                messagebox.showerror("Erro", str(exc))
                return None
            return pw

        prompt = PasswordDialog(self, "Senha da conta", f"Digite a senha de {acc['login']} (não será salva):")
        return prompt.value or None

    def _set_busy(self, busy: bool):
        self.busy = busy
        self.play_btn.configure(state="disabled" if busy else "normal",
                                text="⏳  ENTRANDO..." if busy else "▶  JOGAR")
        self.save_btn.configure(state="disabled" if busy else "normal")
        self.new_btn.configure(state="disabled" if busy else "normal")
        self.delete_btn.configure(state="disabled" if busy or not self.selected_id else "normal")

    def _on_play(self):
        if self.busy:
            return
        if not self.selected_id:
            messagebox.showinfo("Nenhuma conta", "Selecione ou cadastre uma conta antes de jogar.")
            return
        acc = accounts.get_account(self.selected_id)
        if not acc:
            self._refresh_list()
            return
        password = self._get_password_for(acc)
        if password is None:
            return

        self._set_busy(True)
        self.status_var.set("Iniciando...")

        def worker(pw):
            try:
                perform_login(acc["login"], pw, status_cb=self.status_queue.put)
            except LoginError as exc:
                self.status_queue.put(("error", str(exc)))
            except Exception as exc:
                # Mostra apenas o tipo da excecao, nunca dados da conta
                self.status_queue.put(("error", f"Erro inesperado ({type(exc).__name__}) ao abrir o Riot Client. Tente novamente."))
            finally:
                pw = ""
                self.status_queue.put(("done", None))

        threading.Thread(target=worker, args=(password,), daemon=True).start()
        password = ""

    def _poll_status(self):
        try:
            while True:
                item = self.status_queue.get_nowait()
                if isinstance(item, tuple):
                    kind, value = item
                    if kind == "error":
                        messagebox.showerror("Não foi possível entrar", value)
                        self.status_var.set(value)
                    elif kind == "done":
                        self._set_busy(False)
                else:
                    self.status_var.set(str(item))
        except queue.Empty:
            pass
        self.after(100, self._poll_status)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
