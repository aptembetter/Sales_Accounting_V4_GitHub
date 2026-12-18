import unittest
from business import calculate
from support import seed

class SaleCalculation(unittest.TestCase):
    def setUp(self):
        self.data = seed()

    def test_reference(self):
        """B01. Две строки оптовой сделки S01."""
        result = calculate(self.data, {"T01": 8, "T02": 4}, "wholesale")
        self.assertEqual((result["subtotal"], result["discount"], result["total"]), (320000, 16000, 304000))

    def test_threshold(self):
        """B02. Оба порога скидки достигнуты точно."""
        self.assertEqual(calculate(self.data, {"T01": 10}, "wholesale")["total"], 285000)

    def test_below_amount(self):
        """B03. Количество достигнуто, стоимость ниже порога."""
        self.assertEqual(calculate(self.data, {"T01": 8, "T02": 2}, "wholesale")["rate"], 0)

    def test_below_quantity(self):
        """B04. Стоимость достигнута, количество ниже порога."""
        self.assertEqual(calculate(self.data, {"T01": 9}, "retail")["rate"], 0)

    def test_best_rate(self):
        """B05. Из двух подходящих скидок выбирается наибольшая."""
        self.data["rules"].append(dict(id="R02", min_qty=10, min_total=300000, percent=9))
        self.assertEqual(calculate(self.data, {"T01":10}, "wholesale")["total"], 273000)

    def test_round_half(self):
        """B06. Скидка в половину копейки округляется вверх."""
        self.data["products"][0]["retail"] = 10
        self.data["rules"] = [dict(id="R01", min_qty=1, min_total=0, percent=5)]
        r = calculate(self.data, {"T01":1}, "retail")
        self.assertEqual((r["discount"],r["total"]), (1,9))

    def test_quantity(self):
        """B07. Некорректное количество отклоняется."""
        for qty in (0, -1, 1.5, True):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                calculate(self.data, {"T01":qty}, "wholesale")
