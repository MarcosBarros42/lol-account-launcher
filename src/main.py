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
SEL_BG = "#1d3446"
BORDER = "#2a3c4f"
FG = "#ece8e1"
MUTED = "#93a3b1"
ACCENT = "#0ac8b9"
DANGER = "#e84057"
SUCCESS = "#4ade80"
M = 20
IN = 14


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
        self.geometry("560x700")
        self.minsize(520, 660)
        self.configure(bg=BG)
        self.resizable(False, False)

        self.account_list = accounts.load_accounts()
        self.selected_id: str | None = None
        self.status_queue: queue.Queue = queue.Queue()
        self.busy = False
        self.editing_id: str | None = None
        self.password_visible = False
        self.card_frames: dict[str, tk.Frame] = {}
        self.card_play_buttons: dict[str, tk.Button] = {}

        self._build_ui()
        self._refresh_list()
        self.after(100, self._poll_status)

    # --- UI ----------------------------------------------------------------

    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Accent.Horizontal.TProgressbar", troughcolor=ENTRY_BG,
                        background=ACCENT, thickness=6, borderwidth=0)
        self._style = style

        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=M, pady=(8, 4))
        tk.Label(header, text="LAUNCHER DE CONTAS DO LOL", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(header, text=f"Versão {VERSION} — Abra o Riot Client e entre na conta escolhida",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

        # --- Lista em cards ---
        list_frame = tk.LabelFrame(self, text=" Contas salvas ", bg=PANEL, fg=FG,
                                   font=("Segoe UI", 10, "bold"), padx=IN, pady=8)
        list_frame.pack(fill="x", padx=M, pady=4)

        list_bar = tk.Frame(list_frame, bg=PANEL)
        list_bar.pack(fill="x", pady=(0, 6))
        self.new_btn = tk.Button(
            list_bar, text="＋  Nova conta", command=self._start_new_account,
            bg=ENTRY_BG, fg=ACCENT, relief="flat", font=("Segoe UI", 9, "bold"),
            cursor="hand2", padx=12, pady=3,
        )
        self.new_btn.pack(side="left")
        tk.Label(list_bar, text="Duplo clique em uma conta para jogar",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(10, 0))

        list_body = tk.Frame(list_frame, bg=PANEL, height=118)
        list_body.pack(fill="x")
        list_body.pack_propagate(False)

        self.cards_canvas = tk.Canvas(list_body, bg=PANEL, highlightthickness=0, bd=0)
        self.cards_canvas.pack(side="left", fill="both", expand=True)
        self.cards_scroll = ttk.Scrollbar(list_body, orient="vertical",
                                          command=self.cards_canvas.yview)
        self.cards_scroll.pack(side="right", fill="y")
        self.cards_canvas.configure(yscrollcommand=self.cards_scroll.set)

        self.cards_frame = tk.Frame(self.cards_canvas, bg=PANEL)
        self._canvas_item = self.cards_canvas.create_window((0, 0), window=self.cards_frame,
                                                            anchor="nw")
        self.cards_frame.bind("<Configure>", self._on_cards_content_configure)
        self.cards_canvas.bind("<Configure>", self._on_canvas_configure)
        self.cards_canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.cards_frame.bind("<MouseWheel>", self._on_mousewheel)

        # --- Formulario com modo explicito ---
        form = tk.LabelFrame(self, bg=PANEL, padx=IN, pady=4,
                             highlightthickness=1, highlightbackground=BORDER)
        form.pack(fill="x", padx=M, pady=4)

        form_header = tk.Frame(form, bg=PANEL)
        form_header.pack(fill="x", pady=(0, 3))
        self.form_title_var = tk.StringVar(value="Cadastrar nova conta")
        tk.Label(form_header, textvariable=self.form_title_var, bg=PANEL, fg=FG,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.cancel_edit_btn = tk.Button(
            form_header, text="Cancelar edição", command=self._start_new_account,
            bg=ENTRY_BG, fg=MUTED, relief="flat", font=("Segoe UI", 8),
            cursor="hand2", padx=8, pady=2,
        )

        tk.Label(form, text="Apelido (opcional)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_entry = self._entry(form, self.name_var)

        tk.Label(form, text="Nome de usuário (login Riot)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))
        self.login_var = tk.StringVar()
        self.login_entry = self._entry(form, self.login_var)

        tk.Label(form, text="Senha", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))
        pw_row = tk.Frame(form, bg=PANEL)
        pw_row.pack(fill="x")
        self.password_var = tk.StringVar()
        self.password_entry = tk.Entry(pw_row, textvariable=self.password_var, show="•",
                                       bg=ENTRY_BG, fg=FG, insertbackground=FG, relief="flat")
        self.password_entry.pack(side="left", fill="x", expand=True, ipady=2)
        self.eye_btn = tk.Button(
            pw_row, text="Mostrar", command=self._toggle_password,
            bg=ENTRY_BG, fg=MUTED, relief="flat", font=("Segoe UI", 8),
            cursor="hand2", padx=6, pady=2,
        )
        self.eye_btn.pack(side="left", padx=(6, 0), ipady=4)

        self.pw_hint_row = tk.Frame(form, bg=PANEL)
        tk.Label(self.pw_hint_row, text="Deixe em branco para manter a senha salva",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(1, 0))

        self.save_pw_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            form, text="Salvar senha criptografada no Windows (Gerenciador de Credenciais)",
            variable=self.save_pw_var, bg=PANEL, fg=FG, selectcolor=ENTRY_BG,
            activebackground=PANEL, activeforeground=FG, anchor="w",
            font=("Segoe UI", 9),
        ).pack(fill="x", pady=(2, 1), ipady=1)

        actions = tk.Frame(form, bg=PANEL)
        actions.pack(fill="x", pady=(2, 0))
        self.save_btn = tk.Button(actions, text="Salvar conta", command=self._save_account,
                                  bg=ACCENT, fg=BG, relief="flat", font=("Segoe UI", 10, "bold"),
                                  cursor="hand2", padx=14, pady=3)
        self.save_btn.pack(side="left")
        self.delete_btn = tk.Button(actions, text="Excluir", command=self._delete_account,
                                    bg=DANGER, fg="#ffffff", relief="flat", font=("Segoe UI", 10),
                                    cursor="hand2", padx=14, pady=3, state="disabled")
        self.delete_btn.pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Configurações", command=self._open_settings,
                  bg=ENTRY_BG, fg=FG, relief="flat", font=("Segoe UI", 9),
                  cursor="hand2", padx=10, pady=3).pack(side="right")
        tk.Button(actions, text="Limpar campos", command=self._start_new_account,
                  bg=PANEL, fg=MUTED, relief="flat", font=("Segoe UI", 9),
                  cursor="hand2", padx=6, pady=3).pack(side="right", padx=(0, 8))

        # --- Status com etapas e progresso ---
        status_frame = tk.Frame(self, bg=PANEL, highlightthickness=1,
                                highlightbackground=BORDER)
        status_frame.pack(fill="x", padx=M, pady=(0, 8))
        status_row = tk.Frame(status_frame, bg=PANEL)
        status_row.pack(fill="x", padx=IN, pady=(4, 2))
        self.status_dot = tk.Frame(status_row, bg=MUTED, width=8, height=8, bd=0)
        self.status_dot.pack(side="left", padx=(0, 8))
        self.status_var = tk.StringVar(value="Selecione uma conta ou cadastre uma nova.")
        self.status_label = tk.Label(status_row, textvariable=self.status_var, bg=PANEL,
                                     fg=FG, font=("Segoe UI", 9, "bold"), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.step_var = tk.StringVar(value="")
        tk.Label(status_row, textvariable=self.step_var, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="right")
        self.progress = ttk.Progressbar(status_frame, style="Accent.Horizontal.TProgressbar",
                                        mode="determinate", maximum=100)
        self.progress.pack(fill="x", padx=IN, pady=(0, 4))

        self.play_btn = tk.Button(self, text="▶  JOGAR", command=self._on_play,
                                  bg=ACCENT, fg=BG, relief="flat",
                                  font=("Segoe UI", 14, "bold"), cursor="hand2", pady=5)
        self.play_btn.pack(fill="x", padx=M, pady=(0, 5))

        tk.Label(
            self,
            text="Sem rede  ·  Sem clipboard  ·  Senha criptografada no Windows",
            bg=BG, fg=MUTED, font=("Segoe UI", 8),
        ).pack(pady=(0, 5))

        # Atalhos
        self.bind("<Return>", self._on_return)
        self.bind("<Escape>", self._on_escape)

    def _entry(self, parent, var):
        e = tk.Entry(parent, textvariable=var, bg=ENTRY_BG, fg=FG,
                     insertbackground=FG, relief="flat")
        e.pack(fill="x", ipady=2)
        return e

    def _on_cards_content_configure(self, _event=None):
        self.cards_canvas.configure(scrollregion=self.cards_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.cards_canvas.itemconfigure(self._canvas_item, width=event.width)
        self._on_cards_content_configure()

    def _on_mousewheel(self, event):
        self.cards_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        return "break"

    def _on_return(self, _event=None):
        if self.busy:
            return
        if self.focus_get() in (self.name_entry, self.login_entry, self.password_entry):
            self._save_account()

    def _on_escape(self, _event=None):
        if not self.busy:
            self._start_new_account()

    # --- Lista e formulario -------------------------------------------------

    def _refresh_list(self, select_id: str | None = None):
        for child in self.cards_frame.winfo_children():
            child.destroy()
        self.card_frames.clear()
        self.card_play_buttons.clear()
        self.account_list = accounts.load_accounts()

        for acc in self.account_list:
            self._make_card(acc)
        self.cards_frame.update_idletasks()
        self.cards_canvas.configure(scrollregion=self.cards_canvas.bbox("all"))

        if select_id:
            self._select_account(select_id)
        elif not any(acc["id"] == self.selected_id for acc in self.account_list):
            self._clear_form()

    def _make_card(self, acc: dict):
        selected = acc["id"] == self.selected_id
        outer = tk.Frame(self.cards_frame, bg=ACCENT if selected else BORDER,
                         padx=2, pady=1, bd=0)
        outer.pack(fill="x", pady=(0, 4))
        inner = tk.Frame(outer, bg=SEL_BG if selected else ENTRY_BG, bd=0)
        inner.pack(fill="x")

        bar = tk.Frame(inner, bg=ACCENT if selected else (SEL_BG if selected else ENTRY_BG),
                       width=3, bd=0)
        bar.pack(side="left", fill="y")

        left = tk.Frame(inner, bg=inner["bg"])
        left.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=2)
        tk.Label(left, text=acc["name"], bg=left["bg"], fg=FG,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(left, text=acc["login"], bg=left["bg"], fg=MUTED,
                 font=("Segoe UI", 8)).pack(anchor="w")

        right = tk.Frame(inner, bg=inner["bg"])
        right.pack(side="right", padx=(0, 8))
        saved = bool(acc.get("save_password"))
        tk.Label(right, text="senha salva" if saved else "pedir senha",
                 bg=right["bg"], fg=ACCENT if saved else MUTED,
                 font=("Segoe UI", 8), width=12, anchor="center").pack(side="left")
        play = tk.Button(
            right, text="▶", command=lambda aid=acc["id"]: self._play_account(aid),
            bg=ACCENT if selected else "#26485a", fg=BG if selected else ACCENT,
            relief="flat", font=("Segoe UI", 9), cursor="hand2", width=3, pady=1,
            state="disabled" if self.busy else "normal",
        )
        play.pack(side="left", padx=(8, 0))

        self.card_frames[acc["id"]] = outer
        self.card_play_buttons[acc["id"]] = play

        for widget in (outer, inner, bar, left, right):
            self._bind_card(widget, acc["id"])
        for child in left.winfo_children():
            self._bind_card(child, acc["id"])
        for child in right.winfo_children():
            if child is not play:
                self._bind_card(child, acc["id"])

    def _bind_card(self, widget, acc_id: str):
        widget.bind("<Button-1>", lambda _e, aid=acc_id: self._select_account(aid))
        widget.bind("<Double-Button-1>", lambda _e, aid=acc_id: self._play_account(aid))
        widget.bind("<MouseWheel>", self._on_mousewheel)

    def _select_account(self, acc_id: str):
        if self.busy:
            return
        acc = accounts.get_account(acc_id)
        if not acc:
            return
        self.selected_id = acc["id"]
        self.editing_id = acc["id"]
        self.name_var.set(acc["name"])
        self.login_var.set(acc["login"])
        self.save_pw_var.set(bool(acc.get("save_password", True)))
        self._hide_password()
        self.form_title_var.set(f"Editando: {acc['name']}")
        self.cancel_edit_btn.pack(side="right")
        self.pw_hint_row.pack(fill="x")
        self.delete_btn.configure(state="normal")
        self.save_btn.configure(text="Atualizar conta")
        self._refresh_cards_style()
        self._set_status("Conta selecionada.")

    def _refresh_cards_style(self):
        for acc in self.account_list:
            outer = self.card_frames.get(acc["id"])
            play = self.card_play_buttons.get(acc["id"])
            if outer is None or play is None:
                continue
            selected = acc["id"] == self.selected_id
            outer.configure(bg=ACCENT if selected else BORDER)
            inner = outer.winfo_children()[0]
            bar = inner.winfo_children()[0]
            bg = SEL_BG if selected else ENTRY_BG
            inner.configure(bg=bg)
            bar.configure(bg=ACCENT if selected else bg)
            for child in inner.winfo_children():
                if isinstance(child, tk.Frame):
                    child.configure(bg=bg)
                    for grand in child.winfo_children():
                        if isinstance(grand, (tk.Label, tk.Frame)):
                            try:
                                grand.configure(bg=bg)
                            except tk.TclError:
                                pass
            play.configure(bg=ACCENT if selected else "#26485a",
                           fg=BG if selected else ACCENT)

    def _start_new_account(self):
        """Prepara o formulario para cadastrar uma conta nova (sem editar a selecionada)."""
        self._clear_form()
        self.name_entry.focus_set()

    def _clear_form(self):
        self.selected_id = None
        self.editing_id = None
        self.name_var.set("")
        self.login_var.set("")
        self._hide_password()
        self.save_pw_var.set(True)
        self.form_title_var.set("Cadastrar nova conta")
        self.cancel_edit_btn.pack_forget()
        self.pw_hint_row.pack_forget()
        self.delete_btn.configure(state="disabled")
        self.save_btn.configure(text="Salvar conta")
        self._refresh_cards_style()
        self._set_status("Pronto para cadastrar uma nova conta.")

    def _toggle_password(self):
        self.password_visible = not self.password_visible
        self.password_entry.configure(show="" if self.password_visible else "•")
        self.eye_btn.configure(text="Ocultar" if self.password_visible else "Mostrar")

    def _hide_password(self):
        self.password_visible = False
        self.password_var.set("")
        self.password_entry.configure(show="•")
        self.eye_btn.configure(text="Mostrar")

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
        self._hide_password()
        self._refresh_list(select_id=acc["id"])
        self._set_status("Conta salva com sucesso.", "success")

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
        self._set_status("Conta excluída.")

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

    # --- Status -------------------------------------------------------------

    def _set_status(self, text: str, kind: str = "progress"):
        self.status_var.set(text)
        if kind == "error":
            color, pct, step = DANGER, 0, ""
        elif kind == "success":
            color, pct, step = SUCCESS, 100, "Etapa 4 de 4"
        elif kind == "idle":
            color, pct, step = ACCENT, 0, ""
        else:
            low = text.lower()
            if "pronto" in low:
                color, pct, step = SUCCESS, 100, "Etapa 4 de 4"
            elif "aguardando" in low or "tela inicial" in low:
                color, pct, step = ACCENT, 75, "Etapa 3 de 4"
            elif "preenchendo" in low or "localizando" in low:
                color, pct, step = ACCENT, 50, "Etapa 2 de 4"
            else:
                color, pct, step = ACCENT, 25, "Etapa 1 de 4"
        self.status_dot.configure(bg=color if kind != "idle" else MUTED)
        self.status_label.configure(fg=color if kind != "idle" else FG)
        self.step_var.set(step)
        self._style.configure("Accent.Horizontal.TProgressbar", background=color)
        self.progress.configure(value=pct)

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
        self.cancel_edit_btn.configure(state="disabled" if busy else "normal")
        self.delete_btn.configure(state="disabled" if busy or not self.selected_id else "normal")
        for btn in self.card_play_buttons.values():
            btn.configure(state="disabled" if busy else "normal")

    def _play_account(self, acc_id: str):
        if self.busy:
            return
        self._select_account(acc_id)
        self._on_play()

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
        self._set_status("Iniciando...")
        account_id = acc["id"]
        login = acc["login"]
        need_riot_id = not acc.get("riot_id")

        def worker(pw, detect_id):
            try:
                riot_id_cb = (
                    (lambda rid: self.status_queue.put(("riot_id", (account_id, rid))))
                    if detect_id else None
                )
                perform_login(login, pw, status_cb=self.status_queue.put, riot_id_cb=riot_id_cb)
            except LoginError as exc:
                self.status_queue.put(("error", str(exc)))
            except Exception as exc:
                # Mostra apenas o tipo da excecao, nunca dados da conta
                self.status_queue.put(("error", f"Erro inesperado ({type(exc).__name__}) ao abrir o Riot Client. Tente novamente."))
            finally:
                pw = ""
                self.status_queue.put(("done", None))

        threading.Thread(target=worker, args=(password, need_riot_id), daemon=True).start()
        password = ""

    def _apply_riot_id(self, account_id: str, riot_id: str | None):
        """Salva o Riot ID detectado no primeiro login e gera o apelido completo."""
        acc = accounts.get_account(account_id)
        if acc is None:
            return
        if not riot_id:
            self._set_status(
                "Pronto! Seu LoL esta aberto. Preencha o apelido manualmente se quiser.",
                "success",
            )
            return
        if acc.get("riot_id"):
            self._set_status("Pronto! Seu LoL esta aberto.", "success")
            return

        name = (acc.get("name") or "").strip()
        auto_name = not name or name == acc["login"].strip()
        acc["riot_id"] = riot_id
        acc["region"] = accounts.region_from_riot_id(riot_id)
        if auto_name:
            acc["name"] = riot_id
        accounts.upsert_account(acc)
        if self.selected_id == account_id:
            self.name_var.set(acc["name"])
        self._refresh_list()
        msg = (
            f"Riot ID detectado: {riot_id} · apelido atualizado"
            if auto_name else f"Riot ID detectado: {riot_id}"
        )
        self._set_status(msg, "success")

    def _poll_status(self):
        try:
            while True:
                item = self.status_queue.get_nowait()
                if isinstance(item, tuple):
                    kind, value = item
                    if kind == "error":
                        messagebox.showerror("Não foi possível entrar", value)
                        self._set_status(value, "error")
                    elif kind == "riot_id":
                        self._apply_riot_id(*value)
                    elif kind == "done":
                        self._set_busy(False)
                elif item == "Pronto! Seu LoL esta aberto.":
                    self._set_status(item, "success")
                else:
                    self._set_status(str(item))
        except queue.Empty:
            pass
        self.after(100, self._poll_status)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
