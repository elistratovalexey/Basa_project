# -*- coding: utf-8 -*-
"""Паспортные данные: таблица с inline-правкой, карточка, импорт Excel, сортировка."""
import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

ORGS = ['ООО "ВЕКТОР ГРУПП"', 'ООО "ПК "АМИС"']
DFMT = "%d.%m.%Y"
SEX = ["муж", "жен"]

COLS = [("num", "№", 46), ("org", "Организация", 175),
        ("last_name", "Фамилия", 125), ("first_name", "Имя", 105),
        ("middle_name", "Отчество", 125), ("birth_date", "Дата рождения", 105),
        ("citizenship", "Гражданство", 145), ("sex", "Пол", 55),
        ("birth_place", "Место рождения", 175),
        ("reg_address", "Адрес регистрации", 225),
        ("live_address", "Адрес факт. проживания", 225),
        ("passport", "Паспортные данные", 225), ("snils", "СНИЛС", 125),
        ("inn", "ИНН физ. лица", 125), ("phone", "Личный телефон", 130),
        ("relatives_abroad", "Родственники за границей", 235),
        ("criminal", "Уголовная ответственность", 215),
        ("criminal_case", "Уголовное дело", 195), ("pmj", "Выезд на ПМЖ", 175)]

FULL = {
    "num": "№ п/п", "org": "Организация",
    "last_name": "Фамилия", "first_name": "Имя", "middle_name": "Отчество",
    "birth_date": "Дата рождения",
    "citizenship": "Гражданство (если изменял — какое было ранее, когда и по какой причине; "
                   "при втором гражданстве — указать)",
    "sex": "Пол", "birth_place": "Место рождения",
    "reg_address": "Адрес регистрации (данные из паспорта)",
    "live_address": "Адрес временной регистрации и фактического проживания",
    "passport": "Паспортные данные", "snils": "№ СНИЛС", "inn": "ИНН физ. лица",
    "relatives_abroad": "Фамилия, имя, отчество, гражданство, адрес близких родственников, "
                        "проживающих за границей",
    "criminal": "Привлекались ли Вы и (или) Ваши родственники к уголовной ответственности? "
                "(при наличии судимостей, включая снятые, указать когда и за что)",
    "criminal_case": "Возбуждалось ли в отношении Вас и (или) Ваших родственников уголовное дело? "
                     "(если да — когда, за что, основания прекращения)",
    "phone": "Личный телефон",
    "pmj": "Сведения об оформлении документов о выезде на ПМЖ (в др. государство)",
}
LONG = {"citizenship", "reg_address", "live_address", "passport", "birth_place",
        "relatives_abroad", "criminal", "criminal_case", "pmj"}
GROUPS = [("Основное", ["num", "org", "last_name", "first_name", "middle_name",
                        "birth_date", "sex", "birth_place", "citizenship", "phone"]),
          ("Адреса и документы", ["reg_address", "live_address", "passport", "snils", "inn"]),
          ("Анкета", ["relatives_abroad", "criminal", "criminal_case", "pmj"])]
FIELDS = [k for k, _, _ in COLS]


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
              "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%m/%d/%Y"):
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


def ensure(conn):
    cols = ", ".join("%s TEXT DEFAULT ''" % k for k in FIELDS if k != "num")
    conn.execute("CREATE TABLE IF NOT EXISTS passports "
                 "(id INTEGER PRIMARY KEY AUTOINCREMENT, num INTEGER DEFAULT 0, %s)" % cols)
    have = {r[1] for r in conn.execute("PRAGMA table_info(passports)")}
    for k in FIELDS:
        if k not in have:
            t = "INTEGER" if k == "num" else "TEXT"
            conn.execute("ALTER TABLE passports ADD COLUMN %s %s DEFAULT ''" % (k, t))
    conn.execute("CREATE TABLE IF NOT EXISTS passport_ui "
                 "(id INTEGER PRIMARY KEY, sk TEXT DEFAULT 'num', sd INTEGER DEFAULT 0)")
    conn.execute("INSERT OR IGNORE INTO passport_ui (id) VALUES (1)")
    conn.commit()


def rows(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM passports")]


def norm(s):
    return re.sub(r"[^а-яa-z0-9]", "", str(s or "").lower())


def map_header(h):
    t = norm(h)
    if not t:
        return None
    if "родственник" in t and "границ" in t:
        return "relatives_abroad"
    if "привлекал" in t:
        return "criminal"
    if "возбуждал" in t:
        return "criminal_case"
    if "пмж" in t:
        return "pmj"
    if "снилс" in t:
        return "snils"
    if "инн" in t:
        return "inn"
    if "адрес" in t or "регистрац" in t or "фактич" in t or "прожив" in t:
        if "временн" in t or "фактич" in t or "прожив" in t:
            return "live_address"
        return "reg_address"
    if "паспорт" in t:
        return "passport"
    if "месторождения" in t:
        return "birth_place"
    if "датарождения" in t:
        return "birth_date"
    if "гражданств" in t:
        return "citizenship"
    if t == "пол":
        return "sex"
    if "телефон" in t:
        return "phone"
    if t == "отчество":
        return "middle_name"
    if t == "имя":
        return "first_name"
    if t == "фамилия":
        return "last_name"
    if "организац" in t or t.startswith("ооо"):
        return "org"
    if t in ("пп", "№пп", "номер", "№"):
        return "num"
    return None


def read_sheet(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb.worksheets:
            data = [[c for c in r] for r in ws.iter_rows(values_only=True)]
            if any(map_header(c) for r in data[:12] for c in (r or [])):
                return data
        return [[c for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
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
            sample = f.read(4096)
            f.seek(0)
            delim = ";" if sample.count(";") > sample.count(",") else ","
            return list(csv.reader(f, delimiter=delim))
    raise RuntimeError("Поддерживаются .xlsx, .xls, .csv")


def _nk(v):
    """Ключ сравнения: без регистра, пробелов, пунктуации; ё -> е."""
    return re.sub(r"[^а-яa-z0-9]", "", str(v or "").lower().replace("ё", "е"))


def _dg(v):
    return re.sub(r"\D", "", str(v or ""))


def find_match(conn, rec):
    """Частичное совпадение: (id, причина) либо (None, причина отказа)."""
    ln, fn, mn = _nk(rec.get("last_name")), _nk(rec.get("first_name")), _nk(rec.get("middle_name"))
    bd = pdate(rec.get("birth_date"))
    pas, sn, inn, ph = (_dg(rec.get("passport")), _dg(rec.get("snils")),
                        _dg(rec.get("inn")), _dg(rec.get("phone")))
    best, top, why, tie = None, 0, "", False
    for r in conn.execute("SELECT * FROM passports"):
        d = dict(r)
        sc, w = 0, []
        rln, rfn, rmn = _nk(d.get("last_name")), _nk(d.get("first_name")), _nk(d.get("middle_name"))
        rbd = pdate(d.get("birth_date"))
        if pas and _dg(d.get("passport")) == pas:
            sc += 100; w.append("паспорт")
        if sn and _dg(d.get("snils")) == sn:
            sc += 100; w.append("СНИЛС")
        if inn and _dg(d.get("inn")) == inn:
            sc += 100; w.append("ИНН")
        three = bool(ln and fn and mn and ln == rln and fn == rfn and mn == rmn)
        two = bool(ln and fn and ln == rln and fn == rfn)
        deq = bool(bd and rbd and bd == rbd)
        if three and deq:
            sc += 90; w.append("ФИО+дата")
        elif three:
            sc += 70; w.append("ФИО")
        elif two and deq:
            sc += 65; w.append("фамилия+имя+дата")
        elif two:
            sc += 40; w.append("фамилия+имя")
        elif ln and ln == rln and deq:
            sc += 25; w.append("фамилия+дата")
        if ph and _dg(d.get("phone")) == ph:
            sc += 20; w.append("телефон")
        if sc > top:
            best, top, why, tie = d["id"], sc, ", ".join(w), False
        elif sc == top and sc > 0 and d["id"] != best:
            tie = True
    if best is None or top < 40:
        return None, ""
    if tie:
        return None, "неоднозначно"
    return best, why


def import_rows(conn, data, log=None):
    hdr_i, mapping = None, {}
    for i, row in enumerate(data[:15]):
        m = {}
        for j, c in enumerate(row or []):
            k = map_header(c)
            if k and k not in m:
                m[k] = j
        if "last_name" in m and "first_name" in m and len(m) >= 4:
            hdr_i, mapping = i, m
            break
    if hdr_i is None:
        raise RuntimeError("Не найдена строка заголовков (нужны хотя бы «Фамилия» и «Имя»).")
    added = updated = 0
    skipped = []
    cur_org = ""
    for row in data[hdr_i + 1:]:
        cells = [("" if c is None else str(c).strip()) for c in (row or [])]
        filled = [c for c in cells if c]
        if not filled:
            continue
        joined = " ".join(filled)
        if len(filled) <= 2 and "ооо" in joined.lower():
            cur_org = filled[0].split(",")[0].strip()
            continue
        rec = {}
        for k, j in mapping.items():
            v = cells[j] if j < len(cells) else ""
            rec[k] = pdate(v) if k == "birth_date" else v
        if not (rec.get("last_name") or rec.get("first_name")):
            continue
        if cur_org and not rec.get("org"):
            rec["org"] = cur_org
        if rec.get("sex"):
            t = rec["sex"].lower()
            rec["sex"] = "муж" if t.startswith("м") else ("жен" if t.startswith("ж") else rec["sex"])
        rid, why = find_match(conn, rec)
        if rid:
            upd = {k: v for k, v in rec.items() if v and k != "num"}
            if upd:
                conn.execute("UPDATE passports SET %s WHERE id=?" %
                             ",".join(k + "=?" for k in upd), list(upd.values()) + [rid])
                updated += 1
                if log:
                    log("обновлён #%s (%s): %s %s" % (rid, why, rec.get("last_name", ""),
                                                     rec.get("first_name", "")))
        elif why == "неоднозначно":
            skipped.append("%s %s" % (rec.get("last_name", ""), rec.get("first_name", "")))
            if log:
                log("пропуск (неоднозначно): %s %s" % (rec.get("last_name", ""), rec.get("first_name", "")))
        else:
            n = conn.execute("SELECT IFNULL(MAX(num),0)+1 n FROM passports").fetchone()[0]
            try:
                rec["num"] = int(float(rec.get("num") or 0)) or n
            except (TypeError, ValueError):
                rec["num"] = n
            keys = [k for k in FIELDS if k in rec]
            conn.execute("INSERT INTO passports (%s) VALUES (%s)" %
                         (",".join(keys), ",".join("?" for _ in keys)), [rec[k] for k in keys])
            added += 1
    conn.commit()
    if log:
        log("импорт: добавлено %d, обновлено %d, пропущено %d" % (added, updated, len(skipped)))
    return added, updated


def export_xlsx(path, data):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Паспортные данные"
    ws["A1"] = "Приложение № 1"
    ws["A1"].font = Font(bold=True)
    thin = Side(style="thin", color="808080")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    for i, k in enumerate(FIELDS, start=1):
        c = ws.cell(2, i, FULL[k])
        c.font = Font(bold=True, size=9)
        c.fill = PatternFill("solid", fgColor="FFF2CC")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = box
    ws.row_dimensions[2].height = 72
    r = 3
    for d in data:
        for i, k in enumerate(FIELDS, start=1):
            c = ws.cell(r, i, d.get(k) or "")
            c.border = box
            c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    for i, k in enumerate(FIELDS, start=1):
        w = 12 if k in ("num", "sex") else (18 if k in ("birth_date", "snils", "inn", "phone") else 34)
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws.freeze_panes = "D3"
    wb.save(path)
    return path


class PassportDialog(tk.Toplevel):
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.app = db, db.conn, app
        self.title("Паспортные данные")
        self.geometry("1720x820")
        self.transient(parent)
        ensure(self.conn)
        self._id = None
        self._ed = None
        r = self.conn.execute("SELECT sk, sd FROM passport_ui WHERE id=1").fetchone()
        self._sk = (r[0] if r else "num") or "num"
        self._sd = int((r[1] if r else 0) or 0)
        st = ttk.Style(self)
        st.configure("Ps.Treeview", rowheight=26)
        st.configure("Ps.Treeview.Heading", padding=(5, 9, 5, 9), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить", self.add), ("Редактировать", self.edit),
                     ("Дублировать", self.dup), ("Удалить", self.delete),
                     ("Импорт из Excel", self.do_import), ("Экспорт в Excel", self.do_export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Организация:").pack(side=tk.LEFT, padx=(12, 4))
        self.c_org = ttk.Combobox(bar, values=["Все"] + ORGS, state="readonly", width=24)
        self.c_org.set("Все"); self.c_org.pack(side=tk.LEFT)
        self.c_org.bind("<<ComboboxSelected>>", lambda e: self.reload())
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=22); self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Сотрудники · двойной клик по ячейке — правка · клик по заголовку — сортировка",
                             padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=FIELDS, show="headings", height=20, style="Ps.Treeview")
        for k, t, w in COLS:
            self.tree.heading(k, text=t, command=lambda kk=k: self.sort_by(kk))
            self.tree.column(k, width=w, anchor="center" if k in ("num", "sex", "birth_date") else "w")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns"); hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1); top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("odd", background="#f6f8fa")
        self.tree.bind("<Double-1>", self.cell)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Return>", lambda e: self.edit())

        foot = ttk.Frame(self, padding=(10, 2, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333333")
        self.detail.pack(side=tk.LEFT)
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
        org = self.c_org.get()
        if org and org != "Все":
            rs = [r for r in rs if (r.get("org") or "") == org]
        q = (self.e_find.get() or "").strip().lower()
        if q:
            rs = [r for r in rs if q in " ".join(str(v or "") for v in r.values()).lower()]
        return rs

    def keyf(self, r):
        k = self._sk
        if k == "num":
            try:
                return (0, float(r.get("num") or 0), "")
            except (TypeError, ValueError):
                return (1, 0, "")
        if k == "birth_date":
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
        self.conn.execute("UPDATE passport_ui SET sk=?, sd=? WHERE id=1",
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
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=[r.get(k) or "" for k in FIELDS],
                             tags=("odd",) if n % 2 else ())
        self.lbl.config(text="записей: %d" % len(rs))
        if self._id and self.tree.exists(str(self._id)):
            self.tree.selection_set(str(self._id))
        self.pick()

    def get(self, rid):
        r = self.conn.execute("SELECT * FROM passports WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def pick(self, e=None):
        s = self.tree.selection()
        self._id = int(s[0]) if s else None
        if self._id is None:
            self.detail.config(text=""); return
        r = self.get(self._id) or {}
        self.detail.config(text="%s %s %s · %s · %s · паспорт: %s" % (
            r.get("last_name") or "", r.get("first_name") or "", r.get("middle_name") or "",
            r.get("birth_date") or "—", r.get("org") or "—", r.get("passport") or "—"))

    def upd(self, rid, key, val):
        self.conn.execute("UPDATE passports SET %s=? WHERE id=?" % key, (val, rid))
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
            if key == "num":
                try:
                    v = int(float(str(v).replace(",", ".")))
                except (TypeError, ValueError):
                    v = 0
            elif key == "birth_date":
                v = pdate(v)
            self.upd(rid, key, v)

        if key in ("org", "sex"):
            fr = ttk.Frame(self.tree); fr.place(x=x, y=y, width=max(w, 170), height=h)
            cb = ttk.Combobox(fr, values=ORGS if key == "org" else SEX, state="readonly")
            cb.set(r.get(key) or ""); cb.pack(fill="both", expand=True)
            cb.focus_set()
            cb.bind("<<ComboboxSelected>>", lambda ev: commit(cb.get()))
            cb.bind("<Return>", lambda ev: commit(cb.get()))
            cb.bind("<Escape>", lambda ev: self.kill())
            self._ed = fr
            return
        if key == "birth_date":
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
        ent.place(x=x, y=y, width=max(w, 220) if key in LONG else w, height=h)
        ent.focus_set()
        ent.bind("<Return>", lambda ev: commit(ent.get()))
        ent.bind("<Tab>", lambda ev: commit(ent.get()))
        ent.bind("<Escape>", lambda ev: self.kill())
        ent.bind("<FocusOut>", lambda ev: commit(ent.get()))
        self._ed = ent

    # ---------- операции ----------
    def add(self):
        n = self.conn.execute("SELECT IFNULL(MAX(num),0)+1 n FROM passports").fetchone()[0]
        org = self.c_org.get()
        cur = self.conn.execute(
            "INSERT INTO passports (num, org, citizenship) VALUES (?,?,?)",
            (n, "" if org == "Все" else org, "РФ"))
        self.conn.commit()
        self._id = cur.lastrowid
        self.reload()
        self.edit()

    def dup(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите запись", parent=self); return
        r = self.get(self._id)
        n = self.conn.execute("SELECT IFNULL(MAX(num),0)+1 n FROM passports").fetchone()[0]
        keys = [k for k in FIELDS if k != "num"]
        self.conn.execute("INSERT INTO passports (num,%s) VALUES (?,%s)" %
                          (",".join(keys), ",".join("?" for _ in keys)),
                          [n] + [r.get(k) or "" for k in keys])
        self.conn.commit()
        self._id = self.conn.execute("SELECT last_insert_rowid() i").fetchone()[0]
        self.reload()

    def delete(self):
        if self._id is None:
            return
        r = self.get(self._id) or {}
        if messagebox.askyesno("Удалить", "Удалить запись: %s %s?" %
                               (r.get("last_name") or "", r.get("first_name") or ""), parent=self):
            self.conn.execute("DELETE FROM passports WHERE id=?", (self._id,))
            self.conn.commit()
            self._id = None
            self.reload()

    def edit(self):
        if self._id is None:
            messagebox.showwarning("Внимание", "Выберите запись", parent=self); return
        r = self.get(self._id)
        win = tk.Toplevel(self)
        win.title("Паспортные данные — %s %s" % (r.get("last_name") or "", r.get("first_name") or ""))
        win.geometry("900x720"); win.transient(self)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=10, pady=8)
        ents = {}
        for title, keys in GROUPS:
            f = ttk.Frame(nb, padding=12); nb.add(f, text="  " + title + "  ")
            row = 0
            for k in keys:
                ttk.Label(f, text=FULL[k] + ":", wraplength=840, justify="left").grid(
                    row=row, column=0, sticky="w", pady=(8, 2))
                row += 1
                if k in LONG:
                    w = tk.Text(f, height=3, width=96, wrap=tk.WORD)
                    w.insert("1.0", r.get(k) or "")
                elif k == "org":
                    w = ttk.Combobox(f, values=ORGS, width=40); w.set(r.get(k) or "")
                elif k == "sex":
                    w = ttk.Combobox(f, values=SEX, state="readonly", width=12); w.set(r.get(k) or "")
                elif k == "birth_date":
                    try:
                        from dialogs.date_entry import DateEntry
                        w = DateEntry(f, width=14)
                    except Exception:
                        w = ttk.Entry(f, width=16)
                    w.delete(0, tk.END); w.insert(0, pdate(r.get(k)))
                else:
                    w = ttk.Entry(f, width=60); w.insert(0, str(r.get(k) or ""))
                w.grid(row=row, column=0, sticky="ew")
                ents[k] = w
                row += 1
            f.grid_columnconfigure(0, weight=1)

        def save():
            vals = {}
            for k, w in ents.items():
                if isinstance(w, tk.Text):
                    v = w.get("1.0", tk.END).strip()
                else:
                    v = w.get().strip()
                if k == "num":
                    try:
                        v = int(float(v.replace(",", ".")))
                    except (TypeError, ValueError):
                        v = 0
                elif k == "birth_date":
                    v = pdate(v)
                vals[k] = v
            self.conn.execute("UPDATE passports SET %s WHERE id=?" %
                              ",".join(k + "=?" for k in vals), list(vals.values()) + [self._id])
            self.conn.commit()
            win.destroy()
            self.reload()

        b = ttk.Frame(win, padding=(10, 0, 10, 10)); b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def do_import(self):
        p = filedialog.askopenfilename(
            parent=self, title="Файл с паспортными данными",
            filetypes=[("Excel", "*.xlsx *.xls *.xlsm"), ("CSV", "*.csv"), ("Все файлы", "*.*")])
        if not p:
            return
        try:
            data = read_sheet(p)
            a, u = import_rows(self.conn, data, log=lambda m: print("[passport]", m))
        except Exception as e:
            messagebox.showerror("Импорт", str(e), parent=self)
            return
        self.reload()
        messagebox.showinfo("Импорт", "Добавлено: %d\nОбновлено: %d\n\n%s" % (a, u, p), parent=self)

    def do_export(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                         initialfile="Паспортные данные.xlsx")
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
