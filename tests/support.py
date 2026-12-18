import json
import os
import tempfile
import unittest
from pathlib import Path

from create_db import create
from database import Store

def seed():
    path = Path(os.environ["TRADE_APP_FOLDER"]) / "trade.json"
    return json.loads(path.read_text(encoding="utf-8"))

class IsolatedDB(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "trade.sqlite3"
        self.seed = seed()
        create(self.path, self.seed)
        self.store = self.open_store()

    def open_store(self):
        store = Store(self.path)
        self.addCleanup(store.con.close)
        return store
