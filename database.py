import sqlite3
from pathlib import Path
from copy import deepcopy
from data_io import FIELDS, validate

HEADER = ('id','buyer_id','buyer_name','date','price_type','rate','subtotal','discount','total')
LINE = ('product_id','name','qty','price')
SCHEMA = """
CREATE TABLE products(id TEXT PRIMARY KEY, name TEXT NOT NULL, info TEXT NOT NULL, wholesale INTEGER NOT NULL CHECK(wholesale>=0), retail INTEGER NOT NULL CHECK(retail>=0));
CREATE TABLE buyers(id TEXT PRIMARY KEY, name TEXT NOT NULL,address TEXT NOT NULL,phone TEXT NOT NULL,contact TEXT NOT NULL);
CREATE TABLE rules(id TEXT PRIMARY KEY,min_qty INTEGER NOT NULL CHECK(min_qty>=0),min_total INTEGER NOT NULL CHECK(min_total>=0),percent INTEGER NOT NULL CHECK(percent BETWEEN 0 AND 100));
CREATE TABLE sales(id TEXT PRIMARY KEY,buyer_id TEXT NOT NULL REFERENCES buyers(id),buyer_name TEXT NOT NULL,date TEXT NOT NULL,price_type TEXT NOT NULL CHECK(price_type IN ('retail','wholesale')),rate INTEGER NOT NULL CHECK(rate BETWEEN 0 AND 100),subtotal INTEGER NOT NULL CHECK(subtotal>=0),discount INTEGER NOT NULL CHECK(discount>=0),total INTEGER NOT NULL CHECK(total=subtotal-discount));
CREATE TABLE sale_items(sale_id TEXT NOT NULL REFERENCES sales(id) ON DELETE CASCADE,pos INTEGER NOT NULL,product_id TEXT NOT NULL REFERENCES products(id),name TEXT NOT NULL,qty INTEGER NOT NULL CHECK(qty>0),price INTEGER NOT NULL CHECK(price>=0),PRIMARY KEY(sale_id,pos));
CREATE INDEX by_date ON sales(date);
CREATE INDEX by_product ON sale_items(product_id,sale_id);
"""
def insert(con, table, fields, row):
    cols=','.join(fields)
    con.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' for _ in fields)})",[row[k] for k in fields])

def put_sale(con,s):
    insert(con,'sales',HEADER,s)
    for pos,item in enumerate(s['items'],1):
        insert(con,'sale_items',('sale_id','pos',*LINE),dict(item,sale_id=s['id'],pos=pos))

def load(con):
    data={k:[dict(row) for row in con.execute(f'SELECT * FROM {k} ORDER BY rowid')] for k in (*FIELDS,'sales')}
    sales={s['id']:s for s in data['sales']}
    for s in sales.values(): s['items']=[]
    for r in con.execute('SELECT * FROM sale_items ORDER BY sale_id,pos'):
        sales[r['sale_id']]['items'].append({k:r[k] for k in LINE})
    return data

class Store:
    def __init__(self,path):
        self.path=Path(path)
        if not self.path.is_file():
            raise ValueError('Создайте базу командой python create_db.py.')
        self.con=sqlite3.connect(self.path,isolation_level=None)
        self.con.row_factory=sqlite3.Row
        self.con.execute('PRAGMA foreign_keys=ON')
        self.con.create_function('fold',1,lambda s:str(s).casefold())
        self.con.execute('BEGIN')
        try:
            self.version=self.con.execute('PRAGMA data_version').fetchone()[0]
            self.data=load(self.con)
            validate(self.data)
        finally:
            self.con.commit()

    def transaction(self, action, data):
        validate(data)
        try:
            self.con.execute('BEGIN IMMEDIATE')
            if self.con.execute('PRAGMA data_version').fetchone()[0]!=self.version:
                raise ValueError('Другая копия программы изменила базу. Откройте её заново.')
            action()
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        self.data=data

    def put(self,key,row):
        updated=deepcopy(self.data)
        existing=next((r for r in updated[key] if r['id']==row['id']),None)
        if existing is not None:
            if key=='sales': raise ValueError('Такой документ уже проведён.')
            existing.update(row)
        else:
            updated[key].append(row)
        def save():
            if key=='sales': put_sale(self.con,row)
            elif existing is None: insert(self.con,key,FIELDS[key],row)
            else:
                cols=[k for k in FIELDS[key] if k!='id']
                self.con.execute(f"UPDATE {key} SET "+','.join(k+'=?' for k in cols)+' WHERE id=?',[row[k] for k in cols]+[row['id']])
        self.transaction(save,updated)

    def replace(self,data):
        def save():
            for k in ('sale_items','sales','rules','buyers','products'):self.con.execute('DELETE FROM '+k)
            for k,fields in FIELDS.items():
                for r in data[k]:insert(self.con,k,fields,r)
            for r in data['sales']:put_sale(self.con,r)
        self.transaction(save,data)
