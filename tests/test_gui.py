from trade_gui import W, Window
from support import IsolatedDB

class InterfaceCases(IsolatedDB):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        super().setUp()
        self.w=Window(self.store)
        self.addCleanup(self.w.close)
        self.login_as("manager")

    def login_as(self, role):
        self.w.logout()
        self.w.login.setText(role)
        self.w.password.setText("Demo-" + role)
        self.w.sign_in()

    def test_roles(self):
        """G01. Повторный вход в рабочее место меняет доступные разделы."""
        def labels():return [self.w.nav.item(i).text() for i in range(self.w.nav.count())]
        self.assertIn("Новая продажа",labels())
        self.login_as("merchant")
        self.assertIn("Скидки",labels())
        self.assertNotIn("Новая продажа",labels())

    def test_empty(self):
        """G02. Пустую продажу нельзя провести."""
        self.w.nav.setCurrentRow(1)
        self.w.sale.post_button.click()
        self.assertIn("добавьте товар",self.w.msg.text())
        self.assertEqual(self.open_store().data["sales"],self.seed["sales"])

    def test_sale(self):
        """G03. Продажа проходит из формы в журнал и в базу."""
        self.w.nav.setCurrentRow(1)
        sale=self.w.sale
        sale.qty.setValue(10)
        sale.add_button.click()
        sale.post_button.click()
        self.assertEqual(self.open_store().data["sales"][-1]["total"],285000)
        self.assertEqual(self.w.journal.rows[0]["id"],"S04")
        self.assertIn("2 850,00",self.w.journal.view.toPlainText())

    def test_all_roles(self):
        from accounts import PAGES
        names = dict(buyers="Покупатели", sale="Новая продажа", journal="Журнал продаж",
                     products="Товары", rules="Скидки", analytics="Аналитика", exchange="Обмен данными")
        for role, pages in PAGES.items():
            self.login_as(role)
            self.assertEqual([self.w.nav.item(i).text() for i in range(self.w.nav.count())],
                             [names[key] for key in pages])
        self.w.logout()
        self.assertIsNone(self.w.session)
        self.assertEqual(self.w.nav.count(), 0)
