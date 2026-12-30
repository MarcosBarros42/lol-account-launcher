"""Testes de armazenamento local de contas e credenciais (sem dados reais)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import accounts
import credentials


class AccountsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["LOL_LAUNCHER_DATA_DIR"] = self.tmp.name
        accounts.DATA_DIR = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.environ.pop, "LOL_LAUNCHER_DATA_DIR", None)

    def test_crud_and_no_password_in_file(self):
        acc = accounts.new_account("Conta Teste", " usuario_ficticio ", True)
        accounts.upsert_account(acc)
        loaded = accounts.load_accounts()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["login"], "usuario_ficticio")

        raw = (Path(self.tmp.name) / "accounts.json").read_text(encoding="utf-8")
        data = json.loads(raw)
        self.assertIn("accounts", data)
        for stored in data["accounts"]:
            self.assertFalse({"password", "senha", "secret"} & set(stored.keys()))
            self.assertNotIn("senha_ficticia", raw.lower())

        acc["name"] = "Outro nome"
        accounts.upsert_account(acc)
        self.assertEqual(accounts.get_account(acc["id"])["name"], "Outro nome")

        accounts.delete_account(acc["id"])
        self.assertEqual(accounts.load_accounts(), [])

    def test_credential_manager_roundtrip(self):
        account_id = "test-" + uuid4().hex
        fake_secret = "senha_ficticia_nao_real_123"
        try:
            self.assertIsNone(credentials.get_password(account_id))
            credentials.save_password(account_id, fake_secret)
            self.assertEqual(credentials.get_password(account_id), fake_secret)
            self.assertTrue(credentials.has_password(account_id))
        finally:
            credentials.delete_password(account_id)
        self.assertIsNone(credentials.get_password(account_id))


if __name__ == "__main__":
    unittest.main()
