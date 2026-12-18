"""Расчёт документа в целых копейках, независимо от графической формы."""
def discount_amount(subtotal, rate):
    """Округляет скидку до копейки по правилу half-up."""
    return (subtotal * rate + 50) // 100

def calculate(data, cart, price_type):
    """Проверяет корзину и возвращает строки и итоговые суммы."""
    if price_type not in ('wholesale','retail'):
        raise ValueError('Неизвестный вид цены.')
    products = {p['id']: p for p in data['products']}
    items = []
    for code, qty in cart.items():
        if code not in products or type(qty) is not int or qty < 1:
            raise ValueError('Проверьте товар и количество.')
        p = products[code]
        items.append(dict(product_id=code, name=p['name'], qty=qty, price=p[price_type]))
    qty = sum(i['qty'] for i in items)
    subtotal = sum(i['qty'] * i['price'] for i in items)
    rate = max((r['percent'] for r in data['rules']
                if qty >= r['min_qty'] and subtotal >= r['min_total']), default=0)
    discount = discount_amount(subtotal, rate)
    return dict(items=items, rate=rate, subtotal=subtotal, discount=discount, total=subtotal-discount)

def next_id(rows, prefix):
    """Формирует следующий код с заданным префиксом."""
    nums = [int(r["id"][len(prefix):]) for r in rows
            if r["id"].startswith(prefix) and r["id"][len(prefix):].isdigit()]
    return f"{prefix}{max(nums, default=0) + 1:02d}"

def build_sale(data, cart, price_type, buyer_id, buyer_name, day):
    """Создаёт снимок проведённого документа из расчёта и реквизитов."""
    row = calculate(data, cart, price_type)
    row.update(id=next_id(data["sales"], "S"), buyer_id=buyer_id,
               buyer_name=buyer_name, date=day, price_type=price_type)
    return row
