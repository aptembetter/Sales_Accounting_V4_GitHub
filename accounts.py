"""Локальные учебные учётные записи и права рабочих мест."""
import hashlib
import hmac
import secrets

ROLES = {
    'manager': 'Менеджер продаж',
    'merchant': 'Товаровед',
    'accountant': 'Бухгалтер',
    'analyst': 'Аналитик',
    'admin': 'Администратор',
}
PAGES = {
    'manager': ('buyers', 'sale', 'journal'),
    'merchant': ('products', 'rules'),
    'accountant': ('journal', 'exchange'),
    'analyst': ('analytics',),
    'admin': ('exchange',),
}

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 200_000)

def install_demo_accounts(connection):
    connection.execute("""CREATE TABLE accounts (
        login TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL,
        password_hash BLOB NOT NULL
    )""")
    for role in ROLES:
        salt = secrets.token_bytes(16)
        connection.execute('INSERT INTO accounts VALUES (?, ?, ?, ?)',
                           (role, role, salt, password_hash('Demo-' + role, salt)))

def authenticate(connection, login, password):
    row = connection.execute('SELECT role,salt,password_hash FROM accounts WHERE login=?',
                             (login.strip().lower(),)).fetchone()
    if row and row[0] in ROLES and hmac.compare_digest(password_hash(password, row[1]), row[2]):
        return row[0]
    return None

def can_exchange(role, kind, importing=False):
    return role == 'admin' or (role == 'accountant' and kind == 'txt' and not importing)

def can_write(role, key):
    """Проверяет доступ к записи справочника или документа."""
    required_role = "manager" if key in ("buyers", "sales") else "merchant"
    return role == required_role
