import sqlite3
import csv
from pathlib import Path
from PyQt5 import QtWidgets as W
from accounts import can_exchange
from ui_helpers import heading
from data_io import counts, export_file, preview

class Exchange(W.QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.pending=None
        panel=W.QVBoxLayout(self)
        panel.addWidget(heading('Импорт и экспорт'))
        form=W.QFormLayout()
        panel.addLayout(form)
        self.kind=W.QComboBox()
        self.formats = [('Полная база · JSON','json'),('Товары · CSV','products'),('Покупатели · CSV','buyers'),('Правила скидок · CSV','rules'),('Журнал продаж · TXT','txt')]
        form.addRow('Состав данных',self.kind)
        self.path=W.QLineEdit()
        self.path.setPlaceholderText('Путь к файлу импорта или экспорта')
        form.addRow('Файл',self.path)
        row=W.QHBoxLayout()
        panel.addLayout(row)
        self.exp=W.QPushButton('Экспортировать…');row.addWidget(self.exp)
        self.load=W.QPushButton('Проверить импорт…');row.addWidget(self.load)
        self.apply_button=W.QPushButton('Применить импорт');self.apply_button.setObjectName('primary');row.addWidget(self.apply_button)
        self.result=W.QPlainTextEdit();self.result.setReadOnly(True);panel.addWidget(self.result)
        self.exp.clicked.connect(self.export)
        self.load.clicked.connect(self.inspect)
        self.apply_button.clicked.connect(self.commit)
        self.path.textChanged.connect(self.reset)
        self.kind.currentIndexChanged.connect(self.reset)
        self.reset()

    def set_role(self, role):
        self.kind.clear()
        for label, key in self.formats:
            if can_exchange(role, key):
                self.kind.addItem(label, key)
        self.reset()

    def reset(self):
        self.pending=None
        self.apply_button.setEnabled(False)
        self.load.setEnabled(can_exchange(self.host.session, self.kind.currentData(), True) and self.kind.currentData() not in (None, 'txt'))
        self.result.setPlainText('Текущая база\n'+counts(self.host.store.data))

    def target(self,write):
        k=self.kind.currentData()
        suffix=k if k in ('json','txt') else 'csv'
        flt=f'{suffix.upper()} (*.{suffix})'
        text=self.path.text().strip()
        if not text:
            if write: text=W.QFileDialog.getSaveFileName(self,'Экспорт',f'{k}.{suffix}',flt)[0]
            else: text=W.QFileDialog.getOpenFileName(self,'Импорт','',flt)[0]
            if text: self.path.setText(text)
        elif write and Path(text).exists():
            if W.QMessageBox.question(self,'Экспорт','Заменить выбранный файл?')!=W.QMessageBox.Yes: return None
        if not text: return None
        path=Path(text)
        if write and path.resolve()==self.host.store.path.resolve(): raise ValueError('Для экспорта выберите файл, отличный от рабочей базы.')
        return path

    def error(self,e):
        self.reset()
        self.result.setPlainText('Операция отклонена\n'+str(e)+'\n\n'+counts(self.host.store.data))
        self.host.status('Проверьте формат и содержимое файла.',True)

    def export(self):
        if not can_exchange(self.host.session,self.kind.currentData()): return
        self.reset()
        try:
            path=self.target(True)
            if path is None: return
            export_file(path,self.kind.currentData(),self.host.store.data)
            self.result.setPlainText('Файл записан: '+path.name+'\n'+counts(self.host.store.data))
            self.host.status('Экспорт завершён.')
        except (OSError,ValueError,csv.Error) as e: self.error(e)

    def inspect(self):
        if not can_exchange(self.host.session,self.kind.currentData(),True): return
        self.reset()
        try:
            path=self.target(False)
            if path is None: return
            candidate,description=preview(path,self.kind.currentData(),self.host.store.data)
            self.pending=candidate
            self.apply_button.setEnabled(True)
            self.result.setPlainText('Проверка пройдена: '+path.name+'\n'+description+'\n\nДля записи нажмите «Применить импорт».')
            self.host.status('Предварительный просмотр.')
        except (OSError,ValueError,csv.Error,RecursionError) as e: self.error(e)

    def commit(self):
        if self.pending is None or not can_exchange(self.host.session,self.kind.currentData(),True): return
        try: self.host.store.replace(self.pending)
        except (OSError,ValueError,sqlite3.Error,OverflowError) as e:
            self.error(e);return
        json_mode=self.kind.currentData()=='json'
        self.reset()
        if json_mode: self.host.sale.cart.clear()
        for form in self.host.catalogs.values(): form.refresh()
        self.host.sale.refresh()
        self.host.journal.find()
        self.result.setPlainText('Импорт завершён: '+Path(self.path.text()).name+'\n'+counts(self.host.store.data))
        self.host.status('Рабочая база сохранена.')
