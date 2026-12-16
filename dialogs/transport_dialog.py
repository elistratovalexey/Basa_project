# -*- coding: utf-8 -*-
"""ЗАКАЗ ТРАНСПОРТА: заявки, места/габариты, справочники, импорт Excel, заявка в Word."""
import os
import re
import zipfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date

NL = chr(10)
DFMT = "%d-%m-%y"
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def TODAY():
    return date.today().strftime(DFMT)


def num(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


def fmt(v):
    f = num(v)
    return str(int(f)) if f == int(f) else ("%g" % f)


def fmtc(v):
    return fmt(v).replace(".", ",")


def pdate(v):
    if v is None or v == "":
        return ""
    if isinstance(v, datetime):
        return v.strftime(DFMT)
    if isinstance(v, date):
        return v.strftime(DFMT)
    s = str(v).strip()
    if not s:
        return ""
    for f in (DFMT, "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
              "%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y", "%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, f).strftime(DFMT)
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2})[-/ ]([A-Za-z]{3})[-/ ](\d{2,4})$", s)
    if m and m.group(2).lower() in MONTHS:
        y = int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return date(y, MONTHS[m.group(2).lower()], int(m.group(1))).strftime(DFMT)
        except ValueError:
            return s
    return s


def ptime(v):
    s = str(v or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{1,2})[:.](\d{2})", s)
    if m:
        return "%d:%02d" % (int(m.group(1)), int(m.group(2)))
    return s


SCHEMA = [
    ("transport_payers", "name TEXT UNIQUE NOT NULL, inn TEXT DEFAULT '', note TEXT DEFAULT ''"),
    ("transport_send_types", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_deliveries", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_truck_types", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_orgs", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_addresses", "org_id INTEGER NOT NULL, address TEXT NOT NULL, note TEXT DEFAULT ''"),
    ("transport_contacts", "org_id INTEGER NOT NULL, name TEXT NOT NULL, phone TEXT DEFAULT '', position TEXT DEFAULT '', note TEXT DEFAULT ''"),
    ("transport_drivers", "name TEXT UNIQUE NOT NULL, phone TEXT DEFAULT '', passport TEXT DEFAULT '', license TEXT DEFAULT '', car_model TEXT DEFAULT '', car_number TEXT DEFAULT '', note TEXT DEFAULT ''"),
    ("transport_cars", "number TEXT UNIQUE NOT NULL, model TEXT DEFAULT '', note TEXT DEFAULT ''"),
    ("transport_orders", """order_date TEXT DEFAULT '', payer TEXT DEFAULT '', ship_date TEXT DEFAULT '',
        ship_time TEXT DEFAULT '', send_type TEXT DEFAULT '', delivery TEXT DEFAULT '',
        places REAL DEFAULT 0, weight REAL DEFAULT 0, packing TEXT DEFAULT '', truck_type TEXT DEFAULT '',
        from_org TEXT DEFAULT '', from_addr TEXT DEFAULT '', from_contact TEXT DEFAULT '', from_phone TEXT DEFAULT '',
        to_org TEXT DEFAULT '', to_addr TEXT DEFAULT '', to_contact TEXT DEFAULT '', to_phone TEXT DEFAULT '',
        driver TEXT DEFAULT '', driver_phone TEXT DEFAULT '', driver_passport TEXT DEFAULT '', driver_license TEXT DEFAULT '',
        car_model TEXT DEFAULT '', car_number TEXT DEFAULT '', project_name TEXT DEFAULT '',
        note TEXT DEFAULT '', driver_note TEXT DEFAULT '', updated_at TEXT DEFAULT ''"""),
    ("transport_items", """order_id INTEGER NOT NULL, name TEXT DEFAULT '', weight REAL DEFAULT 0,
        length REAL DEFAULT 0, width REAL DEFAULT 0, height REAL DEFAULT 0, note TEXT DEFAULT ''"""),
]

OCOLS = [("id", "Код", 50), ("order_date", "Дата заказа", 86), ("payer", "Плательщик", 170),
         ("ship_date", "Дата отправки", 92), ("ship_time", "Время подачи", 84),
         ("send_type", "Тип отправки", 135), ("delivery", "Доставка", 92),
         ("places", "Кол-во мест ∑", 84), ("weight", "Общий вес кг ∑", 96),
         ("packing", "Упаковка", 80), ("truck_type", "Тип машины", 130),
         ("from_org", "ОТКУДА Организация", 195), ("from_addr", "ОТКУДА Адрес", 240),
         ("from_contact", "ОТКУДА Контакт", 150), ("from_phone", "ОТКУДА Телефон", 132),
         ("to_org", "КУДА Организация", 195), ("to_addr", "КУДА Адрес", 240),
         ("to_contact", "КУДА Контакт", 150), ("to_phone", "КУДА Телефон", 132),
         ("driver", "Водитель", 180), ("driver_phone", "Телефон водителя", 132),
         ("driver_passport", "Паспортные данные водителя", 240), ("driver_license", "ВУ", 165),
         ("car_model", "Модель авто", 115), ("car_number", "Номер авто", 135),
         ("project_name", "ПРОЕКТ", 155), ("note", "Комментарии", 240),
         ("driver_note", "Комментарии для водителя", 260)]

ICOLS = [("id", "Код1", 58), ("order_id", "Код", 55), ("name", "Наименование", 340),
         ("weight", "ВЕС кг", 82), ("length", "ДЛИННА м", 90),
         ("width", "ШИРИНА м", 92), ("height", "ВЫСОТА м", 92), ("note", "Примечание", 210)]

DIR_OF = {"payer": ("transport_payers", "Плательщики"),
          "send_type": ("transport_send_types", "Тип отправки"),
          "delivery": ("transport_deliveries", "Тип доставки"),
          "truck_type": ("transport_truck_types", "Тип машины"),
          "from_org": ("transport_orgs", "Организации"),
          "to_org": ("transport_orgs", "Организации"),
          "driver": ("transport_drivers", "Водители"),
          "car_number": ("transport_cars", "Машины")}
NUMF = {"places", "weight", "length", "width", "height"}
DATEF = {"order_date", "ship_date"}
CALC = {"places", "weight"}


def sync_totals(conn, oid=None):
    """Кол-во мест и общий вес = COUNT/SUM из таблицы мест (если места есть)."""
    if oid is None:
        ids = [r["id"] for r in conn.execute("SELECT id FROM transport_orders").fetchall()]
    else:
        ids = [oid]
    n = 0
    for i in ids:
        r = conn.execute("SELECT COUNT(*) n, IFNULL(SUM(weight),0) w "
                         "FROM transport_items WHERE order_id=?", (i,)).fetchone()
        if r["n"]:
            conn.execute("UPDATE transport_orders SET places=?, weight=? WHERE id=?",
                         (r["n"], r["w"], i))
            n += 1
    conn.commit()
    return n


def ensure(conn):
    for t, cols in SCHEMA:
        conn.execute("CREATE TABLE IF NOT EXISTS %s (id INTEGER PRIMARY KEY AUTOINCREMENT, %s)" % (t, cols))
    conn.commit()
    for t, vals in (("transport_send_types", ["Отдельная машина", "Сборная машина", "Отдельная машина сборная отправка"]),
                    ("transport_deliveries", ["До двери", "До терминала", "Самовывоз"]),
                    ("transport_truck_types", ["Задняя загрузка", "Верхняя загрузка", "Боковая загрузка", "С гидробортом"]),
                    ("transport_payers", ['ООО "ВЕКТОР ГРУПП"'])):
        for v in vals:
            conn.execute("INSERT OR IGNORE INTO %s (name) VALUES (?)" % t, (v,))
    conn.commit()
    n = 0
    for r in conn.execute("SELECT id,order_date,ship_date,ship_time FROM transport_orders").fetchall():
        nd, ns, nt = pdate(r["order_date"]), pdate(r["ship_date"]), ptime(r["ship_time"])
        if (nd, ns, nt) != (r["order_date"], r["ship_date"], r["ship_time"]):
            conn.execute("UPDATE transport_orders SET order_date=?,ship_date=?,ship_time=? WHERE id=?",
                         (nd, ns, nt, r["id"]))
            n += 1
    if n:
        conn.commit()
    sync_totals(conn)
    return n


def rows(conn, table, where="", args=()):
    sql = "SELECT * FROM %s" % table
    if where:
        sql += " WHERE " + where
    return [dict(r) for r in conn.execute(sql + " ORDER BY id", args)]


def names(conn, table):
    return [r["name"] for r in rows(conn, table)]


def add_simple(conn, table, name, extra=None):
    name = (name or "").strip()
    if not name:
        return None
    keys = ["name"] + list((extra or {}).keys())
    vals = [name] + list((extra or {}).values())
    cur = conn.execute("INSERT OR IGNORE INTO %s (%s) VALUES (%s)" % (
        table, ",".join(keys), ",".join("?" for _ in keys)), vals)
    conn.commit()
    if cur.lastrowid:
        return cur.lastrowid
    r = conn.execute("SELECT id FROM %s WHERE name=?" % table, (name,)).fetchone()
    return r["id"] if r else None


# ======================= Word: заявка =======================
WNS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _esc(s):
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(text, bold=False, size=20):
    rpr = '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
    if bold:
        rpr += "<w:b/>"
    rpr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>' % (size, size)
    out = ""
    for i, t in enumerate(str(text).split("\n")):
        if i:
            out += "<w:br/>"
        out += '<w:t xml:space="preserve">%s</w:t>' % _esc(t)
    return "<w:r>%s%s</w:r>" % (rpr, out)


def _para(text="", bold=False, size=20, align=None, before=0, after=40):
    ppr = "<w:pPr>"
    if align:
        ppr += '<w:jc w:val="%s"/>' % align
    ppr += '<w:spacing w:before="%d" w:after="%d"/></w:pPr>' % (before, after)
    return "<w:p>%s%s</w:p>" % (ppr, _run(text, bold, size) if text != "" else "")


def _table(data, widths, borders=False, header=False):
    grid = "".join('<w:gridCol w:w="%d"/>' % w for w in widths)
    b = ""
    if borders:
        b = "<w:tblBorders>" + "".join(
            '<w:%s w:val="single" w:sz="6" w:space="0" w:color="808080"/>' % k
            for k in ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>"
    pr = '<w:tblPr><w:tblW w:w="0" w:type="auto"/>%s<w:tblLayout w:type="fixed"/></w:tblPr>' % b
    trs = ""
    for ri, row in enumerate(data):
        tcs = ""
        for ci, v in enumerate(row):
            w = widths[ci] if ci < len(widths) else widths[-1]
            hd = header and ri == 0
            tcpr = '<w:tcPr><w:tcW w:w="%d" w:type="dxa"/>' % w
            if hd:
                tcpr += '<w:shd w:val="clear" w:color="auto" w:fill="EFEFEF"/>'
            tcpr += '<w:vAlign w:val="center"/></w:tcPr>'
            tcs += "<w:tc>%s%s</w:tc>" % (
                tcpr, _para(v, bold=hd, size=20, align=("center" if hd else None), after=20))
        trs += "<w:tr>%s</w:tr>" % tcs
    return "<w:tbl>%s%s%s</w:tbl>" % (pr, grid, trs)


def build_request_docx(path, o, items):
    """Шапка → ЗАБРАТЬ ГРУЗ → ОТДАТЬ ГРУЗ → РАЗМЕРЫ → комментарии. Без водителя, без разрыва страницы."""
    tw = sum(num(i.get("weight")) for i in items)
    body = [_para("ЗАКАЗ ТРАНСПОРТА", bold=True, size=32, align="center", after=180)]
    head = [("Дата заказа", o.get("order_date")), ("Плательщик", o.get("payer")),
            ("Дата отправки", o.get("ship_date")), ("Время подачи", o.get("ship_time")),
            ("Тип отправки", o.get("send_type")), ("Доставка", o.get("delivery")),
            ("Кол-во мест", fmt(len(items) if items else o.get("places"))),
            ("Общий вес кг", fmtc(tw if items else o.get("weight"))),
            ("Упаковка", o.get("packing")), ("Тип машины", o.get("truck_type"))]
    if o.get("project_name"):
        head.append(("ПРОЕКТ", o.get("project_name")))
    body.append(_table(head, [2600, 6900]))
    for title, side in (("ЗАБРАТЬ ГРУЗ", "from"), ("ОТДАТЬ ГРУЗ", "to")):
        body.append(_para(title, bold=True, size=24, before=180, after=60))
        body.append(_table([("Организация", o.get(side + "_org")),
                            ("Адрес", o.get(side + "_addr")),
                            ("Контакт", o.get(side + "_contact")),
                            ("Телефон", o.get(side + "_phone"))], [2600, 6900]))
    body.append(_para("РАЗМЕРЫ", bold=True, size=24, before=180, after=60))
    data = [["Наименование", "ВЕС кг", "ДЛИННА м", "ШИРИНА м", "ВЫСОТА м"]]
    for it in items:
        data.append([it.get("name"), fmtc(it.get("weight")), fmtc(it.get("length")),
                     fmtc(it.get("width")), fmtc(it.get("height"))])
    if len(data) == 1:
        data.append(["— места не заданы —", "", "", "", ""])
    body.append(_table(data, [4700, 1200, 1200, 1200, 1200], borders=True, header=True))
    body.append(_para("Итого: мест %d · вес %s кг" % (len(items), fmtc(tw)),
                      bold=True, size=20, before=100))
    if o.get("note"):
        body.append(_para("Комментарии", bold=True, size=22, before=160, after=40))
        body.append(_para(o.get("note"), size=20))
    if o.get("driver_note"):
        body.append(_para("Комментарии для водителя", bold=True, size=22, before=160, after=40))
        body.append(_para(o.get("driver_note"), size=20))
    sect = ('<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="850" w:right="850" w:bottom="850" w:left="1134" '
            'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document %s><w:body>%s%s</w:body></w:document>' % (WNS, "".join(body), sect))
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
             '</Relationships>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles %s><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
              '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="40" w:line="240" w:lineRule="auto"/>'
              '</w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
              '<w:name w:val="Normal"/><w:qFormat/></w:style></w:styles>' % WNS)
    footer = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:ftr %s><w:p><w:pPr><w:jc w:val="right"/></w:pPr>'
              '<w:r><w:t xml:space="preserve">Стр. </w:t></w:r>'
              '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
              '<w:r><w:instrText>PAGE</w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
              '<w:r><w:t xml:space="preserve"> из </w:t></w:r>'
              '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
              '<w:r><w:instrText>NUMPAGES</w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
              '</w:p></w:ftr>' % WNS)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", drels)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/footer1.xml", footer)
    return path


# ======================= справочники =======================
class DirDialog(tk.Toplevel):
    def __init__(self, parent, conn, table, title, fields, on_changed=None):
        super().__init__(parent)
        self.conn, self.table, self.fields, self.on_changed = conn, table, fields, on_changed
        self.title(title)
        self.geometry("980x560")
        self.transient(parent)
        self._id = None
        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=self.new).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=26); self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)
        mid = ttk.LabelFrame(self, text=title + " (двойной клик — правка)", padding=6)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(mid, columns=[k for k, _, _ in fields], show="headings", height=12)
        for k, lab, w in fields:
            self.tree.heading(k, text=lab); self.tree.column(k, width=w, anchor="w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(mid, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        mid.grid_rowconfigure(0, weight=1); mid.grid_columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Double-1>", lambda e: self.pick())
        frm = ttk.LabelFrame(self, text="Карточка", padding=10); frm.pack(fill="x", padx=10, pady=4)
        self.ents = {}
        for i, (k, lab, _) in enumerate(fields):
            r, c = divmod(i, 2)
            ttk.Label(frm, text=lab + ":").grid(row=r, column=c * 2, sticky="w", pady=3, padx=(0, 4))
            e = ttk.Entry(frm, width=40); e.grid(row=r, column=c * 2 + 1, sticky="ew", padx=(0, 12))
            self.ents[k] = e
        frm.grid_columnconfigure(1, weight=1); frm.grid_columnconfigure(3, weight=1)
        bot = ttk.Frame(self, padding=(10, 4, 10, 10)); bot.pack(fill="x")
        ttk.Button(bot, text="Сохранить", command=self.save).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Очистить", command=self.new).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.close).pack(side=tk.RIGHT, padx=4)
        self.bind("<Escape>", lambda e: self.close())
        self.reload(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    def reload(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        q = (self.e_find.get() or "").lower()
        n = 0
        for r in rows(self.conn, self.table):
            if q and q not in " ".join(str(r.get(k) or "") for k, _, _ in self.fields).lower():
                continue
            self.tree.insert("", tk.END, iid=str(r["id"]), values=[r.get(k) or "" for k, _, _ in self.fields])
            n += 1
        self.lbl.config(text="записей: %d" % n, foreground="#0a58ca")

    def pick(self, e=None):
        s = self.tree.selection()
        if not s: return
        self._id = int(s[0])
        for (k, _, _), v in zip(self.fields, self.tree.item(s[0])["values"]):
            self.ents[k].delete(0, tk.END); self.ents[k].insert(0, str(v))

    def new(self):
        self._id = None
        for k in self.ents: self.ents[k].delete(0, tk.END)
        self.ents[self.fields[0][0]].focus_set()

    def save(self):
        vals = {k: self.ents[k].get().strip() for k, _, _ in self.fields}
        if not vals[self.fields[0][0]]:
            messagebox.showwarning("Внимание", "Заполните первое поле", parent=self); return
        try:
            if self._id is None:
                keys = list(vals)
                self.conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
                    self.table, ",".join(keys), ",".join("?" for _ in keys)), list(vals.values()))
            else:
                self.conn.execute("UPDATE %s SET %s WHERE id=?" % (
                    self.table, ",".join(k + "=?" for k in vals)), list(vals.values()) + [self._id])
            self.conn.commit()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e), parent=self); return
        self.reload(); self.lbl.config(text="сохранено", foreground="#198754")

    def delete(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите запись", parent=self); return
        if messagebox.askyesno("Удалить", "Удалить запись?", parent=self):
            self.conn.execute("DELETE FROM %s WHERE id=?" % self.table, (int(s[0]),))
            self.conn.commit(); self.new(); self.reload()

    def close(self):
        if self.on_changed:
            try: self.on_changed()
            except Exception: pass
        self.destroy()


class OrgsDialog(tk.Toplevel):
    def __init__(self, parent, conn, on_changed=None):
        super().__init__(parent)
        self.conn, self.on_changed = conn, on_changed
        self.title("Организации · адреса · контакты")
        self.geometry("1180x680"); self.transient(parent)
        self._org = None
        pan = ttk.Frame(self, padding=10); pan.pack(fill="both", expand=True)
        left = ttk.LabelFrame(pan, text="Организации", padding=6)
        left.pack(side=tk.LEFT, fill="y")
        self.orgs = ttk.Treeview(left, columns=("name",), show="headings", height=20)
        self.orgs.heading("name", text="Наименование"); self.orgs.column("name", width=290)
        self.orgs.pack(fill="both", expand=True)
        self.orgs.bind("<<TreeviewSelect>>", self.pick_org)
        lf = ttk.Frame(left); lf.pack(fill="x", pady=6)
        self.e_org = ttk.Entry(lf, width=34); self.e_org.pack(fill="x")
        bf = ttk.Frame(left); bf.pack(fill="x", pady=4)
        ttk.Button(bf, text="Добавить", command=self.add_org).pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="Удалить", command=self.del_org).pack(side=tk.LEFT, padx=2)
        right = ttk.Notebook(pan); right.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0))
        self.a_tree = self._sub(right, "Адреса", [("address", "Адрес", 620), ("note", "Примечание", 200)],
                                self.save_addr, self.del_addr)
        self.c_tree = self._sub(right, "Контакты", [("name", "ФИО", 220), ("phone", "Телефон", 150),
                                                   ("position", "Должность", 160), ("note", "Примечание", 180)],
                                self.save_contact, self.del_contact)
        ttk.Button(self, text="Закрыть", command=self.close).pack(pady=(0, 8))
        self.bind("<Escape>", lambda e: self.close())
        self.reload_orgs(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    def _sub(self, nb, title, fields, save, delete):
        f = ttk.Frame(nb, padding=6); nb.add(f, text="  " + title + "  ")
        tv = ttk.Treeview(f, columns=[k for k, _, _ in fields], show="headings", height=14)
        for k, lab, w in fields:
            tv.heading(k, text=lab); tv.column(k, width=w, anchor="w")
        tv.pack(fill="both", expand=True)
        ef = ttk.Frame(f); ef.pack(fill="x", pady=6)
        ents = {}
        for i, (k, lab, _) in enumerate(fields):
            ttk.Label(ef, text=lab + ":").grid(row=i, column=0, sticky="w", pady=2)
            e = ttk.Entry(ef, width=70); e.grid(row=i, column=1, sticky="ew", padx=6)
            ents[k] = e
        ef.grid_columnconfigure(1, weight=1)
        bb = ttk.Frame(f); bb.pack(fill="x")
        ttk.Button(bb, text="Добавить / сохранить", command=lambda: save(ents, tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Удалить", command=lambda: delete(tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Очистить", command=lambda: [e.delete(0, tk.END) for e in ents.values()]).pack(side=tk.LEFT, padx=3)
        tv._ents = ents; tv._fields = fields; tv._sel = None
        tv.bind("<<TreeviewSelect>>", lambda e, t=tv: self._fill(t))
        return tv

    def _fill(self, tv):
        s = tv.selection()
        if not s: return
        tv._sel = int(s[0])
        for (k, _, _), v in zip(tv._fields, tv.item(s[0])["values"]):
            tv._ents[k].delete(0, tk.END); tv._ents[k].insert(0, str(v))

    def reload_orgs(self):
        for i in self.orgs.get_children(): self.orgs.delete(i)
        for r in rows(self.conn, "transport_orgs"):
            self.orgs.insert("", tk.END, iid=str(r["id"]), values=(r["name"],))
        self.reload_subs()

    def pick_org(self, e=None):
        s = self.orgs.selection()
        self._org = int(s[0]) if s else None
        if s:
            self.e_org.delete(0, tk.END); self.e_org.insert(0, self.orgs.item(s[0])["values"][0])
        self.reload_subs()

    def reload_subs(self):
        for tv, table in ((self.a_tree, "transport_addresses"), (self.c_tree, "transport_contacts")):
            for i in tv.get_children(): tv.delete(i)
            tv._sel = None
            if self._org is None: continue
            for r in rows(self.conn, table, "org_id=?", (self._org,)):
                tv.insert("", tk.END, iid=str(r["id"]), values=[r.get(k) or "" for k, _, _ in tv._fields])

    def add_org(self):
        n = self.e_org.get().strip()
        if not n: return
        self.conn.execute("INSERT OR IGNORE INTO transport_orgs (name) VALUES (?)", (n,))
        self.conn.commit(); self.reload_orgs()

    def del_org(self):
        if self._org is None: return
        if messagebox.askyesno("Удалить", "Удалить организацию с адресами и контактами?", parent=self):
            for t in ("transport_orgs", "transport_addresses", "transport_contacts"):
                col = "id" if t == "transport_orgs" else "org_id"
                self.conn.execute("DELETE FROM %s WHERE %s=?" % (t, col), (self._org,))
            self.conn.commit(); self._org = None; self.reload_orgs()

    def _save_sub(self, tv, table, ents):
        if self._org is None:
            messagebox.showwarning("Внимание", "Выберите организацию", parent=self); return
        vals = {k: ents[k].get().strip() for k, _, _ in tv._fields}
        if not vals[tv._fields[0][0]]: return
        if tv._sel:
            self.conn.execute("UPDATE %s SET %s WHERE id=?" % (
                table, ",".join(k + "=?" for k in vals)), list(vals.values()) + [tv._sel])
        else:
            keys = ["org_id"] + list(vals)
            self.conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
                table, ",".join(keys), ",".join("?" for _ in keys)), [self._org] + list(vals.values()))
        self.conn.commit(); self.reload_subs()

    def save_addr(self, ents, tv): self._save_sub(tv, "transport_addresses", ents)
    def save_contact(self, ents, tv): self._save_sub(tv, "transport_contacts", ents)

    def _del_sub(self, tv, table):
        s = tv.selection()
        if s and messagebox.askyesno("Удалить", "Удалить запись?", parent=self):
            self.conn.execute("DELETE FROM %s WHERE id=?" % table, (int(s[0]),))
            self.conn.commit(); self.reload_subs()

    def del_addr(self, tv): self._del_sub(tv, "transport_addresses")
    def del_contact(self, tv): self._del_sub(tv, "transport_contacts")

    def close(self):
        if self.on_changed:
            try: self.on_changed()
            except Exception: pass
        self.destroy()


def quick_add(parent, conn, table, prefill=""):
    win = tk.Toplevel(parent); win.title("Новая запись"); win.geometry("460x230")
    win.transient(parent)
    f = ttk.Frame(win, padding=12); f.pack(fill="both", expand=True)
    ttk.Label(f, text="Наименование / ФИО / номер:").pack(anchor="w")
    e1 = ttk.Entry(f, width=48); e1.pack(fill="x", pady=4); e1.insert(0, prefill or "")
    ttk.Label(f, text="Телефон / модель / примечание:").pack(anchor="w")
    e2 = ttk.Entry(f, width=48); e2.pack(fill="x", pady=4)
    res = {"v": None}

    def ok():
        v = e1.get().strip()
        if not v: return
        extra = {}
        if table == "transport_drivers":
            extra = {"phone": e2.get().strip()}
        elif table == "transport_cars":
            extra = {"model": e2.get().strip()}
        elif table == "transport_payers":
            extra = {"note": e2.get().strip()}
        add_simple(conn, table, v, extra)
        res["v"] = v; win.destroy()

    b = ttk.Frame(win, padding=(12, 0, 12, 12)); b.pack(fill="x")
    ttk.Button(b, text="Сохранить", command=ok).pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
    win.bind("<Return>", lambda e: ok()); win.bind("<Escape>", lambda e: win.destroy())
    e1.focus_set(); win.grab_set(); parent.wait_window(win)
    return res["v"]


# ======================= импорт Excel =======================
def find_file(name):
    home = os.path.expanduser("~")
    dirs = [r"F:\Basa_project", os.getcwd(),
            os.path.join(home, "Downloads"), os.path.join(home, "Загрузки"),
            os.path.join(home, "Desktop"), os.path.join(home, "Рабочий стол"),
            os.path.join(home, "Documents"), os.path.join(home, "Документы"),
            os.path.join(home, "OneDrive", "Desktop"),
            os.path.join(home, "OneDrive", "Рабочий стол"),
            os.environ.get("TEMP", "")]
    for d in dirs:
        if d and os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    for d in dirs[2:10]:
        if not d or not os.path.isdir(d):
            continue
        base = d.rstrip(os.sep).count(os.sep)
        for root, subs, files in os.walk(d):
            if name in files:
                return os.path.join(root, name)
            if root.count(os.sep) - base >= 2:
                subs[:] = []
    return None


def remember(conn, r):
    d = (r.get("driver") or "").strip()
    if d:
        ex = conn.execute("SELECT id FROM transport_drivers WHERE name=?", (d,)).fetchone()
        vals = (r.get("driver_phone", ""), r.get("driver_passport", ""),
                r.get("driver_license", ""), r.get("car_model", ""), r.get("car_number", ""))
        if ex:
            conn.execute("UPDATE transport_drivers SET phone=?,passport=?,license=?,car_model=?,car_number=? WHERE id=?",
                         vals + (ex["id"],))
        else:
            conn.execute("INSERT INTO transport_drivers (name,phone,passport,license,car_model,car_number) VALUES (?,?,?,?,?,?)",
                         (d,) + vals)
    cn = (r.get("car_number") or "").strip()
    if cn:
        ex = conn.execute("SELECT id FROM transport_cars WHERE number=?", (cn,)).fetchone()
        if ex:
            conn.execute("UPDATE transport_cars SET model=? WHERE id=?", (r.get("car_model", ""), ex["id"]))
        else:
            conn.execute("INSERT INTO transport_cars (number,model) VALUES (?,?)", (cn, r.get("car_model", "")))
    conn.commit()


def import_excel(conn, orders_path, sizes_path, log=print):
    import openpyxl
    ensure(conn)
    n_o = n_i = 0
    if orders_path and os.path.isfile(orders_path):
        wb = openpyxl.load_workbook(orders_path, data_only=True)
        ws = wb[wb.sheetnames[0]]
        head = None
        for row in ws.values:
            cells = [("" if c is None else str(c).strip()) for c in row]
            if cells and cells[0].lower() == "код":
                head = cells; continue
            if not cells or not cells[0] or head is None:
                continue
            try:
                code = int(num(cells[0]))
            except Exception:
                continue
            g = lambda i: cells[i] if i < len(cells) else ""
            rec = {"order_date": pdate(g(1)), "payer": g(2), "ship_date": pdate(g(3)),
                   "ship_time": ptime(g(4)), "send_type": g(5), "delivery": g(6),
                   "places": num(g(7)), "weight": num(g(8)), "packing": g(9), "truck_type": g(10),
                   "from_org": g(11), "from_addr": g(12), "from_contact": g(13), "from_phone": g(14),
                   "to_org": g(15), "to_addr": g(16), "to_contact": g(17), "to_phone": g(18),
                   "driver": g(19), "driver_phone": g(20), "driver_passport": g(21),
                   "driver_license": g(22), "car_model": g(23), "car_number": g(24),
                   "project_name": g(25), "note": g(26), "driver_note": g(27),
                   "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            ex = conn.execute("SELECT id FROM transport_orders WHERE id=?", (code,)).fetchone()
            if ex:
                conn.execute("UPDATE transport_orders SET %s WHERE id=?" % ",".join(
                    k + "=?" for k in rec), list(rec.values()) + [code])
            else:
                keys = ["id"] + list(rec)
                conn.execute("INSERT INTO transport_orders (%s) VALUES (%s)" % (
                    ",".join(keys), ",".join("?" for _ in keys)), [code] + list(rec.values()))
            n_o += 1
            for t, v in (("transport_payers", rec["payer"]), ("transport_send_types", rec["send_type"]),
                         ("transport_deliveries", rec["delivery"]), ("transport_truck_types", rec["truck_type"])):
                if v: add_simple(conn, t, v)
            for side in ("from", "to"):
                org, addr = rec[side + "_org"], rec[side + "_addr"]
                if org:
                    oid = add_simple(conn, "transport_orgs", org)
                    if oid and addr and not conn.execute(
                            "SELECT id FROM transport_addresses WHERE org_id=? AND address=?", (oid, addr)).fetchone():
                        conn.execute("INSERT INTO transport_addresses (org_id,address) VALUES (?,?)", (oid, addr))
                    ct, ph = rec[side + "_contact"], rec[side + "_phone"]
                    if oid and ct and not conn.execute(
                            "SELECT id FROM transport_contacts WHERE org_id=? AND name=?", (oid, ct)).fetchone():
                        conn.execute("INSERT INTO transport_contacts (org_id,name,phone) VALUES (?,?,?)", (oid, ct, ph))
            remember(conn, rec)
        conn.commit()
        log("заявок импортировано: %d" % n_o)
    if sizes_path and os.path.isfile(sizes_path):
        wb = openpyxl.load_workbook(sizes_path, data_only=True)
        ws = wb[wb.sheetnames[0]]
        for row in ws.values:
            c = [("" if x is None else str(x).strip()) for x in row]
            if len(c) < 7 or not c[0] or c[0].lower() == "код":
                continue
            try:
                oid = int(num(c[0])); iid = int(num(c[6]))
            except Exception:
                continue
            rec = {"order_id": oid, "name": c[1], "weight": num(c[2]),
                   "length": num(c[3]), "width": num(c[4]), "height": num(c[5])}
            ex = conn.execute("SELECT id FROM transport_items WHERE id=?", (iid,)).fetchone()
            if ex:
                conn.execute("UPDATE transport_items SET %s WHERE id=?" % ",".join(
                    k + "=?" for k in rec), list(rec.values()) + [iid])
            else:
                keys = ["id"] + list(rec)
                conn.execute("INSERT INTO transport_items (%s) VALUES (%s)" % (
                    ",".join(keys), ",".join("?" for _ in keys)), [iid] + list(rec.values()))
            n_i += 1
        conn.commit()
        log("мест импортировано: %d" % n_i)
    sync_totals(conn)
    return n_o, n_i


# ======================= главное окно =======================
class TransportDialog(tk.Toplevel):
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.project, self.app = db, db.conn, project or "", app
        self.title("ЗАКАЗ ТРАНСПОРТА")
        self.geometry("1680x880"); self.transient(parent)
        ensure(self.conn)
        self._ed = None
        self._oid = None
        st = ttk.Style(self)
        st.configure("Tr.Treeview", rowheight=26)
        st.configure("Tr.Treeview.Heading", padding=(6, 8, 6, 8), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить заказ", self.add_order), ("Редактировать", self.edit_order),
                     ("Заявка", self.make_request),
                     ("Дублировать", self.dup_order), ("Удалить заказ", self.del_order),
                     ("Плательщики", lambda: self.dir("transport_payers", "Плательщики",
                        [("name", "Наименование", 320), ("inn", "ИНН", 140), ("note", "Примечание", 260)])),
                     ("Тип отправки", lambda: self.simple("transport_send_types", "Тип отправки")),
                     ("Тип доставки", lambda: self.simple("transport_deliveries", "Тип доставки")),
                     ("Тип машины", lambda: self.simple("transport_truck_types", "Тип машины")),
                     ("Организации", self.orgs),
                     ("Водители", lambda: self.dir("transport_drivers", "Водители",
                        [("name", "ФИО", 220), ("phone", "Телефон", 130), ("passport", "Паспорт", 260),
                         ("license", "ВУ", 160), ("car_model", "Модель", 120), ("car_number", "Номер", 130)])),
                     ("Машины", lambda: self.dir("transport_cars", "Машины",
                        [("number", "Номер", 200), ("model", "Модель", 200), ("note", "Примечание", 260)])),
                     ("Импорт Excel", self.do_import), ("Экспорт", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=2)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=8)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Заявки на транспорт · двойной клик — правка · даты дд-мм-гг · ∑ Кол-во мест и Общий вес считаются из таблицы мест", padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in OCOLS], show="headings", height=13, style="Tr.Treeview")
        for k, t, w in OCOLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="e" if k in NUMF else "w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("nop", background="#fff8e1")
        self.tree.bind("<Double-1>", lambda e: self.cell(self.tree, OCOLS, "transport_orders", e))
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit_order())

        bot = ttk.LabelFrame(self, text="Места и габариты выбранного заказа (Код) — источник для ∑ Кол-во мест и Общий вес", padding=6)
        bot.pack(fill="both", expand=True, padx=10, pady=4)
        bb = ttk.Frame(bot); bb.pack(fill="x")
        ttk.Button(bb, text="Добавить место", command=self.add_item).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Удалить место", command=self.del_item).pack(side=tk.LEFT, padx=3)
        self.sum = ttk.Label(bb, text="", foreground="#0a58ca"); self.sum.pack(side=tk.RIGHT)
        self.itree = ttk.Treeview(bot, columns=[c[0] for c in ICOLS], show="headings", height=9, style="Tr.Treeview")
        for k, t, w in ICOLS:
            self.itree.heading(k, text=t)
            self.itree.column(k, width=w, anchor="e" if k in NUMF else "w")
        vs2 = ttk.Scrollbar(bot, orient=tk.VERTICAL, command=self.itree.yview)
        self.itree.configure(yscroll=vs2.set)
        self.itree.pack(side=tk.LEFT, fill="both", expand=True); vs2.pack(side=tk.RIGHT, fill="y")
        self.itree.bind("<Double-1>", lambda e: self.cell(self.itree, ICOLS, "transport_items", e))

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333"); self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    # ---------- справочники ----------
    def simple(self, table, title):
        self.dir(table, title, [("name", "Наименование", 420), ("note", "Примечание", 320)])

    def dir(self, table, title, fields):
        DirDialog(self, self.conn, table, title, fields, on_changed=self.reload)

    def orgs(self):
        OrgsDialog(self, self.conn, on_changed=self.reload)

    def org_id(self, name):
        r = self.conn.execute("SELECT id FROM transport_orgs WHERE name=?", (name,)).fetchone()
        return r["id"] if r else None

    def addrs(self, org):
        oid = self.org_id(org)
        return [r["address"] for r in rows(self.conn, "transport_addresses", "org_id=?", (oid,))] if oid else []

    def contacts(self, org):
        oid = self.org_id(org)
        return rows(self.conn, "transport_contacts", "org_id=?", (oid,)) if oid else []

    def phone_of(self, org, contact):
        for c in self.contacts(org):
            if c["name"] == contact:
                return c["phone"]
        return ""

    # ---------- данные ----------
    def orders(self):
        if self.v_proj.get() and self.project:
            return rows(self.conn, "transport_orders", "project_name=?", (self.project,))
        return rows(self.conn, "transport_orders")

    def items_of(self, oid):
        return rows(self.conn, "transport_items", "order_id=?", (oid,))

    def n_items(self, oid):
        return self.conn.execute("SELECT COUNT(*) n FROM transport_items WHERE order_id=?",
                                 (oid,)).fetchone()["n"]

    def reload(self):
        self.kill()
        sync_totals(self.conn)
        for i in self.tree.get_children(): self.tree.delete(i)
        data = self.orders()
        for r in data:
            vals = []
            for k, _, _ in OCOLS:
                v = r.get(k, "")
                if k in NUMF:
                    vals.append(fmt(v))
                elif k in DATEF:
                    vals.append(pdate(v))
                elif k == "ship_time":
                    vals.append(ptime(v))
                else:
                    vals.append(v or "")
            self.tree.insert("", tk.END, iid=str(r["id"]), values=vals,
                             tags=() if r.get("project_name") else ("nop",))
        self.lbl.config(text="заявок: %d · мест: %d" % (
            len(data), self.conn.execute("SELECT COUNT(*) c FROM transport_items").fetchone()["c"]))
        if self._oid and self.tree.exists(str(self._oid)):
            self.tree.selection_set(str(self._oid))
        self.reload_items()

    def reload_items(self):
        for i in self.itree.get_children(): self.itree.delete(i)
        if self._oid is None:
            self.sum.config(text="выберите заявку"); self.detail.config(text=""); return
        rs = self.items_of(self._oid)
        tw = tl = mxw = mxh = 0.0
        for r in rs:
            self.itree.insert("", tk.END, iid=str(r["id"]), values=[
                r["id"], r["order_id"], r["name"], fmt(r["weight"]), fmt(r["length"]),
                fmt(r["width"]), fmt(r["height"]), r.get("note") or ""])
            tw += num(r["weight"]); tl += num(r["length"])
            mxw = max(mxw, num(r["width"])); mxh = max(mxh, num(r["height"]))
        self.sum.config(text="мест: %d · вес: %s кг · сумма длин: %s м · макс Ш×В: %s×%s м" % (
            len(rs), fmt(tw), fmt(tl), fmt(mxw), fmt(mxh)))
        o = self.get(self._oid)
        if o:
            self.detail.config(text="Код %s · %s → %s · отправка %s %s · %s · мест %s · вес %s кг" % (
                o["id"], o["from_org"] or "—", o["to_org"] or "—",
                pdate(o["ship_date"]) or "—", ptime(o["ship_time"]),
                o["project_name"] or "без проекта", fmt(o["places"]), fmt(o["weight"])))

    def pick(self, e=None):
        s = self.tree.selection()
        self._oid = int(s[0]) if s else None
        self.reload_items()

    def get(self, rid):
        r = self.conn.execute("SELECT * FROM transport_orders WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def upd(self, table, rid, field, value):
        self.conn.execute("UPDATE %s SET %s=? WHERE id=?" % (table, field), (value, rid))
        self.conn.commit()
        if table == "transport_orders":
            o = self.get(rid)
            if o: remember(self.conn, o)
            self.reload()
            if self.tree.exists(str(rid)): self.tree.selection_set(str(rid))
        else:
            sync_totals(self.conn, self._oid)
            self.reload()
            if self._oid and self.tree.exists(str(self._oid)):
                self.tree.selection_set(str(self._oid))

    # ---------- Word ----------
    def make_request(self):
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку в таблице", parent=self); return
        sync_totals(self.conn, self._oid)
        o = self.get(self._oid)
        items = self.items_of(self._oid)
        d = filedialog.askdirectory(parent=self, title="Папка для сохранения заявки")
        if not d:
            return
        tag = pdate(o.get("ship_date")) or pdate(o.get("order_date")) or TODAY()
        name = "Заявка_транспорт_%s_%s.docx" % (o["id"], tag)
        name = re.sub(r'[<>:"/\\|?*]', "-", name)
        path = os.path.join(d, name)
        try:
            build_request_docx(path, o, items)
        except Exception as e:
            messagebox.showerror("Заявка", "Не удалось создать файл:" + NL + str(e), parent=self); return
        self.reload()
        if messagebox.askyesno("Заявка сохранена",
                               path + NL + NL + "Мест: %d · вес %s кг" % (len(items), fmt(o["weight"])) +
                               NL + NL + "Открыть файл?", parent=self):
            try:
                os.startfile(path)
            except Exception:
                messagebox.showinfo("Заявка", "Файл сохранён:" + NL + path, parent=self)

    # ---------- инлайн-правка ----------
    def kill(self):
        if self._ed is not None:
            try: self._ed.destroy()
            except Exception: pass
            self._ed = None

    def cell(self, tree, cols, table, e):
        if tree.identify_region(e.x, e.y) != "cell": return
        row = tree.identify_row(e.y); col = tree.identify_column(e.x)
        if not row or not col: return
        key = cols[int(col[1:]) - 1][0]
        if key in ("id", "order_id"): return
        rid = int(row)
        if table == "transport_orders" and key in CALC and self.n_items(rid):
            messagebox.showinfo("Расчётное поле",
                                "«%s» считается из таблицы мест заявки №%s." % (
                                    dict((k, t) for k, t, _ in OCOLS).get(key, key), rid) + NL +
                                "Меняйте количество и вес в нижней таблице.", parent=self)
            return
        box = tree.bbox(row, col)
        if not box: return
        x, y, w, h = box
        self.kill()
        if table == "transport_orders":
            rec = self.get(rid)
        else:
            r = self.conn.execute("SELECT * FROM transport_items WHERE id=?", (rid,)).fetchone()
            rec = dict(r) if r else None
        if rec is None: return
        side = "from" if key.startswith("from_") else ("to" if key.startswith("to_") else None)

        if key in DIR_OF or key.endswith("_addr") or key.endswith("_contact"):
            if key in DIR_OF:
                td = DIR_OF[key][0]
                vals = ([x["number"] for x in rows(self.conn, "transport_cars")]
                        if td == "transport_cars" else names(self.conn, td))
            elif key.endswith("_addr"):
                vals = self.addrs(rec[side + "_org"])
            else:
                vals = [c["name"] for c in self.contacts(rec[side + "_org"])]
            fr = ttk.Frame(tree); fr.place(x=x, y=y, width=w, height=h)
            cb = ttk.Combobox(fr, values=vals, state="readonly")
            cb.set(rec.get(key) or ""); cb.pack(side=tk.LEFT, fill="both", expand=True)

            def plus():
                if key in DIR_OF:
                    v = quick_add(self, self.conn, DIR_OF[key][0], cb.get())
                    if v:
                        self.kill(); self.upd(table, rid, key, v)
                    return
                oid = self.org_id(rec[side + "_org"])
                if oid is None:
                    messagebox.showinfo("Внимание", "Сначала выберите организацию", parent=self); return
                win = tk.Toplevel(self); win.title("Новая запись"); win.geometry("640x200")
                win.transient(self)
                ttk.Label(win, text="Адрес:" if key.endswith("_addr") else "ФИО:").pack(padx=10, anchor="w")
                e1 = ttk.Entry(win, width=88); e1.pack(padx=10)
                e2 = None
                if key.endswith("_contact"):
                    ttk.Label(win, text="Телефон:").pack(padx=10, anchor="w")
                    e2 = ttk.Entry(win, width=88); e2.pack(padx=10)

                def ok():
                    v = e1.get().strip()
                    if not v: return
                    if key.endswith("_addr"):
                        self.conn.execute("INSERT INTO transport_addresses (org_id,address) VALUES (?,?)", (oid, v))
                        self.conn.commit(); win.destroy(); self.kill()
                        self.upd(table, rid, key, v)
                    else:
                        ph = e2.get().strip() if e2 else ""
                        self.conn.execute("INSERT INTO transport_contacts (org_id,name,phone) VALUES (?,?,?)",
                                          (oid, v, ph))
                        self.conn.commit(); win.destroy(); self.kill()
                        self.upd(table, rid, key, v)
                        self.upd(table, rid, side + "_phone", ph)
                ttk.Button(win, text="Сохранить", command=ok).pack(pady=8)
                win.grab_set()

            def sel(ev=None):
                v = cb.get(); self.kill()
                self.upd(table, rid, key, v)
                if key in ("from_org", "to_org"):
                    a = self.addrs(v); c = self.contacts(v)
                    self.upd(table, rid, side + "_addr", a[0] if a else "")
                    self.upd(table, rid, side + "_contact", c[0]["name"] if c else "")
                    self.upd(table, rid, side + "_phone", c[0]["phone"] if c else "")
                elif key.endswith("_contact"):
                    self.upd(table, rid, side + "_phone", self.phone_of(rec[side + "_org"], v))
                elif key == "driver":
                    d = self.conn.execute("SELECT * FROM transport_drivers WHERE name=?", (v,)).fetchone()
                    if d:
                        for f, s in (("driver_phone", "phone"), ("driver_passport", "passport"),
                                     ("driver_license", "license"), ("car_model", "car_model"),
                                     ("car_number", "car_number")):
                            self.upd(table, rid, f, d[s] or "")

            ttk.Button(fr, text="+", width=2, command=plus).pack(side=tk.RIGHT)
            cb.focus_set(); cb.bind("<<ComboboxSelected>>", sel)
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return

        ent = ttk.Entry(tree)
        if key in NUMF:
            cur = fmt(rec.get(key))
        elif key in DATEF:
            cur = pdate(rec.get(key))
        elif key == "ship_time":
            cur = ptime(rec.get(key))
        else:
            cur = str(rec.get(key) or "")
        ent.insert(0, cur)
        ent.select_range(0, tk.END); ent.place(x=x, y=y, width=w, height=h); ent.focus_set()

        def commit(ev=None):
            v = ent.get().strip()
            if key in NUMF:
                val = num(v)
            elif key in DATEF:
                val = pdate(v)
            elif key == "ship_time":
                val = ptime(v)
            else:
                val = v
            self.kill(); self.upd(table, rid, key, val)

        ent.bind("<Return>", commit); ent.bind("<Tab>", commit)
        ent.bind("<Escape>", lambda ev: self.kill()); ent.bind("<FocusOut>", commit)
        self._ed = ent

    # ---------- операции ----------
    def add_order(self):
        n = self.conn.execute("SELECT IFNULL(MAX(id),0)+1 n FROM transport_orders").fetchone()["n"]
        self.conn.execute("""INSERT INTO transport_orders (id,order_date,payer,ship_time,send_type,
                             delivery,packing,project_name,updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                          (n, TODAY(), 'ООО "ВЕКТОР ГРУПП"', "9:00", "Отдельная машина",
                           "До двери", "Нет", self.project, datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        self.conn.commit(); self._oid = n; self.reload(); self.edit_order()

    def dup_order(self):
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        r = self.get(self._oid)
        n = self.conn.execute("SELECT IFNULL(MAX(id),0)+1 n FROM transport_orders").fetchone()["n"]
        keys = [k for k in r if k != "id"]
        self.conn.execute("INSERT INTO transport_orders (id,%s) VALUES (?,%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [n] + [r[k] for k in keys])
        for it in self.items_of(self._oid):
            self.conn.execute("INSERT INTO transport_items (order_id,name,weight,length,width,height,note) VALUES (?,?,?,?,?,?,?)",
                              (n, it["name"], it["weight"], it["length"], it["width"], it["height"], it["note"]))
        self.conn.commit(); self._oid = n; self.reload()

    def del_order(self):
        if self._oid is None: return
        if messagebox.askyesno("Удалить", "Удалить заявку №%s и все её места?" % self._oid, parent=self):
            self.conn.execute("DELETE FROM transport_orders WHERE id=?", (self._oid,))
            self.conn.execute("DELETE FROM transport_items WHERE order_id=?", (self._oid,))
            self.conn.commit(); self._oid = None; self.reload()

    def add_item(self):
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        self.conn.execute("INSERT INTO transport_items (order_id,name) VALUES (?,?)", (self._oid, "Место"))
        self.conn.commit()
        sync_totals(self.conn, self._oid)
        self.reload()
        if self.tree.exists(str(self._oid)): self.tree.selection_set(str(self._oid))

    def del_item(self):
        s = self.itree.selection()
        if s and messagebox.askyesno("Удалить", "Удалить место?", parent=self):
            self.conn.execute("DELETE FROM transport_items WHERE id=?", (int(s[0]),))
            self.conn.commit()
            sync_totals(self.conn, self._oid)
            self.reload()
            if self._oid and self.tree.exists(str(self._oid)): self.tree.selection_set(str(self._oid))

    # ---------- карточка ----------
    def edit_order(self):
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        sync_totals(self.conn, self._oid)
        r = self.get(self._oid)
        has = self.n_items(self._oid) > 0
        win = tk.Toplevel(self); win.title("Заявка №%s — все поля" % r["id"])
        win.geometry("920x780"); win.transient(self)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=10, pady=8)
        ents = {}

        def block(title, keys):
            f = ttk.Frame(nb, padding=12); nb.add(f, text="  " + title + "  ")
            for i, k in enumerate(keys):
                lab = next((t for kk, t, _ in OCOLS if kk == k), k)
                ttk.Label(f, text=lab + ":").grid(row=i, column=0, sticky="w", pady=3)
                if k in CALC and has:
                    ttk.Label(f, text=fmt(r.get(k)) + "   (из таблицы мест)",
                              foreground="#0a58ca").grid(row=i, column=1, columnspan=3, sticky="w", pady=2)
                    continue
                if k in DIR_OF or k.endswith("_addr") or k.endswith("_contact"):
                    if k in DIR_OF:
                        td = DIR_OF[k][0]
                        vals = ([x["number"] for x in rows(self.conn, "transport_cars")]
                                if td == "transport_cars" else names(self.conn, td))
                    elif k.endswith("_addr"):
                        vals = self.addrs(r["from_org" if k.startswith("from") else "to_org"])
                    else:
                        vals = [c["name"] for c in self.contacts(r["from_org" if k.startswith("from") else "to_org"])]
                    fr = ttk.Frame(f); fr.grid(row=i, column=1, columnspan=3, sticky="ew")
                    cb = ttk.Combobox(fr, values=vals, width=62); cb.set(r.get(k) or "")
                    cb.pack(side=tk.LEFT, fill="x", expand=True)
                    ttk.Button(fr, text="+", width=2,
                               command=lambda kk=k, c=cb: self._plus_into(win, kk, c, r)).pack(side=tk.RIGHT)
                    ents[k] = cb
                elif k in ("note", "driver_note", "driver_passport"):
                    t = tk.Text(f, height=3, width=70); t.insert("1.0", r.get(k) or "")
                    t.grid(row=i, column=1, columnspan=3, sticky="ew", pady=2); ents[k] = t
                else:
                    e = ttk.Entry(f, width=40)
                    if k in NUMF:
                        v = fmt(r.get(k))
                    elif k in DATEF:
                        v = pdate(r.get(k))
                    elif k == "ship_time":
                        v = ptime(r.get(k))
                    else:
                        v = str(r.get(k) or "")
                    e.insert(0, v)
                    e.grid(row=i, column=1, columnspan=3, sticky="ew", pady=2); ents[k] = e
            f.grid_columnconfigure(1, weight=1)

        block("Основное", ["order_date", "payer", "ship_date", "ship_time", "send_type", "delivery",
                           "places", "weight", "packing", "truck_type", "project_name"])
        block("ОТКУДА", ["from_org", "from_addr", "from_contact", "from_phone"])
        block("КУДА", ["to_org", "to_addr", "to_contact", "to_phone"])
        block("Водитель и авто", ["driver", "driver_phone", "driver_passport", "driver_license",
                                 "car_model", "car_number"])
        block("Примечания", ["note", "driver_note"])

        def save():
            vals = {}
            for k, w in ents.items():
                v = w.get("1.0", tk.END).strip() if isinstance(w, tk.Text) else w.get().strip()
                if k in NUMF:
                    vals[k] = num(v)
                elif k in DATEF:
                    vals[k] = pdate(v)
                elif k == "ship_time":
                    vals[k] = ptime(v)
                else:
                    vals[k] = v
            vals["updated_at"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            self.conn.execute("UPDATE transport_orders SET %s WHERE id=?" % ",".join(
                k + "=?" for k in vals), list(vals.values()) + [self._oid])
            self.conn.commit()
            remember(self.conn, self.get(self._oid))
            sync_totals(self.conn, self._oid)
            win.destroy(); self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Заявка в Word", command=lambda: (save(), self.make_request())).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy()); win.grab_set()

    def _plus_into(self, win, key, cb, rec):
        if key in DIR_OF:
            v = quick_add(win, self.conn, DIR_OF[key][0], cb.get())
            if v:
                td = DIR_OF[key][0]
                cb["values"] = ([x["number"] for x in rows(self.conn, "transport_cars")]
                                if td == "transport_cars" else names(self.conn, td))
                cb.set(v)
            return
        side = "from" if key.startswith("from") else "to"
        oid = self.org_id(rec[side + "_org"])
        if oid is None:
            messagebox.showinfo("Внимание", "Сначала выберите организацию", parent=win); return
        w2 = tk.Toplevel(win); w2.title("Новая запись"); w2.geometry("600x200"); w2.transient(win)
        ttk.Label(w2, text="Адрес:" if key.endswith("_addr") else "ФИО:").pack(padx=10, anchor="w")
        e1 = ttk.Entry(w2, width=76); e1.pack(padx=10)
        e2 = None
        if key.endswith("_contact"):
            ttk.Label(w2, text="Телефон:").pack(padx=10, anchor="w")
            e2 = ttk.Entry(w2, width=76); e2.pack(padx=10)

        def ok2():
            v = e1.get().strip()
            if not v: return
            if key.endswith("_addr"):
                self.conn.execute("INSERT INTO transport_addresses (org_id,address) VALUES (?,?)", (oid, v))
                cb["values"] = self.addrs(rec[side + "_org"])
            else:
                ph = e2.get().strip() if e2 else ""
                self.conn.execute("INSERT INTO transport_contacts (org_id,name,phone) VALUES (?,?,?)", (oid, v, ph))
                cb["values"] = [c["name"] for c in self.contacts(rec[side + "_org"])]
            self.conn.commit(); cb.set(v); w2.destroy()
        ttk.Button(w2, text="Сохранить", command=ok2).pack(pady=8); w2.grab_set()

    # ---------- импорт/экспорт ----------
    def do_import(self):
        o = find_file("ЗАКАЗ ТРАНСПОРТА.xlsx")
        s = find_file("ЗАКАЗ ТРАНСПОРТА размеры.xlsx")
        if not o:
            o = filedialog.askopenfilename(parent=self, title="Файл ЗАКАЗ ТРАНСПОРТА.xlsx",
                                           filetypes=[("Excel", "*.xlsx")])
        if not s:
            s = filedialog.askopenfilename(parent=self, title="Файл ЗАКАЗ ТРАНСПОРТА размеры.xlsx",
                                           filetypes=[("Excel", "*.xlsx")])
        try:
            a, b = import_excel(self.conn, o, s, log=lambda m: None)
        except Exception as e:
            messagebox.showerror("Импорт", str(e), parent=self); return
        self.reload()
        messagebox.showinfo("Импорт", "Заявок: %d\nМест: %d" % (a, b), parent=self)

    def export(self):
        try:
            import openpyxl
            from openpyxl.styles import Font
        except ImportError:
            messagebox.showerror("Экспорт", "Нужен openpyxl", parent=self); return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                         initialfile="ЗАКАЗ_ТРАНСПОРТА.xlsx")
        if not p: return
        sync_totals(self.conn)
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "ЗАКАЗ ТРАНСПОРТА"
        ws.append([t.replace(" ∑", "") for _, t, _ in OCOLS])
        for c in ws[1]: c.font = Font(bold=True)
        for r in self.orders():
            row = []
            for k, _, _ in OCOLS:
                v = r.get(k)
                row.append(pdate(v) if k in DATEF else (ptime(v) if k == "ship_time" else v))
            ws.append(row)
        ws2 = wb.create_sheet("размеры")
        ws2.append([t for _, t, _ in ICOLS])
        for c in ws2[1]: c.font = Font(bold=True)
        for r in rows(self.conn, "transport_items"):
            ws2.append([r.get(k) for k, _, _ in ICOLS])
        ws.freeze_panes = "C2"
        try:
            wb.save(p); messagebox.showinfo("Экспорт", "Сохранено:\n" + p, parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
