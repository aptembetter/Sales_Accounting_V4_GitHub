from copy import deepcopy
import sqlite3
from create_db import create
from support import IsolatedDB

class Persistence(IsolatedDB):
    def test_seed(self):
        """D01. Восстановление всех данных при открытии базы."""
        self.assertEqual(self.store.data,self.seed)

    def test_no_overwrite(self):
        """D02. Повторное создание базы сохраняет существующий файл."""
        before = self.path.read_bytes()
        with self.assertRaises(FileExistsError): create(self.path,self.seed)
        self.assertEqual(self.path.read_bytes(), before)

    def test_history(self):
        """D03. Новая цена справочника сохраняется отдельно от цены сделки."""
        item = dict(self.seed["products"][0], wholesale=33300)
        self.store.put("products",item)
        d = self.open_store().data
        self.assertEqual(d["products"][0]["wholesale"],33300)
        self.assertEqual(d["sales"][0],self.seed["sales"][0])

    def test_transaction_rollback(self):
        """D04. Отказ записи второй позиции откатывает весь документ."""
        self.store.con.execute("""CREATE TEMP TRIGGER stop_second BEFORE INSERT ON sale_items
            WHEN NEW.pos=2 BEGIN SELECT RAISE(ABORT,'test error'); END""")
        row = dict(deepcopy(self.seed["sales"][0]),id="S04")
        with self.assertRaises(sqlite3.IntegrityError): self.store.put("sales",row)
        self.assertEqual(self.open_store().data,self.seed)
        self.assertEqual(self.store.data,self.seed)

    def test_write_conflict(self):
        """D05. Устаревшая копия не перезаписывает новую цену."""
        other = self.open_store()
        self.store.put("products", dict(self.seed["products"][0], wholesale=33300))
        with self.assertRaisesRegex(ValueError,"Другая копия"):
            other.put("products",dict(self.seed["products"][0], wholesale=22200))
        self.assertEqual(self.open_store().data["products"][0]["wholesale"],33300)

    def test_duplicate(self):
        """D06. Повторное проведение с тем же номером отклоняется."""
        with self.assertRaises(ValueError): self.store.put("sales",self.seed["sales"][0])
        self.assertEqual(self.open_store().data,self.seed)
