"""Обмен файлами для системы оптово-розничной продажи товаров."""
import csv
import io
import json
import os
import tempfile
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from business import discount_amount

FIELDS = {
    'products': ('id', 'name', 'info', 'wholesale', 'retail'),
    'buyers': ('id', 'name', 'address', 'phone', 'contact'),
    'rules': ('id', 'min_qty', 'min_total', 'percent'),
}
GROUPS = (*FIELDS, 'sales')
PRICES = {'min_total', 'wholesale', 'retail'}
NUMBERS = PRICES | {'min_qty', 'percent'}

def fail(path, message):
    raise ValueError(f'{path}: {message}')

def check_fields(row, names, path):
    if not isinstance(row, dict):
        fail(path, 'ожидается объект')
    for name in names:
        if name not in row:
            fail(path, f'нет поля {name}')

def uint(v, path):
    if type(v) is not int or v < 0:
        fail(path, 'ожидается целое неотрицательное число')
    return v

def string(v, path, empty=False):
    if not isinstance(v, str) or (not empty and not v.strip()):
        fail(path, 'ожидается текстовое значение')

def validate(data):
    check_fields(data, GROUPS, 'JSON')
    keys = {}
    for group in GROUPS:
        rows = data[group]
        if not isinstance(rows, list):
            fail(group, 'ожидается массив')
        keys[group] = set()
        for i, row in enumerate(rows, 1):
            path = f'{group}[{i}]'
            check_fields(row, FIELDS.get(group, ('id',)), path)
            string(row['id'], path+'.id')
            if row['id'] in keys[group]:
                fail(path, f"повторяется код {row['id']}")
            keys[group].add(row['id'])
            for k in FIELDS.get(group, ()):
                if k in NUMBERS:
                    uint(row[k], path+'.'+k)
                else:
                    string(row[k], path+'.'+k, k=='info')
            if group=='rules' and row['percent']>100:
                fail(path,'процент выше 100')
    for row in data['sales']:
        p = row['id']
        check_fields(row, ('date','buyer_id','buyer_name','price_type','items','rate','subtotal','discount','total'),p)
        string(row['buyer_id'],p+'.buyer_id')
        string(row['buyer_name'],p+'.buyer_name')
        if row['buyer_id'] not in keys['buyers']: fail(p,'покупатель отсутствует в справочнике')
        try:
            assert_date = date.fromisoformat(row['date']).isoformat()
        except (TypeError, ValueError):
            fail(p,'неверная дата')
        if assert_date != row['date']: fail(p,'дата должна иметь вид ГГГГ-ММ-ДД')
        if row['price_type'] not in ('retail','wholesale'): fail(p,'неверный вид цены')
        if not isinstance(row['items'],list) or not row['items']: fail(p,'нет строк сделки')
        sub = 0
        for item in row['items']:
            check_fields(item, ('product_id','name','qty','price'),p)
            string(item['product_id'],p+'.product_id')
            if item['product_id'] not in keys['products']: fail(p,'товар отсутствует в справочнике')
            string(item['name'],p+'.name')
            qty = uint(item['qty'],p+'.qty')
            if not qty: fail(p,'нулевое количество')
            sub += qty * uint(item['price'],p+'.price')
        for k in ('rate','subtotal','discount','total'): uint(row[k],p+'.'+k)
        if row['rate']>100: fail(p,'процент выше 100')
        discount = discount_amount(sub, row['rate'])
        if (sub,discount,sub-discount) != (row['subtotal'],row['discount'],row['total']):
            fail(p,'итоговые суммы расходятся с составом сделки')

def write_text(path, content, encoding='utf-8'):
    path = Path(path)
    with tempfile.NamedTemporaryFile('w',encoding=encoding,newline='',dir=path.parent,delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(content)
        except Exception:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def money(n):
    return f'{n//100},{n%100:02d}'

def columns(group):
    return [k+'_rub' if k in PRICES else k for k in FIELDS[group]]

def export_file(path, kind, data):
    validate(data)
    if kind=='json':
        write_text(path,json.dumps(data,indent=2,ensure_ascii=False))
    elif kind=='txt':
        lines=['Журнал продаж','Номер | Дата | Покупатель | До скидки, руб. | Скидка, руб. | К оплате, руб.']
        for r in data['sales']:
            lines.append(' | '.join([r['id'],r['date'],r['buyer_name'],money(r['subtotal']),money(r['discount']),money(r['total'])]))
        lines.append('Итого к оплате, руб.: '+money(sum(r['total'] for r in data['sales'])))
        write_text(path,'\n'.join(lines)+'\n')
    else:
        out=io.StringIO(newline='')
        writer=csv.writer(out,delimiter=';')
        writer.writerow(columns(kind))
        for row in data[kind]:
            writer.writerow([money(row[k]) if k in PRICES else row[k] for k in FIELDS[kind]])
        write_text(path,out.getvalue(),'utf-8-sig')

def csv_num(text,k):
    if k in PRICES:
        try:
            d=Decimal(text.replace(',','.'))
            if not d.is_finite() or not 0<=d<=10**12 or d*100!=int(d*100):
                raise ValueError
            return int(d*100)
        except (ValueError,InvalidOperation):
            raise ValueError(f'{k}: неверная сумма в рублях') from None
    if not text.isascii() or not text.isdigit(): raise ValueError(f'{k}: требуется целое число')
    return int(text)

def preview(path,kind,base):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        if kind=='json':
            candidate=json.load(f)
            validate(candidate)
            return candidate, 'Полная замена базы. '+counts(candidate)
        if kind not in FIELDS: raise ValueError('Этот формат предназначен для экспорта.')
        reader=csv.reader(f,delimiter=';',strict=True)
        header=next(reader,None)
        if not header or sorted(header)!=sorted(columns(kind)):
            raise ValueError('Неверный заголовок CSV. Требуются: '+';'.join(columns(kind)))
        candidate=deepcopy(base)
        records={r['id']:r for r in candidate[kind]}
        seen=set()
        added=updated=0
        for values in reader:
            if not values: continue
            if len(values)!=len(header): fail(f'Строка {reader.line_num}','неверное число полей')
            fields=dict(zip(header,values))
            try:
                row={k:csv_num(fields[col].strip(),k) if k in NUMBERS else fields[col].strip() for k,col in zip(FIELDS[kind],columns(kind))}
            except ValueError as e:
                fail(f'Строка {reader.line_num}',str(e))
            key=row['id']
            if key in seen: fail(f'Строка {reader.line_num}',f'повторяется код {key}')
            seen.add(key)
            if key in records: updated+=1
            else: added+=1
            records[key]=row
        candidate[kind]=list(records.values())
        validate(candidate)
        return candidate,f'Добавление: {added}. Обновление по коду: {updated}.'

def counts(d):
    return f"Товары: {len(d['products'])}; покупатели: {len(d['buyers'])}; правила: {len(d['rules'])}; сделки: {len(d['sales'])}."
