from PyQt5 import QtWidgets as W
from search import FIELDS,operators,search
from data_io import money
from ui_helpers import heading, fill
import sqlite3

class Analytics(W.QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        lay=W.QVBoxLayout(self)
        lay.addWidget(heading('Аналитический поиск сделок'))
        bar=W.QHBoxLayout();lay.addLayout(bar)
        self.mode=W.QComboBox();self.mode.addItems(['И','ИЛИ'])
        bar.addWidget(W.QLabel('Связка условий'));bar.addWidget(self.mode)
        self.add_button=W.QPushButton('Добавить условие');bar.addWidget(self.add_button);bar.addStretch()
        self.grid=W.QTableWidget(0,4);self.grid.setHorizontalHeaderLabels(['Поле','Сравнение','Значение',''])
        self.grid.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.grid.setMaximumHeight(180);lay.addWidget(self.grid)
        self.words=W.QLineEdit();self.words.setPlaceholderText('Текстовый поиск: покупатель, товар, вид продажи');lay.addWidget(self.words)
        self.go=W.QPushButton('Найти сделки');self.go.setObjectName('primary');lay.addWidget(self.go)
        self.result=W.QTableWidget(0,5);self.result.setHorizontalHeaderLabels(['Номер','Дата','Покупатель','Скидка, ₽','К оплате, ₽'])
        self.result.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.result.setEditTriggers(W.QAbstractItemView.NoEditTriggers);lay.addWidget(self.result)
        self.summary=W.QLabel();self.summary.setObjectName('summary');lay.addWidget(self.summary)
        self.go.clicked.connect(self.run);self.words.returnPressed.connect(self.run)
        self.add_button.clicked.connect(self.add)
    def add(self):
        i=self.grid.rowCount();self.grid.insertRow(i)
        field=W.QComboBox();field.addItems(FIELDS);op=W.QComboBox();entry=W.QLineEdit();remove=W.QPushButton('Удалить')
        def update():
            op.clear();op.addItems(operators(field.currentText()))
            entry.setPlaceholderText({'date':'ГГГГ-ММ-ДД','kind':'опт / розница','money':'рубли'}.get(FIELDS[field.currentText()][1],''))
        field.currentTextChanged.connect(update);update()
        def drop():
            for j in range(self.grid.rowCount()):
                if self.grid.cellWidget(j,3) is remove:self.grid.removeRow(j);break
        remove.clicked.connect(drop)
        for j,w in enumerate((field,op,entry,remove)):self.grid.setCellWidget(i,j,w)
    def run(self):
        filters=[(self.grid.cellWidget(i,0).currentText(),self.grid.cellWidget(i,1).currentText(),self.grid.cellWidget(i,2).text()) for i in range(self.grid.rowCount())]
        try:rows=search(self.host.store.con,filters,self.mode.currentText(),self.words.text())
        except (ValueError,sqlite3.Error,OverflowError) as e:
            self.result.setRowCount(0);self.summary.setText(str(e));return
        fill(self.result, [(r['id'], r['date'], r['buyer_name'],
                            money(r['discount']), money(r['total'])) for r in rows])
        self.summary.setText(f"Найдено сделок: {len(rows)}   •   Скидки: {money(sum(r['discount'] for r in rows))} ₽   •   К оплате: {money(sum(r['total'] for r in rows))} ₽")
