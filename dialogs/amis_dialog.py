# -*- coding: utf-8 -*-
"""ПЕРЕДАНО В АМИС: рейсы и номенклатура, связь по дате, импорт, печать в Word."""
import os
import re
import zipfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date
TV_LABELS = {
    "id": "Код", "code": "Код", "num": "№", "date": "Дата", "trip_date": "Дата",
    "brought": "Привез", "driver": "Привез", "delivered_by": "Привез",
    "received": "Получил", "receiver": "Получил", "got": "Получил",
    "document": "Документ", "doc": "Документ", "note": "Примечание",
    "comment": "Примечание", "project": "Проект", "project_name": "Проект",
    "article": "Артикул", "name": "Наименование", "qty": "Кол-во",
    "quantity": "Кол-во", "written_off": "Списан", "supplier": "Поставщик",
    "manufacturer": "Производитель", "unit": "Ед.", "price": "Цена",
}
TV_HIDE = ("project", "project_name", "proj")


def fix_tv(tv):
    """Шапка видима, подписи восстановлены, столбец Проекта скрыт."""
    try:
        st = ttk.Style()
        st.configure("Treeview.Heading", foreground="#000000", background="#f0f0f0",
                     padding=(6, 10, 6, 10), font=("Arial", 9, "bold"))
    except Exception:
        pass
    try:
        tv.configure(show="headings")
    except Exception:
        pass
    try:
        cols = list(tv["columns"])
    except Exception:
        return
    for c in cols:
        try:
            if not str(tv.heading(c).get("text") or "").strip():
                tv.heading(c, text=TV_LABELS.get(str(c), str(c)))
        except Exception:
            pass
        if str(c) in TV_HIDE:
            try:
                tv.column(c, width=0, minwidth=0, stretch=False)
            except Exception:
                pass
def setw(w, v):
    """Универсальная установка значения: Combobox / Entry / Text / Variable."""
    v = "" if v is None else str(v)
    if hasattr(w, "set"):
        try:
            w.set(v)
            return
        except Exception:
            pass
    try:
        cls = w.winfo_class()
    except Exception:
        cls = ""
    st = ""
    try:
        st = str(w.cget("state"))
    except Exception:
        pass
    if st in ("readonly", "disabled"):
        try:
            w.configure(state="normal")
        except Exception:
            pass
    try:
        if cls == "Text":
            w.delete("1.0", "end")
            w.insert("1.0", v)
        else:
            w.delete(0, "end")
            w.insert(0, v)
    finally:
        if st in ("readonly", "disabled"):
            try:
                w.configure(state=st)
            except Exception:
                pass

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
    for f in (DFMT, "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d",
              "%m/%d/%y", "%m/%d/%Y", "%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y"):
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


def cols_of(conn, t):
    try:
        return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)}
    except Exception:
        return set()


def pick(cols, *names):
    for n in names:
        if n in cols:
            return n
    return None


def dkey(v):
    """Ключ сортировки: настоящая дата из дд-мм-гг (пустые — в конец)."""
    s = pdate(v)
    try:
        return datetime.strptime(s, DFMT).date()
    except Exception:
        return date.min


SCHEMA = [
    ("amis_trips", """trip_date TEXT DEFAULT '', comment TEXT DEFAULT '',
        brought_by TEXT DEFAULT '', received_by TEXT DEFAULT '', document TEXT DEFAULT '',
        project_name TEXT DEFAULT '', updated_at TEXT DEFAULT ''"""),
    ("amis_items", """trip_date TEXT DEFAULT '', project_name TEXT DEFAULT '',
        article TEXT DEFAULT '', name TEXT DEFAULT '', qty REAL DEFAULT 0,
        written_off INTEGER DEFAULT 0, supplier TEXT DEFAULT '', manufacturer TEXT DEFAULT '',
        source TEXT DEFAULT '', source_id INTEGER DEFAULT 0, updated_at TEXT DEFAULT ''"""),
]

TCOLS = [("id", "Код", 55), ("trip_date", "Дата", 92), ("project_name", "Проект", 190),
         ("brought_by", "Привез", 235), ("received_by", "Получил", 225),
         ("document", "Документ", 175), ("comment", "Комментарий", 520)]
ICOLS = [("id", "Код", 55), ("trip_date", "Дата", 88), ("project_name", "Проект", 195),
         ("article", "Артикул", 180), ("name", "Наименование", 430),
         ("qty", "Кол-во", 80), ("written_off", "Списан", 78),
         ("supplier", "Поставщик", 265), ("manufacturer", "Производитель", 160)]
TEDIT = {"trip_date", "brought_by", "received_by", "document", "comment", "project_name"}
IEDIT = {"trip_date", "project_name", "article", "name", "qty", "written_off",
         "supplier", "manufacturer"}

# Код скрыт в верхней таблице; Код и Дата — в нижней (видны в заголовке и подписи)
TVIS = [k for k, _, _ in TCOLS if k != "id"]
IVIS = [k for k, _, _ in ICOLS if k not in ("id", "trip_date")]


def ensure(conn):
    for t, c in SCHEMA:
        conn.execute("CREATE TABLE IF NOT EXISTS %s (id INTEGER PRIMARY KEY AUTOINCREMENT, %s)" % (t, c))
    conn.commit()
    n = 0
    for r in conn.execute("SELECT id,trip_date FROM amis_trips").fetchall():
        d = pdate(r["trip_date"])
        if d != r["trip_date"]:
            conn.execute("UPDATE amis_trips SET trip_date=? WHERE id=?", (d, r["id"])); n += 1
    for r in conn.execute("SELECT id,trip_date FROM amis_items").fetchall():
        d = pdate(r["trip_date"])
        if d != r["trip_date"]:
            conn.execute("UPDATE amis_items SET trip_date=? WHERE id=?", (d, r["id"])); n += 1
    if n:
        conn.commit()
    return n


def rows(conn, table, where="", args=(), order="id"):
    sql = "SELECT * FROM %s" % table
    if where:
        sql += " WHERE " + where
    return [dict(r) for r in conn.execute(sql + " ORDER BY " + order, args)]


def distinct(conn, table, col, *alts):
    """Значения колонки. Нет таблицы/колонки — пустой список, без исключения."""
    cols = cols_of(conn, table)
    if not cols:
        return []
    low = {c.lower(): c for c in cols}
    real = None
    for c in (col,) + alts:
        if c.lower() in low:
            real = low[c.lower()]
            break
    if real is None:
        for c in cols:
            if c.lower() in ("name", "title", "nomenclature", "project_name",
                             "supplier_name", "manufacturer_name", "value"):
                real = c
                break
    if real is None:
        return []
    out = []
    try:
        sql = ('SELECT DISTINCT "%s" AS v FROM "%s" WHERE "%s" IS NOT NULL '
               'AND "%s" != \'\' ORDER BY 1' % (real, table, real, real))
        for r in conn.execute(sql):
            v = (r["v"] or "").strip()
            if v and v not in out:
                out.append(v)
    except Exception:
        return []
    return out


def add_dir_value(conn, key, value):
    """Добавляет значение в справочник, подстраиваясь под имя колонки."""
    table = {"supplier": "suppliers", "manufacturer": "manufacturers",
             "project_name": "projects"}.get(key)
    if not table or not value:
        return False
    cols = cols_of(conn, table)
    if not cols:
        return False
    col = None
    for c in ("name", "project_name", "title", "supplier_name", "manufacturer_name"):
        if c in cols:
            col = c
            break
    if col is None:
        return False
    try:
        conn.execute('INSERT OR IGNORE INTO "%s" ("%s") VALUES (?)' % (table, col), (value,))
        conn.commit()
        return True
    except Exception:
        return False


def find_file(name):
    home = os.path.expanduser("~")
    dirs = [r"F:\Basa_project", os.getcwd(),
            os.path.join(home, "Downloads"), os.path.join(home, "Загрузки"),
            os.path.join(home, "Desktop"), os.path.join(home, "Рабочий стол"),
            os.path.join(home, "Documents"), os.path.join(home, "Документы"),
            os.path.join(home, "OneDrive", "Desktop"), os.environ.get("TEMP", "")]
    for d in dirs:
        if d and os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    for d in dirs[2:9]:
        if not d or not os.path.isdir(d):
            continue
        base = d.rstrip(os.sep).count(os.sep)
        for root, subs, files in os.walk(d):
            if name in files:
                return os.path.join(root, name)
            if root.count(os.sep) - base >= 2:
                subs[:] = []
    return None


def import_excel(conn, trips_path, items_path, log=print):
    import openpyxl
    ensure(conn)
    nt = ni = 0
    if trips_path and os.path.isfile(trips_path):
        ws = openpyxl.load_workbook(trips_path, data_only=True).worksheets[0]
        for row in ws.values:
            c = [("" if x is None else str(x).strip()) for x in row]
            if not c or not c[0] or c[0].lower() == "код":
                continue
            try:
                code = int(num(c[0]))
            except Exception:
                continue
            g = lambda i: c[i] if i < len(c) else ""
            rec = {"trip_date": pdate(g(1)), "comment": g(2), "brought_by": g(3),
                   "received_by": g(4), "document": g(5),
                   "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            if conn.execute("SELECT id FROM amis_trips WHERE id=?", (code,)).fetchone():
                conn.execute("UPDATE amis_trips SET %s WHERE id=?" % ",".join(
                    k + "=?" for k in rec), list(rec.values()) + [code])
            else:
                k = ["id"] + list(rec)
                conn.execute("INSERT INTO amis_trips (%s) VALUES (%s)" % (
                    ",".join(k), ",".join("?" for _ in k)), [code] + list(rec.values()))
            nt += 1
        conn.commit()
        log("рейсов: %d" % nt)
    if items_path and os.path.isfile(items_path):
        ws = openpyxl.load_workbook(items_path, data_only=True).worksheets[0]
        for row in ws.values:
            c = [("" if x is None else str(x).strip()) for x in row]
            if len(c) < 5 or not c[0] or c[0].lower() == "код":
                continue
            try:
                code = int(num(c[0]))
            except Exception:
                continue
            g = lambda i: c[i] if i < len(c) else ""
            wo = 1 if g(6).strip().upper() in ("TRUE", "1", "ДА", "YES", "ИСТИНА") else 0
            rec = {"trip_date": pdate(g(1)), "project_name": g(2), "article": g(3),
                   "name": g(4), "qty": num(g(5)), "written_off": wo,
                   "supplier": g(7), "manufacturer": g(8), "source": "excel", "source_id": 0,
                   "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            if conn.execute("SELECT id FROM amis_items WHERE id=?", (code,)).fetchone():
                conn.execute("UPDATE amis_items SET %s WHERE id=?" % ",".join(
                    k + "=?" for k in rec), list(rec.values()) + [code])
            else:
                k = ["id"] + list(rec)
                conn.execute("INSERT INTO amis_items (%s) VALUES (%s)" % (
                    ",".join(k), ",".join("?" for _ in k)), [code] + list(rec.values()))
            ni += 1
        conn.commit()
        log("позиций: %d" % ni)
    return nt, ni


# ======================= Word =======================
WNS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _esc(s):
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(t, bold=False, size=20):
    rpr = '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
    if bold:
        rpr += "<w:b/>"
    rpr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>' % (size, size)
    out = ""
    for i, x in enumerate(str(t).split("\n")):
        if i:
            out += "<w:br/>"
        out += '<w:t xml:space="preserve">%s</w:t>' % _esc(x)
    return "<w:r>%s%s</w:r>" % (rpr, out)


def _para(t="", bold=False, size=20, align=None, before=0, after=40):
    p = "<w:pPr>"
    if align:
        p += '<w:jc w:val="%s"/>' % align
    p += '<w:spacing w:before="%d" w:after="%d"/></w:pPr>' % (before, after)
    return "<w:p>%s%s</w:p>" % (p, _run(t, bold, size) if t != "" else "")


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
            tp = '<w:tcPr><w:tcW w:w="%d" w:type="dxa"/>' % w
            if hd:
                tp += '<w:shd w:val="clear" w:color="auto" w:fill="EFEFEF"/>'
            tp += '<w:vAlign w:val="center"/></w:tcPr>'
            tcs += "<w:tc>%s%s</w:tc>" % (tp, _para(v, hd, 18, "center" if hd else None, after=20))
        trs += "<w:tr>%s</w:tr>" % tcs
    return "<w:tbl>%s%s%s</w:tbl>" % (pr, grid, trs)


def build_amis_docx(path, trip, items):
    body = [_para("ПЕРЕДАНО В АМИС", bold=True, size=32, align="center", after=180)]
    body.append(_table([("Код", trip.get("id")), ("Дата", trip.get("trip_date")),
                        ("Привез", trip.get("brought_by")), ("Получил", trip.get("received_by")),
                        ("Документ", trip.get("document")),
], [2400, 7100]))
    if trip.get("comment"):
        body.append(_para("Комментарий", bold=True, size=22, before=140, after=40))
        body.append(_para(trip.get("comment"), size=20))
    body.append(_para("НОМЕНКЛАТУРА", bold=True, size=24, before=180, after=60))
    data = [["Проект", "Артикул", "Наименование", "Кол-во", "Списан", "Поставщик", "Производитель"]]
    tq = 0.0
    nw = 0
    for it in items:
        tq += num(it.get("qty"))
        if it.get("written_off"):
            nw += 1
        data.append([it.get("project_name"), it.get("article"), it.get("name"),
                     fmt(it.get("qty")), "да" if it.get("written_off") else "нет",
                     it.get("supplier"), it.get("manufacturer")])
    if len(data) == 1:
        data.append(["— позиций нет —", "", "", "", "", "", ""])
    body.append(_table(data, [1500, 1400, 3000, 700, 700, 1600, 1100], borders=True, header=True))
    body.append(_para('Итого: позиций %d · количество %s' % (len(items), fmt(tq)),
                      bold=True, size=20, before=120))
    body.append(_para("Подпись привёз: ____________________    Подпись получил: ____________________",
                      size=20, before=280))
    sect = ('<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
            '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
            '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="850" '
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
    dr = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
          '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
          '</Relationships>')
    st = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:styles %s><w:docDefaults><w:rPrDefault><w:rPr>'
          '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
          '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:rPrDefault>'
          '<w:pPrDefault><w:pPr><w:spacing w:after="40" w:line="240" w:lineRule="auto"/>'
          '</w:pPr></w:pPrDefault></w:docDefaults>'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
          '<w:name w:val="Normal"/><w:qFormat/></w:style></w:styles>' % WNS)
    ft = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:ftr %s><w:p><w:pPr><w:jc w:val="right"/></w:pPr>'
          '<w:r><w:t xml:space="preserve">Стр. </w:t></w:r>'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>PAGE</w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
          '<w:r><w:t xml:space="preserve"> из </w:t></w:r>'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>NUMPAGES</w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>' % WNS)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", dr)
        z.writestr("word/styles.xml", st)
        z.writestr("word/footer1.xml", ft)
    return path


# ======================= выбор из Закупок / Заказов =======================
def sp_tables(conn):
    try:
        return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    except Exception:
        return []


def sp_cols(conn, t):
    try:
        return [r[1] for r in conn.execute('PRAGMA table_info("%s")' % t)]
    except Exception:
        return []


def sp_first(cols, *names):
    low = {c.lower(): c for c in cols}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return None


def sp_like(cols, *subs):
    for x in subs:
        for c in cols:
            if x.lower() in c.lower():
                return c
    return None


def _proj_expr(alias, cols):
    c = sp_first(cols, "project_name", "project")
    if c:
        return 'IFNULL(%s."%s",\'\')' % (alias, c)
    c = sp_first(cols, "project_id")
    if c:
        return "IFNULL((SELECT name FROM projects WHERE id=%s.%s),'')" % (alias, c)
    return "''"


def _ship_expr(alias, cols):
    n = sp_first(cols, "number", "batch_number", "shipment_number", "name", "title", "batch")
    inv = sp_first(cols, "invoice", "invoice_number", "inv_number")
    parts = []
    if n:
        parts.append('%s."%s"' % (alias, n))
    if inv:
        parts.append('%s."%s"' % (alias, inv))
    if not parts:
        return ("'№' || %s.id" % alias) if "id" in cols else "''"
    return "TRIM(%s)" % " || ' · ' || ".join("IFNULL(%s,'')" % p for p in parts)


def _sp_query(conn, it, pt, fk, ic, pc, doc_expr, source):
    n = sp_first(ic, "name", "nomenclature", "title", "description")
    if not n:
        return [], "нет колонки наименования"
    a = sp_first(ic, "article", "art", "articul", "sku", "part_number", "code")
    q = sp_first(ic, "quantity", "qty", "count", "amount")
    man = sp_first(ic, "manufacturer", "brand", "producer")
    sup_i = sp_first(ic, "supplier", "supplier_name", "vendor")
    sup_p = sp_first(pc, "supplier", "supplier_name", "vendor") if pc else None
    sup = ('IFNULL(i."%s",\'\')' % sup_i) if sup_i else (
        ('IFNULL(s."%s",\'\')' % sup_p) if sup_p else "''")
    mene = ('IFNULL(i."%s",\'\')' % man) if man else "''"
    party = "COALESCE(NULLIF(%s,''), %s)" % (sup, mene)
    proj = _proj_expr("i", ic)
    if proj == "''" and pc:
        proj = _proj_expr("s", pc)
    ship = _ship_expr("s", pc) if pc else _ship_expr("i", ic)
    sql = ('SELECT i.id AS id, %s AS proj, %s AS shipment, %s AS party, %s AS article, '
           'IFNULL(i."%s",\'\') AS name, %s AS qty, %s AS doc, %s AS sup, %s AS man '
           'FROM "%s" i'
           % (proj, ship, party, ('IFNULL(i."%s",\'\')' % a) if a else "''", n,
              ('i."%s"' % q) if q else "0", doc_expr, sup, mene, it))
    if pc and fk:
        sql += ' LEFT JOIN "%s" s ON s.id = i."%s"' % (pt, fk)
    sql += " ORDER BY i.id DESC"
    try:
        out = []
        for r in conn.execute(sql):
            d = dict(r)
            out.append({"proj": d["proj"] or "", "shipment": d["shipment"] or "",
                        "party": d["party"] or "", "article": d["article"] or "",
                        "name": d["name"] or "", "qty": num(d["qty"]), "doc": d["doc"] or "",
                        "supplier": d["sup"] or "", "manufacturer": d["man"] or "",
                        "source": source, "id": d["id"]})
        return out, ""
    except Exception as e:
        return [], str(e)


def sp_load_purchases(conn):
    """Позиции Закупок Россия: схема определяется автоматически."""
    tabs = sp_tables(conn)
    if not tabs:
        return [], "база недоступна"
    tried = []
    pairs = [("purchase_spec_items", "purchase_specifications"),
             ("purchase_spec_items", "purchase_specs"),
             ("purchase_spec_items", "purchase_spec"),
             ("purchase_spec_positions", "purchase_specifications"),
             ("purchase_items", "purchases"),
             ("purchase_positions", "purchases")]
    for it, pt in pairs:
        if it not in tabs:
            continue
        ic = sp_cols(conn, it)
        pc = sp_cols(conn, pt) if pt in tabs else []
        fk = None
        if pc:
            fk = sp_first(ic, "spec_id", "specification_id", "purchase_spec_id",
                          "purchase_id", "parent_id", "batch_id") or sp_like(ic, "spec_id")
        doc = "'Счёт №' || IFNULL(s.id, i.id)" if (pc and fk) else "'Счёт №' || i.id"
        res, err = _sp_query(conn, it, pt if pc else None, fk, ic, pc, doc, "purchase")
        if res:
            return res, ""
        tried.append("%s (%s)" % (it, err or "0 строк"))
    for it in tabs:
        low = it.lower()
        if "purchase" not in low and "zakup" not in low:
            continue
        ic = sp_cols(conn, it)
        if not sp_first(ic, "name", "nomenclature", "title"):
            continue
        pt, pc, fk = None, [], None
        for cand in tabs:
            cl = cand.lower()
            if cand != it and "purchase" in cl and ("spec" in cl or "batch" in cl):
                pt = cand
                pc = sp_cols(conn, cand)
                fk = sp_first(ic, "spec_id", "purchase_spec_id", "purchase_id",
                              "parent_id") or sp_like(ic, "spec_id")
                break
        doc = "'Счёт №' || IFNULL(s.id, i.id)" if (pc and fk) else "'Счёт №' || i.id"
        res, err = _sp_query(conn, it, pt, fk, ic, pc, doc, "purchase")
        if res:
            return res, ""
        tried.append("%s (%s)" % (it, err or "0 строк"))
    cand = [t for t in tabs if "purchase" in t.lower()]
    return [], ("позиции закупок не найдены. Таблицы: " + (", ".join(cand) or "нет") +
                ("; попытки: " + "; ".join(tried[:3]) if tried else ""))


def sp_load_orders(conn):
    tabs = sp_tables(conn)
    if "orders" not in tabs:
        return [], "нет таблицы orders"
    oc = sp_cols(conn, "orders")
    bt = None
    for c in ("order_batches", "batches", "order_batch", "shipments", "supplies", "deliveries"):
        if c in tabs:
            bt = c
            break
    fk = sp_first(oc, "order_batch_id", "batch_id", "shipment_id", "supply_id", "delivery_id")
    bc = sp_cols(conn, bt) if bt else []
    if not fk or not bc:
        bt, bc, fk = None, [], None
    doc = ("'Заказ №' || IFNULL(i.\"%s\", i.id)" % fk) if fk else "'Заказ №' || i.id"
    return _sp_query(conn, "orders", bt, fk, oc, bc, doc, "orders")


class SourcePicker(tk.Toplevel):
    """Подтягивание позиций: фильтр по проекту, поиск, столбец Поставка, мультивыбор."""

    COLS = [("proj", "Проект", 170), ("shipment", "Поставка", 155),
            ("party", "Поставщик / Производитель", 215), ("article", "Артикул", 155),
            ("name", "Наименование", 355), ("qty", "Кол-во", 72), ("doc", "Документ", 140)]

    def __init__(self, parent, conn, trip_date, on_add, project=""):
        super().__init__(parent)
        self.conn, self.trip_date, self.on_add = conn, trip_date, on_add
        self.title("Подтянуть позиции · дата рейса " + (trip_date or "—"))
        self.geometry("1440x740")
        self.transient(parent)
        self.views = {}

        st = ttk.Style(self)
        st.configure("Sp.Treeview", rowheight=25)
        st.configure("Sp.Treeview.Heading", padding=(5, 8, 5, 8), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        ttk.Label(bar, text="Проект:").pack(side=tk.LEFT)
        self.c_proj = ttk.Combobox(bar, width=30, state="readonly")
        self.c_proj.pack(side=tk.LEFT, padx=(4, 14))
        self.c_proj.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT)
        self.e_find = ttk.Entry(bar, width=38); self.e_find.pack(side=tk.LEFT, padx=6)
        self.e_find.bind("<KeyRelease>", lambda e: self.apply_filters())
        ttk.Button(bar, text="Сбросить", command=self.reset).pack(side=tk.LEFT, padx=4)
        self.total = ttk.Label(bar, text="", foreground="#0a58ca"); self.total.pack(side=tk.RIGHT)

        self.nb = ttk.Notebook(self); self.nb.pack(fill="both", expand=True, padx=10, pady=4)
        for key, title, loader in (("purchase", "Закупки Россия", sp_load_purchases),
                                   ("orders", "Заказы", sp_load_orders)):
            f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="  " + title + "  ")
            tv = ttk.Treeview(f, columns=[c[0] for c in self.COLS], show="headings",
                              selectmode="extended", style="Sp.Treeview")
            try:
                fix_tv(tv)
            except Exception:
                pass
            for k, t, w in self.COLS:
                tv.heading(k, text=t)
                tv.column(k, width=w, anchor="e" if k == "qty" else "w")
            vs = ttk.Scrollbar(f, orient=tk.VERTICAL, command=tv.yview)
            hs = ttk.Scrollbar(f, orient=tk.HORIZONTAL, command=tv.xview)
            tv.configure(yscroll=vs.set, xscroll=hs.set)
            tv.grid(row=0, column=0, sticky="nsew")
            vs.grid(row=0, column=1, sticky="ns")
            hs.grid(row=1, column=0, sticky="ew")
            f.grid_rowconfigure(0, weight=1); f.grid_columnconfigure(0, weight=1)
            info = ttk.Label(f, text="", foreground="#b02a37", justify="left", wraplength=1300)
            info.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
            tv.bind("<Double-1>", lambda e, k=key: self.add_one(k))
            data, err = loader(self.conn)
            self.views[key] = {"tv": tv, "data": data, "info": info, "err": err, "title": title}

        bot = ttk.Frame(self, padding=(10, 4, 10, 10)); bot.pack(fill="x")
        ttk.Button(bot, text="Добавить выбранные в рейс", command=self.add).pack(side=tk.LEFT, padx=3)
        ttk.Button(bot, text="Выбрать всё в вкладке", command=self.select_all).pack(side=tk.LEFT, padx=3)
        ttk.Button(bot, text="Снять выделение", command=self.clear_sel).pack(side=tk.LEFT, padx=3)
        ttk.Label(bot, foreground="gray",
                  text="Ctrl+клик — несколько · двойной клик — добавить строку сразу").pack(side=tk.LEFT, padx=10)
        ttk.Button(bot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())

        projs = set()
        for r in rows(self.conn, "projects"):
            if r.get("name"):
                projs.add(r["name"])
        for v in self.views.values():
            for d in v["data"]:
                if d["proj"]:
                    projs.add(d["proj"])
        vals = ["Все проекты"] + sorted(projs, key=str.lower)
        self.c_proj["values"] = vals
        self.c_proj.set(project if project in vals else "Все проекты")
        self.apply_filters()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reset(self):
        self.c_proj.set("Все проекты")
        self.e_find.delete(0, tk.END)
        self.apply_filters()

    def cur_key(self):
        i = self.nb.index(self.nb.select())
        return ("purchase", "orders")[i]

    def apply_filters(self):
        proj = self.c_proj.get()
        q = (self.e_find.get() or "").strip().lower()
        shown_all = 0
        for key, v in self.views.items():
            tv = v["tv"]
            for i in tv.get_children():
                tv.delete(i)
            n = 0
            for idx, d in enumerate(v["data"]):
                if proj and proj != "Все проекты" and d["proj"] != proj:
                    continue
                if q and q not in " ".join(str(x) for x in d.values()).lower():
                    continue
                tv.insert("", tk.END, iid=str(idx), values=(
                    d["proj"], d["shipment"], d["party"], d["article"],
                    d["name"], fmt(d["qty"]), d["doc"]))
                n += 1
            shown_all += n
            if v["err"] and not v["data"]:
                v["info"].config(text="⚠ " + v["err"], foreground="#b02a37")
            elif n == 0 and v["data"]:
                v["info"].config(text="Под текущий фильтр ничего не подходит — нажмите «Сбросить».",
                                 foreground="#b8860b")
            else:
                v["info"].config(text="")
            self.nb.tab(self.nb.index(0) if key == "purchase" else self.nb.index(1),
                        text="  %s (%d)  " % (v["title"], n))
        self.total.config(text="показано строк: %d" % shown_all)

    def select_all(self):
        v = self.views[self.cur_key()]
        v["tv"].selection_set(v["tv"].get_children())

    def clear_sel(self):
        for v in self.views.values():
            v["tv"].selection_remove(v["tv"].get_children())

    def add_one(self, key):
        v = self.views[key]
        sel = v["tv"].selection()
        if not sel:
            return
        self.on_add(v["data"][int(sel[0])])
        messagebox.showinfo("Добавлено", "Позиция добавлена в рейс за %s" % self.trip_date, parent=self)
        self.destroy()

    def add(self):
        total = 0
        for v in self.views.values():
            for iid in v["tv"].selection():
                self.on_add(v["data"][int(iid)])
                total += 1
        if total:
            messagebox.showinfo("Готово", "Добавлено позиций: %d" % total, parent=self)
            self.destroy()
        else:
            messagebox.showwarning("Внимание", "Выберите строки (Ctrl+клик)", parent=self)


# ======================= главное окно =======================
class AmisDialog(tk.Toplevel):

    def open_files(self, tid=None, parent=None):
        """Файлы рейса: добавление, просмотр, удаление."""
        rid = tid if tid is not None else getattr(self, "_tid", None)
        host = parent or self
        if rid is None:
            messagebox.showwarning("Внимание", "Выберите рейс в таблице", parent=host)
            return
        try:
            from dialogs.item_files_dialog import ItemFilesDialog
        except ImportError as e:
            messagebox.showerror("Файлы", "Модуль вложений недоступен:\n%s" % e, parent=host)
            return
        t = {}
        try:
            t = self.trip(rid) or {}
        except Exception:
            pass
        title = "Рейс №%s · %s" % (rid, pdate(t.get("trip_date")))
        proj = t.get("project_name") or getattr(self, "project", "") or ""
        try:
            ItemFilesDialog(host, self.db, "amis_trip", rid, title=title, project_name=proj)
        except Exception as e:
            messagebox.showerror("Файлы", str(e), parent=host)
            return
        try:
            self.reload()
        except Exception:
            pass

    def files_of(self, rid):
        try:
            return self.db.files_count("amis_trip", rid)
        except Exception:
            return 0
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.project, self.app = db, db.conn, project or "", app
        self.title("ПЕРЕДАНО В АМИС")
        self.geometry("1660x880"); self.transient(parent)
        ensure(self.conn)
        self._ed = None
        self._tid = None
        st = ttk.Style(self)
        st.configure("Am.Treeview", rowheight=27, background="#ffffff",
                     fieldbackground="#ffffff", foreground="#12222f", borderwidth=0)
        st.configure("Am.Treeview.Heading", padding=(6, 9, 6, 9), font=("Arial", 9, "bold"),
                     background="#0f2233", foreground="#ffffff", relief="flat")
        st.map("Am.Treeview.Heading", background=[("active", "#1b3b55")])
        st.map("Am.Treeview", background=[("selected", "#0a6ed1")],
               foreground=[("selected", "#ffffff")])
        st.configure("Am.Vertical.TScrollbar", troughcolor="#e6edf3",
                     background="#8fa6b8", bordercolor="#e6edf3",
                     arrowcolor="#0f2233", width=13)
        st.map("Am.Vertical.TScrollbar", background=[("active", "#0a6ed1")])
        st.configure("Am.Horizontal.TScrollbar", troughcolor="#e6edf3",
                     background="#8fa6b8", bordercolor="#e6edf3",
                     arrowcolor="#0f2233", width=13)
        st.map("Am.Horizontal.TScrollbar", background=[("active", "#0a6ed1")])

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить рейс", self.add_trip), ("Редактировать", self.edit_trip),
                     ("Распечатать", self.print_trip), ("Файл", self.open_files), ("Дублировать", self.dup_trip),
                     ("Удалить рейс", self.del_trip),
                     ("Из Закупок Россия / Заказов", self.from_source),
                     ("Добавить позицию", self.add_item), ("Удалить позицию", self.del_item),
                     ("Импорт Excel", self.do_import), ("Экспорт", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=2)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Рейсы · двойной клик по ячейке — правка · даты дд-мм-гг · жёлтая строка — проект не указан", padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in TCOLS],
                                 displaycolumns=TVIS, show="headings",
                                 height=11, style="Am.Treeview")
        try:
            fix_tv(self.tree)
        except Exception:
            pass
        for k, t, w in TCOLS:
            self.tree.heading(k, text=t); self.tree.column(k, width=w, anchor="w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview,
                           style="Am.Vertical.TScrollbar")
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview,
                           style="Am.Horizontal.TScrollbar")
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns"); hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda e: self.cell(self.tree, TVIS, "amis_trips", TEDIT, e))
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit_trip())

        self.bot = ttk.LabelFrame(self, text="Номенклатура — связь по ДАТЕ", padding=6)
        self.bot.pack(fill="both", expand=True, padx=10, pady=4)
        bb = ttk.Frame(self.bot)
        bb.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.v_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(bb, text="Показать все позиции (без фильтра по дате)", variable=self.v_all,
                        command=self.reload_items).pack(side=tk.LEFT)
        self.sum = ttk.Label(bb, text="", foreground="#0a58ca"); self.sum.pack(side=tk.RIGHT)
        self.itree = ttk.Treeview(self.bot, columns=[c[0] for c in ICOLS],
                                  displaycolumns=IVIS, show="headings",
                                  height=10, style="Am.Treeview")
        try:
            fix_tv(self.itree)
        except Exception:
            pass
        for k, t, w in ICOLS:
            self.itree.heading(k, text=t)
            self.itree.column(k, width=w, anchor="e" if k == "qty" else "w")
        vs2 = ttk.Scrollbar(self.bot, orient=tk.VERTICAL, command=self.itree.yview,
                            style="Am.Vertical.TScrollbar")
        hs2 = ttk.Scrollbar(self.bot, orient=tk.HORIZONTAL, command=self.itree.xview,
                            style="Am.Horizontal.TScrollbar")
        self.itree.configure(yscroll=vs2.set, xscroll=hs2.set)
        self.itree.grid(row=1, column=0, sticky="nsew")
        vs2.grid(row=1, column=1, sticky="ns"); hs2.grid(row=2, column=0, sticky="ew")
        self.bot.grid_rowconfigure(1, weight=1); self.bot.grid_columnconfigure(0, weight=1)
        self.itree.tag_configure("wo", background="#e8f0fe")
        self.itree.tag_configure("odd", background="#f7fafc")
        self.tree.tag_configure("odd", background="#f7fafc")
        self.tree.tag_configure("noproj", background="#fff6e5")
        self.itree.bind("<Double-1>", lambda e: self.cell(self.itree, IVIS, "amis_items", IEDIT, e))

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333"); self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    # ---------- данные ----------
    def trips(self):
        rs = rows(self.conn, "amis_trips")
        rs.sort(key=lambda r: (dkey(r.get("trip_date")), r["id"]), reverse=True)
        return rs

    def trip(self, tid):
        r = self.conn.execute("SELECT * FROM amis_trips WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None

    def cur_date(self):
        t = self.trip(self._tid) if self._tid else None
        return (t or {}).get("trip_date") or ""

    def items(self):
        if self.v_all.get() or not self.cur_date():
            return rows(self.conn, "amis_items", order="id")
        return rows(self.conn, "amis_items", "trip_date=?", (self.cur_date(),))

    def reload(self):
        self.kill()
        for i in self.tree.get_children():
            self.tree.delete(i)
        data = self.trips()
        for n, r in enumerate(data):
            vals = []
            for k, _, _ in TCOLS:
                v = r.get(k, "")
                vals.append(pdate(v) if k == "trip_date" else ("" if v is None else v))
            if not str(r.get("project_name") or "").strip():
                tag = "noproj"
            else:
                tag = "odd" if n % 2 else ""
            self.tree.insert("", tk.END, iid=str(r["id"]), values=vals,
                             tags=(tag,) if tag else ())
        self.lbl.config(text="рейсов: %d · позиций: %d" % (
            len(data), self.conn.execute("SELECT COUNT(*) c FROM amis_items").fetchone()["c"]))
        if self._tid and self.tree.exists(str(self._tid)):
            self.tree.selection_set(str(self._tid))
        elif data:
            self._tid = data[0]["id"]
            self.tree.selection_set(str(self._tid))
        self.reload_items()

    def reload_items(self):
        for i in self.itree.get_children():
            self.itree.delete(i)
        d = self.cur_date()
        self.bot.config(text="Номенклатура рейса за %s — связь по ДАТЕ" % (d or "—"))
        rs = self.items()
        tq = 0.0
        nw = 0
        for n, r in enumerate(rs):
            vals = []
            for k, _, _ in ICOLS:
                v = r.get(k, "")
                if k == "trip_date":
                    vals.append(pdate(v))
                elif k == "qty":
                    vals.append(fmt(v))
                elif k == "written_off":
                    vals.append("да" if v else "нет")
                else:
                    vals.append("" if v is None else v)
            tag = "wo" if r.get("written_off") else ("odd" if n % 2 else "")
            self.itree.insert("", tk.END, iid=str(r["id"]), values=vals,
                              tags=(tag,) if tag else ())
            tq += num(r.get("qty"))
            nw += 1 if r.get("written_off") else 0
        self.sum.config(text='позиций: %d · количество: %s' % (len(rs), fmt(tq)))
        t = self.trip(self._tid) if self._tid else None
        if t:
            self.detail.config(text="Код %s · %s · проект: %s · привёз %s · получил %s · файлов: %d" % (
                t["id"], pdate(t["trip_date"]), t.get("project_name") or "не указан",
                t["brought_by"] or "—", t["received_by"] or "—", self.files_of(t["id"])))
        else:
            self.detail.config(text="")

    def pick(self, e=None):
        s = self.tree.selection()
        self._tid = int(s[0]) if s else None
        self.reload_items()

    def upd(self, table, rid, field, value):
        self.conn.execute("UPDATE %s SET %s=?, updated_at=? WHERE id=?" % (table, field),
                          (value, datetime.now().strftime("%d.%m.%Y %H:%M:%S"), rid))
        self.conn.commit()
        self.reload()
        for t in (self.tree, self.itree):
            if t.exists(str(rid)):
                t.selection_set(str(rid))

    # ---------- списки значений ----------
    def values_for(self, key):
        c = self.conn
        try:
            if key == "project_name":
                v = distinct(c, "projects", "name", "project_name", "title")
                for t in ("amis_items", "amis_trips", "orders", "tooling_items"):
                    for x in distinct(c, t, "project_name", "project"):
                        if x not in v:
                            v.append(x)
                return sorted(set(v), key=str.lower)
            if key == "brought_by":
                return sorted(set(distinct(c, "amis_trips", "brought_by") +
                                  distinct(c, "managers", "name", "fio", "full_name") +
                                  distinct(c, "transport_contacts", "name", "fio")), key=str.lower)
            if key == "received_by":
                return sorted(set(distinct(c, "amis_trips", "received_by") +
                                  distinct(c, "transport_contacts", "name", "fio") +
                                  distinct(c, "managers", "name", "fio", "full_name")), key=str.lower)
            if key == "document":
                return sorted(set(distinct(c, "amis_trips", "document")), key=str.lower)
            if key == "supplier":
                return sorted(set(distinct(c, "amis_items", "supplier") +
                                  distinct(c, "suppliers", "name", "supplier_name", "title") +
                                  distinct(c, "purchase_specifications", "supplier")), key=str.lower)
            if key == "manufacturer":
                return sorted(set(distinct(c, "amis_items", "manufacturer") +
                                  distinct(c, "manufacturers", "name", "manufacturer_name", "title") +
                                  distinct(c, "orders", "manufacturer")), key=str.lower)
            if key == "article":
                return sorted(set(distinct(c, "amis_items", "article") +
                                  distinct(c, "orders", "article", "art")), key=str.lower)
            if key == "name":
                return sorted(set(distinct(c, "amis_items", "name") +
                                  distinct(c, "nomenclature", "name", "nomenclature", "title") +
                                  distinct(c, "orders", "name", "nomenclature")), key=str.lower)
        except Exception:
            return []
        return []

    def kill(self):
        if self._ed is not None:
            try: self._ed.destroy()
            except Exception: pass
            self._ed = None

    def cell(self, tree, cols, table, allowed, e):
        if tree.identify_region(e.x, e.y) != "cell":
            return
        row = tree.identify_row(e.y); col = tree.identify_column(e.x)
        if not row or not col:
            return
        idx = int(col[1:]) - 1
        if idx < 0 or idx >= len(cols):
            return
        key = cols[idx]
        if key not in allowed:
            return
        box = tree.bbox(row, col)
        if not box:
            return
        x, y, w, h = box
        self.kill()
        rid = int(row)
        r = self.conn.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone()
        if not r:
            return
        rec = dict(r)
        if key in ("brought_by", "received_by", "supplier", "manufacturer",
                   "project_name", "article", "name", "written_off"):
            vals = ["да", "нет"] if key == "written_off" else self.values_for(key)
            fr = ttk.Frame(tree); fr.place(x=x, y=y, width=w, height=h)
            cb = ttk.Combobox(fr, values=vals)
            setw(cb, "да" if key == "written_off" and rec["written_off"] else
                   ("нет" if key == "written_off" else (rec.get(key) or "")))
            cb.pack(side=tk.LEFT, fill="both", expand=True)

            def plus():
                v = cb.get().strip()
                if not v:
                    return
                add_dir_value(self.conn, key, v)
                self.kill()
                self.upd(table, rid, key, v)

            def sel(ev=None):
                v = cb.get().strip()
                val = (1 if v == "да" else 0) if key == "written_off" else v
                self.kill(); self.upd(table, rid, key, val)

            if key != "written_off":
                ttk.Button(fr, text="+", width=2, command=plus).pack(side=tk.RIGHT)
            cb.focus_set()
            cb.bind("<<ComboboxSelected>>", sel)
            cb.bind("<Return>", sel)
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return
        ent = ttk.Entry(tree)
        cur = fmt(rec.get(key)) if key == "qty" else (
            pdate(rec.get(key)) if key == "trip_date" else str(rec.get(key) or ""))
        ent.insert(0, cur); ent.select_range(0, tk.END)
        ent.place(x=x, y=y, width=w, height=h); ent.focus_set()

        def commit(ev=None):
            v = ent.get().strip()
            val = num(v) if key == "qty" else (pdate(v) if key == "trip_date" else v)
            self.kill(); self.upd(table, rid, key, val)

        ent.bind("<Return>", commit); ent.bind("<Tab>", commit)
        ent.bind("<Escape>", lambda ev: self.kill()); ent.bind("<FocusOut>", commit)
        self._ed = ent

    # ---------- операции ----------
    def add_trip(self):
        self.conn.execute("INSERT INTO amis_trips (trip_date,project_name,updated_at) VALUES (?,?,?)",
                          (TODAY(), self.project, datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        self.conn.commit()
        self._tid = self.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        self.reload(); self.edit_trip()

    def dup_trip(self):
        t = self.trip(self._tid) if self._tid else None
        if not t:
            messagebox.showwarning("Внимание", "Выберите рейс", parent=self); return
        keys = [k for k in t if k != "id"]
        self.conn.execute("INSERT INTO amis_trips (%s) VALUES (%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [t[k] for k in keys])
        nid = self.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        for it in rows(self.conn, "amis_items", "trip_date=?", (t["trip_date"],)):
            self.conn.execute("""INSERT INTO amis_items (trip_date,project_name,article,name,qty,
                                 written_off,supplier,manufacturer,source,source_id)
                                 VALUES (?,?,?,?,?,?,?,?,?,?)""",
                              (t["trip_date"], it["project_name"], it["article"], it["name"],
                               it["qty"], it["written_off"], it["supplier"], it["manufacturer"],
                               it["source"], it["source_id"]))
        self.conn.commit(); self._tid = nid; self.reload()

    def del_trip(self):
        if not self._tid:
            return
        t = self.trip(self._tid)
        n = self.conn.execute("SELECT COUNT(*) c FROM amis_items WHERE trip_date=?",
                              (t["trip_date"],)).fetchone()["c"]
        if messagebox.askyesno("Удалить", "Удалить рейс №%s за %s?\nПозиций с этой датой: %d" % (
                self._tid, t["trip_date"], n) + NL + "«Да» — удалить и позиции, «Нет» — только рейс",
                parent=self):
            self.conn.execute("DELETE FROM amis_items WHERE trip_date=?", (t["trip_date"],))
        self.conn.execute("DELETE FROM amis_trips WHERE id=?", (self._tid,))
        self.conn.commit(); self._tid = None; self.reload()

    def add_item(self):
        d = self.cur_date()
        if not d:
            messagebox.showwarning("Внимание", "Выберите рейс", parent=self); return
        self.conn.execute("INSERT INTO amis_items (trip_date,project_name,name,updated_at) VALUES (?,?,?,?)",
                          (d, self.project, "Позиция", datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        self.conn.commit(); self.reload_items()

    def del_item(self):
        s = self.itree.selection()
        if s and messagebox.askyesno("Удалить", "Удалить выбранные позиции?", parent=self):
            for i in s:
                self.conn.execute("DELETE FROM amis_items WHERE id=?", (int(i),))
            self.conn.commit(); self.reload_items()

    def from_source(self):
        d = self.cur_date()
        if not d:
            messagebox.showwarning("Внимание", "Выберите рейс в верхней таблице", parent=self); return

        def add(rec):
            self.conn.execute("""INSERT INTO amis_items (trip_date,project_name,article,name,qty,
                                 written_off,supplier,manufacturer,source,source_id,updated_at)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                              (d, rec["proj"], rec["article"], rec["name"], rec["qty"], 0,
                               rec["supplier"], rec["manufacturer"], rec["source"], rec["id"],
                               datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
            self.conn.commit()

        dlg = SourcePicker(self, self.conn, d, add)
        self.wait_window(dlg)
        self.reload_items()

    # ---------- карточка рейса ----------
    def _amis_items_tab(self, nb, win, tid, count_lbl=None):
        """Вкладка «Позиции»: номенклатура рейса прямо в карточке."""
        tr = self.trip(tid) or {}
        tdate = tr.get("trip_date") or ""
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="  Позиции  ")
        state = {"sel": None, "ed": None}

        bar = ttk.Frame(f); bar.pack(fill="x")
        tot = ttk.Label(bar, text="", foreground="#0a58ca", font=("Arial", 9, "bold"))
        tot.pack(side=tk.RIGHT)

        cols = [("project_name", "Проект", 175), ("article", "Артикул", 165),
                ("name", "Наименование", 330), ("qty", "Кол-во", 72),
                ("written_off", "Списан", 68), ("supplier", "Поставщик", 215),
                ("manufacturer", "Производитель", 135)]
        NUMK = {"qty"}
        CBK = {"project_name", "article", "name", "supplier", "manufacturer", "written_off"}

        wrap = ttk.Frame(f); wrap.pack(fill="both", expand=True, pady=(6, 0))
        tv = ttk.Treeview(wrap, columns=[k for k, _, _ in cols], show="headings",
                          height=9, style="Am.Treeview")
        try:
            fix_tv(tv)
        except Exception:
            pass
        for k, lab, w in cols:
            tv.heading(k, text=lab)
            tv.column(k, width=w, anchor="e" if k == "qty" else "w")
        vs = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tv.yview)
        hs = ttk.Scrollbar(wrap, orient=tk.HORIZONTAL, command=tv.xview)
        tv.configure(yscroll=vs.set, xscroll=hs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        wrap.grid_rowconfigure(0, weight=1); wrap.grid_columnconfigure(0, weight=1)
        tv.tag_configure("wo", background="#e8f0fe")

        frm = ttk.LabelFrame(f, text="Выбранная позиция · двойной клик по ячейке — быстрая правка", padding=8)
        frm.pack(fill="x", pady=(8, 0))
        e = {}
        ttk.Label(frm, text="Наименование:").grid(row=0, column=0, sticky="w", pady=2)
        e["name"] = ttk.Combobox(frm, values=self.values_for("name"), width=62)
        e["name"].grid(row=0, column=1, columnspan=5, sticky="ew", pady=2)
        ttk.Label(frm, text="Проект:").grid(row=1, column=0, sticky="w", pady=2)
        e["project_name"] = ttk.Combobox(frm, values=self.values_for("project_name"), width=24)
        e["project_name"].grid(row=1, column=1, sticky="w")
        ttk.Label(frm, text="Артикул:").grid(row=1, column=2, sticky="e", padx=(10, 4))
        e["article"] = ttk.Combobox(frm, values=self.values_for("article"), width=20)
        e["article"].grid(row=1, column=3, sticky="w")
        ttk.Label(frm, text="Кол-во:").grid(row=1, column=4, sticky="e", padx=(10, 4))
        e["qty"] = ttk.Entry(frm, width=10); e["qty"].grid(row=1, column=5, sticky="w")
        ttk.Label(frm, text="Поставщик:").grid(row=2, column=0, sticky="w", pady=2)
        e["supplier"] = ttk.Combobox(frm, values=self.values_for("supplier"), width=30)
        e["supplier"].grid(row=2, column=1, columnspan=2, sticky="ew")
        ttk.Label(frm, text="Производитель:").grid(row=2, column=2, sticky="e", padx=(10, 4))
        e["manufacturer"] = ttk.Combobox(frm, values=self.values_for("manufacturer"), width=18)
        e["manufacturer"].grid(row=2, column=3, sticky="w")
        ttk.Label(frm, text="Списан:").grid(row=2, column=4, sticky="e", padx=(10, 4))
        e["written_off"] = ttk.Combobox(frm, values=["да", "нет"], state="readonly", width=8)
        e["written_off"].grid(row=2, column=5, sticky="w")
        ttk.Button(frm, text="Сохранить позицию", command=lambda: save_form()).grid(
            row=3, column=4, columnspan=2, sticky="e", pady=(6, 0))
        frm.grid_columnconfigure(1, weight=1)

        def items():
            return rows(self.conn, "amis_items", "trip_date=?", (tdate,))

        def kill_ed():
            if state["ed"] is not None:
                try: state["ed"].destroy()
                except Exception: pass
                state["ed"] = None

        def fill(iid):
            r = self.conn.execute("SELECT * FROM amis_items WHERE id=?", (int(iid),)).fetchone()
            if not r: return
            state["sel"] = int(iid)
            d = dict(r)
            for k in e:
                w = e[k]
                if k == "written_off":
                    setw(w, "да" if d["written_off"] else "нет")
                else:
                    setw(w, fmt(d[k]) if k in NUMK else (d.get(k) or ""))

        def refresh(keep=None):
            kill_ed()
            for i in tv.get_children(): tv.delete(i)
            rs = items()
            tq = 0.0; nw = 0
            for r in rs:
                tv.insert("", tk.END, iid=str(r["id"]), values=(
                    r["project_name"], r["article"], r["name"], fmt(r["qty"]),
                    "да" if r["written_off"] else "нет", r["supplier"], r["manufacturer"]),
                    tags=("wo",) if r["written_off"] else ())
                tq += num(r["qty"]); nw += 1 if r["written_off"] else 0
            tot.config(text='позиций: %d · количество: %s' % (len(rs), fmt(tq)))
            if count_lbl is not None:
                try: count_lbl.config(text="Позиций с этой датой: %d" % len(rs))
                except Exception: pass
            sel = keep if (keep and tv.exists(str(keep))) else (
                tv.get_children()[0] if tv.get_children() else None)
            if sel:
                tv.selection_set(sel); tv.see(sel); fill(sel)
            else:
                state["sel"] = None
                for k in e:
                    w = e[k]
                    if k == "written_off": setw(w, "нет")
                    else: setw(w, "")
            self.reload()

        def add():
            cur = self.conn.execute(
                "INSERT INTO amis_items (trip_date,project_name,name,updated_at) VALUES (?,?,?,?)",
                (tdate, self.project, "Позиция", datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
            self.conn.commit()
            refresh(cur.lastrowid)
            e["name"].focus_set()

        def dup():
            if state["sel"] is None:
                messagebox.showwarning("Внимание", "Выберите позицию", parent=win); return
            d = dict(self.conn.execute("SELECT * FROM amis_items WHERE id=?",
                                       (state["sel"],)).fetchone())
            cur = self.conn.execute(
                "INSERT INTO amis_items (trip_date,project_name,article,name,qty,written_off,"
                "supplier,manufacturer,source,source_id,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (tdate, d["project_name"], d["article"], d["name"], d["qty"], d["written_off"],
                 d["supplier"], d["manufacturer"], d["source"], d["source_id"],
                 datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
            self.conn.commit()
            refresh(cur.lastrowid)

        def dele():
            sl = tv.selection()
            if not sl:
                messagebox.showwarning("Внимание", "Выберите позицию", parent=win); return
            if messagebox.askyesno("Удалить", "Удалить выбранные позиции (%d)?" % len(sl), parent=win):
                for i in sl:
                    self.conn.execute("DELETE FROM amis_items WHERE id=?", (int(i),))
                self.conn.commit()
                refresh()

        def clear():
            if not items(): return
            if messagebox.askyesno("Очистить", "Удалить ВСЕ позиции рейса за %s?" % tdate, parent=win):
                self.conn.execute("DELETE FROM amis_items WHERE trip_date=?", (tdate,))
                self.conn.commit()
                refresh()

        def pull():
            self.from_source()
            refresh()

        def save_form():
            if state["sel"] is None:
                messagebox.showwarning("Внимание", "Выберите позицию или нажмите «Добавить»", parent=win)
                return
            vals = {}
            for k, w in e.items():
                v = w.get().strip()
                if k == "qty": vals[k] = num(v)
                elif k == "written_off": vals[k] = 1 if v == "да" else 0
                else: vals[k] = v
            vals["updated_at"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            self.conn.execute("UPDATE amis_items SET %s WHERE id=?" % ",".join(
                k + "=?" for k in vals), list(vals.values()) + [state["sel"]])
            self.conn.commit()
            refresh(state["sel"])

        def cell_edit(ev):
            if tv.identify_region(ev.x, ev.y) != "cell": return
            row = tv.identify_row(ev.y); col = tv.identify_column(ev.x)
            if not row or not col: return
            idx = int(col[1:]) - 1
            if idx < 0 or idx >= len(cols): return
            key = cols[idx][0]
            box = tv.bbox(row, col)
            if not box: return
            x, y, w, h = box
            kill_ed()
            rid = int(row)
            d = dict(self.conn.execute("SELECT * FROM amis_items WHERE id=?", (rid,)).fetchone())
            if key in CBK:
                wdg = ttk.Combobox(tv, values=["да", "нет"] if key == "written_off"
                                   else self.values_for(key))
                setw(wdg, "да" if key == "written_off" and d["written_off"] else
                        ("нет" if key == "written_off" else (d.get(key) or "")))
            else:
                wdg = ttk.Entry(tv)
                wdg.insert(0, fmt(d[key]))
                wdg.select_range(0, tk.END)
            wdg.place(x=x, y=y, width=w, height=h); wdg.focus_set()

            def commit(e2=None):
                v = wdg.get().strip()
                if key == "qty": val = num(v)
                elif key == "written_off": val = 1 if v == "да" else 0
                else: val = v
                kill_ed()
                self.conn.execute("UPDATE amis_items SET %s=?, updated_at=? WHERE id=?" % key,
                                  (val, datetime.now().strftime("%d.%m.%Y %H:%M:%S"), rid))
                self.conn.commit()
                refresh(rid)

            if key == "written_off":
                wdg.bind("<<ComboboxSelected>>", commit)
            wdg.bind("<Return>", commit); wdg.bind("<Tab>", commit)
            wdg.bind("<Escape>", lambda e2: kill_ed())
            if key not in CBK:
                wdg.bind("<FocusOut>", commit)
            state["ed"] = wdg

        for t, c, wd in (("Добавить", add, 10), ("Дублировать", dup, 12),
                         ("Удалить", dele, 9), ("Из Закупок / Заказов", pull, 20),
                         ("Очистить всё", clear, 13)):
            ttk.Button(bar, text=t, command=c, width=wd).pack(side=tk.LEFT, padx=2)
        tv.bind("<<TreeviewSelect>>", lambda ev: fill(tv.selection()[0]) if tv.selection() else None)
        tv.bind("<Double-1>", cell_edit)
        tv.bind("<Delete>", lambda ev: dele())
        refresh()

    def edit_trip(self):
        t = self.trip(self._tid) if self._tid else None
        if not t:
            messagebox.showwarning("Внимание", "Выберите рейс", parent=self); return
        win = tk.Toplevel(self); win.title("Рейс №%s — все поля" % t["id"])
        win.geometry("900x640"); win.transient(self)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=10, pady=8)
        f = ttk.Frame(nb, padding=14); nb.add(f, text="  Рейс  ")
        ents = {}
        for i, (k, lab) in enumerate((("trip_date", "Дата"), ("brought_by", "Привез"),
                                      ("received_by", "Получил"), ("document", "Документ"),
                                      ("project_name", "Проект"))):
            ttk.Label(f, text=lab + ":").grid(row=i, column=0, sticky="w", pady=4)
            if k == "trip_date":
                e = ttk.Entry(f, width=20); e.insert(0, pdate(t[k]))
                e.grid(row=i, column=1, sticky="w"); ents[k] = e
            else:
                cb = ttk.Combobox(f, values=self.values_for(k), width=58)
                setw(cb, t.get(k) or ""); cb.grid(row=i, column=1, sticky="ew"); ents[k] = cb
        ttk.Label(f, text="Комментарий:").grid(row=5, column=0, sticky="nw", pady=4)
        txt = tk.Text(f, height=7, width=60); txt.insert("1.0", t["comment"] or "")
        txt.grid(row=5, column=1, sticky="nsew")
        f.grid_columnconfigure(1, weight=1)
        f.grid_rowconfigure(5, weight=1)
        n = self.conn.execute("SELECT COUNT(*) c FROM amis_items WHERE trip_date=?",
                              (t["trip_date"],)).fetchone()["c"]
        cnt = ttk.Label(f, text="Позиций с этой датой: %d" % n, foreground="#0a58ca")
        cnt.grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Label(f, foreground="gray", justify="left",
                  text="Код рейса: %s · связь с позициями по ДАТЕ." % t["id"] + NL +
                       "При смене даты позиции переезжают на новую дату автоматически."
                  ).grid(row=7, column=0, columnspan=2, sticky="w")
        self._amis_items_tab(nb, win, t["id"], cnt)

        def save():
            old = t["trip_date"]
            vals = {}
            for k, w in ents.items():
                v = w.get().strip()
                vals[k] = pdate(v) if k == "trip_date" else v
            vals["comment"] = txt.get("1.0", tk.END).strip()
            vals["updated_at"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            self.conn.execute("UPDATE amis_trips SET %s WHERE id=?" % ",".join(
                k + "=?" for k in vals), list(vals.values()) + [t["id"]])
            if vals["trip_date"] and vals["trip_date"] != old:
                self.conn.execute("UPDATE amis_items SET trip_date=? WHERE trip_date=?",
                                  (vals["trip_date"], old))
            self.conn.commit(); win.destroy(); self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Распечатать", command=lambda: (save(), self.print_trip())).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Файл", command=lambda: self.open_files(parent=win)).pack(side=tk.LEFT, padx=3)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        try:
            from dialogs.files_preview import attach_preview as _ap
            _ap(win, self.db, "amis_trip", self._tid,
                project=getattr(self, "project", "") or "")
        except Exception as _e:
            print("[preview]", _e)
        win.bind("<Escape>", lambda e: win.destroy()); win.grab_set()

    def print_trip(self):
        t = self.trip(self._tid) if self._tid else None
        if not t:
            messagebox.showwarning("Внимание", "Выберите рейс в верхней таблице", parent=self); return
        items = rows(self.conn, "amis_items", "trip_date=?", (t["trip_date"],))
        d = filedialog.askdirectory(parent=self, title="Папка для сохранения документа")
        if not d:
            return
        name = re.sub(r'[<>:"/\\|?*]', "-", "ОТВЕЗ_АМИС_%s_%s.docx" % (t["id"], t["trip_date"]))
        path = os.path.join(d, name)
        try:
            build_amis_docx(path, t, items)
        except Exception as e:
            messagebox.showerror("Печать", str(e), parent=self); return
        if messagebox.askyesno("Сохранено", path + NL + NL + "Позиций: %d" % len(items) +
                               NL + NL + "Открыть файл?", parent=self):
            try: os.startfile(path)
            except Exception: pass

    # ---------- импорт/экспорт ----------
    def do_import(self):
        a = find_file("ПЕРЕДАНО В АМИС.xlsx")
        b = find_file("ПЕРЕДАНО В АМИС наименование.xlsx")
        if not a:
            a = filedialog.askopenfilename(parent=self, title="ПЕРЕДАНО В АМИС.xlsx",
                                           filetypes=[("Excel", "*.xlsx")])
        if not b:
            b = filedialog.askopenfilename(parent=self, title="ПЕРЕДАНО В АМИС наименование.xlsx",
                                           filetypes=[("Excel", "*.xlsx")])
        try:
            x, y = import_excel(self.conn, a, b, log=lambda m: None)
        except Exception as e:
            messagebox.showerror("Импорт", str(e), parent=self); return
        self.reload()
        messagebox.showinfo("Импорт", "Рейсов: %d\nПозиций: %d" % (x, y), parent=self)

    def export(self):
        try:
            import openpyxl
            from openpyxl.styles import Font
        except ImportError:
            messagebox.showerror("Экспорт", "Нужен openpyxl", parent=self); return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                         initialfile="ОТВЕЗ_в_АМИС.xlsx")
        if not p:
            return
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "ПЕРЕДАНО В АМИС"
        ws.append([t for _, t, _ in TCOLS])
        for c in ws[1]: c.font = Font(bold=True)
        for r in self.trips():
            ws.append([pdate(r["trip_date"]) if k == "trip_date" else r.get(k) for k, _, _ in TCOLS])
        w2 = wb.create_sheet("наименование")
        w2.append([t for _, t, _ in ICOLS])
        for c in w2[1]: c.font = Font(bold=True)
        for r in rows(self.conn, "amis_items"):
            w2.append(["да" if r["written_off"] else "нет" if k == "written_off" else
                       (pdate(r["trip_date"]) if k == "trip_date" else r.get(k)) for k, _, _ in ICOLS])
        ws.freeze_panes = "C2"; w2.freeze_panes = "C2"
        try:
            wb.save(p); messagebox.showinfo("Экспорт", "Сохранено:\n" + p, parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
