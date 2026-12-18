"""python create_db.py [--db путь] [--source JSON | --empty]"""
import argparse,json,sqlite3,tempfile,os
from pathlib import Path
from accounts import install_demo_accounts
from database import SCHEMA,Store
from data_io import GROUPS
ROOT=Path(__file__).resolve().parent
def create(path,data):
    path=Path(path)
    if path.exists():raise FileExistsError(f'Файл уже существует: {path}.')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:name=Path(tmp.name)
    try:
        con=sqlite3.connect(name)
        try:
            con.executescript(SCHEMA)
            install_demo_accounts(con)
            con.commit()
        finally: con.close()
        store=Store(name)
        try: store.replace(data)
        finally: store.con.close()
        os.link(name,path)
    finally:name.unlink(missing_ok=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description='Создание базы продаж SQLite')
    p.add_argument('--db',type=Path,default=ROOT/'trade.sqlite3')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--source',type=Path,default=ROOT/'trade.json')
    g.add_argument('--empty',action='store_true')
    a=p.parse_args()
    try:
        data={k:[] for k in GROUPS} if a.empty else json.loads(a.source.read_text(encoding='utf-8-sig'))
        create(a.db,data)
        print(f'База создана: {a.db}; сделок: {len(data["sales"])}.')
    except (OSError,ValueError,sqlite3.Error,OverflowError) as e:p.exit(1,str(e)+'\n')
