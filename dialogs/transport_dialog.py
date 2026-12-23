# -*- coding: utf-8 -*-
"""ЗАКАЗ ТРАНСПОРТА: заявки, места, справочники, ИНН организаций с подсказками, заявка в Word."""
import json
import os
import re
import threading
import urllib.request
import zipfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date
def project_names(db):
    """Все проекты для выпадающего списка."""
    fn = getattr(db, "get_projects", None)
    if callable(fn):
        try:
            out = []
            for r in fn():
                if isinstance(r, str):
                    v = r
                else:
                    try:
                        d = dict(r)
                        v = d.get("name") or d.get("project") or ""
                    except Exception:
                        v = r[0] if len(r) else ""
                if v:
                    out.append(str(v))
            if out:
                return sorted(set(out))
        except Exception:
            pass
    try:
        return [r[0] for r in db.conn.execute("SELECT name FROM projects ORDER BY name") if r[0]]
    except Exception:
        return []

NL = chr(10)
DFMT = "%d-%m-%y"
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
DADATA_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/party"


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


def inn_ok(inn):
    """Контрольные суммы ИНН (10 цифр — ЮЛ, 12 — ИП/ФЛ)."""
    s = re.sub(r"\D", "", str(inn or ""))
    if len(s) == 10:
        w = (2, 4, 10, 3, 5, 9, 4, 6, 8)
        return sum(w[i] * int(s[i]) for i in range(9)) % 11 % 10 == int(s[9])
    if len(s) == 12:
        w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        n1 = sum(w1[i] * int(s[i]) for i in range(10)) % 11 % 10
        n2 = sum(w2[i] * int(s[i]) for i in range(11)) % 11 % 10
        return n1 == int(s[10]) and n2 == int(s[11])
    return False


def dkey(v):
    """Ключ сортировки: настоящая дата из дд-мм-гг (пустые — в конец)."""
    s = pdate(v)
    try:
        return datetime.strptime(s, DFMT).date()
    except Exception:
        return date.min


SCHEMA = [
    ("transport_settings", "dadata_token TEXT DEFAULT ''"),
    ("transport_payers", "name TEXT UNIQUE NOT NULL, inn TEXT DEFAULT '', note TEXT DEFAULT ''"),
    ("transport_send_types", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_deliveries", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_truck_types", "name TEXT UNIQUE NOT NULL, note TEXT DEFAULT ''"),
    ("transport_orgs", "name TEXT UNIQUE NOT NULL, inn TEXT DEFAULT '', kpp TEXT DEFAULT '', ogrn TEXT DEFAULT '', legal_address TEXT DEFAULT '', note TEXT DEFAULT ''"),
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

OCOLS = [("id", "Код", 50), ("order_date", "Дата заказа", 86), ("payer", "Плательщик", 175),
         ("ship_date", "Дата отправки", 92), ("ship_time", "Время подачи", 84),
         ("send_type", "Тип отправки", 140), ("delivery", "Доставка", 92),
         ("places", "Кол-во мест ∑", 84), ("weight", "Общий вес кг ∑", 96),
         ("packing", "Упаковка", 80), ("truck_type", "Тип машины", 132),
         ("from_org", "ОТКУДА Организация", 200), ("from_addr", "ОТКУДА Адрес", 245),
         ("from_contact", "ОТКУДА Контакт", 152), ("from_phone", "ОТКУДА Телефон", 134),
         ("to_org", "КУДА Организация", 200), ("to_addr", "КУДА Адрес", 245),
         ("to_contact", "КУДА Контакт", 152), ("to_phone", "КУДА Телефон", 134),
         ("driver", "Водитель", 182), ("driver_phone", "Телефон водителя", 134),
         ("driver_passport", "Паспортные данные водителя", 245), ("driver_license", "ВУ", 168),
         ("driver_citizenship", "Гражданство", 130),
         ("driver_birthplace", "Место рождения", 220),
         ("car_model", "Модель авто", 118), ("car_number", "Номер авто", 138),
         ("project_name", "ПРОЕКТ", 158), ("note", "Комментарии", 245),
         ("driver_note", "Комментарии для водителя", 265)]

ICOLS = [("id", "Код1", 58), ("order_id", "Код", 55), ("name", "Наименование", 400),
         ("weight", "ВЕС кг", 86), ("length", "ДЛИННА м", 94),
         ("width", "ШИРИНА м", 96), ("height", "ВЫСОТА м", 96), ("note", "Примечание", 230)]

OVIS = [k for k, _, _ in OCOLS if k != "id"]
IVIS = [k for k, _, _ in ICOLS if k not in ("id", "order_id")]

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
    oh = {r[1] for r in conn.execute("PRAGMA table_info(transport_orgs)")}
    for c in ("inn", "kpp", "ogrn", "legal_address", "note"):
        if c not in oh:
            conn.execute("ALTER TABLE transport_orgs ADD COLUMN %s TEXT DEFAULT ''" % c)
    ih = {r[1] for r in conn.execute("PRAGMA table_info(transport_items)")}
    if "pos" not in ih:
        conn.execute("ALTER TABLE transport_items ADD COLUMN pos INTEGER DEFAULT 0")
        conn.commit()
    sh = {r[1] for r in conn.execute("PRAGMA table_info(transport_settings)")}
    if "dadata_token" not in sh:
        conn.execute("ALTER TABLE transport_settings ADD COLUMN dadata_token TEXT DEFAULT ''")
    conn.execute("INSERT OR IGNORE INTO transport_settings (id) VALUES (1)")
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
    for _t, _cols in (("transport_orders", ("driver_citizenship", "driver_birthplace")),
                      ("transport_drivers", ("citizenship", "birthplace"))):
        try:
            _have = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % _t)}
            for _c in _cols:
                if _c not in _have:
                    conn.execute("ALTER TABLE %s ADD COLUMN %s TEXT DEFAULT ''" % (_t, _c))
        except Exception:
            pass
    try:
        conn.commit()
    except Exception:
        pass
    return n


def rows(conn, table, where="", args=()):
    sql = "SELECT * FROM %s" % table
    if where:
        sql += " WHERE " + where
    return [dict(r) for r in conn.execute(sql + " ORDER BY id", args)]


def sorted_rows(conn, table, key, where="", args=()):
    return sorted(rows(conn, table, where, args), key=lambda r: str(r.get(key) or "").lower())


def names(conn, table):
    key = _key_field(conn, table)
    return [r[key] for r in sorted_rows(conn, table, key) if r.get(key)]


def _key_field(conn, table):
    """Ключевое поле справочника: name, number или title."""
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
    except Exception:
        return "name"
    for k in ("name", "number", "title"):
        if k in cols:
            return k
    return "name"


def add_simple(conn, table, name, extra=None):
    """Добавляет запись в любой справочник, учитывая его схему."""
    name = (name or "").strip()
    if not name:
        return None
    key = _key_field(conn, table)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
    except Exception:
        cols = set()
    extra = {k: v for k, v in (extra or {}).items() if k in cols and k != key}
    keys = [key] + list(extra.keys())
    vals = [name] + list(extra.values())
    cur = conn.execute("INSERT OR IGNORE INTO %s (%s) VALUES (%s)" % (
        table, ",".join(keys), ",".join("?" for _ in keys)), vals)
    conn.commit()
    if cur.lastrowid:
        return cur.lastrowid
    r = conn.execute("SELECT id FROM %s WHERE %s=?" % (table, key), (name,)).fetchone()
    return r["id"] if r else None


def get_token(conn):
    r = conn.execute("SELECT dadata_token FROM transport_settings WHERE id=1").fetchone()
    return (r["dadata_token"] or "") if r else ""


def set_token(conn, tok):
    conn.execute("INSERT OR IGNORE INTO transport_settings (id) VALUES (1)")
    conn.execute("UPDATE transport_settings SET dadata_token=? WHERE id=1", (tok.strip(),))
    conn.commit()


def org_field(conn, name, field):
    r = conn.execute("SELECT %s v FROM transport_orgs WHERE name=?" % field, (name,)).fetchone()
    return (r["v"] or "") if r else ""


def suggest_party(query, token, count=12):
    """DaData: подсказки по названию или ИНН. Возвращает список словарей."""
    body = json.dumps({"query": query, "count": count}).encode("utf-8")
    req = urllib.request.Request(DADATA_URL, data=body, headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "Authorization": "Token " + token})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out = []
    for s in data.get("suggestions") or []:
        d = s.get("data") or {}
        addr = ((d.get("address") or {}).get("unrestricted_value")
                or (d.get("address") or {}).get("value") or "")
        nm = ((d.get("name") or {}).get("short_with_opf") or s.get("value") or "")
        out.append({"name": nm, "inn": d.get("inn") or "", "kpp": d.get("kpp") or "",
                    "ogrn": d.get("ogrn") or "", "address": addr,
                    "status": ((d.get("state") or {}).get("status") or "")})
    return out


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


def build_request_docx(path, o, items, conn=None):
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
        org = o.get(side + "_org") or ""
        inn = o.get(side + "_inn") or (org_field(conn, org, "inn") if conn else "")
        body.append(_para(title, bold=True, size=24, before=180, after=60))
        body.append(_table([("Организация", org),
                            ("ИНН", inn or "—"),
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
        self.geometry("1000x580")
        self.transient(parent)
        self._id = None
        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=self.new).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=26); self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)
        mid = ttk.LabelFrame(self, text=title + " · по возрастанию · двойной клик — правка", padding=6)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(mid, columns=[k for k, _, _ in fields], show="headings", height=12)
        for k, lab, w in fields:
            self.tree.heading(k, text=lab + (" ▲" if k == fields[0][0] else ""))
            self.tree.column(k, width=w, anchor="w")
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
        for r in sorted_rows(self.conn, self.table, self.fields[0][0]):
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
    """Организации по возрастанию + адреса, контакты, реквизиты с подсказками ИНН."""
    def __init__(self, parent, conn, on_changed=None):
        super().__init__(parent)
        self.conn, self.on_changed = conn, on_changed
        self.title("Организации · адреса · контакты · ИНН")
        self.geometry("1340x760"); self.transient(parent)
        ensure(conn)
        self._org = None
        self._busy = False
        self._sug = []

        pan = ttk.Frame(self, padding=10); pan.pack(fill="both", expand=True)
        left = ttk.LabelFrame(pan, text="Организации · по возрастанию", padding=6)
        left.pack(side=tk.LEFT, fill="y")
        f0 = ttk.Frame(left); f0.pack(fill="x", pady=(0, 4))
        ttk.Label(f0, text="Поиск:").pack(side=tk.LEFT)
        self.e_find = ttk.Entry(f0, width=30); self.e_find.pack(side=tk.LEFT, padx=4)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload_orgs())
        self.orgs = ttk.Treeview(left, columns=("name", "inn"), show="headings", height=21)
        self.orgs.heading("name", text="Наименование ▲"); self.orgs.column("name", width=270)
        self.orgs.heading("inn", text="ИНН"); self.orgs.column("inn", width=112, anchor="w")
        self.orgs.pack(fill="both", expand=True)
        self.orgs.bind("<<TreeviewSelect>>", self.pick_org)
        lf = ttk.Frame(left); lf.pack(fill="x", pady=6)
        self.e_org = ttk.Entry(lf, width=42); self.e_org.pack(fill="x")
        bf = ttk.Frame(left); bf.pack(fill="x", pady=4)
        ttk.Button(bf, text="Добавить", command=self.add_org).pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="Переименовать", command=self.rename_org).pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="Удалить", command=self.del_org).pack(side=tk.LEFT, padx=2)
        self.o_lbl = ttk.Label(left, text="", foreground="#0a58ca"); self.o_lbl.pack(anchor="w")

        nb = ttk.Notebook(pan); nb.pack(side=tk.LEFT, fill="both", expand=True, padx=(10, 0))
        self.a_tree = self._sub(nb, "Адреса", [("address", "Адрес", 640), ("note", "Примечание", 210)],
                                self.save_addr, self.del_addr)
        self.c_tree = self._sub(nb, "Контакты", [("name", "ФИО", 230), ("phone", "Телефон", 155),
                                                 ("position", "Должность", 165), ("note", "Примечание", 185)],
                                self.save_contact, self.del_contact)
        self._req_tab(nb)
        ttk.Button(self, text="Закрыть", command=self.close).pack(pady=(0, 8))
        self.bind("<Escape>", lambda e: self.close())
        self.reload_orgs(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    def _sub(self, nb, title, fields, save, delete):
        f = ttk.Frame(nb, padding=6); nb.add(f, text="  " + title + "  ")
        tv = ttk.Treeview(f, columns=[k for k, _, _ in fields], show="headings", height=15)
        for k, lab, w in fields:
            tv.heading(k, text=lab + (" ▲" if k == fields[0][0] else ""))
            tv.column(k, width=w, anchor="w")
        tv.pack(fill="both", expand=True)
        ef = ttk.Frame(f); ef.pack(fill="x", pady=6)
        ents = {}
        for i, (k, lab, _) in enumerate(fields):
            ttk.Label(ef, text=lab + ":").grid(row=i, column=0, sticky="w", pady=2)
            e = ttk.Entry(ef, width=78); e.grid(row=i, column=1, sticky="ew", padx=6)
            ents[k] = e
        ef.grid_columnconfigure(1, weight=1)
        bb = ttk.Frame(f); bb.pack(fill="x")
        ttk.Button(bb, text="Добавить / сохранить", command=lambda: save(ents, tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Удалить", command=lambda: delete(tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Очистить", command=lambda: [e.delete(0, tk.END) for e in ents.values()]).pack(side=tk.LEFT, padx=3)
        tv._ents = ents; tv._fields = fields; tv._sel = None
        tv.bind("<<TreeviewSelect>>", lambda e, t=tv: self._fill(t))
        return tv

    def _req_tab(self, nb):
        f = ttk.Frame(nb, padding=10); nb.add(f, text="  Реквизиты · ИНН  ")
        top = ttk.LabelFrame(f, text="Реквизиты выбранной организации", padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="ИНН:").grid(row=0, column=0, sticky="w", pady=3)
        self.e_inn = ttk.Entry(top, width=20); self.e_inn.grid(row=0, column=1, sticky="w")
        self.e_inn.bind("<KeyRelease>", lambda e: self.check_inn())
        ttk.Button(top, text="Проверить", command=self.check_inn).grid(row=0, column=2, padx=6)
        self.inn_lbl = ttk.Label(top, text="", foreground="#666666")
        self.inn_lbl.grid(row=0, column=3, sticky="w")
        ttk.Label(top, text="КПП:").grid(row=1, column=0, sticky="w", pady=3)
        self.e_kpp = ttk.Entry(top, width=20); self.e_kpp.grid(row=1, column=1, sticky="w")
        ttk.Label(top, text="ОГРН:").grid(row=1, column=2, sticky="e", padx=(10, 4))
        self.e_ogrn = ttk.Entry(top, width=22); self.e_ogrn.grid(row=1, column=3, sticky="w")
        ttk.Label(top, text="Юр. адрес:").grid(row=2, column=0, sticky="w", pady=3)
        self.e_legal = ttk.Entry(top, width=88); self.e_legal.grid(row=2, column=1, columnspan=3, sticky="ew")
        top.grid_columnconfigure(3, weight=1)
        bf = ttk.Frame(f); bf.pack(fill="x", pady=6)
        ttk.Button(bf, text="Сохранить реквизиты", command=self.save_req).pack(side=tk.LEFT, padx=3)
        self.v_addr = tk.BooleanVar(value=True)
        ttk.Checkbutton(bf, text="добавлять юр. адрес в список адресов", variable=self.v_addr).pack(side=tk.LEFT, padx=8)

        net = ttk.LabelFrame(f, text="Подсказки из интернета · DaData (ЕГРЮЛ)", padding=8)
        net.pack(fill="both", expand=True)
        qf = ttk.Frame(net); qf.pack(fill="x")
        ttk.Label(qf, text="Запрос:").pack(side=tk.LEFT)
        self.e_q = ttk.Entry(qf, width=44); self.e_q.pack(side=tk.LEFT, padx=6)
        self.e_q.bind("<Return>", lambda e: self.find_net())
        ttk.Button(qf, text="Найти", command=self.find_net).pack(side=tk.LEFT, padx=3)
        ttk.Button(qf, text="По ИНН", command=lambda: self.find_net(True)).pack(side=tk.LEFT, padx=3)
        self.net_lbl = ttk.Label(qf, text="", foreground="#0a58ca"); self.net_lbl.pack(side=tk.LEFT, padx=8)
        self.sug = ttk.Treeview(net, columns=("name", "inn", "addr"), show="headings", height=9)
        for k, lab, w in (("name", "Наименование", 330), ("inn", "ИНН", 110), ("addr", "Адрес", 430)):
            self.sug.heading(k, text=lab); self.sug.column(k, width=w, anchor="w")
        self.sug.pack(fill="both", expand=True, pady=6)
        self.sug.bind("<Double-1>", lambda e: self.apply_sug())
        sf = ttk.Frame(net); sf.pack(fill="x")
        ttk.Button(sf, text="Применить выбранное", command=self.apply_sug).pack(side=tk.LEFT, padx=3)
        ttk.Label(sf, text="Ключ DaData:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_tok = ttk.Entry(sf, width=42, show="•"); self.e_tok.pack(side=tk.LEFT)
        self.e_tok.insert(0, get_token(self.conn))
        ttk.Button(sf, text="Сохранить ключ", command=self.save_token).pack(side=tk.LEFT, padx=4)
        ttk.Label(f, foreground="#666666", justify="left",
                  text="Без ключа подсказки берутся из вашей базы. Бесплатный ключ (10 000 запросов в сутки): "
                       "dadata.ru → Личный кабинет → API-ключи.").pack(anchor="w", pady=(6, 0))

    def _fill(self, tv):
        s = tv.selection()
        if not s: return
        tv._sel = int(s[0])
        for (k, _, _), v in zip(tv._fields, tv.item(s[0])["values"]):
            tv._ents[k].delete(0, tk.END); tv._ents[k].insert(0, str(v))

    def reload_orgs(self):
        keep = self._org
        for i in self.orgs.get_children(): self.orgs.delete(i)
        q = (self.e_find.get() or "").lower()
        n = 0
        for r in sorted_rows(self.conn, "transport_orgs", "name"):
            if q and q not in (str(r["name"]) + " " + str(r.get("inn") or "")).lower():
                continue
            self.orgs.insert("", tk.END, iid=str(r["id"]), values=(r["name"], r.get("inn") or ""))
            n += 1
        self.o_lbl.config(text="организаций: %d" % n)
        if keep and self.orgs.exists(str(keep)):
            self.orgs.selection_set(str(keep))
        self.reload_subs()

    def pick_org(self, e=None):
        s = self.orgs.selection()
        self._org = int(s[0]) if s else None
        if s:
            self.e_org.delete(0, tk.END); self.e_org.insert(0, self.orgs.item(s[0])["values"][0])
            r = self.conn.execute("SELECT * FROM transport_orgs WHERE id=?", (self._org,)).fetchone()
            if r:
                d = dict(r)
                for w, k in ((self.e_inn, "inn"), (self.e_kpp, "kpp"),
                             (self.e_ogrn, "ogrn"), (self.e_legal, "legal_address")):
                    w.delete(0, tk.END); w.insert(0, d.get(k) or "")
                self.e_q.delete(0, tk.END); self.e_q.insert(0, d["name"])
                self.check_inn()
        self.reload_subs()

    def reload_subs(self):
        for tv, table, key in ((self.a_tree, "transport_addresses", "address"),
                               (self.c_tree, "transport_contacts", "name")):
            for i in tv.get_children(): tv.delete(i)
            tv._sel = None
            if self._org is None: continue
            for r in sorted_rows(self.conn, table, key, "org_id=?", (self._org,)):
                tv.insert("", tk.END, iid=str(r["id"]), values=[r.get(k) or "" for k, _, _ in tv._fields])

    def add_org(self):
        n = self.e_org.get().strip()
        if not n: return
        self.conn.execute("INSERT OR IGNORE INTO transport_orgs (name) VALUES (?)", (n,))
        self.conn.commit()
        r = self.conn.execute("SELECT id FROM transport_orgs WHERE name=?", (n,)).fetchone()
        self._org = r["id"] if r else None
        self.reload_orgs()

    def rename_org(self):
        if self._org is None:
            messagebox.showwarning("Внимание", "Выберите организацию", parent=self); return
        n = self.e_org.get().strip()
        if not n: return
        old = self.conn.execute("SELECT name FROM transport_orgs WHERE id=?", (self._org,)).fetchone()["name"]
        try:
            self.conn.execute("UPDATE transport_orgs SET name=? WHERE id=?", (n, self._org))
            for side in ("from_org", "to_org"):
                self.conn.execute("UPDATE transport_orders SET %s=? WHERE %s=?" % (side, side), (n, old))
            self.conn.commit()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e), parent=self); return
        self.reload_orgs()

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

    def check_inn(self):
        v = re.sub(r"\D", "", self.e_inn.get())
        if not v:
            self.inn_lbl.config(text="", foreground="#666666"); return
        if len(v) not in (10, 12):
            self.inn_lbl.config(text="нужно 10 или 12 цифр (сейчас %d)" % len(v), foreground="#b02a37")
        elif inn_ok(v):
            self.inn_lbl.config(text="✓ ИНН корректен (%s)" % ("ЮЛ" if len(v) == 10 else "ИП/ФЛ"),
                                foreground="#198754")
        else:
            self.inn_lbl.config(text="✗ контрольная сумма не сходится", foreground="#b02a37")

    def save_req(self):
        if self._org is None:
            messagebox.showwarning("Внимание", "Выберите организацию", parent=self); return
        inn = re.sub(r"\D", "", self.e_inn.get())
        if inn and not inn_ok(inn):
            if not messagebox.askyesno("ИНН", "Контрольная сумма ИНН не сходится. Всё равно сохранить?",
                                       parent=self):
                return
        self.conn.execute("UPDATE transport_orgs SET inn=?,kpp=?,ogrn=?,legal_address=? WHERE id=?",
                          (inn, self.e_kpp.get().strip(), self.e_ogrn.get().strip(),
                           self.e_legal.get().strip(), self._org))
        self.conn.commit()
        a = self.e_legal.get().strip()
        if a and self.v_addr.get():
            if not self.conn.execute("SELECT id FROM transport_addresses WHERE org_id=? AND address=?",
                                     (self._org, a)).fetchone():
                self.conn.execute("INSERT INTO transport_addresses (org_id,address) VALUES (?,?)",
                                  (self._org, a))
                self.conn.commit()
        self.reload_orgs()
        self.net_lbl.config(text="реквизиты сохранены", foreground="#198754")

    def save_token(self):
        set_token(self.conn, self.e_tok.get())
        self.net_lbl.config(text="ключ сохранён", foreground="#198754")

    def find_net(self, by_inn=False):
        if self._busy: return
        q = (re.sub(r"\D", "", self.e_inn.get()) if by_inn else self.e_q.get().strip())
        if not q:
            q = self.e_org.get().strip()
        if not q:
            messagebox.showwarning("Внимание", "Введите название или ИНН", parent=self); return
        tok = get_token(self.conn)
        for i in self.sug.get_children(): self.sug.delete(i)
        self._sug = []
        if not tok:
            for r in sorted_rows(self.conn, "transport_orgs", "name"):
                if q.lower() in str(r["name"]).lower() or q in str(r.get("inn") or ""):
                    self._sug.append({"name": r["name"], "inn": r.get("inn") or "",
                                      "kpp": r.get("kpp") or "", "ogrn": r.get("ogrn") or "",
                                      "address": r.get("legal_address") or "", "status": "локально"})
            self._show_sug()
            self.net_lbl.config(text="локальная база: %d · для ЕГРЮЛ укажите ключ DaData" % len(self._sug),
                                foreground="#b8860b")
            return
        self._busy = True
        self.net_lbl.config(text="запрос в интернет…", foreground="#0a58ca")

        def work():
            try:
                res = suggest_party(q, tok)
                self.after(0, lambda: self._net_done(res))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: self._net_fail(msg))
        threading.Thread(target=work, daemon=True).start()

    def _net_done(self, res):
        self._busy = False
        self._sug = res
        self._show_sug()
        self.net_lbl.config(text="найдено: %d · двойной клик — применить" % len(res), foreground="#198754")

    def _net_fail(self, msg):
        self._busy = False
        self.net_lbl.config(text="ошибка запроса", foreground="#b02a37")
        messagebox.showerror("Подсказки", "Не удалось получить данные:" + NL + msg + NL + NL +
                             "Проверьте ключ DaData и доступ в интернет.", parent=self)

    def _show_sug(self):
        for i, s in enumerate(self._sug):
            mark = "" if s.get("status") in ("ACTIVE", "локально", "") else " · " + str(s.get("status"))
            self.sug.insert("", tk.END, iid=str(i),
                            values=(s["name"] + mark, s["inn"], s["address"]))

    def apply_sug(self):
        s = self.sug.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите вариант в списке", parent=self); return
        d = self._sug[int(s[0])]
        for w, k in ((self.e_inn, "inn"), (self.e_kpp, "kpp"),
                     (self.e_ogrn, "ogrn"), (self.e_legal, "address")):
            w.delete(0, tk.END); w.insert(0, d.get(k) or "")
        self.check_inn()
        self.net_lbl.config(text="подставлено · нажмите «Сохранить реквизиты»", foreground="#0a58ca")

    def close(self):
        if self.on_changed:
            try: self.on_changed()
            except Exception: pass
        self.destroy()


def quick_add(parent, conn, table, prefill=""):
    win = tk.Toplevel(parent); win.title("Новая запись"); win.geometry("470x240")
    win.transient(parent)
    f = ttk.Frame(win, padding=12); f.pack(fill="both", expand=True)
    ttk.Label(f, text="Наименование / ФИО / номер:").pack(anchor="w")
    e1 = ttk.Entry(f, width=50); e1.pack(fill="x", pady=4); e1.insert(0, prefill or "")
    ttk.Label(f, text="Телефон / модель / примечание:").pack(anchor="w")
    e2 = ttk.Entry(f, width=50); e2.pack(fill="x", pady=4)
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
    """Водители и машины запоминаются автоматически, включая гражданство и место рождения."""
    try:
        cols = {x[1] for x in conn.execute("PRAGMA table_info(transport_drivers)")}
    except Exception:
        cols = set()
    pairs = (("phone", "driver_phone"), ("passport", "driver_passport"),
             ("license", "driver_license"), ("car_model", "car_model"),
             ("car_number", "car_number"), ("citizenship", "driver_citizenship"),
             ("birthplace", "driver_birthplace"))
    d = str(r.get("driver") or "").strip()
    if d:
        vals = {k: str(r.get(src) or "") for k, src in pairs if k in cols}
        ex = conn.execute("SELECT id FROM transport_drivers WHERE name=?", (d,)).fetchone()
        if ex:
            cur = conn.execute("SELECT * FROM transport_drivers WHERE id=?", (ex[0],)).fetchone()
            upd = {}
            for k, v in vals.items():
                if not v:
                    continue
                try:
                    old = cur[k]
                except Exception:
                    old = ""
                if not str(old or "").strip():
                    upd[k] = v
            if upd:
                conn.execute("UPDATE transport_drivers SET %s WHERE id=?" %
                             ",".join(k + "=?" for k in upd), list(upd.values()) + [ex[0]])
        else:
            keys = ["name"] + list(vals)
            conn.execute("INSERT OR IGNORE INTO transport_drivers (%s) VALUES (%s)" %
                         (",".join(keys), ",".join("?" for _ in keys)), [d] + list(vals.values()))
    cn = str(r.get("car_number") or "").strip()
    if cn:
        ex = conn.execute("SELECT id FROM transport_cars WHERE number=?", (cn,)).fetchone()
        if ex:
            if str(r.get("car_model") or "").strip():
                conn.execute("UPDATE transport_cars SET model=? WHERE id=?",
                             (r.get("car_model"), ex[0]))
        else:
            conn.execute("INSERT OR IGNORE INTO transport_cars (number,model) VALUES (?,?)",
                         (cn, r.get("car_model") or ""))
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
        self._sort_key = "order_date"
        self._sort_desc = True
        st = ttk.Style(self)
        st.configure("Tr.Treeview", rowheight=26)
        st.configure("Tr.Treeview.Heading", padding=(6, 8, 6, 8), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить заказ", self.add_order), ("Редактировать", self.edit_order),
                     ("Заявка", self.make_request),
                     ("Дублировать", self.dup_order), ("Удалить заказ", self.del_order),
                     ("Плательщики", lambda: self.dir("transport_payers", "Плательщики",
                        [("name", "Наименование", 330), ("inn", "ИНН", 140), ("note", "Примечание", 260)])),
                     ("Тип отправки", lambda: self.simple("transport_send_types", "Тип отправки")),
                     ("Тип доставки", lambda: self.simple("transport_deliveries", "Тип доставки")),
                     ("Тип машины", lambda: self.simple("transport_truck_types", "Тип машины")),
                     ("Организации", self.orgs),
                     ("Водители", lambda: self.dir("transport_drivers", "Водители",
                        [("name", "ФИО", 230), ("phone", "Телефон", 130), ("passport", "Паспорт", 260),
                         ("license", "ВУ", 160), ("car_model", "Модель", 120), ("car_number", "Номер", 130)])),
                     ("Машины", lambda: self.dir("transport_cars", "Машины",
                        [("number", "Номер", 210), ("model", "Модель", 210), ("note", "Примечание", 260)])),
                     ("Импорт Excel", self.do_import), ("Водитель и груз", self.driver_cargo_excel), ("Экспорт", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=2)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=8)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Заявки на транспорт · двойной клик — правка · клик по «Дата заказа» / «Дата отправки» — сортировка · ∑ из таблицы мест", padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in OCOLS], displaycolumns=OVIS,
                                 show="headings", height=13, style="Tr.Treeview")
        for k, t, w in OCOLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="e" if k in NUMF else "w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self._mark_sort()
        self.tree.tag_configure("nop", background="#fff8e1")
        self.tree.bind("<Double-1>", lambda e: self.cell(self.tree, OVIS, "transport_orders", e))
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit_order())

        self.bot = ttk.LabelFrame(self, text="Места и габариты — источник для ∑ Кол-во мест и Общий вес", padding=6)
        self.bot.pack(fill="both", expand=True, padx=10, pady=4)
        bb = ttk.Frame(self.bot); bb.pack(fill="x")
        ttk.Button(bb, text="Добавить место", command=self.add_item).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Дублировать", command=self.dup_place).pack(side=tk.LEFT, padx=3)
        ttk.Button(bb, text="Удалить место", command=self.del_item).pack(side=tk.LEFT, padx=3)
        self.sum = ttk.Label(bb, text="", foreground="#0a58ca"); self.sum.pack(side=tk.RIGHT)
        self.itree = ttk.Treeview(self.bot, columns=[c[0] for c in ICOLS], displaycolumns=IVIS,
                                  show="headings", height=9, style="Tr.Treeview")
        for k, t, w in ICOLS:
            self.itree.heading(k, text=t)
            self.itree.column(k, width=w, anchor="e" if k in NUMF else "w")
        vs2 = ttk.Scrollbar(self.bot, orient=tk.VERTICAL, command=self.itree.yview)
        self.itree.configure(yscroll=vs2.set)
        self.itree.pack(side=tk.LEFT, fill="both", expand=True); vs2.pack(side=tk.RIGHT, fill="y")
        self.itree.bind("<Double-1>", lambda e: self.cell(self.itree, IVIS, "transport_items", e))

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333"); self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass
        try:
            from dialogs.places_order import install as _po
            self.after(150, lambda: _po(self, self))
        except Exception as _e:
            print("порядок мест:", _e)
        try:
            from dialogs.phone_autofill import hook as _ph_hook
            _ph_hook(self)
        except Exception as _e:
            print("автоподстановка телефона:", _e)

    def simple(self, table, title):
        self.dir(table, title, [("name", "Наименование", 430), ("note", "Примечание", 330)])

    def dir(self, table, title, fields):
        DirDialog(self, self.conn, table, title, fields, on_changed=self.reload)

    def orgs(self):
        OrgsDialog(self, self.conn, on_changed=self.reload)

    def org_id(self, name):
        r = self.conn.execute("SELECT id FROM transport_orgs WHERE name=?", (name,)).fetchone()
        return r["id"] if r else None

    def addrs(self, org):
        oid = self.org_id(org)
        return [r["address"] for r in sorted_rows(self.conn, "transport_addresses", "address",
                                                  "org_id=?", (oid,))] if oid else []

    def contacts(self, org):
        oid = self.org_id(org)
        return sorted_rows(self.conn, "transport_contacts", "name", "org_id=?", (oid,)) if oid else []

    def phone_of(self, org, contact):
        """Телефон: справочник организации -> любой контакт с ФИО -> история заявок."""
        contact = str(contact or "").strip()
        if not contact:
            return ""
        try:
            for c in self.contacts(org):
                if c["name"] == contact and str(c.get("phone") or "").strip():
                    return str(c["phone"]).strip()
        except Exception:
            pass
        try:
            r = self.conn.execute(
                "SELECT phone FROM transport_contacts WHERE name=? AND IFNULL(phone,'')<>'' "
                "ORDER BY id DESC LIMIT 1", (contact,)).fetchone()
            if r:
                return str(r[0]).strip()
        except Exception:
            pass
        for side in ("from", "to"):
            try:
                r = self.conn.execute(
                    "SELECT %s_phone p FROM transport_orders WHERE %s_contact=? "
                    "AND IFNULL(%s_phone,'')<>'' ORDER BY id DESC LIMIT 1" % (side, side, side),
                    (contact,)).fetchone()
                if r:
                    return str(r[0]).strip()
            except Exception:
                pass
        return ""

    def _store_phones(self, vals):
        """Сохранить введённые телефоны в справочник контактов."""
        for side in ("from", "to"):
            org = str(vals.get(side + "_org") or "").strip()
            name = str(vals.get(side + "_contact") or "").strip()
            ph = str(vals.get(side + "_phone") or "").strip()
            if not (org and name and ph):
                continue
            try:
                oid = self.org_id(org) or add_simple(self.conn, "transport_orgs", org)
                if not oid:
                    continue
                r = self.conn.execute("SELECT id, phone FROM transport_contacts "
                                      "WHERE org_id=? AND name=?", (oid, name)).fetchone()
                if r:
                    if not str(r["phone"] or "").strip():
                        self.conn.execute("UPDATE transport_contacts SET phone=? WHERE id=?",
                                          (ph, r["id"]))
                else:
                    self.conn.execute("INSERT INTO transport_contacts (org_id,name,phone) "
                                      "VALUES (?,?,?)", (oid, name, ph))
            except Exception:
                pass
        try:
            self.conn.commit()
        except Exception:
            pass

    def _place_tree(self):
        """Найти таблицу мест по набору колонок."""
        need = {"weight", "length", "width", "height"}
        for name in vars(self):
            try:
                w = getattr(self, name)
            except Exception:
                continue
            if isinstance(w, ttk.Treeview):
                try:
                    cols = {str(c) for c in w["columns"]}
                except Exception:
                    continue
                if need <= cols:
                    return w
        return None

    def dup_place(self):
        """Дублировать выбранное место."""
        tv = self._place_tree()
        if tv is None:
            messagebox.showwarning("Внимание", "Таблица мест не найдена", parent=self)
            return
        sel = tv.selection()
        if not sel:
            messagebox.showwarning("Внимание", "Выберите место в таблице", parent=self)
            return
        rid = None
        try:
            rid = int(sel[0])
            if not self.conn.execute("SELECT id FROM transport_items WHERE id=?", (rid,)).fetchone():
                rid = None
        except Exception:
            rid = None
        if rid is None:
            for v in (tv.item(sel[0]).get("values") or ()):
                try:
                    cand = int(str(v).strip())
                except Exception:
                    continue
                if self.conn.execute("SELECT id FROM transport_items WHERE id=?", (cand,)).fetchone():
                    rid = cand
                    break
        if rid is None:
            messagebox.showwarning("Внимание", "Не удалось определить место", parent=self)
            return
        d = dict(self.conn.execute("SELECT * FROM transport_items WHERE id=?", (rid,)).fetchone())
        keys = [k for k in d if k != "id"]
        self.conn.execute("INSERT INTO transport_items (%s) VALUES (%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [d[k] for k in keys])
        self.conn.commit()
        new_id = self.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        try:
            sync_totals(self.conn, d.get("order_id"))
        except Exception:
            pass
        for meth in ("_reload_places", "reload_places", "_places_reload",
                     "_fill_places", "reload_items", "reload"):
            fn = getattr(self, meth, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
                break
        try:
            if tv.exists(str(new_id)):
                tv.selection_set(str(new_id))
                tv.see(str(new_id))
        except Exception:
            pass

    def orders(self):
        if self.v_proj.get() and self.project:
            rs = rows(self.conn, "transport_orders", "project_name=?", (self.project,))
        else:
            rs = rows(self.conn, "transport_orders")
        key = getattr(self, "_sort_key", "order_date")
        desc = getattr(self, "_sort_desc", True)
        if key in DATEF:
            rs.sort(key=lambda r: (dkey(r.get(key)), r["id"]), reverse=desc)
        else:
            rs.sort(key=lambda r: r["id"], reverse=desc)
        return rs

    def _sort_by(self, key):
        if getattr(self, "_sort_key", None) == key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_key = key
            self._sort_desc = True
        self._mark_sort()
        self.reload()

    def _mark_sort(self):
        for k, t, _w in OCOLS:
            if k in DATEF:
                arrow = (" ▼" if self._sort_desc else " ▲") if k == self._sort_key else ""
                self.tree.heading(k, text=t + arrow,
                                  command=lambda kk=k: self._sort_by(kk))

    def items_of(self, oid):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM transport_items WHERE order_id=? ORDER BY pos, id", (oid,))]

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
            self.bot.config(text="Места и габариты — выберите заявку")
            self.sum.config(text="выберите заявку"); self.detail.config(text=""); return
        self.bot.config(text="Места и габариты заявки №%s — источник для ∑ Кол-во мест и Общий вес" % self._oid)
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
            fi = org_field(self.conn, o["from_org"], "inn")
            ti = org_field(self.conn, o["to_org"], "inn")
            self.detail.config(text="Код %s · %s%s → %s%s · отправка %s %s · %s · мест %s · вес %s кг" % (
                o["id"], o["from_org"] or "—", (" ИНН " + fi) if fi else "",
                o["to_org"] or "—", (" ИНН " + ti) if ti else "",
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
        name = re.sub(r'[<>:"/\\|?*]', "-", "Заявка_транспорт_%s_%s.docx" % (o["id"], tag))
        path = os.path.join(d, name)
        try:
            build_request_docx(path, o, items, self.conn)
        except Exception as e:
            messagebox.showerror("Заявка", "Не удалось создать файл:" + NL + str(e), parent=self); return
        self.reload()
        inn_note = ""
        for side, lab in (("from", "ОТКУДА"), ("to", "КУДА")):
            v = org_field(self.conn, o.get(side + "_org"), "inn")
            inn_note += NL + "%s ИНН: %s" % (lab, v or "не заполнен")
        if messagebox.askyesno("Заявка сохранена",
                               path + NL + NL + "Мест: %d · вес %s кг" % (len(items), fmt(o["weight"])) +
                               inn_note + NL + NL + "Открыть файл?", parent=self):
            try:
                os.startfile(path)
            except Exception:
                messagebox.showinfo("Заявка", "Файл сохранён:" + NL + path, parent=self)

    def kill(self):
        if self._ed is not None:
            try: self._ed.destroy()
            except Exception: pass
            self._ed = None

    def cell(self, tree, vis, table, e):
        if tree.identify_region(e.x, e.y) != "cell": return
        row = tree.identify_row(e.y); col = tree.identify_column(e.x)
        if not row or not col: return
        idx = int(col[1:]) - 1
        if idx < 0 or idx >= len(vis): return
        key = vis[idx]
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

        if key == "project_name" or key in DIR_OF or key.endswith("_addr") or key.endswith("_contact"):
            if key == "project_name":
                vals = project_names(self.db)
            elif key in DIR_OF:
                td = DIR_OF[key][0]
                vals = ([x["number"] for x in sorted_rows(self.conn, "transport_cars", "number")]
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
                win = tk.Toplevel(self); win.title("Новая запись"); win.geometry("660x210")
                win.transient(self)
                ttk.Label(win, text="Адрес:" if key.endswith("_addr") else "ФИО:").pack(padx=10, anchor="w")
                e1 = ttk.Entry(win, width=90); e1.pack(padx=10)
                e2 = None
                if key.endswith("_contact"):
                    ttk.Label(win, text="Телефон:").pack(padx=10, anchor="w")
                    e2 = ttk.Entry(win, width=90); e2.pack(padx=10)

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
                try:
                    from dialogs.places_order import install as _po_win
                    win.after(150, lambda: _po_win(win, self))
                except Exception:
                    pass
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
                                     ("car_number", "car_number"),
                                     ("driver_citizenship", "citizenship"),
                                     ("driver_birthplace", "birthplace")):
                            self.upd(table, rid, f, d[s] or "")

            if key != "project_name":
                ttk.Button(fr, text="+", width=2, command=plus).pack(side=tk.RIGHT)
            cb.focus_set(); cb.bind("<<ComboboxSelected>>", sel)
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return

        if key in DATEF:
            try:
                from dialogs.date_entry import DateEntry
                ent = DateEntry(tree, width=8)
            except Exception:
                ent = ttk.Entry(tree)
        else:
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
        ent.bind("<Escape>", lambda ev: self.kill())
        if not hasattr(ent, "entry"):
            ent.bind("<FocusOut>", commit)
        self._ed = ent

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
            self.conn.execute("INSERT INTO transport_items (order_id,name,weight,length,width,height,note,pos) "
                              "VALUES (?,?,?,?,?,?,?,?)",
                              (n, it["name"], it["weight"], it["length"], it["width"],
                               it["height"], it["note"], it.get("pos", 0)))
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
        _p = self.conn.execute("SELECT IFNULL(MAX(pos),-1)+1 n FROM transport_items "
                               "WHERE order_id=?", (self._oid,)).fetchone()["n"]
        self.conn.execute("INSERT INTO transport_items (order_id,name,pos) VALUES (?,?,?)",
                          (self._oid, "Место", _p))
        self.conn.commit(); sync_totals(self.conn, self._oid); self.reload()
        if self.tree.exists(str(self._oid)): self.tree.selection_set(str(self._oid))

    def del_item(self):
        s = self.itree.selection()
        if s and messagebox.askyesno("Удалить", "Удалить место?", parent=self):
            self.conn.execute("DELETE FROM transport_items WHERE id=?", (int(s[0]),))
            self.conn.commit(); sync_totals(self.conn, self._oid); self.reload()
            if self._oid and self.tree.exists(str(self._oid)): self.tree.selection_set(str(self._oid))

    def _items_normalize(self, oid):
        """Проставляет позиции местам, чтобы работал порядок погрузки."""
        rs = [dict(r) for r in self.conn.execute(
            "SELECT id,pos FROM transport_items WHERE order_id=? ORDER BY pos, id", (oid,))]
        for i, r in enumerate(rs):
            if r["pos"] != i:
                self.conn.execute("UPDATE transport_items SET pos=? WHERE id=?", (i, r["id"]))
        self.conn.commit()

    def _items_tab(self, nb, win, calc_lbl, ents):
        """Вкладка «Места»: габариты груза прямо в карточке заявки."""
        oid = self._oid
        self._items_normalize(oid)
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Места  ")

        bar = ttk.Frame(f); bar.pack(fill="x")
        tot = ttk.Label(bar, text="", foreground="#0a58ca", font=("Arial", 9, "bold"))
        tot.pack(side=tk.RIGHT)

        cols = [("name", "Наименование", 290), ("weight", "ВЕС кг", 78),
                ("length", "ДЛИННА м", 86), ("width", "ШИРИНА м", 88),
                ("height", "ВЫСОТА м", 88), ("vol", "ОБЪЁМ м³", 84),
                ("note", "Примечание", 175)]
        EDITK = {"name", "weight", "length", "width", "height", "note"}
        NUMK = {"weight", "length", "width", "height"}

        wrap = ttk.Frame(f); wrap.pack(fill="both", expand=True, pady=(6, 0))
        tv = ttk.Treeview(wrap, columns=[k for k, _, _ in cols], show="headings",
                          height=9, style="Tr.Treeview")
        for k, lab, w in cols:
            tv.heading(k, text=lab)
            tv.column(k, width=w, anchor="w" if k in ("name", "note") else "e")
        vs = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tv.yview)
        hs = ttk.Scrollbar(wrap, orient=tk.HORIZONTAL, command=tv.xview)
        tv.configure(yscroll=vs.set, xscroll=hs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        wrap.grid_rowconfigure(0, weight=1); wrap.grid_columnconfigure(0, weight=1)
        tv.tag_configure("heavy", background="#fff8e1")

        frm = ttk.LabelFrame(f, text="Выбранное место · двойной клик по ячейке таблицы — быстрая правка", padding=8)
        frm.pack(fill="x", pady=(8, 0))
        e = {}
        ttk.Label(frm, text="Наименование:").grid(row=0, column=0, sticky="w", pady=2)
        e["name"] = ttk.Entry(frm, width=64)
        e["name"].grid(row=0, column=1, columnspan=5, sticky="ew", pady=2)
        ttk.Label(frm, text="ДЛИННА м:").grid(row=1, column=0, sticky="w", pady=2)
        e["length"] = ttk.Entry(frm, width=10); e["length"].grid(row=1, column=1, sticky="w")
        ttk.Label(frm, text="ШИРИНА м:").grid(row=1, column=2, sticky="e", padx=(10, 4))
        e["width"] = ttk.Entry(frm, width=10); e["width"].grid(row=1, column=3, sticky="w")
        ttk.Label(frm, text="ВЫСОТА м:").grid(row=1, column=4, sticky="e", padx=(10, 4))
        e["height"] = ttk.Entry(frm, width=10); e["height"].grid(row=1, column=5, sticky="w")
        ttk.Label(frm, text="ВЕС кг:").grid(row=2, column=0, sticky="w", pady=2)
        e["weight"] = ttk.Entry(frm, width=10); e["weight"].grid(row=2, column=1, sticky="w")
        ttk.Label(frm, text="Примечание:").grid(row=2, column=2, sticky="e", padx=(10, 4))
        e["note"] = ttk.Entry(frm, width=44); e["note"].grid(row=2, column=3, columnspan=3, sticky="ew")
        vol_lbl = ttk.Label(frm, text="", foreground="#666666")
        vol_lbl.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(frm, text="Сохранить место", command=lambda: save_form()).grid(
            row=3, column=4, columnspan=2, sticky="e", pady=(4, 0))
        for _c in range(6):
            frm.grid_columnconfigure(_c, weight=1)

        state = {"sel": None, "ed": None}

        def items():
            return [dict(r) for r in self.conn.execute(
                "SELECT * FROM transport_items WHERE order_id=? ORDER BY pos, id", (oid,))]

        def kill_ed():
            if state["ed"] is not None:
                try: state["ed"].destroy()
                except Exception: pass
                state["ed"] = None

        def volume_preview(ev=None):
            v = num(e["length"].get()) * num(e["width"].get()) * num(e["height"].get())
            vol_lbl.config(text="Объём места: %s м³ · вес %s кг" % (fmtc(v), fmt(num(e["weight"].get()))))

        for k in ("weight", "length", "width", "height"):
            e[k].bind("<KeyRelease>", volume_preview)

        def refresh(keep=None):
            kill_ed()
            sync_totals(self.conn, oid)
            for i in tv.get_children(): tv.delete(i)
            rs = items()
            tw = tvv = tl = mw = mh = 0.0
            for r in rs:
                v = num(r["length"]) * num(r["width"]) * num(r["height"])
                tv.insert("", tk.END, iid=str(r["id"]),
                          values=(r["name"], fmt(r["weight"]), fmt(r["length"]),
                                  fmt(r["width"]), fmt(r["height"]), fmtc(v), r["note"] or ""),
                          tags=("heavy",) if num(r["weight"]) >= 1000 else ())
                tw += num(r["weight"]); tvv += v; tl += num(r["length"])
                mw = max(mw, num(r["width"])); mh = max(mh, num(r["height"]))
            tot.config(text="мест: %d · вес %s кг · объём %s м³ · сумма длин %s м · макс Ш×В %s×%s" % (
                len(rs), fmt(tw), fmtc(tvv), fmt(tl), fmt(mw), fmt(mh)))
            o = self.get(oid)
            if o:
                for k in ("places", "weight"):
                    if k in calc_lbl:
                        calc_lbl[k].config(text=fmt(o[k]) + "   (из таблицы мест)")
                    elif k in ents:
                        w = ents[k]; w.delete(0, tk.END); w.insert(0, fmt(o[k]))
            sel = keep if (keep and tv.exists(str(keep))) else (
                tv.get_children()[0] if tv.get_children() else None)
            if sel:
                tv.selection_set(sel); tv.see(sel); fill(sel)
            else:
                state["sel"] = None
                for k in e:
                    e[k].delete(0, tk.END)
                vol_lbl.config(text="Мест нет — нажмите «Добавить»")
            self.reload()
            if self.tree.exists(str(oid)):
                self.tree.selection_set(str(oid))

        def fill(iid):
            r = self.conn.execute("SELECT * FROM transport_items WHERE id=?", (int(iid),)).fetchone()
            if not r: return
            state["sel"] = int(iid)
            d = dict(r)
            for k in e:
                e[k].delete(0, tk.END)
                e[k].insert(0, fmt(d[k]) if k in NUMK else (d.get(k) or ""))
            volume_preview()

        def on_sel(ev=None):
            sl = tv.selection()
            if sl: fill(sl[0])

        def next_pos():
            r = self.conn.execute("SELECT IFNULL(MAX(pos),-1)+1 n FROM transport_items WHERE order_id=?",
                                  (oid,)).fetchone()
            return r["n"]

        def add():
            cur = self.conn.execute(
                "INSERT INTO transport_items (order_id,name,pos) VALUES (?,?,?)",
                (oid, "Место", next_pos()))
            self.conn.commit()
            refresh(cur.lastrowid)
            e["name"].focus_set(); e["name"].select_range(0, tk.END)

        def dup():
            if state["sel"] is None:
                messagebox.showwarning("Внимание", "Выберите место", parent=win); return
            d = dict(self.conn.execute("SELECT * FROM transport_items WHERE id=?",
                                       (state["sel"],)).fetchone())
            cur = self.conn.execute(
                "INSERT INTO transport_items (order_id,name,weight,length,width,height,note,pos) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (oid, d["name"], d["weight"], d["length"], d["width"], d["height"],
                 d["note"], next_pos()))
            self.conn.commit()
            refresh(cur.lastrowid)

        def dele():
            if state["sel"] is None:
                messagebox.showwarning("Внимание", "Выберите место", parent=win); return
            if messagebox.askyesno("Удалить", "Удалить выбранное место?", parent=win):
                self.conn.execute("DELETE FROM transport_items WHERE id=?", (state["sel"],))
                self.conn.commit()
                self._items_normalize(oid)
                refresh()

        def clear():
            if not items(): return
            if messagebox.askyesno("Очистить", "Удалить ВСЕ места заявки №%s?" % oid, parent=win):
                self.conn.execute("DELETE FROM transport_items WHERE order_id=?", (oid,))
                self.conn.commit()
                refresh()

        def move(delta):
            rs = items()
            ids = [r["id"] for r in rs]
            if state["sel"] is None or state["sel"] not in ids:
                messagebox.showwarning("Внимание", "Выберите место", parent=win); return
            i = ids.index(state["sel"]); j = i + delta
            if j < 0 or j >= len(ids): return
            ids[i], ids[j] = ids[j], ids[i]
            for k, rid in enumerate(ids):
                self.conn.execute("UPDATE transport_items SET pos=? WHERE id=?", (k, rid))
            self.conn.commit()
            refresh(state["sel"])

        def save_form():
            if state["sel"] is None:
                messagebox.showwarning("Внимание", "Выберите место или нажмите «Добавить»", parent=win)
                return
            vals = {"name": e["name"].get().strip() or "Место",
                    "note": e["note"].get().strip()}
            for k in NUMK:
                vals[k] = num(e[k].get())
            self.conn.execute("UPDATE transport_items SET %s WHERE id=?" % ",".join(
                k + "=?" for k in vals), list(vals.values()) + [state["sel"]])
            self.conn.commit()
            refresh(state["sel"])

        def cell_edit(ev):
            if tv.identify_region(ev.x, ev.y) != "cell": return
            row = tv.identify_row(ev.y); col = tv.identify_column(ev.x)
            if not row or not col: return
            key = cols[int(col[1:]) - 1][0]
            if key not in EDITK: return
            box = tv.bbox(row, col)
            if not box: return
            x, y, w, h = box
            kill_ed()
            rid = int(row)
            d = dict(self.conn.execute("SELECT * FROM transport_items WHERE id=?", (rid,)).fetchone())
            ent = ttk.Entry(tv)
            ent.insert(0, fmt(d[key]) if key in NUMK else (d.get(key) or ""))
            ent.select_range(0, tk.END)
            ent.place(x=x, y=y, width=w, height=h); ent.focus_set()

            def commit(e2=None):
                v = ent.get().strip()
                val = num(v) if key in NUMK else v
                kill_ed()
                self.conn.execute("UPDATE transport_items SET %s=? WHERE id=?" % key, (val, rid))
                self.conn.commit()
                refresh(rid)

            ent.bind("<Return>", commit); ent.bind("<Tab>", commit)
            ent.bind("<KP_Enter>", commit)
            ent.bind("<Escape>", lambda e2: kill_ed())
            ent.bind("<FocusOut>", commit)
            state["ed"] = ent

        for t, c, wd in (("Добавить", add, 10), ("Дублировать", dup, 12),
                         ("Удалить", dele, 9), ("▲", lambda: move(-1), 3),
                         ("▼", lambda: move(1), 3), ("Очистить всё", clear, 13)):
            ttk.Button(bar, text=t, command=c, width=wd).pack(side=tk.LEFT, padx=2)
        ttk.Label(bar, text="порядок = порядок погрузки", foreground="#666666").pack(side=tk.LEFT, padx=8)

        tv.bind("<<TreeviewSelect>>", on_sel)
        tv.bind("<Double-1>", cell_edit)
        tv.bind("<Delete>", lambda ev: dele())
        refresh()

    def edit_order(self):
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        sync_totals(self.conn, self._oid)
        r = self.get(self._oid)
        has = self.n_items(self._oid) > 0
        win = tk.Toplevel(self); win.title("Заявка №%s — все поля" % r["id"])
        win.geometry("940x790"); win.transient(self)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=10, pady=8)
        ents = {}
        calc_lbl = {}

        def block(title, keys):
            f = ttk.Frame(nb, padding=12); nb.add(f, text="  " + title + "  ")
            for i, k in enumerate(keys):
                lab = next((t for kk, t, _ in OCOLS if kk == k), k)
                ttk.Label(f, text=lab + ":").grid(row=i, column=0, sticky="w", pady=3)
                if k in CALC and has:
                    _cl = ttk.Label(f, text=fmt(r.get(k)) + "   (из таблицы мест)",
                                    foreground="#0a58ca")
                    _cl.grid(row=i, column=1, columnspan=3, sticky="w", pady=2)
                    calc_lbl[k] = _cl
                    continue
                if k == "project_name" or k in DIR_OF or k.endswith("_addr") or k.endswith("_contact"):
                    if k == "project_name":
                        vals = project_names(self.db)
                    elif k in DIR_OF:
                        td = DIR_OF[k][0]
                        vals = ([x["number"] for x in sorted_rows(self.conn, "transport_cars", "number")]
                                if td == "transport_cars" else names(self.conn, td))
                    elif k.endswith("_addr"):
                        vals = self.addrs(r["from_org" if k.startswith("from") else "to_org"])
                    else:
                        vals = [c["name"] for c in self.contacts(r["from_org" if k.startswith("from") else "to_org"])]
                    fr = ttk.Frame(f); fr.grid(row=i, column=1, columnspan=3, sticky="ew")
                    cb = ttk.Combobox(fr, values=vals, width=62); cb.set(r.get(k) or "")
                    cb.pack(side=tk.LEFT, fill="x", expand=True)
                    if k != "project_name":
                        ttk.Button(fr, text="+", width=2,
                                   command=lambda kk=k, c=cb: self._plus_into(win, kk, c, ents)).pack(side=tk.RIGHT)
                    ents[k] = cb
                    if k in ("from_org", "to_org"):
                        il = ttk.Label(f, text="", foreground="#666666")
                        il.grid(row=i, column=4, sticky="w", padx=(8, 0))
                        side = "from" if k.startswith("from") else "to"
                        def upd_inn(ev=None, s=side, w=il, c=cb):
                            v = org_field(self.conn, c.get(), "inn")
                            w.config(text=("ИНН " + v) if v else "ИНН не заполнен",
                                     foreground="#198754" if v else "#b8860b")
                        cb.bind("<<ComboboxSelected>>", upd_inn)
                        upd_inn()
                elif k in ("note", "driver_note", "driver_passport"):
                    t = tk.Text(f, height=3, width=70); t.insert("1.0", r.get(k) or "")
                    t.grid(row=i, column=1, columnspan=3, sticky="ew", pady=2); ents[k] = t
                elif k in DATEF:
                    try:
                        from dialogs.date_entry import DateEntry
                        e = DateEntry(f, width=36)
                    except Exception:
                        e = ttk.Entry(f, width=40)
                    e.delete(0, tk.END)
                    e.insert(0, pdate(r.get(k)))
                    e.grid(row=i, column=1, columnspan=3, sticky="ew", pady=2); ents[k] = e
                else:
                    e = ttk.Entry(f, width=40)
                    if k in NUMF:
                        v = fmt(r.get(k))
                    elif k == "ship_time":
                        v = ptime(r.get(k))
                    else:
                        v = str(r.get(k) or "")
                    e.insert(0, v)
                    e.grid(row=i, column=1, columnspan=3, sticky="ew", pady=2); ents[k] = e
            f.grid_columnconfigure(1, weight=1)

        block("Основное", ["order_date", "payer", "ship_date", "ship_time", "send_type", "delivery",
                           "places", "weight", "packing", "truck_type", "project_name"])
        self._items_tab(nb, win, calc_lbl, ents)
        block("ОТКУДА", ["from_org", "from_addr", "from_contact", "from_phone"])
        block("КУДА", ["to_org", "to_addr", "to_contact", "to_phone"])
        block("Водитель и авто", ["driver", "driver_phone", "driver_citizenship", "driver_birthplace", "driver_passport", "driver_license",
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
            self._store_phones(vals)
            sync_totals(self.conn, self._oid)
            win.destroy(); self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Заявка в Word", command=lambda: (save(), self.make_request())).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Водитель и груз", command=lambda: (save(), self.driver_cargo_excel())).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        try:
            from dialogs.places_order import install as _po_win
            win.after(150, lambda: _po_win(win, self))
        except Exception:
            pass
        win.bind("<Escape>", lambda e: win.destroy()); win.grab_set()

    def _cur_org(self, src, side):
        """Актуальная организация: из комбобокса, иначе из записи."""
        try:
            w = src.get(side + "_org")
        except Exception:
            w = None
        if w is not None and hasattr(w, "get") and not isinstance(w, (str, int, float)):
            try:
                return str(w.get() or "").strip()
            except Exception:
                pass
        try:
            return str(src.get(side + "_org") or "").strip()
        except Exception:
            return ""

    def _sync_side(self, src, side, fill=True):
        """Обновить списки адресов/контактов под выбранную организацию."""
        try:
            org = self._cur_org(src, side)
            a = self.addrs(org)
            c = self.contacts(org)
            wa = src.get(side + "_addr")
            wc = src.get(side + "_contact")
            wp = src.get(side + "_phone")
            if wa is not None:
                wa["values"] = a
            if wc is not None:
                wc["values"] = [x["name"] for x in c]
            if fill and a and wa is not None:
                wa.set(a[0])
            if fill and c and wc is not None:
                wc.set(c[0]["name"])
                ph = self.phone_of(org, c[0]["name"])
                if wp is not None and hasattr(wp, "delete") and ph:
                    wp.delete(0, tk.END)
                    wp.insert(0, ph)
        except Exception:
            pass

    def _plus_into(self, win, key, cb, src):
        if key in DIR_OF:
            v = quick_add(win, self.conn, DIR_OF[key][0], cb.get())
            if v:
                td = DIR_OF[key][0]
                cb["values"] = ([x["number"] for x in sorted_rows(self.conn, "transport_cars", "number")]
                                if td == "transport_cars" else names(self.conn, td))
                cb.set(v)
                if key in ("from_org", "to_org"):
                    add_simple(self.conn, "transport_orgs", v)
                    self._sync_side(src, "from" if key.startswith("from") else "to")
            return
        side = "from" if key.startswith("from") else "to"
        org = self._cur_org(src, side)
        if not org:
            messagebox.showinfo("Внимание", "Сначала выберите организацию", parent=win)
            return
        oid = add_simple(self.conn, "transport_orgs", org)
        if oid is None:
            messagebox.showerror("Ошибка", "Не удалось создать организацию", parent=win)
            return
        is_addr = key.endswith("_addr")
        w2 = tk.Toplevel(win)
        w2.title("Новый адрес" if is_addr else "Новый контакт")
        w2.geometry("640x220")
        w2.transient(win)
        ttk.Label(w2, text="Организация: " + org, foreground="#0a58ca").pack(padx=10, anchor="w", pady=(8, 0))
        ttk.Label(w2, text="Адрес:" if is_addr else "ФИО:").pack(padx=10, anchor="w")
        e1 = ttk.Entry(w2, width=80)
        e1.pack(padx=10)
        e2 = None
        if not is_addr:
            ttk.Label(w2, text="Телефон:").pack(padx=10, anchor="w")
            e2 = ttk.Entry(w2, width=80)
            e2.pack(padx=10)

        def ok2():
            v = e1.get().strip()
            if not v:
                return
            if is_addr:
                if not self.conn.execute("SELECT id FROM transport_addresses WHERE org_id=? AND address=?",
                                         (oid, v)).fetchone():
                    self.conn.execute("INSERT INTO transport_addresses (org_id,address) VALUES (?,?)", (oid, v))
                self.conn.commit()
                cb["values"] = self.addrs(org)
                cb.set(v)
            else:
                ph = e2.get().strip() if e2 else ""
                if not self.conn.execute("SELECT id FROM transport_contacts WHERE org_id=? AND name=?",
                                         (oid, v)).fetchone():
                    self.conn.execute("INSERT INTO transport_contacts (org_id,name,phone) VALUES (?,?,?)",
                                      (oid, v, ph))
                self.conn.commit()
                cb["values"] = [c["name"] for c in self.contacts(org)]
                cb.set(v)
                wp = src.get(side + "_phone") if hasattr(src, "get") else None
                if wp is not None and hasattr(wp, "delete"):
                    wp.delete(0, tk.END)
                    wp.insert(0, ph)
            w2.destroy()

        b = ttk.Frame(w2, padding=(10, 8, 10, 10))
        b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=ok2).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=w2.destroy).pack(side=tk.LEFT, padx=4)
        w2.bind("<Return>", lambda e: ok2())
        w2.bind("<Escape>", lambda e: w2.destroy())
        e1.focus_set()
        w2.grab_set()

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
        hdr = [t.replace(" ∑", "") for k, t, _ in OCOLS if k in OVIS]
        ws.append(hdr)
        for c in ws[1]: c.font = Font(bold=True)
        for r in self.orders():
            row = []
            for k in OVIS:
                v = r.get(k)
                row.append(pdate(v) if k in DATEF else (ptime(v) if k == "ship_time" else v))
            ws.append(row)
        ws2 = wb.create_sheet("размеры")
        ws2.append([t for k, t, _ in ICOLS if k in IVIS])
        for c in ws2[1]: c.font = Font(bold=True)
        for r in rows(self.conn, "transport_items"):
            ws2.append([r.get(k) for k in IVIS])
        ws.freeze_panes = "B2"
        try:
            wb.save(p); messagebox.showinfo("Экспорт", "Сохранено:\n" + p, parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)

    def driver_cargo_excel(self):
        """Excel: автомобиль, водитель и грузовые места выбранной заявки."""
        if self._oid is None:
            messagebox.showwarning("Внимание", "Выберите заявку в таблице", parent=self)
            return
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        except ImportError:
            messagebox.showerror("Экспорт", "Нужен openpyxl: pip install openpyxl", parent=self)
            return
        folder = filedialog.askdirectory(parent=self, title="Папка для файла «Водитель и груз»")
        if not folder:
            return
        o = self.get(self._oid)
        if not o:
            return
        try:
            items = self.items_of(self._oid)
        except Exception:
            items = [dict(r) for r in self.conn.execute(
                "SELECT * FROM transport_items WHERE order_id=? ORDER BY id", (self._oid,))]
        try:
            sync_totals(self.conn, self._oid)
            o = self.get(self._oid)
        except Exception:
            pass
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Водитель и груз"
        bold = Font(bold=True)
        big = Font(bold=True, size=13)
        yellow = PatternFill("solid", fgColor="FFF2CC")
        thin = Side(style="thin", color="808080")
        box = Border(left=thin, right=thin, top=thin, bottom=thin)
        wrap = Alignment(wrap_text=True, vertical="top")
        row = 1
        ws.cell(row, 1, "ВОДИТЕЛЬ И ГРУЗ — заявка №%s" % o["id"]).font = big
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        row += 2

        def block(title, pairs):
            nonlocal row
            ws.cell(row, 1, title).font = bold
            ws.cell(row, 1).fill = yellow
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
            row += 1
            for lab, val in pairs:
                ws.cell(row, 1, lab).font = bold
                c = ws.cell(row, 2, val if val not in (None, "") else "—")
                c.alignment = wrap
                ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=8)
                row += 1
            row += 1

        block("Заявка", [
            ("Дата заказа", pdate(o.get("order_date"))),
            ("Дата отправки", pdate(o.get("ship_date"))),
            ("Время подачи", ptime(o.get("ship_time"))),
            ("Плательщик", o.get("payer")),
            ("Тип отправки", o.get("send_type")),
            ("Доставка", o.get("delivery")),
            ("Упаковка", o.get("packing")),
            ("Тип машины", o.get("truck_type")),
            ("Кол-во мест", fmt(o.get("places"))),
            ("Общий вес, кг", fmt(o.get("weight"))),
            ("Проект", o.get("project_name")),
        ])
        block("Водитель", [
            ("ФИО", o.get("driver")),
            ("Телефон", o.get("driver_phone")),
            ("Гражданство", o.get("driver_citizenship")),
            ("Место рождения", o.get("driver_birthplace")),
            ("Паспортные данные", o.get("driver_passport")),
            ("ВУ", o.get("driver_license")),
        ])
        block("Автомобиль", [
            ("Модель", o.get("car_model")),
            ("Номер", o.get("car_number")),
        ])
        for title, side in (("ОТКУДА", "from"), ("КУДА", "to")):
            org = o.get(side + "_org") or ""
            try:
                inn = org_field(self.conn, org, "inn")
            except Exception:
                inn = ""
            block(title, [
                ("Организация", org),
                ("ИНН", inn),
                ("Адрес", o.get(side + "_addr")),
                ("Контакт", o.get(side + "_contact")),
                ("Телефон", o.get(side + "_phone")),
            ])

        ws.cell(row, 1, "ГРУЗОВЫЕ МЕСТА").font = bold
        ws.cell(row, 1).fill = yellow
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        row += 1
        head = ["№", "Наименование", "ВЕС кг", "ДЛИННА м", "ШИРИНА м",
                "ВЫСОТА м", "ОБЪЁМ м³", "Примечание"]
        for i, h in enumerate(head, start=1):
            c = ws.cell(row, i, h)
            c.font = bold
            c.fill = yellow
            c.border = box
            c.alignment = Alignment(horizontal="center", wrap_text=True)
        row += 1
        tw = tl = mxw = mxh = tv = 0.0
        for n, it in enumerate(items, start=1):
            l, w, h = num(it.get("length")), num(it.get("width")), num(it.get("height"))
            v = l * w * h
            vals = [n, it.get("name") or "", num(it.get("weight")), l, w, h,
                    round(v, 5), it.get("note") or ""]
            for i, val in enumerate(vals, start=1):
                c = ws.cell(row, i, val)
                c.border = box
                if i in (3, 4, 5, 6, 7):
                    c.number_format = "0.####"
                if i in (2, 8):
                    c.alignment = wrap
            tw += num(it.get("weight")); tl += l; tv += v
            mxw = max(mxw, w); mxh = max(mxh, h)
            row += 1
        ws.cell(row, 2, "ИТОГО").font = bold
        for i, val in ((3, tw), (4, tl), (5, mxw), (6, mxh), (7, round(tv, 5))):
            c = ws.cell(row, i, val)
            c.font = bold
            c.number_format = "0.####"
        ws.cell(row, 8, "мест: %d" % len(items)).font = bold
        for c in ws[row]:
            c.fill = yellow
        row += 2
        for lab, key in (("Комментарии", "note"), ("Комментарии для водителя", "driver_note")):
            if o.get(key):
                ws.cell(row, 1, lab).font = bold
                row += 1
                c = ws.cell(row, 1, o.get(key))
                c.alignment = wrap
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
                ws.row_dimensions[row].height = 45
                row += 2
        for col, w in (("A", 26), ("B", 42), ("C", 12), ("D", 12),
                       ("E", 12), ("F", 12), ("G", 13), ("H", 40)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"
        tag = pdate(o.get("ship_date")) or pdate(o.get("order_date")) or TODAY()
        name = re.sub(r'[<>:"/\\|?*]', "-", "Водитель и груз_%s_%s.xlsx" % (o["id"], tag))
        path = os.path.join(folder, name)
        try:
            wb.save(path)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
            return
        if messagebox.askyesno("Файл сохранён",
                               path + "\n\nМест: %d · вес %s кг" % (len(items), fmt(tw)) +
                               "\n\nОткрыть файл?", parent=self):
            try:
                os.startfile(path)
            except Exception:
                pass
