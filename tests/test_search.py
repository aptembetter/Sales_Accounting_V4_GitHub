from search import search
from support import IsolatedDB

class SearchCases(IsolatedDB):
    def ids(self, filters, mode="И", query=""):
        return [r["id"] for r in search(self.store.con,filters,mode,query)]

    def test_all(self):
        """A01. Полный оборот без повторного учёта строк."""
        rows=search(self.store.con,[])
        self.assertEqual(len(rows),3)
        self.assertEqual(sum(r["total"] for r in rows),659000)

    def test_and(self):
        """A02. Покупатель и нижняя граница суммы."""
        self.assertEqual(self.ids([("Покупатель","содержит","ВЕКТОР"),("К оплате, ₽",">=","3000")]),["S01"])

    def test_or(self):
        """A03. Объединение выборок по номеру и стоимости."""
        self.assertEqual(self.ids([("Номер","=","S02"),("К оплате, ₽",">","3000")],"ИЛИ"),["S02","S01"])

    def test_same_line(self):
        """A04. Два критерия должны выполняться для одной строки."""
        self.assertEqual(self.ids([("Товар","содержит","папка"),("Количество в строке",">=","8")]),["S03"])

    def test_rank(self):
        """A05. Ранжирование текстового запроса."""
        self.assertEqual(self.ids([],query="орбита бумага розница"),["S02","S01"])

    def test_empty(self):
        """A06. Дата за пределами контрольного периода."""
        self.assertEqual(self.ids([("Дата",">","2026-11-01")]),[])

    def test_invalid_date(self):
        """A07. Невозможная календарная дата отклоняется."""
        with self.assertRaises(ValueError):self.ids([("Дата","=","2026-02-30")])
