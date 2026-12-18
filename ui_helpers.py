"""Общие фабрики виджетов и заполнение таблиц."""
from PyQt5 import QtWidgets as W

def button(text, fn, primary=False):
    b = W.QPushButton(text)
    if primary: b.setObjectName("primary")
    b.clicked.connect(lambda: fn())
    return b

def table(headers):
    t = W.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
    t.verticalHeader().hide()
    t.setSelectionBehavior(W.QAbstractItemView.SelectRows)
    t.setSelectionMode(W.QAbstractItemView.SingleSelection)
    t.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    return t

def fill(t, rows):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, x in enumerate(row):
            t.setItem(i, j, W.QTableWidgetItem(str(x)))

def heading(t):
    label = W.QLabel(t)
    label.setObjectName("heading")
    return label

