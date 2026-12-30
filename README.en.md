# LoL Account Launcher — Version 1

[Versão em português](README.md)

A small Windows program that stores multiple League of Legends accounts and, when you click **Jogar (Play)**, opens the official Riot Client and signs in to the selected account.

## Security (top priority)

- **No credentials ever leave your PC:** the launcher makes zero network requests, has no telemetry, and only interacts with the official Riot Client installed locally.
- **No clipboard:** the password is typed character by character straight into the Riot Client fields using Unicode `SendInput` — it is never copied to the Windows clipboard.
- **Window validation:** before typing, the program checks the window title and owning process (`Riot Client.exe` / `RiotClientServices.exe`); if they do not match, it aborts.
- **Secure storage:** passwords live only in the **Windows Credential Manager** (DPAPI encryption tied to your Windows user). `accounts.json` stores display names and logins only, never passwords.
- **No traces:** logins and passwords are never printed, logged, or written to config/error messages.
- **Automated CI guard:** GitHub Actions fails the build if network/clipboard imports or credential-writing code appear in `src/`. Each Release publishes the **SHA-256** of the `.exe` for verification.
- **Open source, no obfuscation:** the executable is built directly from this public repository with no embedded secrets.

> **Honest limitation:** no program that types passwords can protect a PC that already has malware/keyloggers or another administrator account. Use a unique password for LoL and enable two-factor authentication (Riot Authenticator). If 2FA or a captcha appears, the launcher stops and lets you finish directly in the official client — it never attempts to bypass verification.

> **Terms of Service:** automating client login may count as automation under Riot's Terms of Service and risk account restrictions. Use it only on your own accounts, for convenience.

## Download and run (no Python needed)

1. Download `LoLLauncher.exe` from **[Releases](../../releases)** (latest version).
2. Optionally verify the published hash:
   ```powershell
   Get-FileHash .\LoLLauncher.exe -Algorithm SHA256
   ```
3. Double-click it, add your accounts, and click **Jogar**.

After formatting your PC: download the `.exe` again from Releases and re-add your accounts (saved passwords are bound to the old Windows profile and are not transferred, by design). The Riot Client install path is detected automatically, even on a different drive; you can also set it manually in **Configurações**.

## How it works

- Accounts are shown as **cards** with display name, login, and a `senha salva (saved password)` / `pedir senha (ask password)` badge. Click a card to select it, **double-click** it (or its **▶** button) to play that account directly.
- Click **＋ Nova conta (New account)** at any time to add another account (clears the selection and form), filling in display name, Riot login, and password. To edit an existing account, select its card and click **Atualizar conta (Update account)** or **Cancelar edição (Cancel edit)** to return to registration.
- The password field has a **Mostrar / Ocultar (Show / Hide)** button; switching accounts always clears and hides the typed password. Shortcuts: `Enter` saves the form, `Esc` cancels editing.
- The status panel shows login stages with color and a progress bar; the footer summarizes the security policy.
- Choose per account: **save password encrypted in Windows** or **ask for the password every time** (nothing stored).
- Click **▶ Jogar**: the launcher starts `RiotClientServices.exe`, locates the login fields using built-in Windows OCR (PT-BR/EN-US), fills them in, and submits. It then **automatically passes the post-login Riot Client home screen by clicking "Play"**, leaving League of Legends open — it does **not** queue for a match automatically.
- **Automatic account switching:** if another account is signed in, the launcher closes the previous LoL session, signs out of the Riot Client (**Sign out**), and signs in to the selected account — no manual logout needed.
- **Automatic Riot ID on first login:** the first time you sign in to an account through the launcher, it hovers over the account level card in LoL, reads `Name#TAG` via built-in Windows OCR, and restores the mouse cursor. The card's display name is set to the **full Riot ID** (e.g. `ZéPeroka#brl`) only if it was empty or equal to the login — a nickname you chose is never overwritten. It also saves `riot_id` and the region inferred from the tag in `accounts.json` (no password and **zero network requests**), ready for future OP.GG lookups. If OCR cannot find the tag, login still succeeds and you can fill in the nickname manually.

## Run from source

Requires: Windows 10/11, Python 3.10+, League of Legends installed via Riot Client.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v   # includes the security guard
python src\main.py
```

Build the `.exe` locally:

```powershell
pyinstaller --noconfirm --onefile --noconsole --name LoLLauncher --add-data "src\ocr.ps1;." src\main.py
```

## Layout

| File | Purpose |
| --- | --- |
| `src/main.py` | GUI (tkinter) |
| `src/accounts.py` | Account index in `%APPDATA%\LoLLauncher\accounts.json` (no passwords) |
| `src/credentials.py` | Passwords in Windows Credential Manager (DPAPI) |
| `src/settings.py` | Portable Riot Client detection (registry + drives) |
| `src/client.py` | Launch, offline OCR, input, and window validation |
| `src/ocr.ps1` | Wrapper for built-in `Windows.Media.Ocr` (offline) |
| `tests/test_security_guard.py` | Blocks network, clipboard, and credential leaks |

## License

[MIT](LICENSE)
