"""Конструктор условий и локальное ранжирование текстов методом TF–IDF."""
from collections import Counter
from datetime import date
from math import log,sqrt
import re
from data_io import csv_num

FIELDS={
 'Номер':('s.id','text'), 'Дата':('s.date','date'), 'Покупатель':('s.buyer_name','text'),
 'Код покупателя':('s.buyer_id','text'),'Вид цены':('s.price_type','kind'),
 'Товар':('i.name','text'),'Код товара':('i.product_id','text'),'Количество в строке':('i.qty','int'),
 'Цена за единицу, ₽':('i.price','money'),'До скидки, ₽':('s.subtotal','money'),
 'Скидка, %':('s.rate','int'),'Скидка, ₽':('s.discount','money'),'К оплате, ₽':('s.total','money'),
 'Всего единиц':('(SELECT SUM(qty) FROM sale_items j WHERE j.sale_id=s.id)','int')}
def operators(field):
    kind=FIELDS[field][1]
    if kind=='text':return ['содержит','=']
    if kind=='kind':return ['=']
    return ['=','>=','<=','>','<']

def predicate(field,op,raw):
    if field not in FIELDS or op not in operators(field):raise ValueError('Некорректное условие.')
    col,kind=FIELDS[field];v=raw.strip()
    if not v:raise ValueError('Введите значение условия.')
    if kind=='text':
        if op=='содержит':return f'instr(fold({col}),?)>0',v.casefold()
        return f'fold({col})=?',v.casefold()
    if kind=='kind':
        choices={'опт':'wholesale','розница':'retail','wholesale':'wholesale','retail':'retail'}
        if v.casefold() not in choices:raise ValueError('Введите «опт» или «розница».')
        v=choices[v.casefold()]
    elif kind=='date':
        try:v=date.fromisoformat(v).isoformat()
        except ValueError:raise ValueError('Введите дату в формате ГГГГ-ММ-ДД.') from None
    elif kind=='money':v=csv_num(v.replace(' ',''),'min_total')
    else:v=csv_num(v,'min_qty')
    return f'{col} {op} ?',v

def tokens(t):return Counter(re.findall(r'[\w]+',t.casefold().replace('ё','е')))
def rank(rows,query):
    docs=[tokens(' '.join(str(r[k]) for k in ('id','buyer_name','date','names'))+' '+('опт оптовая' if r['price_type']=='wholesale' else 'розница розничная')) for r in rows]
    df=Counter(term for doc in docs for term in doc)
    def vec(doc):return {t:n*(1+log((1+len(docs))/(1+df[t]))) for t,n in doc.items() if t in df}
    def norm(v):return sqrt(sum(n*n for n in v.values()))
    q=vec(tokens(query));scored=[]
    for row,doc in zip(rows,docs):
        v=vec(doc);denom=norm(q)*norm(v)
        score=sum(n*v.get(t,0) for t,n in q.items())/denom if denom else 0
        if score:scored.append((score,row))
    return [r for _,r in sorted(scored,key=lambda x:-x[0])]

def search(con,filters,mode='И',query=''):
    if mode not in ('И','ИЛИ'):raise ValueError('Неизвестная связка.')
    parts=[predicate(*f) for f in filters]
    where=(' AND ' if mode=='И' else ' OR ').join(p[0] for p in parts) or '1'
    sql="""SELECT s.*, (SELECT group_concat(name,' ') FROM sale_items j WHERE j.sale_id=s.id) AS names
           FROM sales s WHERE EXISTS (SELECT 1 FROM sale_items i WHERE i.sale_id=s.id AND ("""+where+')) ORDER BY s.date DESC,s.id'
    rows=list(con.execute(sql,[p[1] for p in parts]))
    return rank(rows,query) if query.strip() else rows
