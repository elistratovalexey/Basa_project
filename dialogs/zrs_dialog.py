# -*- coding: utf-8 -*-
"""ЗРС — заявки на расходование средств: таблица, карточка, выгрузка в Excel по образцу."""
import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date
def _zrs_filename(r):
    """ЗРС_<№>_<наименование платежа> <проект>.xlsx — как в образцах."""
    pay = str(r.get("payment_name") or "платёж").strip()
    proj = str(r.get("project_name") or "").strip()
    base = "ЗРС_%s_%s" % (r.get("num") or 0, pay)
    if proj and proj.lower() not in base.lower():
        base += " " + proj
    base = re.sub(r'[<>:"/\\|?*\r\n\t]', "-", base)
    base = re.sub(r"\s+", " ", base).strip(" .")
    return base[:150] + ".xlsx"
def _suppliers(db):
    out = []
    for m in ("get_suppliers", "get_all_suppliers"):
        fn = getattr(db, m, None)
        if callable(fn):
            try:
                for r in fn():
                    d = dict(r)
                    v = d.get("name") or d.get("supplier") or ""
                    if v:
                        out.append(str(v))
                if out:
                    return sorted(set(out))
            except Exception:
                pass
    for t in ("suppliers", "purchase_suppliers"):
        try:
            out += [r[0] for r in db.conn.execute("SELECT name FROM %s ORDER BY name" % t) if r[0]]
        except Exception:
            pass
    try:
        out += [r[0] for r in db.conn.execute(
            "SELECT DISTINCT supplier FROM purchase_specifications WHERE IFNULL(supplier,'')<>''")]
    except Exception:
        pass
    return sorted(set(out))


def _projects(db):
    fn = getattr(db, "get_projects", None)
    if callable(fn):
        try:
            return sorted({str(dict(r).get("name") or "") for r in fn()} - {""})
        except Exception:
            pass
    try:
        return [r[0] for r in db.conn.execute("SELECT name FROM projects ORDER BY name") if r[0]]
    except Exception:
        return []


def _genitive(fio):
    parts = str(fio or "").split()
    if parts and re.search(r"(ов|ев|ёв|ин|ын)$", parts[0], re.I):
        parts[0] = parts[0] + "а"
    return " ".join(parts)

NL = chr(10)
DFMT = "%d-%m-%y"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DEF_PAYER = 'ООО "ВЕКТОР ГРУПП"'


def TODAY():
    return date.today().strftime(DFMT)


def num(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


def money(v):
    f = num(v)
    return ("{:,.2f} ₽" if f != int(f) else "{:,.0f} ₽").format(f).replace(",", " ")


def pdate(v):
    if v is None or v == "":
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime(DFMT)
    s = str(v).strip()
    for f in (DFMT, "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%b-%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, f).strftime(DFMT)
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2})[-/ ]([A-Za-z]{3})[-/ ]?(\d{2,4})?$", s)
    if m:
        mo = m.group(2).title()
        if mo in MON:
            y = int(m.group(3) or date.today().year)
            if y < 100:
                y += 2000
            try:
                return date(y, MON.index(mo) + 1, int(m.group(1))).strftime(DFMT)
            except ValueError:
                return s
    return s


def xl_date(v):
    s = pdate(v)
    if not s:
        return ""
    try:
        d = datetime.strptime(s, DFMT)
        return "%d-%s" % (d.day, MON[d.month - 1])
    except ValueError:
        return s


COLS = [("num", "№", 46), ("pay_date", "Дата оплаты", 92), ("project_name", "Проект", 175),
        ("responsible", "Ответственный", 150), ("counterparty", "Контрагент", 235),
        ("payment_name", "Наименование платежа", 225), ("amount", "Сумма", 130),
        ("author", "От", 150), ("to_whom", "Кому", 245),
        ("comment", "Комментарий", 210), ("approved", "Согласование", 130)]
NUMF = {"amount"}
DATEF = {"req_date", "pay_date"}
STATES = ["На согласовании", "СОГЛАСОВАНО", "НЕ СОГЛАСОВАНО", "Оплачено"]

SCHEMA = """CREATE TABLE IF NOT EXISTS zrs_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, num INTEGER DEFAULT 0,
    req_date TEXT DEFAULT '', project_name TEXT DEFAULT '', author TEXT DEFAULT '',
    to_whom TEXT DEFAULT '', responsible TEXT DEFAULT '', counterparty TEXT DEFAULT '',
    payment_name TEXT DEFAULT '', amount REAL DEFAULT 0, pay_date TEXT DEFAULT '',
    comment TEXT DEFAULT '', situation TEXT DEFAULT '', details TEXT DEFAULT '',
    decision TEXT DEFAULT '', approved TEXT DEFAULT 'На согласовании',
    approved_by TEXT DEFAULT '', updated_at TEXT DEFAULT '')"""


def ensure(conn):
    conn.execute(SCHEMA)
    have = {r[1] for r in conn.execute("PRAGMA table_info(zrs_requests)")}
    for c in ("num", "req_date", "project_name", "author", "to_whom", "responsible",
              "counterparty", "payment_name", "amount", "pay_date", "comment",
              "situation", "details", "decision", "approved", "approved_by", "updated_at"):
        if c not in have:
            t = "REAL" if c == "amount" else ("INTEGER" if c == "num" else "TEXT")
            conn.execute("ALTER TABLE zrs_requests ADD COLUMN %s %s DEFAULT ''" % (c, t))
    conn.commit()


def rows(conn, where="", args=()):
    sql = "SELECT * FROM zrs_requests"
    if where:
        sql += " WHERE " + where
    return [dict(r) for r in conn.execute(sql + " ORDER BY num, id", args)]


def uniq(conn, field):
    return [r[0] for r in conn.execute(
        "SELECT DISTINCT %s FROM zrs_requests WHERE IFNULL(%s,'')<>'' ORDER BY %s" % (field, field, field))]


def build_zrs_xlsx(path, r):
    """Форма ЗРС точно по образцу: жёлтая шапка, рамки C1:H3, тексты в колонке A."""
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from datetime import datetime as _dt
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Лист1"
    thin = Side(style="thin", color="000000")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    yellow = PatternFill("solid", fgColor="FFFF00")
    f9 = Font(name="Arial", size=9)
    f9b = Font(name="Arial", size=9, bold=True)
    f10 = Font(name="Arial", size=10)
    f11b = Font(name="Arial", size=11, bold=True)
    right = Alignment(horizontal="right", vertical="center")
    ctr = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    wrap = Alignment(horizontal="left", vertical="top", wrap_text=True)

    ws["A1"] = "от " + _genitive(r.get("author") or "")
    ws["A1"].font = f10
    ws["A1"].alignment = right

    heads = ["ответственный", "контрагент", "наименование платежа",
             "сумма", "дата оплаты", "комментарий"]
    for i, h in enumerate(heads):
        c = ws.cell(1, 3 + i, h)
        c.font = f9b
        c.fill = yellow
        c.alignment = ctr
        c.border = box

    lines = [x.strip() for x in str(r.get("to_whom") or "").split("\n") if x.strip()]
    ws["A2"] = lines[0] if lines else "руководителя проектов"
    ws["A3"] = lines[1] if len(lines) > 1 else "руководителю отдела Кудрявицкому А.Е."
    for a in ("A2", "A3"):
        ws[a].font = f10
        ws[a].alignment = right

    vals = [r.get("responsible"), r.get("counterparty"), r.get("payment_name"),
            num(r.get("amount")), None, r.get("comment")]
    for i, v in enumerate(vals):
        c = ws.cell(2, 3 + i, v)
        c.font = f9
        c.border = box
        c.alignment = left
    cf = ws.cell(2, 6)
    cf.number_format = '#,##0.00 ₽' if num(r.get("amount")) != int(num(r.get("amount"))) else '#,##0 ₽'
    cf.font = f9b
    cf.border = box
    cf.alignment = Alignment(horizontal="right", vertical="center")
    cg = ws.cell(2, 7)
    d = pdate(r.get("pay_date"))
    try:
        cg.value = _dt.strptime(d, DFMT)
        cg.number_format = "dd-mm-yy"
    except Exception:
        cg.value = d
    cg.font = f9
    cg.border = box
    cg.alignment = Alignment(horizontal="center", vertical="center")
    for col in range(3, 9):
        ws.cell(3, col).border = box
        ws.cell(3, col).font = f9

    ws["A6"] = "ЗРС"
    ws["A6"].font = f11b
    ws["A6"].alignment = Alignment(horizontal="center", vertical="center")

    for row, text in ((7, "Ситуация: " + str(r.get("situation") or "")),
                      (9, "Подробности:"),
                      (10, str(r.get("details") or "")),
                      (12, "Решение: " + str(r.get("decision") or ""))):
        c = ws.cell(row, 1, text)
        c.font = f10
        c.alignment = wrap
        n = max(1, len(text) // 112 + text.count("\n") + 1)
        ws.row_dimensions[row].height = 15 * n

    ws["A20"] = "СОГЛАСОВАНО:" + " " * 95 + "НЕ СОГЛАСОВАНО:"
    ws["A20"].font = f10
    ws["A20"].alignment = Alignment(horizontal="left", vertical="center")

    for col, w in (("A", 116.14), ("B", 3), ("C", 13), ("D", 12),
                 ("E", 28), ("F", 13), ("G", 13), ("H", 15)):
        ws.column_dimensions[col].width = w
    for rr in (1, 2, 3):
        ws.row_dimensions[rr].height = 16
    ws.row_dimensions[6].height = 18
    wb.create_sheet("Лист2")
    wb.create_sheet("Лист3")
    wb.save(path)
    return path


class ZrsDialog(tk.Toplevel):
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.project, self.app = db, db.conn, project or "", app
        self.title("ЗРС — заявки на расходование средств")
        self.geometry("1640x760")
        self.transient(parent)
        ensure(self.conn)
        self._ed = None
        self._id = None
        self._sort_key, self._sort_desc = self._ui_get()
        st = ttk.Style(self)
        st.configure("Zrs.Treeview", rowheight=27)
        st.configure("Zrs.Treeview.Heading", padding=(6, 10, 6, 10), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить ЗРС", self.add), ("Редактировать", self.edit),
                     ("ЗРС в Excel", self.export_one), ("Дублировать", self.dup),
                     ("Удалить", self.delete), ("Экспорт всех", self.export_all)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=10)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(8, 4))
        self.e_find = ttk.Entry(bar, width=22); self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Заявки · двойной клик по ячейке — правка · даты дд-мм-гг", padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in COLS], show="headings",
                                 height=16, style="Zrs.Treeview")
        for k, t, w in COLS:
            self.tree.heading(k, text=t, command=lambda kk=k: self.sort_by(kk))
            self.tree.column(k, width=w, anchor="e" if k in NUMF else "w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("ok", background="#e8f5e9")
        self.tree.tag_configure("no", background="#fdecea")
        self.tree.tag_configure("sum", background="#e8f0fe", font=("Arial", 9, "bold"))
        self.tree.bind("<Double-1>", self.cell)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit())

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333", justify="left")
        self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload(); self.update_idletasks()
        try: self.grab_set()
        except tk.TclError: pass

    def data(self):
        q = (self.e_find.get() or "").strip().lower()
        rs = rows(self.conn, "project_name=?", (self.project,)) if (self.v_proj.get() and self.project) else rows(self.conn)
        if q:
            rs = [r for r in rs if q in " ".join(str(v or "") for v in r.values()).lower()]
        return rs

    def reload(self):
        self.kill()
        for i in self.tree.get_children(): self.tree.delete(i)
        rs = self._sorted(self.data())
        self._heads()
        total = 0.0
        for r in rs:
            vals = []
            for k, _, _ in COLS:
                v = r.get(k, "")
                if k in NUMF:
                    vals.append(money(v)); total += num(v)
                elif k in DATEF:
                    vals.append(pdate(v))
                elif k == "to_whom":
                    vals.append(" / ".join(x.strip() for x in str(v or "").split("\n") if x.strip()))
                else:
                    vals.append(v or "")
            tag = "ok" if (r.get("approved") or "").upper().startswith("СОГЛАС") else (
                "no" if "НЕ СОГЛАС" in (r.get("approved") or "").upper() else ())
            self.tree.insert("", tk.END, iid=str(r["id"]), values=vals,
                             tags=(tag,) if tag else ())
        tv = ["ИТОГО"] + [""] * (len(COLS) - 1)
        tv[[k for k, _, _ in COLS].index("amount")] = money(total)
        self.tree.insert("", tk.END, iid="__sum", values=tv, tags=("sum",))
        self.lbl.config(text="заявок: %d · сумма: %s" % (len(rs), money(total)))
        if self._id and self.tree.exists(str(self._id)):
            self.tree.selection_set(str(self._id))
        self.pick()

    def pick(self, e=None):
        s = self.tree.selection()
        self._id = int(s[0]) if s and s[0] != "__sum" else None
        if self._id is None:
            self.detail.config(text="")
            return
        r = self.get(self._id)
        if r:
            self.detail.config(text="ЗРС №%s · %s · %s · %s · %s" % (
                r["num"], r["project_name"] or "без проекта", r["counterparty"] or "—",
                money(r["amount"]), r["approved"] or ""))

    def get(self, rid):
        r = self.conn.execute("SELECT * FROM zrs_requests WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def upd(self, rid, field, value):
        self.conn.execute("UPDATE zrs_requests SET %s=?, updated_at=? WHERE id=?" % field,
                          (value, datetime.now().strftime("%d.%m.%Y %H:%M:%S"), rid))
        self.conn.commit()
        self.reload()
        if self.tree.exists(str(rid)): self.tree.selection_set(str(rid))

    def kill(self):
        if self._ed is not None:
            try: self._ed.destroy()
            except Exception: pass
            self._ed = None

    def cell(self, e):
        if self.tree.identify_region(e.x, e.y) != "cell": return
        row = self.tree.identify_row(e.y); col = self.tree.identify_column(e.x)
        if not row or row == "__sum" or not col: return
        key = COLS[int(col[1:]) - 1][0]
        box = self.tree.bbox(row, col)
        if not box: return
        x, y, w, h = box
        self.kill()
        rid = int(row)
        r = self.get(rid)
        opts = {"approved": STATES, "responsible": uniq(self.conn, "responsible"),
                "counterparty": _suppliers(self.db),
                "author": uniq(self.conn, "author"),
                "project_name": _projects(self.db),
                "payment_name": uniq(self.conn, "payment_name")}
        if key in opts and opts[key]:
            fr = ttk.Frame(self.tree); fr.place(x=x, y=y, width=w, height=h)
            cb = ttk.Combobox(fr, values=opts[key])
            cb.set(r.get(key) or ""); cb.pack(side=tk.LEFT, fill="both", expand=True)

            def ok(ev=None):
                v = cb.get().strip(); self.kill(); self.upd(rid, key, v)
            ttk.Button(fr, text="✓", width=2, command=ok).pack(side=tk.RIGHT)
            cb.focus_set()
            cb.bind("<Return>", ok); cb.bind("<<ComboboxSelected>>", ok)
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return
        ent = ttk.Entry(self.tree)
        cur = money(r.get(key)).replace(" ₽", "").replace(" ", "") if key in NUMF else (
            pdate(r.get(key)) if key in DATEF else str(r.get(key) or ""))
        if key == "to_whom":
            cur = str(r.get(key) or "").replace("\n", " / ")
        ent.insert(0, cur)
        ent.select_range(0, tk.END); ent.place(x=x, y=y, width=w, height=h); ent.focus_set()

        def commit(ev=None):
            v = ent.get().strip()
            if key in NUMF:
                val = num(v)
            elif key in DATEF:
                val = pdate(v)
            elif key == "num":
                val = int(num(v))
            elif key == "to_whom":
                val = "\n".join(x.strip() for x in v.split("/") if x.strip())
            else:
                val = v
            self.kill(); self.upd(rid, key, val)
        ent.bind("<Return>", commit); ent.bind("<Tab>", commit)
        ent.bind("<Escape>", lambda ev: self.kill()); ent.bind("<FocusOut>", commit)
        self._ed = ent

    def add(self):
        n = self.conn.execute("SELECT IFNULL(MAX(num),0)+1 n FROM zrs_requests").fetchone()["n"]
        who = uniq(self.conn, "author")
        resp = uniq(self.conn, "responsible")
        self.conn.execute("""INSERT INTO zrs_requests
            (num,req_date,project_name,author,to_whom,responsible,payment_name,pay_date,approved,decision,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (n, TODAY(), self.project, "Елистратов А.И",
             "руководителя проектов\nруководителю отдела Кудрявицкому А.Е.",
             resp[0] if resp else "Елистратов", "Новый платёж", TODAY(),
             "На согласовании", "Предлагаю оплатить",
             datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        self.conn.commit()
        rid = self.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        self._id = rid
        self.reload()
        self.edit()

    def dup(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        r = self.get(self._id)
        n = self.conn.execute("SELECT IFNULL(MAX(num),0)+1 n FROM zrs_requests").fetchone()["n"]
        keys = [k for k in r if k not in ("id", "num")]
        self.conn.execute("INSERT INTO zrs_requests (num,%s) VALUES (?,%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [n] + [r[k] for k in keys])
        self.conn.commit()
        self._id = self.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        self.reload()

    def delete(self):
        if self._id is None: return
        if messagebox.askyesno("Удалить", "Удалить ЗРС №%s?" % self.get(self._id)["num"], parent=self):
            self.conn.execute("DELETE FROM zrs_requests WHERE id=?", (self._id,))
            self.conn.commit(); self._id = None; self.reload()

    def edit(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        r = self.get(self._id)
        win = tk.Toplevel(self); win.title("ЗРС №%s — все поля" % r["num"])
        win.geometry("900x720"); win.transient(self)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=10, pady=8)
        ents = {}

        f1 = ttk.Frame(nb, padding=12); nb.add(f1, text="  Основное  ")
        base = [("num", "№"), ("req_date", "Дата заявки"), ("project_name", "Проект"),
                ("author", "От (ФИО)"), ("responsible", "Ответственный"),
                ("counterparty", "Контрагент"), ("payment_name", "Наименование платежа"),
                ("amount", "Сумма, ₽"), ("pay_date", "Дата оплаты"), ("comment", "Комментарий")]
        for i, (k, lab) in enumerate(base):
            ttk.Label(f1, text=lab + ":").grid(row=i, column=0, sticky="w", pady=3)
            opts = {"author": uniq(self.conn, "author"), "responsible": uniq(self.conn, "responsible"),
                    "counterparty": _suppliers(self.db),
                    "project_name": _projects(self.db),
                    "payment_name": uniq(self.conn, "payment_name")}
            if k in opts and opts[k]:
                w = ttk.Combobox(f1, values=opts[k], width=58)
                w.set(r.get(k) or "")
            else:
                w = ttk.Entry(f1, width=60)
                v = r.get(k)
                w.insert(0, money(v).replace(" ₽", "").replace(" ", "") if k in NUMF else (
                    pdate(v) if k in DATEF else str(v or "")))
            w.grid(row=i, column=1, sticky="ew", pady=2)
            ents[k] = w
        ttk.Label(f1, text="Кому (по строкам):").grid(row=len(base), column=0, sticky="nw", pady=3)
        t_to = tk.Text(f1, height=3, width=60); t_to.insert("1.0", r.get("to_whom") or "")
        t_to.grid(row=len(base), column=1, sticky="ew"); ents["to_whom"] = t_to
        f1.grid_columnconfigure(1, weight=1)

        f2 = ttk.Frame(nb, padding=12); nb.add(f2, text="  Тексты ЗРС  ")
        for i, (k, lab) in enumerate([("situation", "Ситуация"), ("details", "Подробности"),
                                      ("decision", "Решение")]):
            ttk.Label(f2, text=lab + ":").grid(row=i * 2, column=0, sticky="nw", pady=(8, 2))
            t = tk.Text(f2, height=6, width=96, wrap=tk.WORD)
            t.insert("1.0", r.get(k) or "")
            t.grid(row=i * 2 + 1, column=0, sticky="ew")
            ents[k] = t
        f2.grid_columnconfigure(0, weight=1)

        f3 = ttk.Frame(nb, padding=12); nb.add(f3, text="  Согласование  ")
        ttk.Label(f3, text="Статус:").grid(row=0, column=0, sticky="w", pady=4)
        c_ap = ttk.Combobox(f3, values=STATES, width=30); c_ap.set(r.get("approved") or STATES[0])
        c_ap.grid(row=0, column=1, sticky="w"); ents["approved"] = c_ap
        ttk.Label(f3, text="Кем согласовано:").grid(row=1, column=0, sticky="w", pady=4)
        e_by = ttk.Entry(f3, width=44); e_by.insert(0, r.get("approved_by") or "")
        e_by.grid(row=1, column=1, sticky="w"); ents["approved_by"] = e_by

        def save():
            vals = {}
            for k, w in ents.items():
                v = w.get("1.0", tk.END).strip() if isinstance(w, tk.Text) else w.get().strip()
                if k in NUMF:
                    vals[k] = num(v)
                elif k in DATEF:
                    vals[k] = pdate(v)
                elif k == "num":
                    vals[k] = int(num(v))
                else:
                    vals[k] = v
            vals["updated_at"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            self.conn.execute("UPDATE zrs_requests SET %s WHERE id=?" % ",".join(
                k + "=?" for k in vals), list(vals.values()) + [self._id])
            self.conn.commit()
            win.destroy(); self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Сохранить и выгрузить", command=lambda: (save(), self.export_one())).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy()); win.grab_set()

    def export_one(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите заявку", parent=self); return
        r = self.get(self._id)
        d = filedialog.askdirectory(parent=self, title="Папка для сохранения ЗРС")
        if not d: return
        name = _zrs_filename(r)
        name = re.sub(r'[<>:"/\\|?*]', "-", name).strip()
        path = os.path.join(d, name)
        try:
            build_zrs_xlsx(path, r)
        except Exception as e:
            messagebox.showerror("ЗРС", "Не удалось создать файл:" + NL + str(e), parent=self); return
        if messagebox.askyesno("ЗРС сохранена", path + NL + NL + "Сумма: " + money(r["amount"]) +
                               NL + NL + "Открыть файл?", parent=self):
            try: os.startfile(path)
            except Exception: pass

    def export_all(self):
        d = filedialog.askdirectory(parent=self, title="Папка для выгрузки всех ЗРС")
        if not d: return
        n = 0
        for r in self.data():
            name = re.sub(r'[<>:"/\\|?*]', "-", _zrs_filename(r)).strip()
            try:
                build_zrs_xlsx(os.path.join(d, name), r)
                n += 1
            except Exception:
                pass
        messagebox.showinfo("Экспорт", "Сохранено файлов: %d" % n + NL + d, parent=self)

    # ---------- сортировка с сохранением ----------
    def _ui_get(self):
        c = self.conn
        c.execute("""CREATE TABLE IF NOT EXISTS zrs_ui (
            id INTEGER PRIMARY KEY, sort_key TEXT DEFAULT 'num', sort_desc INTEGER DEFAULT 0)""")
        c.execute("INSERT OR IGNORE INTO zrs_ui (id) VALUES (1)")
        c.commit()
        r = c.execute("SELECT sort_key, sort_desc FROM zrs_ui WHERE id=1").fetchone()
        key = (r[0] if r else "num") or "num"
        if key not in [k for k, _, _ in COLS]:
            key = "num"
        return key, int((r[1] if r else 0) or 0)

    def _ui_set(self, key, desc):
        try:
            self.conn.execute("UPDATE zrs_ui SET sort_key=?, sort_desc=? WHERE id=1",
                              (key, 1 if desc else 0))
            self.conn.commit()
        except Exception:
            pass

    def sort_by(self, key):
        if getattr(self, "_sort_key", None) == key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_key, self._sort_desc = key, False
        self._ui_set(self._sort_key, self._sort_desc)
        self.reload()

    def _heads(self):
        for k, t, _w in COLS:
            mark = (" ▼" if self._sort_desc else " ▲") if k == self._sort_key else ""
            try:
                self.tree.heading(k, text=t + mark, command=lambda kk=k: self.sort_by(kk))
            except Exception:
                pass

    def _sorted(self, rs):
        k = getattr(self, "_sort_key", "num")
        desc = getattr(self, "_sort_desc", False)

        def keyf(r):
            v = r.get(k)
            if k in NUMF or k == "num":
                return (0, num(v), "")
            if k in DATEF or k == "pay_date":
                try:
                    return (0, datetime.strptime(pdate(v), DFMT).toordinal(), "")
                except Exception:
                    return (1, 0, "")
            return (0, 0, str(v or "").lower())
        try:
            return sorted(rs, key=keyf, reverse=desc)
        except Exception:
            return rs
