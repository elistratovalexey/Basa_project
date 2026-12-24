# -*- coding: utf-8 -*-
"""Отправка писем: таблица, inline-правка, карточка, импорт Excel, база организаций."""
import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

DFMT = "%d.%m.%Y"
SENDERS = ["Курьерская служба", "Почта РФ", "СДЭК", "Лично", "Email"]
COLS = [("code", "Код", 62), ("date", "Дата", 95), ("to_org", "Кому", 235),
        ("contact", "Контакт", 175), ("phone", "Телефон", 155),
        ("address", "АДРЕС", 300), ("docs", "Что", 265),
        ("sender", "Кем", 150), ("note", "Комментарии", 245),
        ("scans", "Сканы документов", 90)]
FULL = {"code": "Код", "date": "Дата", "to_org": "Кому (организация)",
        "contact": "Контакт", "phone": "Телефон", "address": "Адрес",
        "docs": "Что (документы)", "sender": "Кем отправлено",
        "note": "Комментарии", "scans": "Сканы документов"}
FIELDS = [k for k, _, _ in COLS]
LONG = {"address", "docs", "note"}
NUMK = {"code", "scans"}


def pdate(v):
    if v is None or v == "":
        return ""
    if isinstance(v, datetime):
        return v.strftime(DFMT)
    try:
        return v.strftime(DFMT)
    except Exception:
        pass
    t = str(v).strip()
    for f in (DFMT, "%d.%m.%y", "%d-%m-%y", "%d-%m-%Y", "%Y-%m-%d",
              "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(t, f).strftime(DFMT)
        except ValueError:
            pass
    return t


def dord(v):
    try:
        return datetime.strptime(pdate(v), DFMT).toordinal()
    except Exception:
        return 0


def num(v):
    try:
        return int(float(str(v or 0).replace(" ", "").replace(",", ".")))
    except (TypeError, ValueError):
        return 0


def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT, code INTEGER DEFAULT 0,
        date TEXT DEFAULT '', to_org TEXT DEFAULT '', contact TEXT DEFAULT '',
        phone TEXT DEFAULT '', address TEXT DEFAULT '', docs TEXT DEFAULT '',
        sender TEXT DEFAULT '', note TEXT DEFAULT '', scans INTEGER DEFAULT 0)""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(letters)")}
    for k in FIELDS:
        if k not in have:
            t = "INTEGER" if k in NUMK else "TEXT"
            conn.execute("ALTER TABLE letters ADD COLUMN %s %s DEFAULT %s"
                         % (k, t, "0" if k in NUMK else "''"))
    conn.execute("""CREATE TABLE IF NOT EXISTS letters_ui (
        id INTEGER PRIMARY KEY, sk TEXT DEFAULT 'code', sd INTEGER DEFAULT 1,
        import_dir TEXT DEFAULT '')""")
    conn.execute("INSERT OR IGNORE INTO letters_ui (id) VALUES (1)")
    conn.commit()


def rows(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM letters")]


# ---------- база организаций из ЗАКАЗ ТРАНСПОРТА ----------
def org_names(conn):
    try:
        return [r[0] for r in conn.execute("SELECT name FROM transport_orgs ORDER BY name")]
    except Exception:
        return []


def org_id(conn, name):
    try:
        r = conn.execute("SELECT id FROM transport_orgs WHERE name=?", (name,)).fetchone()
        return r[0] if r else None
    except Exception:
        return None


def org_addresses(conn, name):
    oid = org_id(conn, name)
    if not oid:
        return []
    try:
        return [r[0] for r in conn.execute(
            "SELECT address FROM transport_addresses WHERE org_id=? ORDER BY address", (oid,))]
    except Exception:
        return []


def org_contacts(conn, name):
    oid = org_id(conn, name)
    if not oid:
        return []
    try:
        return [dict(r) for r in conn.execute(
            "SELECT name, phone FROM transport_contacts WHERE org_id=? ORDER BY name", (oid,))]
    except Exception:
        return []


def norm(s):
    return re.sub(r"[^а-яa-z0-9]", "", str(s or "").lower())


def map_header(h):
    t = norm(h)
    if not t:
        return None
    if "скан" in t:
        return "scans"
    if "коммент" in t:
        return "note"
    if t.startswith("кем"):
        return "sender"
    if t == "что" or "документ" in t and "скан" not in t:
        return "docs"
    if "адрес" in t:
        return "address"
    if "телефон" in t:
        return "phone"
    if "контакт" in t or "контакат" in t:
        return "contact"
    if "кому" in t or "получател" in t or "организац" in t:
        return "to_org"
    if "дата" in t:
        return "date"
    if t in ("код", "код1", "номер", "№", "пп"):
        return "code"
    return None


def read_sheet(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb.worksheets:
            data = [list(r) for r in ws.iter_rows(values_only=True)]
            if any(map_header(c) for r in data[:12] for c in (r or [])):
                return data
        return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    if ext == ".xls":
        try:
            import xlrd
        except ImportError:
            raise RuntimeError("Для чтения .xls нужен xlrd.\n\n"
                               "Установите:  py -m pip install xlrd\n"
                               "или пересохраните файл как .xlsx")
        wb = xlrd.open_workbook(path)
        for sh in wb.sheets():
            data = [[sh.cell_value(r, c) for c in range(sh.ncols)] for r in range(sh.nrows)]
            if any(map_header(c) for r in data[:12] for c in r):
                return data
        sh = wb.sheets()[0]
        return [[sh.cell_value(r, c) for c in range(sh.ncols)] for r in range(sh.nrows)]
    if ext == ".csv":
        import csv
        with open(path, encoding="utf-8-sig", newline="") as f:
            head = f.read(4096); f.seek(0)
            d = ";" if head.count(";") > head.count(",") else ","
            return list(csv.reader(f, delimiter=d))
    raise RuntimeError("Поддерживаются .xlsx, .xls, .csv")


def import_rows(conn, data, log=None):
    hdr_i, mapping = None, {}
    for i, row in enumerate(data[:15]):
        m = {}
        for j, c in enumerate(row or []):
            k = map_header(c)
            if k and k not in m:
                m[k] = j
        if "to_org" in m and ("date" in m or "code" in m):
            hdr_i, mapping = i, m
            break
    if hdr_i is None:
        raise RuntimeError("Не найдена строка заголовков (нужны «Кому» и «Дата»/«Код»).")
    added = updated = 0
    for row in data[hdr_i + 1:]:
        cells = [("" if c is None else str(c).strip()) for c in (row or [])]
        if not any(cells):
            continue
        rec = {}
        for k, j in mapping.items():
            v = cells[j] if j < len(cells) else ""
            rec[k] = pdate(v) if k == "date" else v
        if not (rec.get("to_org") or rec.get("docs")):
            continue
        code = num(rec.get("code"))
        ex = None
        if code:
            ex = conn.execute("SELECT id FROM letters WHERE code=?", (code,)).fetchone()
        if ex is None and rec.get("date") and rec.get("to_org"):
            ex = conn.execute("SELECT id FROM letters WHERE date=? AND to_org=? "
                              "AND IFNULL(docs,'')=?",
                              (rec["date"], rec["to_org"], rec.get("docs", ""))).fetchone()
        if ex is None and rec.get("to_org") and rec.get("docs"):
            ex = conn.execute("SELECT id FROM letters WHERE to_org=? AND docs=?",
                              (rec["to_org"], rec["docs"])).fetchone()
        if ex:
            upd = {k: v for k, v in rec.items() if v != ""}
            if "scans" in upd:
                upd["scans"] = num(upd["scans"])
            if "code" in upd:
                upd["code"] = num(upd["code"])
            if upd:
                conn.execute("UPDATE letters SET %s WHERE id=?" %
                             ",".join(k + "=?" for k in upd), list(upd.values()) + [ex[0]])
                updated += 1
        else:
            if not code:
                code = conn.execute("SELECT IFNULL(MAX(code),0)+1 c FROM letters").fetchone()[0]
            rec["code"] = code
            rec["scans"] = num(rec.get("scans"))
            keys = [k for k in FIELDS if k in rec]
            conn.execute("INSERT INTO letters (%s) VALUES (%s)" %
                         (",".join(keys), ",".join("?" for _ in keys)), [rec[k] for k in keys])
            added += 1
    conn.commit()
    if log:
        log("импорт писем: добавлено %d, обновлено %d" % (added, updated))
    return added, updated


def export_xlsx(path, data):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    wb = openpyxl.Workbook(); ws = wb.active
    ws.title = "Отправка корреспонденции"
    thin = Side(style="thin", color="808080")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    for i, k in enumerate(FIELDS, start=1):
        c = ws.cell(1, i, FULL[k])
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="FFF2CC")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        c.border = box
    ws.row_dimensions[1].height = 30
    r = 2
    for d in data:
        for i, k in enumerate(FIELDS, start=1):
            c = ws.cell(r, i, d.get(k) if d.get(k) not in (None, "") else "")
            c.border = box
            c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    for i, k in enumerate(FIELDS, start=1):
        w = 10 if k in ("code", "scans") else (14 if k == "date" else 38)
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws.freeze_panes = "C2"
    wb.save(path)
    return path


class LettersDialog(tk.Toplevel):
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.app = db, db.conn, app
        self.title("Отправка писем")
        self.geometry("1760x820")
        self.transient(parent)
        ensure(self.conn)
        self._id = None
        self._ed = None
        r = self.conn.execute("SELECT sk, sd, import_dir FROM letters_ui WHERE id=1").fetchone()
        self._sk = (r[0] if r else "code") or "code"
        self._sd = int((r[1] if r else 1) or 0)
        self._dir = (r[2] if r and len(r) > 2 else "") or ""
        st = ttk.Style(self)
        st.configure("Lt.Treeview", rowheight=26)
        st.configure("Lt.Treeview.Heading", padding=(5, 9, 5, 9), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить", self.add), ("Редактировать", self.edit),
                     ("Дублировать", self.dup), ("Удалить", self.delete),
                     ("Импорт из Excel", self.do_import), ("Папка импорта", self.set_dir),
                     ("Экспорт в Excel", self.do_export), ("База организаций", self.orgs_db)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=24); self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Отправка корреспонденции · двойной клик по ячейке — правка · клик по заголовку — сортировка",
                             padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=FIELDS, show="headings", height=20, style="Lt.Treeview")
        for k, t, w in COLS:
            self.tree.heading(k, text=t, command=lambda kk=k: self.sort_by(kk))
            self.tree.column(k, width=w, anchor="center" if k in ("code", "date", "scans") else "w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns"); hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("odd", background="#f6f8fa")
        self.tree.tag_configure("noscan", background="#fff8e1")
        self.tree.bind("<Double-1>", self.cell)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit())

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333"); self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ---------- данные ----------
    def data(self):
        rs = rows(self.conn)
        q = (self.e_find.get() or "").strip().lower()
        if q:
            rs = [r for r in rs if q in " ".join(str(v or "") for v in r.values()).lower()]
        return rs

    def keyf(self, r):
        k = self._sk
        if k in NUMK:
            return (0, float(num(r.get(k))), "")
        if k == "date":
            return (0, float(dord(r.get(k))), "")
        return (1, 0, str(r.get(k) or "").lower())

    def heads(self):
        for k, t, _w in COLS:
            mark = (" ▼" if self._sd else " ▲") if k == self._sk else ""
            self.tree.heading(k, text=t + mark, command=lambda kk=k: self.sort_by(kk))

    def sort_by(self, key):
        if self._sk == key:
            self._sd = not self._sd
        else:
            self._sk, self._sd = key, False
        self.conn.execute("UPDATE letters_ui SET sk=?, sd=? WHERE id=1",
                          (self._sk, 1 if self._sd else 0))
        self.conn.commit()
        self.reload()

    def reload(self):
        self.kill()
        for i in self.tree.get_children():
            self.tree.delete(i)
        rs = sorted(self.data(), key=self.keyf, reverse=bool(self._sd))
        self.heads()
        for n, r in enumerate(rs):
            tags = ("noscan",) if not num(r.get("scans")) else (("odd",) if n % 2 else ())
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=[r.get(k) if r.get(k) not in (None, "") else "" for k in FIELDS],
                             tags=tags)
        self.lbl.config(text="записей: %d" % len(rs))
        if self._id and self.tree.exists(str(self._id)):
            self.tree.selection_set(str(self._id))
        self.pick()

    def get(self, rid):
        r = self.conn.execute("SELECT * FROM letters WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def pick(self, e=None):
        s = self.tree.selection()
        self._id = int(s[0]) if s else None
        if self._id is None:
            self.detail.config(text=""); return
        r = self.get(self._id) or {}
        self.detail.config(text="Код %s · %s · %s · %s · %s" % (
            r.get("code") or "", r.get("date") or "—", r.get("to_org") or "—",
            r.get("contact") or "—", r.get("sender") or "—"))

    def upd(self, rid, key, val):
        self.conn.execute("UPDATE letters SET %s=? WHERE id=?" % key, (val, rid))
        self.conn.commit()
        self.reload()
        if self.tree.exists(str(rid)):
            self.tree.selection_set(str(rid))

    # ---------- inline ----------
    def kill(self):
        if self._ed is not None:
            try:
                self._ed.destroy()
            except Exception:
                pass
            self._ed = None

    def cell(self, e):
        if self.tree.identify_region(e.x, e.y) != "cell":
            return
        row = self.tree.identify_row(e.y)
        col = self.tree.identify_column(e.x)
        if not row or not col:
            return
        disp = list(self.tree["displaycolumns"])
        if disp == ["#all"]:
            disp = list(self.tree["columns"])
        key = disp[int(col[1:]) - 1]
        box = self.tree.bbox(row, col)
        if not box:
            return
        x, y, w, h = box
        self.kill()
        rid = int(row)
        r = self.get(rid) or {}

        def commit(v):
            self.kill()
            if key in NUMK:
                v = num(v)
            elif key == "date":
                v = pdate(v)
            self.upd(rid, key, v)

        opts = None
        if key == "sender":
            opts = SENDERS
        elif key == "to_org":
            opts = org_names(self.conn)
        elif key == "address":
            opts = org_addresses(self.conn, r.get("to_org"))
        elif key == "contact":
            opts = [c["name"] for c in org_contacts(self.conn, r.get("to_org"))]
        elif key == "phone":
            opts = [c["phone"] for c in org_contacts(self.conn, r.get("to_org")) if c.get("phone")]
        if opts is not None:
            fr = ttk.Frame(self.tree); fr.place(x=x, y=y, width=max(w, 230), height=h)
            cb = ttk.Combobox(fr, values=opts)
            cb.set(str(r.get(key) or "")); cb.pack(fill="both", expand=True)
            cb.focus_set()

            def picked(ev=None):
                v = cb.get()
                if key == "contact":
                    for c in org_contacts(self.conn, r.get("to_org")):
                        if c["name"] == v and c.get("phone"):
                            self.conn.execute("UPDATE letters SET phone=? WHERE id=?", (c["phone"], rid))
                            break
                commit(v)
            cb.bind("<<ComboboxSelected>>", picked)
            cb.bind("<Return>", picked)
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return
        if key == "date":
            try:
                from dialogs.date_entry import DateEntry
                ent = DateEntry(self.tree, width=10)
            except Exception:
                ent = ttk.Entry(self.tree)
            ent.delete(0, tk.END); ent.insert(0, pdate(r.get(key)))
            ent.place(x=x, y=y, width=w + 34, height=h)
            ent.focus_set()
            ent.bind("<Return>", lambda ev: commit(ent.get()))
            ent.bind("<Escape>", lambda ev: self.kill())
            if hasattr(ent, "entry"):
                _os = ent.set

                def sc(v, ww=ent, f=_os):
                    f(v); commit(ww.get())
                ent.set = sc
            else:
                ent.bind("<FocusOut>", lambda ev: commit(ent.get()))
            self._ed = ent
            return
        ent = ttk.Entry(self.tree)
        ent.insert(0, str(r.get(key) or ""))
        ent.select_range(0, tk.END)
        ent.place(x=x, y=y, width=max(w, 260) if key in LONG else w, height=h)
        ent.focus_set()
        ent.bind("<Return>", lambda ev: commit(ent.get()))
        ent.bind("<Tab>", lambda ev: commit(ent.get()))
        ent.bind("<Escape>", lambda ev: self.kill())
        ent.bind("<FocusOut>", lambda ev: commit(ent.get()))
        self._ed = ent

    # ---------- операции ----------
    def add(self):
        n = self.conn.execute("SELECT IFNULL(MAX(code),0)+1 c FROM letters").fetchone()[0]
        cur = self.conn.execute("INSERT INTO letters (code, date, sender) VALUES (?,?,?)",
                                (n, datetime.now().strftime(DFMT), SENDERS[0]))
        self.conn.commit()
        self._id = cur.lastrowid
        self.reload()
        self.edit()

    def dup(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите запись", parent=self); return
        r = self.get(self._id)
        n = self.conn.execute("SELECT IFNULL(MAX(code),0)+1 c FROM letters").fetchone()[0]
        keys = [k for k in FIELDS if k != "code"]
        self.conn.execute("INSERT INTO letters (code,%s) VALUES (?,%s)" %
                          (",".join(keys), ",".join("?" for _ in keys)),
                          [n] + [r.get(k) for k in keys])
        self.conn.commit()
        self._id = self.conn.execute("SELECT last_insert_rowid() i").fetchone()[0]
        self.reload()

    def delete(self):
        if self._id is None:
            return
        r = self.get(self._id) or {}
        if messagebox.askyesno("Удалить", "Удалить запись №%s (%s)?" %
                               (r.get("code"), r.get("to_org") or ""), parent=self):
            self.conn.execute("DELETE FROM letters WHERE id=?", (self._id,))
            self.conn.commit()
            self._id = None
            self.reload()

    def edit(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите запись", parent=self); return
        r = self.get(self._id)
        win = tk.Toplevel(self)
        win.title("Отправка письма №%s" % r.get("code"))
        win.geometry("820x640"); win.transient(self)
        f = ttk.Frame(win, padding=12); f.pack(fill="both", expand=True)
        ents = {}
        row = 0
        for k in FIELDS:
            ttk.Label(f, text=FULL[k] + ":").grid(row=row, column=0, sticky="w", pady=(6, 2))
            if k in LONG:
                w = tk.Text(f, height=3, width=80, wrap=tk.WORD)
                w.insert("1.0", r.get(k) or "")
                w.grid(row=row, column=1, columnspan=3, sticky="ew")
            elif k == "date":
                try:
                    from dialogs.date_entry import DateEntry
                    w = DateEntry(f, width=14)
                except Exception:
                    w = ttk.Entry(f, width=16)
                w.delete(0, tk.END); w.insert(0, pdate(r.get(k)))
                w.grid(row=row, column=1, sticky="w")
            elif k in ("to_org", "sender", "address", "contact", "phone"):
                vals = {"to_org": org_names(self.conn), "sender": SENDERS,
                        "address": org_addresses(self.conn, r.get("to_org")),
                        "contact": [c["name"] for c in org_contacts(self.conn, r.get("to_org"))],
                        "phone": [c["phone"] for c in org_contacts(self.conn, r.get("to_org")) if c.get("phone")]}[k]
                w = ttk.Combobox(f, values=vals, width=60)
                w.set(str(r.get(k) or ""))
                w.grid(row=row, column=1, columnspan=3, sticky="ew")
            else:
                w = ttk.Entry(f, width=16)
                w.insert(0, str(r.get(k) if r.get(k) not in (None, "") else ""))
                w.grid(row=row, column=1, sticky="w")
            ents[k] = w
            row += 1
        f.grid_columnconfigure(1, weight=1)

        def pull(ev=None):
            name = ents["to_org"].get()
            a = org_addresses(self.conn, name)
            c = org_contacts(self.conn, name)
            ents["address"]["values"] = a
            ents["contact"]["values"] = [x["name"] for x in c]
            ents["phone"]["values"] = [x["phone"] for x in c if x.get("phone")]
            if a and not ents["address"].get("1.0", tk.END).strip():
                ents["address"].delete("1.0", tk.END); ents["address"].insert("1.0", a[0])
            if c:
                if not ents["contact"].get():
                    ents["contact"].set(c[0]["name"])
                if not ents["phone"].get() and c[0].get("phone"):
                    ents["phone"].set(c[0]["phone"])

        def pick_contact(ev=None):
            for x in org_contacts(self.conn, ents["to_org"].get()):
                if x["name"] == ents["contact"].get() and x.get("phone"):
                    ents["phone"].set(x["phone"])
                    break

        ents["to_org"].bind("<<ComboboxSelected>>", pull)
        ents["contact"].bind("<<ComboboxSelected>>", pick_contact)

        def save():
            vals = {}
            for k, w in ents.items():
                v = w.get("1.0", tk.END).strip() if isinstance(w, tk.Text) else w.get().strip()
                vals[k] = num(v) if k in NUMK else (pdate(v) if k == "date" else v)
            self.conn.execute("UPDATE letters SET %s WHERE id=?" %
                              ",".join(k + "=?" for k in vals), list(vals.values()) + [self._id])
            self.conn.commit()
            win.destroy()
            self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Подставить из базы", command=pull).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="База организаций", command=self.orgs_db).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def orgs_db(self):
        try:
            from dialogs.transport_dialog import OrgsDialog
        except Exception as e:
            messagebox.showerror("База организаций", "Модуль недоступен:\n%s" % e, parent=self)
            return
        OrgsDialog(self, self.conn, on_changed=self.reload)

    def set_dir(self):
        d = filedialog.askdirectory(parent=self, title="Папка с файлами для импорта",
                                    initialdir=self._dir or os.path.expanduser("~"))
        if not d:
            return
        self._dir = d
        self.conn.execute("UPDATE letters_ui SET import_dir=? WHERE id=1", (d,))
        self.conn.commit()
        messagebox.showinfo("Папка импорта", "Запомнена папка:\n%s" % d, parent=self)

    def do_import(self):
        p = filedialog.askopenfilename(
            parent=self, title="Файл отправки корреспонденции",
            initialdir=self._dir or os.path.expanduser("~"),
            filetypes=[("Excel", "*.xlsx *.xls *.xlsm"), ("CSV", "*.csv"), ("Все файлы", "*.*")])
        if not p:
            return
        self._dir = os.path.dirname(p)
        self.conn.execute("UPDATE letters_ui SET import_dir=? WHERE id=1", (self._dir,))
        self.conn.commit()
        try:
            a, u = import_rows(self.conn, read_sheet(p), log=lambda m: print("[letters]", m))
        except Exception as e:
            messagebox.showerror("Импорт", str(e), parent=self)
            return
        self.reload()
        messagebox.showinfo("Импорт", "Добавлено: %d\nОбновлено: %d\n\n%s" % (a, u, p), parent=self)

    def do_export(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                         initialfile="Отправка корреспонденции.xlsx")
        if not p:
            return
        try:
            export_xlsx(p, sorted(self.data(), key=self.keyf, reverse=bool(self._sd)))
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
            return
        if messagebox.askyesno("Экспорт", "Сохранено:\n%s\n\nОткрыть файл?" % p, parent=self):
            try:
                os.startfile(p)
            except Exception:
                pass
