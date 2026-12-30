"""Lancamento e login automatico no Riot Client oficial.

Seguranca:
- So digita na janela cujo titulo/processo pertence ao Riot Client.
- Nunca usa area de transferencia (SendInput Unicode direto).
- Nunca registra login ou senha em log, console ou arquivo.
- Encerra a sessao anterior automaticamente ao trocar de conta; para em 2FA/captcha.
"""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageGrab
from pywinauto import Desktop

from settings import find_riot_client

LAUNCH_ARGS = ("--launch-product=league_of_legends", "--launch-patchline=live")
ALLOWED_PROCESSES = {"riot client.exe", "riotclientservices.exe", "riotclientux.exe"}
LEAGUE_PROCESS = "leagueclientux.exe"
WINDOW_TITLE_HINT = "riot client"
OCR_SCALE = 2

USERNAME_WORDS = {"USUARIO", "USERNAME"}
USERNAME_FALLBACK = {"NOME"}
PASSWORD_WORDS = {"SENHA", "PASSWORD"}
BLOCKED_WORDS = {"HCAPTCHA", "CAPTCHA", "AUTENTICACAO", "VERIFICACAO", "2FA", "VERIFY", "OTP"}
AUTH_ERROR_WORDS = {"COINCIDEM", "INCORRETA", "INCORRECT", "DOES NOT MATCH"}
HOME_WORDS = {"JOGAR", "PLAY"}
PLAYING_WORDS = {"JOGANDO", "PLAYING"}
SIGNOUT_WORDS = {"ENCERRAR", "SAIR", "SIGN"}
PROFILE_X_RATIO = 1250 / 1552
PROFILE_Y_RATIO = 75 / 872
LEAGUE_TITLE_HINT = "league"
# Card de nivel/conta no cliente do LoL (amostra 1600x899: nome em 1021,185 e #tag em 1022,211)
RIOT_ID_HOVER_X_RATIO = 1070 / 1600
RIOT_ID_HOVER_Y_RATIO = 230 / 899
RIOT_ID_IGNORE = {"EXIBIR", "PERFIL", "ONLINE", "OFFLINE", "JOGAR", "USUARIO", "SENHA"}
RIOT_ID_TAG_RE = re.compile(r"^[A-Za-z0-9._-]{2,8}$")


class LoginError(Exception):
    """Erro de fluxo com mensagem segura (sem credenciais)."""


class ClientNotFound(LoginError):
    pass


class ManualInterventionNeeded(LoginError):
    pass


class LoginTimeout(LoginError):
    pass


class AuthRejected(LoginError):
    pass


class OcrUnavailable(LoginError):
    pass


@dataclass(frozen=True)
class Word:
    text: str
    norm: str
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def center_y(self) -> int:
        return self.y + self.h / 2


def normalize(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    ).upper().strip()


def resource_path(filename: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) / filename if base else Path(__file__).resolve().parent / filename


# --- Win32 SendInput (teclado Unicode, sem clipboard) ----------------------

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
VK_BACK = 0x08
VK_RETURN = 0x0D
VK_CONTROL = 0x11
VK_A = 0x41
WM_CLOSE = 0x0010


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL
_user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
_user32.SetCursorPos.restype = wintypes.BOOL


def _send_key(vk: int, flags: int = 0) -> None:
    inp = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _send_unicode(ch: str) -> None:
    code = ord(ch)
    down = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)))
    up = INPUT(
        type=INPUT_KEYBOARD,
        union=INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)),
    )
    arr = (INPUT * 2)(down, up)
    _user32.SendInput(2, arr, ctypes.sizeof(INPUT))


def type_secure_text(text: str) -> None:
    """Digita caractere a caractere via SendInput Unicode (sem clipboard)."""
    for ch in text:
        _send_unicode(ch)
        time.sleep(0.012)  # CEF pode descartar rajadas muito rapidas


def press_enter() -> None:
    _send_key(VK_RETURN)
    _send_key(VK_RETURN, KEYEVENTF_KEYUP)


def select_all_and_clear() -> None:
    _send_key(VK_CONTROL)
    _send_key(VK_A)
    _send_key(VK_A, KEYEVENTF_KEYUP)
    _send_key(VK_CONTROL, KEYEVENTF_KEYUP)
    _send_key(VK_BACK)
    _send_key(VK_BACK, KEYEVENTF_KEYUP)


def get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    if _user32.GetCursorPos(ctypes.byref(pt)):
        return pt.x, pt.y
    return 0, 0


def move_cursor(x: int, y: int) -> None:
    _user32.SetCursorPos(int(x), int(y))


def click_screen(x: int, y: int) -> None:
    move_cursor(x, y)
    _user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    _user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


# --- Janela e processo -----------------------------------------------------

def process_name(pid: int) -> str:
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name.lower()
        return ""
    finally:
        _kernel32.CloseHandle(handle)


def find_client_window():
    """Retorna a janela visivel do Riot Client validada por titulo e processo."""
    for win in Desktop(backend="uia").windows():
        try:
            if not win.is_visible():
                continue
            title = win.window_text()
            if WINDOW_TITLE_HINT not in title.lower():
                continue
            if process_name(win.process_id()) in ALLOWED_PROCESSES:
                return win
        except Exception:
            continue
    return None


def league_is_running() -> bool:
    for win in Desktop(backend="uia").windows():
        try:
            if win.is_visible() and process_name(win.process_id()) == LEAGUE_PROCESS:
                return True
        except Exception:
            continue
    return False


def find_league_window():
    """Retorna a janela visivel do cliente do League of Legends."""
    for win in Desktop(backend="uia").windows():
        try:
            if win.is_visible() and process_name(win.process_id()) == LEAGUE_PROCESS:
                return win
        except Exception:
            continue
    return None


def close_league_window() -> None:
    """Fecha o LoL; se aparecer 'SAIR AGORA?', confirma 'ENCERRAR SESSAO'."""
    win = find_league_window()
    if win is None:
        return
    try:
        _user32.PostMessageW(win.handle, WM_CLOSE, 0, 0)
    except Exception:
        pass
    confirmed = False
    for _ in range(16):
        time.sleep(0.6)
        league_win = find_league_window()
        if league_win is None:
            return
        try:
            words = capture_words(league_win)
        except OcrUnavailable:
            continue
        if _is_signout_dialog(words) and not confirmed:
            button = _find_confirm_signout_word(words)
            if button is not None:
                try:
                    rect = league_win.rectangle()
                    click_screen(
                        rect.left + int(button.x + button.w / 2),
                        rect.top + int(button.center_y),
                    )
                    confirmed = True
                except Exception:
                    continue
        elif not words and confirmed:
            return


def ensure_client_running() -> None:
    if find_client_window() or league_is_running():
        return
    client_path = find_riot_client()
    if not client_path:
        raise ClientNotFound(
            "Riot Client nao encontrado. Abra o LoL uma vez ou informe o caminho nas configuracoes."
        )
    subprocess.Popen([client_path, *LAUNCH_ARGS], close_fds=True)


# --- OCR local (Windows.Media.Ocr, sem rede) -------------------------------

def _ocr_capture(rect, width: int, height: int) -> list[Word]:
    tmp_path = Path(tempfile.gettempdir()) / "lol_launcher_ocr_tmp.png"
    try:
        img = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).convert("RGB")
        scaled = img.resize((width * OCR_SCALE, height * OCR_SCALE), Image.Resampling.LANCZOS)
        scaled.save(tmp_path)
        ocr_script = resource_path("ocr.ps1")
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ocr_script),
                "-ImagePath",
                str(tmp_path),
                "-Scale",
                str(OCR_SCALE),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            raise OcrUnavailable("OCR do Windows indisponivel ou falhou.")
        words: list[Word] = []
        for line in proc.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) != 5:
                continue
            try:
                words.append(
                    Word(
                        text=parts[0],
                        norm=normalize(parts[0]),
                        x=int(parts[1]),
                        y=int(parts[2]),
                        w=int(parts[3]),
                        h=int(parts[4]),
                    )
                )
            except ValueError:
                continue
        return words
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def capture_words(win) -> list[Word]:
    """Le a janela com retentativas; retorna [] se a janela mudou/fechou momentaneamente."""
    for _ in range(3):
        try:
            rect = win.rectangle()
            width, height = rect.width(), rect.height()
            if width < 100 or height < 100:
                return []
            try:
                win.set_focus()
            except Exception:
                pass
            time.sleep(0.25)
            return _ocr_capture(rect, width, height)
        except OcrUnavailable:
            raise
        except Exception:
            time.sleep(0.5)
    return []


def window_width(win) -> int:
    try:
        return win.rectangle().width()
    except Exception:
        return 0


# --- Riot ID (Nome#TAG) pelo card de nivel do LoL ---------------------------

def _valid_riot_id_name(text: str) -> bool:
    name = text.strip(" .,:;!?\"'")
    if not (2 <= len(name) <= 40) or "#" in name:
        return False
    if normalize(name) in RIOT_ID_IGNORE:
        return False
    return any(ch.isalnum() for ch in name)


def _valid_riot_id_tag(text: str) -> bool:
    return bool(RIOT_ID_TAG_RE.fullmatch(text.strip(" .,:;!?")))


def parse_riot_id(words: list[Word]) -> str | None:
    """Extrai 'Nome#TAG' das palavras do OCR (nome + #tag separados ou juntos)."""
    for word in words:
        if "#" not in word.text:
            continue
        name, _, tag = word.text.partition("#")
        if _valid_riot_id_name(name) and _valid_riot_id_tag(tag):
            return f"{name.strip()}#{tag.strip(' .,:;!?')}"

    tags = [w for w in words if w.text.lstrip().startswith("#")]
    for tag_word in sorted(tags, key=lambda w: w.y):
        tag = tag_word.text.lstrip()[1:].strip(" .,:;!?")
        if not _valid_riot_id_tag(tag):
            continue
        tag_cx = tag_word.x + tag_word.w / 2
        candidates = [
            w for w in words
            if w.y < tag_word.y
            and 0 <= tag_word.y - (w.y + w.h) <= 45
            and abs((w.x + w.w / 2) - tag_cx) <= 90
            and _valid_riot_id_name(w.text)
        ]
        if candidates:
            name = min(candidates, key=lambda w: tag_word.y - (w.y + w.h)).text.strip(" .,:;!?\"'")
            return f"{name}#{tag}"
    return None


def detect_riot_id(timeout: float = 12.0) -> str | None:
    """Posiciona o mouse no card de nivel do LoL, le Nome#TAG por OCR e restaura o cursor."""
    win = find_league_window()
    if win is None:
        return None
    try:
        if process_name(win.process_id()) != LEAGUE_PROCESS:
            return None
        if LEAGUE_TITLE_HINT not in win.window_text().lower():
            return None
        rect = win.rectangle()
    except Exception:
        return None
    width, height = rect.width(), rect.height()
    if width < 600 or height < 400:
        return None
    try:
        win.set_focus()
    except Exception:
        pass

    hx = rect.left + int(width * RIOT_ID_HOVER_X_RATIO)
    hy = rect.top + int(height * RIOT_ID_HOVER_Y_RATIO)
    original = get_cursor_pos()
    try:
        deadline = time.monotonic() + timeout
        nudge = 0
        while time.monotonic() < deadline:
            if find_league_window() is None:
                return None
            move_cursor(hx + nudge, hy)
            nudge = (nudge + 1) % 3
            time.sleep(0.6)
            try:
                words = _ocr_capture(rect, width, height)
            except Exception:
                words = []
            riot_id = parse_riot_id(words)
            if riot_id:
                return riot_id
            time.sleep(0.6)
    finally:
        move_cursor(*original)
    return None


# --- Interpretacao da tela -------------------------------------------------

@dataclass(frozen=True)
class ScreenState:
    kind: str  # "login" | "home" | "ready" | "blocked" | "auth_error" | "unknown"
    username_point: tuple[int, int] | None = None
    password_point: tuple[int, int] | None = None
    play_point: tuple[int, int] | None = None
    reason: str = ""


def _field_point(word: Word, window_width: int) -> tuple[int, int]:
    """Clica um pouco a direita do placeholder, dentro da caixa de texto."""
    x = word.right + 35
    if x > window_width * 0.55:
        x = max(word.x - 30, 10)
    return x, int(word.center_y)


def _play_point(words: list[Word]) -> tuple[int, int] | None:
    """Centro do botao grande 'Jogar' da tela inicial do Riot Client."""
    candidates = [w for w in words if w.norm in HOME_WORDS]
    if not candidates:
        return None
    button = max(candidates, key=lambda w: (w.h, w.w))
    return int(button.x + button.w / 2), int(button.center_y)


def interpret_screen(words: list[Word], window_width: int) -> ScreenState:
    norms = {w.norm for w in words}
    if norms & BLOCKED_WORDS:
        return ScreenState(
            "blocked",
            reason="Verificacao de seguranca (2FA/captcha) detectada. Conclua no Riot Client.",
        )
    if norms & AUTH_ERROR_WORDS:
        return ScreenState(
            "auth_error",
            reason="Usuario ou senha nao aceitos pelo Riot Client. Confira os dados da conta.",
        )

    username = next((w for w in words if w.norm in USERNAME_WORDS), None)
    if username is None:
        username = next((w for w in words if w.norm in USERNAME_FALLBACK), None)
    password = next((w for w in words if w.norm in PASSWORD_WORDS), None)

    if username and password:
        return ScreenState(
            "login",
            username_point=_field_point(username, window_width),
            password_point=_field_point(password, window_width),
        )

    play = _play_point(words)
    if play is not None:
        return ScreenState("home", play_point=play)
    if not (norms & (USERNAME_WORDS | USERNAME_FALLBACK | PASSWORD_WORDS)) and (
        league_is_running() or norms & PLAYING_WORDS
    ):
        return ScreenState("ready")
    return ScreenState("unknown")


def pass_home_screen(win, state: ScreenState, status_cb=None, timeout: float = 90.0) -> None:
    """Clica em 'Jogar' na tela inicial do Riot Client e aguarda o LoL abrir."""
    if state.play_point is None:
        return
    if status_cb:
        status_cb("Passando pela tela inicial do Riot Client (Jogar)...")
    try:
        rect = win.rectangle()
    except Exception:
        raise LoginError("A janela do Riot Client fechou ao abrir o LoL. Tente novamente.") from None
    try:
        win.set_focus()
    except Exception:
        pass
    time.sleep(0.2)
    px, py = state.play_point
    click_screen(rect.left + px, rect.top + py)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if league_is_running():
            return
        time.sleep(1.5)
    raise LoginTimeout(
        "O League of Legends nao abriu a tempo apos clicar em Jogar. Confira a tela do Riot Client."
    )


def _find_signout_word(words: list[Word]) -> Word | None:
    return next((w for w in words if w.norm in SIGNOUT_WORDS), None)


def _is_signout_dialog(words: list[Word]) -> bool:
    """Reconhece a caixa 'SAIR AGORA? ... encerrar sessao?' do LoL/Riot Client."""
    norms = {w.norm for w in words}
    return (
        {"AGORA", "AGORA?", "DESEJA", "MESMO"} & norms
    ) and ({"ENCERRAR", "SAIR", "SIGN"} & norms)


def _find_confirm_signout_word(words: list[Word]) -> Word | None:
    """Palavra 'ENCERRAR' do botao de confirmacao (maior que o texto do aviso)."""
    candidates = [w for w in words if w.norm in ("ENCERRAR", "SIGN")]
    return max(candidates, key=lambda w: (w.h, w.w)) if candidates else None


def sign_out_if_logged_in(status_cb=None, timeout: float = 45.0) -> bool:
    """Encerra a sessao atual do Riot Client para entrar em outra conta.

    Retorna True se havia sessao ativa e o logout foi concluido.
    """
    def status(msg: str) -> None:
        if status_cb:
            status_cb(msg)

    if league_is_running():
        status("Fechando a sessao atual do LoL...")
        close_league_window()

    win = find_client_window()
    if win is None:
        ensure_client_running()
        return False
    try:
        win.set_focus()
    except Exception:
        pass
    time.sleep(0.4)
    try:
        rect = win.rectangle()
    except Exception:
        return False
    words = capture_words(win)
    state = interpret_screen(words, rect.width())
    if state.kind in ("login", "auth_error", "blocked"):
        return False
    if state.kind not in ("home", "ready") and not league_is_running():
        return False

    status("Saindo da conta atual...")
    clicked_signout = False
    for _ in range(3):
        try:
            rect = win.rectangle()
        except Exception:
            break
        click_screen(
            rect.left + int(rect.width() * PROFILE_X_RATIO),
            rect.top + int(rect.height() * PROFILE_Y_RATIO),
        )
        time.sleep(0.8)
        menu_words = capture_words(win)
        signout = _find_signout_word(menu_words)
        if signout is not None:
            try:
                rect = win.rectangle()
            except Exception:
                break
            click_screen(
                rect.left + int(signout.x + signout.w / 2),
                rect.top + int(signout.center_y),
            )
            clicked_signout = True
            break
    if not clicked_signout:
        raise LoginTimeout(
            "Nao foi possivel encontrar a opcao de sair no Riot Client. "
            "Faca logout manualmente (Encerrar sessao) e tente novamente."
        )

    deadline = time.monotonic() + timeout
    last_launch = 0.0
    while time.monotonic() < deadline:
        win = find_client_window()
        if win is not None:
            try:
                win.set_focus()
            except Exception:
                pass
            time.sleep(0.3)
            try:
                words = capture_words(win)
                state = interpret_screen(words, window_width(win))
            except OcrUnavailable:
                time.sleep(1.0)
                continue
            if state.kind in ("login", "auth_error"):
                return True
            if state.kind == "blocked":
                raise ManualInterventionNeeded(state.reason)
            if _is_signout_dialog(words):
                button = _find_confirm_signout_word(words)
                if button is not None:
                    try:
                        rect = win.rectangle()
                        click_screen(
                            rect.left + int(button.x + button.w / 2),
                            rect.top + int(button.center_y),
                        )
                    except Exception:
                        pass
        else:
            now = time.monotonic()
            if now - last_launch > 8.0:
                ensure_client_running()
                last_launch = now
        time.sleep(1.5)
    raise LoginTimeout(
        "Nao foi possivel concluir o logout da conta atual. "
        "Faca logout manualmente no Riot Client e tente novamente."
    )


def wait_for_login_screen(timeout: float = 45.0) -> tuple[object, ScreenState]:
    deadline = time.monotonic() + timeout
    last = ScreenState("unknown")
    while time.monotonic() < deadline:
        win = find_client_window()
        if win is not None:
            state = interpret_screen(capture_words(win), window_width(win))
            if state.kind == "login":
                return win, state
            if state.kind == "blocked":
                raise ManualInterventionNeeded(state.reason)
            if state.kind == "auth_error":
                raise AuthRejected(state.reason)
            if state.kind in ("home", "ready"):
                return win, state
            last = state
        elif league_is_running():
            return None, ScreenState("ready")
        time.sleep(1.5)
    raise LoginTimeout(
        "Nao foi possivel localizar a tela de login do Riot Client a tempo. "
        "Verifique se o cliente abriu e tente novamente."
    )


def wait_for_login_success(timeout: float = 90.0, status_cb=None) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if league_is_running():
            return
        win = find_client_window()
        if win is not None:
            words = capture_words(win)
            state = interpret_screen(words, window_width(win))
            if state.kind == "blocked":
                raise ManualInterventionNeeded(state.reason)
            if state.kind == "auth_error":
                raise AuthRejected(state.reason)
            if state.kind == "home":
                pass_home_screen(win, state, status_cb=status_cb)
                return
            if state.kind == "ready":
                return
            if state.kind != "login":
                # Formulario desapareceu: aguarda confirmacao do cliente
                time.sleep(1.0)
                if find_client_window() is None or league_is_running():
                    return
        time.sleep(2.0)
    raise LoginTimeout(
        "O login nao foi concluido a tempo. Pode ter pedido verificacao ou a senha pode estar incorreta; "
        "confira a tela do Riot Client."
    )


def perform_login(login: str, password: str, status_cb=None, riot_id_cb=None) -> None:
    """Abre o Riot Client e realiza o login. Nao imprime nem salva credenciais."""
    def status(msg: str) -> None:
        if status_cb:
            status_cb(msg)

    status("Abrindo Riot Client...")
    ensure_client_running()
    sign_out_if_logged_in(status_cb=status)
    status("Localizando campos de login...")
    win, state = wait_for_login_screen()
    if state.kind in ("home", "ready"):
        # Sessao apareceu apos a abertura: encerra e volta a procurar o login
        sign_out_if_logged_in(status_cb=status)
        win, state = wait_for_login_screen()
        if state.kind in ("home", "ready"):
            raise LoginTimeout(
                "Nao foi possivel sair da conta anterior no Riot Client. "
                "Use Encerrar sessao no cliente e tente novamente."
            )

    try:
        rect = win.rectangle()
    except Exception:
        raise LoginError("A janela do Riot Client fechou durante o login. Tente novamente.") from None
    ux, uy = state.username_point
    px, py = state.password_point

    status("Preenchendo login...")
    click_screen(rect.left + ux, rect.top + uy)
    time.sleep(0.15)
    select_all_and_clear()
    type_secure_text(login)

    status("Preenchendo senha...")
    click_screen(rect.left + px, rect.top + py)
    time.sleep(0.15)
    select_all_and_clear()
    type_secure_text(password)
    press_enter()

    # Descarta a referencia local o quanto antes
    password = ""
    status("Aguardando entrada no LoL...")
    wait_for_login_success(status_cb=status)
    status("Pronto! Seu LoL esta aberto.")
    if riot_id_cb:
        riot_id_cb(detect_riot_id())
