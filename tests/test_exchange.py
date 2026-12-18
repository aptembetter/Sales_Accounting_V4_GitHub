import json
from data_io import export_file,preview
from support import IsolatedDB

class ExchangeCases(IsolatedDB):
    def test_json(self):
        """E01. Полный цикл JSON сохраняет справочники и сделки."""
        f = self.folder/"all.json"
        export_file(f,"json",self.seed)
        d,_ = preview(f,"json",{})
        self.store.replace(d)
        self.assertEqual(self.open_store().data,self.seed)

    def test_merge(self):
        """E02. Добавление, обновление и повторный импорт CSV по коду."""
        f=self.folder/"items.csv"
        f.write_text("id;name;info;wholesale_rub;retail_rub\nT01;Бумага А4;;320,00;350\nT03;Карандаш;;18.50;25",encoding="utf-8")
        for _ in range(2):
            d,_=preview(f,"products",self.store.data)
            self.store.replace(d)
        self.assertEqual([r["wholesale"] for r in self.open_store().data["products"]],[32000,20000,1850])
        self.assertEqual(d["sales"],self.seed["sales"])

    def test_csv_quotes(self):
        """E03. Кавычки и точка с запятой в названии проходят цикл CSV."""
        self.seed["buyers"][0]["name"]='ООО "А;Б"'
        f=self.folder/"buyers.csv"
        export_file(f,"buyers",self.seed)
        d,_=preview(f,"buyers",self.seed)
        self.assertEqual(d["buyers"],self.seed["buyers"])

    def test_bad_price(self):
        """E04. Некорректная вторая запись CSV отклоняет весь импорт."""
        f=self.folder/"bad.csv"
        f.write_text("id;name;info;wholesale_rub;retail_rub\nT01;Бумага;;320;350\nT03;Карандаш;;-1;25",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Строка 3"): preview(f,"products",self.store.data)
        self.assertEqual(self.store.data,self.seed)

    def test_invalid_total(self):
        """E05. Расхождение в одну копейку отклоняется до замены базы."""
        d=self.open_store().data
        d["sales"][0]["total"]+=1
        f=self.folder/"bad.json"
        f.write_text(json.dumps(d),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"итоговые суммы"): preview(f,"json",self.store.data)
        self.assertEqual(self.open_store().data,self.seed)

    def test_txt(self):
        """E06. TXT содержит итог по трём документам."""
        f=self.folder/"sales.txt"
        export_file(f,"txt",self.seed)
        text=f.read_text(encoding="utf-8")
        self.assertEqual(text.count(" | 2026-10-"),3)
        self.assertIn("Итого к оплате, руб.: 6590,00",text)
