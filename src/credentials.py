"""Armazenamento de senhas no Gerenciador de Credenciais do Windows (DPAPI).

Nenhuma senha e escrita em arquivo, log ou console. O blob fica criptografado
pelo Windows para o perfil do usuario atual e so e lido no momento do login.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2  # persiste entre sessoes, criptografado para o usuario

TARGET_PREFIX = "LoLLauncher:v1:"


class CREDENTIAL_ATTRIBUTEW(ctypes.Structure):
    _fields_ = [
        ("Keyword", wintypes.LPWSTR),
        ("Flags", wintypes.DWORD),
        ("ValueSize", wintypes.DWORD),
        ("Value", ctypes.POINTER(ctypes.c_ubyte)),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.POINTER(CREDENTIAL_ATTRIBUTEW)),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_advapi32.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
_advapi32.CredWriteW.restype = wintypes.BOOL
_advapi32.CredReadW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.POINTER(CREDENTIALW)),
]
_advapi32.CredReadW.restype = wintypes.BOOL
_advapi32.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
_advapi32.CredDeleteW.restype = wintypes.BOOL
_advapi32.CredFree.argtypes = [ctypes.c_void_p]
_advapi32.CredFree.restype = None


def target_for(account_id: str) -> str:
    return TARGET_PREFIX + account_id


def save_password(account_id: str, password: str) -> None:
    """Salva/cria a senha de uma conta no Gerenciador de Credenciais."""
    data = password.encode("utf-8")
    buf = ctypes.create_string_buffer(data, len(data))
    cred = CREDENTIALW()
    cred.Type = CRED_TYPE_GENERIC
    cred.TargetName = ctypes.c_wchar_p(target_for(account_id))
    cred.CredentialBlobSize = len(data)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    cred.Persist = CRED_PERSIST_LOCAL_MACHINE

    ok = _advapi32.CredWriteW(ctypes.byref(cred), 0)
    ctypes.memset(buf, 0, len(data))
    if not ok:
        raise OSError(ctypes.get_last_error(), "Falha ao salvar senha no Gerenciador de Credenciais")


def get_password(account_id: str) -> str | None:
    """Retorna a senha da conta ou None se nao houver credencial salva."""
    pcred = ctypes.POINTER(CREDENTIALW)()
    ok = _advapi32.CredReadW(target_for(account_id), CRED_TYPE_GENERIC, 0, ctypes.byref(pcred))
    if not ok:
        err = ctypes.get_last_error()
        if err == 1168:  # ERROR_NOT_FOUND
            return None
        raise OSError(err, "Falha ao ler senha do Gerenciador de Credenciais")
    try:
        cred = pcred.contents
        size = cred.CredentialBlobSize
        raw = bytes(ctypes.string_at(cred.CredentialBlob, size)) if size else b""
        return raw.decode("utf-8")
    finally:
        _advapi32.CredFree(pcred)


def delete_password(account_id: str) -> None:
    """Remove a credencial salva (ignora se ja nao existir)."""
    ok = _advapi32.CredDeleteW(target_for(account_id), CRED_TYPE_GENERIC, 0)
    if not ok and ctypes.get_last_error() != 1168:
        raise OSError(ctypes.get_last_error(), "Falha ao remover senha do Gerenciador de Credenciais")


def has_password(account_id: str) -> bool:
    return get_password(account_id) is not None
