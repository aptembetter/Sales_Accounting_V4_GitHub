"""Учёт продаж. Установка: python -m pip install PyQt5. Запуск: python trade_gui.py"""
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

import sqlite3
from database import Store
from business import calculate, next_id, build_sale
from ui_helpers import button, table, fill, heading
from analytics import Analytics
from exchange import Exchange
from accounts import PAGES, ROLES, authenticate, can_write

from PyQt5 import QtCore as C, QtWidgets as W
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog

PATH = Path(__file__).resolve().with_name("trade.sqlite3")
SPEC = {
    "products": ("Товары", "Карточка товара", "T", [
        ("name", "Наименование"), ("info", "Описание"), ("wholesale", "Оптовая цена, ₽"), ("retail", "Розничная цена, ₽")]),
    "buyers": ("Покупатели", "Карточка покупателя", "K", [
        ("name", "Наименование"), ("address", "Адрес"), ("phone", "Телефон"), ("contact", "Контактное лицо")]),
    "rules": ("Скидки", "Правило скидки", "R", [
        ("min_qty", "Количество от, шт."), ("min_total", "Стоимость от, ₽"), ("percent", "Скидка, %")])
}
MONEY = {"wholesale", "retail", "min_total"}

def rub(n):
    return f"{n // 100:,}".replace(",", " ") + f",{n % 100:02}"

def value(key, raw):
    raw = raw.strip()
    if key in MONEY:
        try:
            n = Decimal(raw.replace(",", ".").replace(" ", ""))
            if not n.is_finite() or n < 0 or n > 10**12 or n * 100 != int(n * 100):
                raise ValueError
            return int(n * 100)
        except (InvalidOperation, ValueError, OverflowError):
            raise ValueError("Введите неотрицательную сумму с точностью до копейки.")
    if key in ("min_qty", "percent"):
        if not raw.isascii() or not raw.isdigit() or (key == "percent" and int(raw) > 100):
            raise ValueError("Введите целое неотрицательное значение. Процент — от 0 до 100.")
        return int(raw)
    if not raw and key != "info":
        raise ValueError("Заполните обязательное поле.")
    return raw

class Catalog(W.QWidget):
    def __init__(self, host, key):
        super().__init__()
        self.host, self.key = host, key
        name, subtitle, self.prefix, fields = SPEC[key]
        layout = W.QVBoxLayout(self)
        layout.addWidget(heading(name))
        columns = W.QHBoxLayout()
        layout.addLayout(columns, 1)
        left = W.QVBoxLayout()
        columns.addLayout(left, 1)
        self.list = W.QListWidget()
        left.addWidget(self.list)
        self.new_button = button("Новая запись", self.clear)
        left.addWidget(self.new_button)
        card = W.QGroupBox(subtitle)
        columns.addWidget(card, 2)
        form = W.QFormLayout(card)
        self.fields = {}
        for key_, label in fields:
            entry = W.QLineEdit()
            self.fields[key_] = entry
            form.addRow(label, entry)
        self.save_button = button("Сохранить", self.save, True)
        form.addRow("", self.save_button)
        self.list.currentRowChanged.connect(self.select)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for row in self.host.store.data[self.key]:
            label = row.get("name") or f"от {row.get('min_qty')} шт. · {row.get('percent')} %"
            self.list.addItem(f"{row['id']}   {label}")
        self.clear()

    def clear(self):
        self.list.setCurrentRow(-1)
        self.active = None
        for entry in self.fields.values(): entry.clear()

    def select(self, i):
        if i < 0: return
        row = self.host.store.data[self.key][i]
        self.active = row["id"]
        for k, entry in self.fields.items():
            entry.setText(rub(row[k]) if k in MONEY else str(row[k]))

    def save(self):
        row = {}
        for k, entry in self.fields.items():
            try:
                row[k] = value(k, entry.text())
            except ValueError as e:
                entry.setFocus()
                self.host.status(str(e), True)
                return
        row["id"] = self.active or next_id(self.host.store.data[self.key], self.prefix)
        if self.host.write(self.key, row):
            self.refresh()
            self.list.setCurrentRow(next(i for i, v in enumerate(self.host.store.data[self.key]) if v["id"] == row["id"]))
            self.host.status(f"Сохранена запись {row['id']}.")

class Sale(W.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host, self.cart = host, {}
        lay = W.QVBoxLayout(self)
        lay.addWidget(heading("Новая продажа"))
        form = W.QFormLayout()
        lay.addLayout(form)
        self.day = W.QDateEdit(C.QDate.currentDate())
        self.day.setDisplayFormat("dd.MM.yyyy")
        self.day.setCalendarPopup(True)
        self.buyer = W.QComboBox()
        self.kind = W.QComboBox()
        self.kind.addItem("Оптовая", "wholesale")
        self.kind.addItem("Розничная", "retail")
        for name, widget in [("Дата сделки", self.day), ("Покупатель", self.buyer), ("Вид цены", self.kind)]:
            form.addRow(name, widget)
        bar = W.QHBoxLayout()
        lay.addLayout(bar)
        self.product = W.QComboBox()
        self.qty = W.QSpinBox()
        self.qty.setRange(1, 1000000)
        self.qty.setSuffix(" шт.")
        self.add_button = button("Добавить товар", self.add)
        for widget in (self.product, self.qty, self.add_button): bar.addWidget(widget)
        self.grid = table(["Товар", "Количество", "Цена, ₽", "Сумма, ₽"])
        lay.addWidget(self.grid, 1)
        self.remove_button = button("Удалить строку", self.remove)
        lay.addWidget(self.remove_button, 0, C.Qt.AlignLeft)
        self.summary = W.QLabel()
        self.summary.setObjectName("summary")
        lay.addWidget(self.summary)
        self.post_button = button("Провести сделку", self.post, True)
        lay.addWidget(self.post_button, 0, C.Qt.AlignRight)
        self.kind.currentIndexChanged.connect(self.render)
        self.refresh()

    def refresh(self):
        for box, key in [(self.buyer, "buyers"), (self.product, "products")]:
            before = box.currentData()
            box.clear()
            for row in self.host.store.data[key]: box.addItem(row["name"], row["id"])
            if box.findData(before) >= 0: box.setCurrentIndex(box.findData(before))
        self.render()

    def add(self):
        ident = self.product.currentData()
        if not ident:
            self.host.status("Сначала добавьте товар в справочник.", True)
            return
        self.cart[ident] = self.cart.get(ident, 0) + self.qty.value()
        self.render()
        self.host.status("Строки сделки пересчитаны.")

    def remove(self):
        idx = self.grid.currentRow()
        if idx >= 0:
            del self.cart[list(self.cart)[idx]]
            self.render()

    def calculate(self):
        return calculate(self.host.store.data,self.cart,self.kind.currentData())

    def render(self):
        sale = self.calculate()
        fill(self.grid, [(i["name"], i["qty"], rub(i["price"]), rub(i["qty"] * i["price"])) for i in sale["items"]])
        self.summary.setText(f"До скидки   {rub(sale['subtotal'])} ₽     •     Скидка {sale['rate']} %   {rub(sale['discount'])} ₽\nК оплате   {rub(sale['total'])} ₽")

    def post(self):
        if not self.cart or not self.buyer.currentData():
            self.host.status("Для проведения выберите покупателя и добавьте товар.", True)
            return
        row = build_sale(self.host.store.data, self.cart, self.kind.currentData(),
                         self.buyer.currentData(), self.buyer.currentText(),
                         self.day.date().toString("yyyy-MM-dd"))
        if self.host.write("sales", row):
            self.cart.clear()
            self.render()
            self.host.nav.setCurrentRow(2)
            self.host.journal.search.setText(row["id"])
            self.host.journal.find()
            self.host.status(f"Сделка {row['id']} проведена.")

class Journal(W.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        lay = W.QVBoxLayout(self)
        lay.addWidget(heading("Журнал продаж"))
        bar = W.QHBoxLayout()
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Номер сделки, например S01")
        self.find_button = button("Найти", self.find)
        bar.addWidget(self.search); bar.addWidget(self.find_button)
        lay.addLayout(bar)
        self.grid = table(["Документ", "Дата", "Покупатель", "К оплате, ₽"])
        self.grid.setMaximumHeight(140)
        lay.addWidget(self.grid)
        self.view = W.QTextBrowser()
        lay.addWidget(self.view, 1)
        self.print_button = button("Печать документа", self.print_doc)
        lay.addWidget(self.print_button, 0, C.Qt.AlignRight)
        self.search.returnPressed.connect(self.find)
        self.grid.itemSelectionChanged.connect(self.show_doc)
        self.find()

    def find(self):
        needle = self.search.text().strip().upper()
        self.rows = [r for r in reversed(self.host.store.data["sales"]) if not needle or r["id"] == needle]
        fill(self.grid, [(r["id"], date.fromisoformat(r["date"]).strftime("%d.%m.%Y"), r["buyer_name"], rub(r["total"])) for r in self.rows])
        if self.rows: self.grid.selectRow(0)
        self.show_doc()

    def show_doc(self):
        idx = self.grid.currentRow()
        ok = 0 <= idx < len(self.rows)
        self.print_button.setEnabled(ok)
        if not ok:
            self.view.setPlainText("Документ не найден." if self.search.text().strip() else "В журнале пока нет сделок.")
            return
        r = self.rows[idx]
        def cell(v): return "<td>" + escape(str(v)) + "</td>"
        rows = "".join("<tr>" + "".join(cell(s) for s in (i["name"], i["qty"], rub(i["price"]), rub(i["qty"]*i["price"]))) + "</tr>" for i in r["items"])
        day = date.fromisoformat(r["date"]).strftime("%d.%m.%Y")
        kind = "Оптовая" if r["price_type"] == "wholesale" else "Розничная"
        self.view.setHtml(f"<h2>Документ {escape(r['id'])} от {day}</h2><p>{escape(r['buyer_name'])} · {kind} продажа</p><table width='98%' cellpadding='4'><tr><th>Товар</th><th>Шт.</th><th>Цена, ₽</th><th>Сумма, ₽</th></tr>{rows}</table><p>До скидки: {rub(r['subtotal'])} ₽ &nbsp; · &nbsp; Скидка {r['rate']} %: {rub(r['discount'])} ₽</p><h3>К оплате: {rub(r['total'])} ₽</h3>")

    def print_doc(self):
        printer = QPrinter(QPrinter.HighResolution)
        if QPrintDialog(printer, self).exec_() == W.QDialog.Accepted:
            self.view.document().print_(printer)

class Window(W.QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.setWindowTitle("Учёт продаж")
        self.resize(950, 625)
        main = W.QVBoxLayout(self)
        header = W.QHBoxLayout()
        header.addWidget(heading("Учёт продаж"))
        header.addStretch()
        self.session = None
        self.role_label = W.QLabel()
        self.logout_button = button("Выйти", self.logout)
        header.addWidget(self.role_label)
        header.addWidget(self.logout_button)
        main.addLayout(header)
        body = W.QHBoxLayout()
        main.addLayout(body, 1)
        self.nav = W.QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(165)
        body.addWidget(self.nav)
        self.stack = W.QStackedWidget()
        body.addWidget(self.stack, 1)
        self.catalogs = {k: Catalog(self, k) for k in SPEC}
        self.sale = Sale(self)
        self.journal = Journal(self)
        for widget in [*self.catalogs.values(), self.sale, self.journal]: self.stack.addWidget(widget)
        self.analytics = Analytics(self)
        self.stack.addWidget(self.analytics)
        self.exchange = Exchange(self)
        self.stack.addWidget(self.exchange)
        self.msg = W.QLabel("Готово")
        main.addWidget(self.msg)
        self.login_page = W.QWidget()
        login_form = W.QFormLayout(self.login_page)
        login_form.addRow(heading("Вход в систему"))
        self.login = W.QLineEdit()
        self.password = W.QLineEdit()
        self.password.setEchoMode(W.QLineEdit.Password)
        self.login_button = button("Войти", self.sign_in, True)
        login_form.addRow("Логин", self.login)
        login_form.addRow("Пароль", self.password)
        login_form.addRow("", self.login_button)
        self.stack.addWidget(self.login_page)
        self.password.returnPressed.connect(self.sign_in)
        self.nav.currentRowChanged.connect(self.open_page)
        self.logout()

    def sign_in(self):
        try:
            role = authenticate(self.store.con, self.login.text(), self.password.text())
        except sqlite3.Error:
            self.status("Обновите базу: создайте её из JSON с помощью create_db.py.", True)
            return
        self.password.clear()
        if role is None:
            self.status("Неверный логин или пароль.", True)
            return
        self.session = role
        self.role_label.setText(ROLES[role])
        self.logout_button.show()
        self.nav.show()
        modules = {
            "buyers": ("Покупатели", self.catalogs["buyers"]),
            "sale": ("Новая продажа", self.sale),
            "journal": ("Журнал продаж", self.journal),
            "products": ("Товары", self.catalogs["products"]),
            "rules": ("Скидки", self.catalogs["rules"]),
            "exchange": ("Обмен данными", self.exchange),
            "analytics": ("Аналитика", self.analytics),
        }
        self.exchange.set_role(role)
        self.pages = [modules[key] for key in PAGES[role]]
        self.nav.addItems([name for name, widget in self.pages])
        self.nav.setCurrentRow(0)

    def logout(self):
        self.session = None
        self.nav.clear()
        self.nav.hide()
        self.role_label.clear()
        self.logout_button.hide()
        self.password.clear()
        self.login.clear()
        self.sale.cart.clear()
        self.journal.search.clear()
        self.analytics.grid.setRowCount(0)
        self.analytics.words.clear()
        self.exchange.path.clear()
        self.exchange.reset()
        for form in self.catalogs.values():
            form.refresh()
        self.stack.setCurrentWidget(self.login_page)
        self.status("Введите логин и пароль.")

    def open_page(self, i):
        if i < 0: return
        w = self.pages[i][1]
        self.stack.setCurrentWidget(w)
        self.exchange.reset()
        if w is self.analytics:self.analytics.run()
        if w is self.sale: self.sale.refresh()
        if w is self.journal: self.journal.find()
        self.status("Готово")

    def status(self, text, error=False):
        self.msg.setText(text)
        self.msg.setStyleSheet("padding:8px;color:" + ("#942e21;background:#fff1ed" if error else "#145349;background:#ecf5f2"))

    def write(self, key, row):
        if not can_write(self.session, key):
            self.status("Для записи требуется соответствующее рабочее место.", True)
            return False
        try:
            self.store.put(key,row)
        except (OSError, ValueError, sqlite3.Error, OverflowError) as e:
            self.status(f"Не удалось сохранить данные: {e}", True)
            return False
        return True

STYLE = """
QWidget {font-family:'Segoe UI','DejaVu Sans',sans-serif;font-size:14px;color:#213749;background:#f7f8fa;}
QLabel#heading {font-size:23px;font-weight:bold;padding:6px 0;}
QLineEdit,QComboBox,QSpinBox,QDateEdit,QTextBrowser,QListWidget,QTableWidget {background:white;border:1px solid #b7c5cc;border-radius:4px;padding:5px;selection-background-color:#21635f;selection-color:white;}
QListWidget::item {padding:7px;} QListWidget#nav {background:#253d4a;color:white;border:0;}
QListWidget::item:selected {background:#21635f;color:white;}
QGroupBox {margin-top:10px;padding:15px 7px;border:1px solid #bdcbd0;font-weight:bold;}
QGroupBox::title {subcontrol-origin:margin;left:10px;padding:0 4px;}
QPushButton {background:#eaf0f1;border:1px solid #acbec6;border-radius:4px;padding:7px 13px;}
QPushButton#primary {background:#20635d;color:white;font-weight:bold;}
QLabel#summary {background:#e7f0ee;padding:9px;font-weight:bold;}
QHeaderView::section {background:#e6ecee;border:0;padding:6px;}
"""
def main():
    app = W.QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    try:
        store = Store(PATH)
    except (ValueError, OSError, sqlite3.Error) as e:
        W.QMessageBox.critical(None, "Ошибка открытия базы", str(e))
        return 1
    window = Window(store)
    window.show()
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())
