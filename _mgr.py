# -*- coding: utf-8 -*-
import pathlib, subprocess, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
ROOT = pathlib.Path(r"F:\Basa_project")
(ROOT / "dialogs").mkdir(exist_ok=True)

MGR = r'''# -*- coding: utf-8 -*-
"""База менеджеров: справочник, быстрый выбор, контроль использования."""
import tkinter as tk
from tkinter import ttk, messagebox

FIELDS = [("name", "ФИО", 240), ("short_name", "Кратко", 120),
          ("position", "Должность", 165), ("phone", "Телефон", 125),
          ("email", "E-mail", 175), ("note", "Примечание", 240)]


def ensure_managers(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS managers (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        short_name TEXT DEFAULT '', position TEXT DEFAULT '',
        phone TEXT DEFAULT '', email TEXT DEFAULT '', note TEXT DEFAULT '')""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(managers)")}
    for k, _, _ in FIELDS:
        if k not in have and k != "name":
            conn.execute("ALTER TABLE managers ADD COLUMN %s TEXT DEFAULT ''" % k)
    if conn.execute("SELECT COUNT(*) c FROM managers").fetchone()["c"] == 0:
        names = set()
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
            for c in ("manager", "manager_name", "responsible"):
                if c in cols:
                    for r in conn.execute("SELECT DISTINCT %s v FROM projects" % c):
                        v = (r["v"] or "").strip()
                        if v:
                            names.add(v)
        except Exception:
            pass
        try:
            t = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "responsibles" in t:
                for r in conn.execute("SELECT name v FROM responsibles"):
                    v = (r["v"] or "").strip()
                    if v:
                        names.add(v)
        except Exception:
            pass
        for n in sorted(names):
            conn.execute("INSERT OR IGNORE INTO managers (name) VALUES (?)", (n,))
    conn.commit()


def managers(conn):
    ensure_managers(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM managers ORDER BY name")]


def add_manager(conn, vals):
    name = (vals.get("name") or "").strip()
    if not name:
        return None, "Укажите ФИО менеджера"
    try:
        cur = conn.execute(
            "INSERT INTO managers (name,short_name,position,phone,email,note) VALUES (?,?,?,?,?,?)",
            (name, vals.get("short_name", ""), vals.get("position", ""),
             vals.get("phone", ""), vals.get("email", ""), vals.get("note", "")))
        conn.commit()
        return cur.lastrowid, ""
    except Exception as e:
        return None, "Менеджер с таким ФИО уже есть" if "UNIQUE" in str(e) else str(e)


def ask_new_manager(parent, conn, prefill=""):
    win = tk.Toplevel(parent)
    win.title("Новый менеджер")
    win.geometry("480x340")
    win.transient(parent)
    f = ttk.Frame(win, padding=12)
    f.pack(fill="both", expand=True)
    ents = {}
    for i, (k, lab, _) in enumerate(FIELDS):
        ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3)
        e = ttk.Entry(f, width=34)
        e.grid(row=i, column=1, sticky="ew")
        ents[k] = e
    if prefill:
        ents["name"].insert(0, prefill)
    f.grid_columnconfigure(1, weight=1)
    res = {"id": None}

    def save():
        rid, err = add_manager(conn, {k: ents[k].get().strip() for k in ents})
        if rid is None:
            messagebox.showwarning("Внимание", err, parent=win)
            return
        res["id"] = rid
        win.destroy()

    b = ttk.Frame(win, padding=(12, 0, 12, 12))
    b.pack(fill="x")
    ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
    win.bind("<Escape>", lambda e: win.destroy())
    win.bind("<Return>", lambda e: save())
    ents["name"].focus_set()
    win.grab_set()
    parent.wait_window(win)
    return res["id"]


class ManagersDialog(tk.Toplevel):
    def __init__(self, parent, conn, on_changed=None):
        super().__init__(parent)
        self.conn, self.on_changed = conn, on_changed
        self.title("База менеджеров")
        self.geometry("1120x620")
        self.transient(parent)
        self._id = None
        ensure_managers(conn)

        st = ttk.Style(self)
        st.configure("Mgr.Treeview", rowheight=26)
        st.configure("Mgr.Treeview.Heading", padding=(4, 9, 4, 9), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=self.new).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=28)
        self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        mid = ttk.LabelFrame(self, text="Менеджеры (двойной клик — правка)", padding=6)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(mid, columns=[k for k, _, _ in FIELDS], show="headings",
                                 height=12, style="Mgr.Treeview")
        for k, lab, w in FIELDS:
            self.tree.heading(k, text=lab)
            self.tree.column(k, width=w, anchor="w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(mid, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        mid.grid_rowconfigure(0, weight=1)
        mid.grid_columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Double-1>", lambda e: self.new(edit=True))

        frm = ttk.LabelFrame(self, text="Карточка менеджера", padding=10)
        frm.pack(fill="x", padx=10, pady=4)
        self.ents = {}
        for i, (k, lab, _) in enumerate(FIELDS):
            r, c = divmod(i, 2)
            ttk.Label(frm, text=lab + ":").grid(row=r, column=c * 2, sticky="w", pady=3, padx=(0, 4))
            e = ttk.Entry(frm, width=38)
            e.grid(row=r, column=c * 2 + 1, sticky="ew", padx=(0, 14))
            self.ents[k] = e
        frm.grid_columnconfigure(1, weight=1)
        frm.grid_columnconfigure(3, weight=1)

        bot = ttk.Frame(self, padding=(10, 4, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="Сохранить карточку", command=self.save).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Очистить поля", command=self.new).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.close).pack(side=tk.RIGHT, padx=4)
        self.bind("<Escape>", lambda e: self.close())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        q = (self.e_find.get() or "").strip().lower()
        n = 0
        for r in managers(self.conn):
            if q and q not in " ".join(str(r.get(k) or "") for k, _, _ in FIELDS).lower():
                continue
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=[r.get(k) or "" for k, _, _ in FIELDS])
            n += 1
        self.lbl.config(text="менеджеров: %d" % n, foreground="#0a58ca")

    def pick(self, e=None):
        s = self.tree.selection()
        if not s:
            return
        self._id = int(s[0])
        vals = self.tree.item(s[0])["values"]
        for (k, _, _), v in zip(FIELDS, vals):
            self.ents[k].delete(0, tk.END)
            self.ents[k].insert(0, str(v))

    def new(self, edit=False):
        if edit and self._id is None:
            return
        if not edit:
            self._id = None
            for k in self.ents:
                self.ents[k].delete(0, tk.END)
        self.ents["name"].focus_set()

    def save(self):
        vals = {k: self.ents[k].get().strip() for k in self.ents}
        if self._id is None:
            rid, err = add_manager(self.conn, vals)
            if rid is None:
                messagebox.showwarning("Внимание", err, parent=self)
                return
            self._id = rid
        else:
            if not vals["name"]:
                messagebox.showwarning("Внимание", "Укажите ФИО", parent=self)
                return
            try:
                self.conn.execute("UPDATE managers SET %s WHERE id=?" %
                                  ",".join(k + "=?" for k, _, _ in FIELDS),
                                  [vals[k] for k, _, _ in FIELDS] + [self._id])
                self.conn.commit()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e), parent=self)
                return
        self.reload()
        if self.tree.exists(str(self._id)):
            self.tree.selection_set(str(self._id))
        self.lbl.config(text="сохранено", foreground="#198754")

    def delete(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите менеджера!", parent=self)
            return
        used = 0
        try:
            used = self.conn.execute("SELECT COUNT(*) c FROM tooling_items WHERE manager_id=?",
                                     (int(s[0]),)).fetchone()["c"]
        except Exception:
            pass
        msg = "Удалить менеджера?"
        if used:
            msg += "\n\nОн указан в %d позициях расчёта — там поле станет пустым." % used
        if messagebox.askyesno("Удалить", msg, parent=self):
            self.conn.execute("DELETE FROM managers WHERE id=?", (int(s[0]),))
            try:
                self.conn.execute("UPDATE tooling_items SET manager_id=0 WHERE manager_id=?",
                                  (int(s[0]),))
            except Exception:
                pass
            self.conn.commit()
            self._id = None
            self.new()
            self.reload()

    def close(self):
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass
        self.destroy()
'''

DLG = r'''# -*- coding: utf-8 -*-
"""Расчёт оснастки: себестоимость по ставкам, коэффициенты, НДС, заказчик и менеджер."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

try:
    from dialogs.customers_dialog import (ensure_customers, customers,
                                          CustomersDialog, ask_new_customer)
    from dialogs.managers_dialog import (ensure_managers, managers,
                                         ManagersDialog, ask_new_manager)
except ImportError:
    from customers_dialog import (ensure_customers, customers,
                                  CustomersDialog, ask_new_customer)
    from managers_dialog import (ensure_managers, managers,
                                 ManagersDialog, ask_new_manager)

DEF = {"rate_day": 7500.0, "rate_clamp": 10000.0, "rate_pneum": 105000.0,
       "rate_motor": 250000.0, "rate_kg": 300.0, "rate_hour_mach": 5000.0,
       "rate_hour_ass": 5000.0, "rate_scan": 7500.0,
       "coef_cost": 1.25, "coef_sale": 2.0, "vat": 22.0}

SET_LABELS = [("rate_day", "Конструктор — 1 день, ₽"),
              ("rate_clamp", "Прижимы — 1 шт, ₽"),
              ("rate_pneum", "Пневматика — 1 шт, ₽"),
              ("rate_motor", "Мотор — 1 шт, ₽"),
              ("rate_kg", "Металл — 1 кг, ₽"),
              ("rate_hour_mach", "Обработка — 1 час, ₽"),
              ("rate_hour_ass", "Сборка — 1 час, ₽"),
              ("rate_scan", "3D сканирование — 1 день, ₽"),
              ("coef_cost", "Коэффициент себестоимости"),
              ("coef_sale", "Коэффициент продажи"),
              ("vat", "НДС, %")]

NUM_FIELDS = [("c_days", "Конструктор, дней"), ("cl_qty", "Прижимы, кол-во"),
              ("pn_qty", "Пневматика, кол-во"), ("mo_qty", "Мотор, кол-во"),
              ("mt_kg", "Металл, вес, кг"), ("ma_h", "Обработка, часов"),
              ("as_h", "Сборка, часов"), ("sc_days", "3D сканирование, дней"),
              ("paint", "Покраска, ₽")]

COLS = [("customer", "Заказчик", 210), ("manager", "Менеджер", 190),
        ("num", "№", 45), ("name", "Наименование", 200), ("make", "Изготовл.", 80),
        ("c_days", "Констр.\nДней", 72), ("c_cost", "Констр.\nСтоимость", 108),
        ("cl_qty", "Прижимы\nкол-во", 72), ("cl_cost", "Прижимы\nСтоимость", 108),
        ("pn_qty", "Пневм.\nкол-во", 72), ("pn_cost", "Пневм.\nСтоимость", 108),
        ("mo_qty", "Мотор\nкол-во", 68), ("mo_cost", "Мотор\nСтоимость", 112),
        ("mt_kg", "Металл\nВес", 72), ("mt_cost", "Металл\nСтоимость", 108),
        ("ma_h", "Обработка\nЧасы", 82), ("ma_cost", "Обработка\nСтоимость", 108),
        ("as_h", "Сборка\nЧасы", 72), ("as_cost", "Сборка\nСтоимость", 108),
        ("sc_days", "3D скан\nдней", 72), ("sc_cost", "3D скан\nСтоимость", 102),
        ("paint", "Покраска", 104), ("total", "Итого с/с", 118),
        ("total_coef", "Итого с/с\nс коэфф", 118), ("sale", "Продажа\nбез НДС", 124)]

EDITABLE = {"customer", "manager", "name", "make", "paint", "num"} | {k for k, _ in NUM_FIELDS}

FCOLS = [("customer", "Заказчик", 205), ("manager", "Менеджер", 180),
         ("num", "№", 45), ("name", "Наименование", 205),
         ("sale", "Цена без НДС", 132), ("sale_vat", "Цена с НДС", 132),
         ("term_qty", "Срок\nкол-во", 72), ("term_unit", "Срок\nединицы", 92),
         ("note", "Примечание", 265)]
FEDIT = {"customer", "manager", "term_qty", "term_unit", "note", "name"}
UNITS = ["недели", "дни", "рабочие дни", "месяцы"]
MONEY_KEYS = {"paint", "total", "total_coef", "sale"}
TEXT_KEYS = {"customer", "manager", "num", "make"}
LEFT_KEYS = {"customer", "manager", "name", "make", "note", "term_unit"}


def num(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


def money(v):
    return "{:,.2f} ₽".format(num(v)).replace(",", " ")


def qty(v):
    f = num(v)
    return str(int(f)) if f == int(f) else str(f)


class ToolingCalcDialog(tk.Toplevel):
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.project, self.app = db, project or "", app
        self.title("Расчёт оснастки")
        self.geometry("1620x840")
        self.transient(parent)
        self._ensure()
        self.s = self.load_settings()
        self._editor = None
        self.custs, self.cmap, self.mgrs, self.mmap = [], {}, [], {}

        st = ttk.Style(self)
        st.configure("Tool.Treeview", rowheight=27)
        st.configure("Tool.Treeview.Heading", padding=(4, 11, 4, 11),
                     font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        for t, c in (("Настройки", self.settings),
                     ("База Заказчиков", self.customers_db),
                     ("База Менеджеров", self.managers_db),
                     ("Добавить", self.add), ("Редактировать", self.edit),
                     ("Дублировать", self.dup), ("Удалить", self.delete),
                     ("Экспорт в Excel", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=10)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Расчёт себестоимости · двойной клик по ячейке — правка · в «Заказчике» и «Менеджере» есть кнопка +",
                             padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in COLS], show="headings",
                                 height=12, style="Tool.Treeview")
        for k, t, w in COLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w" if k in LEFT_KEYS else "e")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1)
        top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("sum", background="#e8f0fe", font=("Arial", 9, "bold"))
        self.tree.tag_configure("warn", background="#fff8e1")
        self.tree.bind("<Double-1>", lambda e: self._cell(self.tree, COLS, EDITABLE, e))
        self.tree.bind("<Return>", lambda e: self.edit())

        bot = ttk.LabelFrame(self, text="Итоговая цена", padding=6)
        bot.pack(fill="both", expand=True, padx=10, pady=4)
        self.ftree = ttk.Treeview(bot, columns=[c[0] for c in FCOLS], show="headings",
                                  height=7, style="Tool.Treeview")
        for k, t, w in FCOLS:
            self.ftree.heading(k, text=t)
            self.ftree.column(k, width=w, anchor="w" if k in LEFT_KEYS else "e")
        vs2 = ttk.Scrollbar(bot, orient=tk.VERTICAL, command=self.ftree.yview)
        self.ftree.configure(yscroll=vs2.set)
        self.ftree.pack(side=tk.LEFT, fill="both", expand=True)
        vs2.pack(side=tk.RIGHT, fill="y")
        self.ftree.tag_configure("warn", background="#fff8e1")
        self.ftree.bind("<Double-1>", lambda e: self._cell(self.ftree, FCOLS, FEDIT, e))
        self.tree.bind("<<TreeviewSelect>>", self._sync_sel)
        self.ftree.bind("<<TreeviewSelect>>", self._sync_sel)

        info = ttk.Frame(self, padding=(10, 0, 10, 0))
        info.pack(fill="x")
        self.detail = ttk.Label(info, text="", foreground="#333333")
        self.detail.pack(side=tk.LEFT)

        foot = ttk.Frame(self, padding=(10, 4, 10, 10))
        foot.pack(fill="x")
        ttk.Label(foot, foreground="gray", justify="left",
                  text="Стоимость = количество × ставка из «Настроек». Итого с/с × коэфф.себестоимости × коэфф.продажи = цена без НДС; "
                       "цена с НДС = без НДС × (1 + НДС/100).\nЖёлтая строка — не заполнен заказчик или менеджер."
                  ).pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ---------- БД ----------
    def _ensure(self):
        c = self.db.conn
        c.execute("""CREATE TABLE IF NOT EXISTS tooling_settings (
            id INTEGER PRIMARY KEY, rate_day REAL, rate_clamp REAL, rate_pneum REAL,
            rate_motor REAL, rate_kg REAL, rate_hour_mach REAL, rate_hour_ass REAL,
            rate_scan REAL, coef_cost REAL, coef_sale REAL, vat REAL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS tooling_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, number INTEGER DEFAULT 0,
            name TEXT DEFAULT '', make TEXT DEFAULT 'да',
            c_days REAL DEFAULT 0, cl_qty REAL DEFAULT 0, pn_qty REAL DEFAULT 0,
            mo_qty REAL DEFAULT 0, mt_kg REAL DEFAULT 0, ma_h REAL DEFAULT 0,
            as_h REAL DEFAULT 0, sc_days REAL DEFAULT 0, paint REAL DEFAULT 0,
            term_qty REAL DEFAULT 4, term_unit TEXT DEFAULT 'недели',
            note TEXT DEFAULT 'Доставка не включена в цену',
            project_name TEXT DEFAULT '', updated_at TEXT DEFAULT '',
            customer_id INTEGER DEFAULT 0, manager_id INTEGER DEFAULT 0)""")
        have = {r[1] for r in c.execute("PRAGMA table_info(tooling_items)")}
        for col in ("customer_id", "manager_id"):
            if col not in have:
                c.execute("ALTER TABLE tooling_items ADD COLUMN %s INTEGER DEFAULT 0" % col)
        hs = {r[1] for r in c.execute("PRAGMA table_info(tooling_settings)")}
        for k in DEF:
            if k not in hs:
                c.execute("ALTER TABLE tooling_settings ADD COLUMN %s REAL DEFAULT %s" % (k, DEF[k]))
        c.commit()
        ensure_customers(c)
        ensure_managers(c)

    def load_settings(self):
        r = self.db.conn.execute("SELECT * FROM tooling_settings WHERE id=1").fetchone()
        if not r:
            self.db.conn.execute("INSERT INTO tooling_settings (id) VALUES (1)")
            self.db.conn.commit()
            return dict(DEF)
        d = dict(r)
        return {k: num(d.get(k), DEF[k]) for k in DEF}

    def save_settings(self, vals):
        keys = list(DEF)
        self.db.conn.execute("UPDATE tooling_settings SET %s WHERE id=1" %
                             ",".join(k + "=?" for k in keys), [vals[k] for k in keys])
        self.db.conn.commit()
        self.s = self.load_settings()

    def rows(self):
        sql = "SELECT * FROM tooling_items"
        a = []
        if self.v_proj.get() and self.project:
            sql += " WHERE project_name=?"
            a.append(self.project)
        return [dict(r) for r in self.db.conn.execute(sql + " ORDER BY number, id", a)]

    def calc(self, r):
        s = self.s
        d = {"c_cost": num(r["c_days"]) * s["rate_day"],
             "cl_cost": num(r["cl_qty"]) * s["rate_clamp"],
             "pn_cost": num(r["pn_qty"]) * s["rate_pneum"],
             "mo_cost": num(r["mo_qty"]) * s["rate_motor"],
             "mt_cost": num(r["mt_kg"]) * s["rate_kg"],
             "ma_cost": num(r["ma_h"]) * s["rate_hour_mach"],
             "as_cost": num(r["as_h"]) * s["rate_hour_ass"],
             "sc_cost": num(r["sc_days"]) * s["rate_scan"]}
        d["total"] = sum(d.values()) + num(r["paint"])
        d["total_coef"] = d["total"] * s["coef_cost"]
        d["sale"] = d["total_coef"] * s["coef_sale"]
        d["sale_vat"] = d["sale"] * (1 + s["vat"] / 100.0)
        return d

    # ---------- справочники ----------
    def _load_refs(self):
        self.custs = customers(self.db.conn)
        self.cmap = {c["id"]: c["name"] for c in self.custs}
        self.mgrs = managers(self.db.conn)
        self.mmap = {m["id"]: m["name"] for m in self.mgrs}

    def cust_name(self, cid):
        try:
            return self.cmap.get(int(cid or 0), "")
        except Exception:
            return ""

    def mgr_name(self, mid):
        try:
            return self.mmap.get(int(mid or 0), "")
        except Exception:
            return ""

    def cust_id_by_name(self, name):
        for c in self.custs:
            if c["name"] == name:
                return c["id"]
        return 0

    def mgr_id_by_name(self, name):
        for m in self.mgrs:
            if m["name"] == name:
                return m["id"]
        return 0

    def customers_db(self):
        CustomersDialog(self, self.db.conn, on_changed=self.reload)

    def managers_db(self):
        ManagersDialog(self, self.db.conn, on_changed=self.reload)

    # ---------- таблица ----------
    def reload(self):
        self._kill_editor()
        self._load_refs()
        for t in (self.tree, self.ftree):
            for i in t.get_children():
                t.delete(i)
        sums = {}
        data = self.rows()
        for r in data:
            c = self.calc(r)
            cn = self.cust_name(r.get("customer_id"))
            mn = self.mgr_name(r.get("manager_id"))
            tags = () if (cn and mn) else ("warn",)
            vals = []
            for k, _, _ in COLS:
                if k == "customer":
                    vals.append(cn)
                elif k == "manager":
                    vals.append(mn)
                elif k in ("num", "name", "make"):
                    vals.append(r.get(k, ""))
                elif k == "paint":
                    vals.append(money(r["paint"]))
                    sums[k] = sums.get(k, 0) + num(r["paint"])
                elif k in c:
                    vals.append(money(c[k]))
                    sums[k] = sums.get(k, 0) + c[k]
                else:
                    vals.append(qty(r.get(k)))
                    sums[k] = sums.get(k, 0) + num(r.get(k))
            self.tree.insert("", tk.END, iid=str(r["id"]), values=vals, tags=tags)
            self.ftree.insert("", tk.END, iid=str(r["id"]), tags=tags, values=(
                cn, mn, r["number"], r["name"], money(c["sale"]), money(c["sale_vat"]),
                qty(r["term_qty"]), r["term_unit"], r["note"]))
        tv = []
        for k, _, _ in COLS:
            if k == "name":
                tv.append("ИТОГО")
            elif k in TEXT_KEYS:
                tv.append("")
            elif k.endswith("_cost") or k in MONEY_KEYS:
                tv.append(money(sums.get(k, 0)))
            else:
                tv.append(qty(sums.get(k, 0)))
        self.tree.insert("", tk.END, iid="__sum", values=tv, tags=("sum",))
        self.lbl.config(text="позиций: %d · продажа без НДС: %s · с НДС: %s" % (
            len(data), money(sums.get("sale", 0)),
            money(sums.get("sale", 0) * (1 + self.s["vat"] / 100.0))))
        self._sync_sel()

    def _sync_sel(self, e=None):
        rid = self._sel_id()
        if rid is None:
            self.detail.config(text="")
            return
        r = self._get(rid)
        if not r:
            self.detail.config(text="")
            return
        cn = self.cust_name(r.get("customer_id")) or "— заказчик не указан"
        mn = self.mgr_name(r.get("manager_id")) or "— менеджер не указан"
        self.detail.config(text="№%s · %s   |   Заказчик: %s   |   Менеджер: %s" % (
            r["number"], r["name"], cn, mn))
        src = self.ftree if (e is not None and getattr(e, "widget", None) is self.ftree) else self.tree
        dst = self.tree if src is self.ftree else self.ftree
        if dst.exists(str(rid)) and str(rid) not in dst.selection():
            dst.selection_set(str(rid))
            dst.see(str(rid))

    def _sel_id(self):
        for t in (self.tree, self.ftree):
            s = t.selection()
            if s and s[0] != "__sum":
                return int(s[0])
        return None

    def _get(self, rid):
        r = self.db.conn.execute("SELECT * FROM tooling_items WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def _upd(self, rid, field, value):
        self.db.conn.execute("UPDATE tooling_items SET %s=?, updated_at=? WHERE id=?" % field,
                             (value, datetime.now().strftime("%d.%m.%Y %H:%M:%S"), rid))
        self.db.conn.commit()
        self.reload()
        for t in (self.tree, self.ftree):
            if t.exists(str(rid)):
                t.selection_set(str(rid))

    # ---------- правка в ячейке ----------
    def _kill_editor(self):
        if self._editor is not None:
            try:
                self._editor.destroy()
            except Exception:
                pass
            self._editor = None

    def _cell(self, tree, cols, allowed, e):
        if tree.identify_region(e.x, e.y) != "cell":
            return
        row = tree.identify_row(e.y)
        col = tree.identify_column(e.x)
        if not row or row == "__sum" or not col:
            return
        key = cols[int(col[1:]) - 1][0]
        if key not in allowed:
            return
        box = tree.bbox(row, col)
        if not box:
            return
        x, y, w, h = box
        self._kill_editor()
        rid = int(row)
        rec = self._get(rid)
        if rec is None:
            return

        if key in ("customer", "manager"):
            is_c = key == "customer"
            field = "customer_id" if is_c else "manager_id"
            namef = self.cust_name if is_c else self.mgr_name
            idf = self.cust_id_by_name if is_c else self.mgr_id_by_name
            addf = ask_new_customer if is_c else ask_new_manager
            fr = ttk.Frame(tree)
            fr.place(x=x, y=y, width=w, height=h)
            cb = ttk.Combobox(fr, state="readonly",
                              values=[i["name"] for i in (self.custs if is_c else self.mgrs)])
            cur = namef(rec.get(field))
            if cur:
                cb.set(cur)
            cb.pack(side=tk.LEFT, fill="both", expand=True)

            def plus():
                nid = addf(self, self.db.conn, cb.get())
                if nid:
                    self._load_refs()
                    cb["values"] = [i["name"] for i in (self.custs if is_c else self.mgrs)]
                    cb.set(namef(nid))
                    self._kill_editor()
                    self._upd(rid, field, nid)

            def picked(ev=None):
                val = idf(cb.get())
                self._kill_editor()
                self._upd(rid, field, val)

            ttk.Button(fr, text="+", width=2, command=plus).pack(side=tk.RIGHT)
            cb.focus_set()
            cb.bind("<<ComboboxSelected>>", picked)
            cb.bind("<Escape>", lambda ev: self._kill_editor())
            self._editor = fr
            return

        cur = rec.get(key, "")
        if key in ("make", "term_unit"):
            wdg = ttk.Combobox(tree, values=["да", "нет"] if key == "make" else UNITS,
                               state="readonly")
            wdg.set(cur or ("да" if key == "make" else UNITS[0]))
            wdg.place(x=x, y=y, width=w, height=h)
            wdg.focus_set()
            wdg.bind("<<ComboboxSelected>>",
                     lambda ev: (self._kill_editor(), self._upd(rid, key, wdg.get())))
            wdg.bind("<Escape>", lambda ev: self._kill_editor())
        else:
            wdg = ttk.Entry(tree)
            raw = cur if key in ("name", "note") else qty(cur)
            wdg.insert(0, str(raw))
            wdg.select_range(0, tk.END)
            wdg.place(x=x, y=y, width=w, height=h)
            wdg.focus_set()

            def commit(ev=None):
                v = wdg.get().strip()
                if key in ("name", "note"):
                    val = v
                elif key == "num":
                    val = int(num(v))
                else:
                    val = num(v)
                self._kill_editor()
                self._upd(rid, key, val)

            wdg.bind("<Return>", commit)
            wdg.bind("<Tab>", commit)
            wdg.bind("<KP_Enter>", commit)
            wdg.bind("<Escape>", lambda ev: self._kill_editor())
            wdg.bind("<FocusOut>", commit)
        self._editor = wdg

    # ---------- операции ----------
    def add(self):
        n = self.db.conn.execute("SELECT IFNULL(MAX(number),0)+1 n FROM tooling_items").fetchone()["n"]
        self.db.conn.execute(
            "INSERT INTO tooling_items (number,name,project_name,updated_at) VALUES (?,?,?,?)",
            (n, "Новая оснастка", self.project, datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        self.db.conn.commit()
        rid = self.db.conn.execute("SELECT last_insert_rowid() i").fetchone()["i"]
        self.reload()
        self.tree.selection_set(str(rid))
        self.edit()

    def dup(self):
        rid = self._sel_id()
        if rid is None:
            messagebox.showwarning("Внимание", "Выберите строку!", parent=self)
            return
        r = self._get(rid)
        n = self.db.conn.execute("SELECT IFNULL(MAX(number),0)+1 n FROM tooling_items").fetchone()["n"]
        keys = [k for k in r if k not in ("id", "number")]
        self.db.conn.execute("INSERT INTO tooling_items (number,%s) VALUES (?,%s)" % (
            ",".join(keys), ",".join("?" for _ in keys)), [n] + [r[k] for k in keys])
        self.db.conn.commit()
        self.reload()

    def delete(self):
        rid = self._sel_id()
        if rid is None:
            messagebox.showwarning("Внимание", "Выберите строку!", parent=self)
            return
        if messagebox.askyesno("Удалить", "Удалить выбранную позицию?", parent=self):
            self.db.conn.execute("DELETE FROM tooling_items WHERE id=?", (rid,))
            self.db.conn.commit()
            self.reload()

    # ---------- настройки ----------
    def settings(self):
        win = tk.Toplevel(self)
        win.title("Настройки расчёта оснастки")
        win.geometry("540x540")
        win.transient(self)
        f = ttk.LabelFrame(win, text="Ставки и коэффициенты (подставляются в таблицу)", padding=12)
        f.pack(fill="both", expand=True, padx=10, pady=10)
        ents = {}
        for i, (k, lab) in enumerate(SET_LABELS):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3)
            e = ttk.Entry(f, width=16)
            e.insert(0, qty(self.s[k]))
            e.grid(row=i, column=1, sticky="e", padx=8)
            ents[k] = e
        f.grid_columnconfigure(0, weight=1)

        def save():
            self.save_settings({k: num(ents[k].get(), DEF[k]) for k in DEF})
            win.destroy()
            self.reload()

        def reset():
            for k in DEF:
                ents[k].delete(0, tk.END)
                ents[k].insert(0, qty(DEF[k]))

        b = ttk.Frame(win, padding=(10, 0, 10, 10))
        b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="По умолчанию", command=reset).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.RIGHT, padx=4)
        win.grab_set()

    # ---------- редактор строки ----------
    def edit(self):
        rid = self._sel_id()
        if rid is None:
            messagebox.showwarning("Внимание", "Выберите строку!", parent=self)
            return
        r = self._get(rid)
        win = tk.Toplevel(self)
        win.title("Позиция №%s — все поля" % r["number"])
        win.geometry("700x800")
        win.transient(self)
        f = ttk.Frame(win, padding=12)
        f.pack(fill="both", expand=True)

        ttk.Label(f, text="№").grid(row=0, column=0, sticky="w")
        e_num = ttk.Entry(f, width=10)
        e_num.insert(0, str(r["number"]))
        e_num.grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Заказчик").grid(row=0, column=2, sticky="e", padx=(10, 4))
        cf = ttk.Frame(f)
        cf.grid(row=0, column=3, sticky="ew")
        c_cust = ttk.Combobox(cf, values=[c["name"] for c in self.custs], state="readonly", width=26)
        c_cust.set(self.cust_name(r.get("customer_id")))
        c_cust.pack(side=tk.LEFT, fill="x", expand=True)

        def plus_cust():
            nid = ask_new_customer(win, self.db.conn, c_cust.get())
            if nid:
                self._load_refs()
                c_cust["values"] = [c["name"] for c in self.custs]
                c_cust.set(self.cust_name(nid))

        ttk.Button(cf, text="+", width=2, command=plus_cust).pack(side=tk.RIGHT)

        ttk.Label(f, text="Менеджер").grid(row=1, column=2, sticky="e", padx=(10, 4))
        mf = ttk.Frame(f)
        mf.grid(row=1, column=3, sticky="ew")
        c_mgr = ttk.Combobox(mf, values=[m["name"] for m in self.mgrs], state="readonly", width=26)
        c_mgr.set(self.mgr_name(r.get("manager_id")))
        c_mgr.pack(side=tk.LEFT, fill="x", expand=True)

        def plus_mgr():
            nid = ask_new_manager(win, self.db.conn, c_mgr.get())
            if nid:
                self._load_refs()
                c_mgr["values"] = [m["name"] for m in self.mgrs]
                c_mgr.set(self.mgr_name(nid))

        ttk.Button(mf, text="+", width=2, command=plus_mgr).pack(side=tk.RIGHT)

        ttk.Label(f, text="Наименование").grid(row=2, column=0, sticky="w")
        e_name = ttk.Entry(f, width=44)
        e_name.insert(0, r["name"] or "")
        e_name.grid(row=2, column=1, columnspan=3, sticky="ew", pady=2)
        ttk.Label(f, text="Изготовление").grid(row=3, column=0, sticky="w")
        c_make = ttk.Combobox(f, values=["да", "нет"], state="readonly", width=10)
        c_make.set(r["make"] or "да")
        c_make.grid(row=3, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Проект").grid(row=3, column=2, sticky="e", padx=(10, 4))
        e_proj = ttk.Entry(f, width=20)
        e_proj.insert(0, r["project_name"] or "")
        e_proj.grid(row=3, column=3, sticky="ew")
        ents = {}
        for i, (k, lab) in enumerate(NUM_FIELDS, start=4):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            e = ttk.Entry(f, width=16)
            e.insert(0, qty(r[k]))
            e.grid(row=i, column=1, sticky="w")
            ents[k] = e
        base = 4 + len(NUM_FIELDS)
        ttk.Label(f, text="Срок: кол-во").grid(row=base, column=0, sticky="w", pady=2)
        e_tq = ttk.Entry(f, width=10)
        e_tq.insert(0, qty(r["term_qty"]))
        e_tq.grid(row=base, column=1, sticky="w")
        ttk.Label(f, text="единицы").grid(row=base, column=2, sticky="e", padx=(10, 4))
        c_tu = ttk.Combobox(f, values=UNITS, state="readonly", width=18)
        c_tu.set(r["term_unit"] or UNITS[0])
        c_tu.grid(row=base, column=3, sticky="w")
        ttk.Label(f, text="Примечание").grid(row=base + 1, column=0, sticky="nw", pady=2)
        t_note = tk.Text(f, height=3, width=44)
        t_note.insert("1.0", r["note"] or "")
        t_note.grid(row=base + 1, column=1, columnspan=3, sticky="ew", pady=2)
        prev = ttk.Label(f, text="", foreground="#0a58ca", justify="left")
        prev.grid(row=base + 2, column=0, columnspan=4, sticky="w", pady=8)
        f.grid_columnconfigure(3, weight=1)

        def preview(ev=None):
            tmp = dict(r)
            for k in ents:
                tmp[k] = num(ents[k].get())
            c = self.calc(tmp)
            prev.config(text="Итого с/с: %s\nС коэфф: %s\nПродажа без НДС: %s\nС НДС: %s" % (
                money(c["total"]), money(c["total_coef"]), money(c["sale"]), money(c["sale_vat"])))

        for e in ents.values():
            e.bind("<KeyRelease>", preview)
        preview()

        def save():
            vals = {"number": int(num(e_num.get())), "name": e_name.get().strip(),
                    "make": c_make.get(), "project_name": e_proj.get().strip(),
                    "customer_id": self.cust_id_by_name(c_cust.get()),
                    "manager_id": self.mgr_id_by_name(c_mgr.get()),
                    "term_qty": num(e_tq.get()), "term_unit": c_tu.get(),
                    "note": t_note.get("1.0", tk.END).strip(),
                    "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            for k in ents:
                vals[k] = num(ents[k].get())
            self.db.conn.execute("UPDATE tooling_items SET %s WHERE id=?" %
                                 ",".join(k + "=?" for k in vals), list(vals.values()) + [rid])
            self.db.conn.commit()
            win.destroy()
            self.reload()
            for t in (self.tree, self.ftree):
                if t.exists(str(rid)):
                    t.selection_set(str(rid))

        b = ttk.Frame(win, padding=(12, 0, 12, 12))
        b.pack(fill="x")
        ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    # ---------- экспорт ----------
    def export(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Экспорт", "Нужен openpyxl: pip install openpyxl", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                            initialfile="Расчет_оснастки.xlsx")
        if not path:
            return
        wb = openpyxl.Workbook()
        sh = wb.active
        sh.title = "Настройки"
        for i, (k, lab) in enumerate(SET_LABELS, start=1):
            sh.cell(i, 1, lab)
            sh.cell(i, 2, self.s[k])
        sh.column_dimensions["A"].width = 42
        ws = wb.create_sheet("Расчеты")
        h1 = ["Заказчик", "Менеджер", "№", "Наименование", "Изготовление",
              "Конструктор", "", "Прижимы", "", "Пневматика", "", "Мотор", "",
              "Металл", "", "Обработка", "", "Сборка", "", "3D сканирование", "",
              "Покраска", "Итого с/с", "Итого с/с с коэфф", "Итого продажа без НДС"]
        h2 = ["Заказчик", "Менеджер", "№", "Наименование", "Изготовление",
              "Дней", "Стоимость", "кол-во", "Стоимость", "кол-во", "Стоимость",
              "кол-во", "Стоимость", "Вес", "Стоимость", "Часы", "Стоимость",
              "Часы", "Стоимость", "дней", "Стоимость", "Покраска",
              "Итого с/с", "Итого с/с с коэфф", "Итого продажа без НДС"]
        ws.append(h1)
        ws.append(h2)
        for row in (1, 2):
            for c in ws[row]:
                c.font = Font(bold=True)
                c.alignment = Alignment(horizontal="center", wrap_text=True)
            ws.row_dimensions[row].height = 34
        fs = wb.create_sheet("Итоговая цена")
        fs.append(["Заказчик", "Менеджер", "№", "Наименование", "Цена без НДС",
                   "Цена с НДС", "СРОК кол-во", "СРОК единицы", "Примечание"])
        for c in fs[1]:
            c.font = Font(bold=True)
        r = 3
        for it in self.rows():
            cn = self.cust_name(it.get("customer_id"))
            mn = self.mgr_name(it.get("manager_id"))
            ws.cell(r, 1, cn)
            ws.cell(r, 2, mn)
            ws.cell(r, 3, it["number"])
            ws.cell(r, 4, it["name"])
            ws.cell(r, 5, it["make"])
            pairs = [("c_days", 6, 7, 1), ("cl_qty", 8, 9, 2), ("pn_qty", 10, 11, 3),
                     ("mo_qty", 12, 13, 4), ("mt_kg", 14, 15, 5), ("ma_h", 16, 17, 6),
                     ("as_h", 18, 19, 7), ("sc_days", 20, 21, 8)]
            for key, cq, cc, srow in pairs:
                ws.cell(r, cq, num(it[key]))
                ws.cell(r, cc, "=%s%d*Настройки!$B$%d" % (get_column_letter(cq), r, srow))
            ws.cell(r, 22, num(it["paint"]))
            ws.cell(r, 23, "=SUM(G{0},I{0},K{0},M{0},O{0},Q{0},S{0},U{0},V{0})".format(r))
            ws.cell(r, 24, "=W%d*Настройки!$B$9" % r)
            ws.cell(r, 25, "=X%d*Настройки!$B$10" % r)
            fr = r - 1
            fs.cell(fr, 1, cn)
            fs.cell(fr, 2, mn)
            fs.cell(fr, 3, it["number"])
            fs.cell(fr, 4, it["name"])
            fs.cell(fr, 5, "=Расчеты!Y%d" % r)
            fs.cell(fr, 6, "=E%d*(1+Настройки!$B$11/100)" % fr)
            fs.cell(fr, 7, num(it["term_qty"]))
            fs.cell(fr, 8, it["term_unit"])
            fs.cell(fr, 9, it["note"])
            r += 1
        for row in ws.iter_rows(min_row=3):
            for c in row:
                if c.column in (7, 9, 11, 13, 15, 17, 19, 21, 22, 23, 24, 25):
                    c.number_format = '#,##0.00 ₽'
        for row in fs.iter_rows(min_row=2):
            for c in row:
                if c.column in (5, 6):
                    c.number_format = '#,##0.00 ₽'
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 24
        ws.column_dimensions["D"].width = 30
        fs.column_dimensions["A"].width = 30
        fs.column_dimensions["B"].width = 24
        fs.column_dimensions["D"].width = 30
        fs.column_dimensions["I"].width = 40
        ws.freeze_panes = "F3"
        try:
            wb.save(path)
            messagebox.showinfo("Экспорт", "Сохранено:\n" + path, parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
'''

for name, text in (("managers_dialog.py", MGR), ("tooling_dialog.py", DLG)):
    p = ROOT / "dialogs" / name
    if p.exists():
        p.with_suffix(".py.bak_mgr").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    p.write_text(text, encoding="utf-8")
    print("OK:", name, len(text.split(chr(10))), "строк")

import py_compile
for name in ("managers_dialog.py", "tooling_dialog.py"):
    py_compile.compile(str(ROOT / "dialogs" / name), doraise=True)
print("OK: синтаксис проверен")

sys.path.insert(0, str(ROOT))
import importlib.util
spec = importlib.util.spec_from_file_location("td", ROOT / "dialogs" / "tooling_dialog.py")
td = importlib.util.module_from_spec(spec)
spec.loader.exec_module(td)
obj = td.ToolingCalcDialog.__new__(td.ToolingCalcDialog)
obj.s = dict(td.DEF)
c = obj.calc({"c_days": 0, "cl_qty": 0, "pn_qty": 0, "mo_qty": 1, "mt_kg": 500,
              "ma_h": 25, "as_h": 20, "sc_days": 0, "paint": 70000})
print("ПРОВЕРКА: с/с=%s | коэфф=%s | продажа=%s | НДС=%s" % (
    td.money(c["total"]), td.money(c["total_coef"]), td.money(c["sale"]), td.money(c["sale_vat"])))
print("порядок столбцов:", [k for k, _, _ in td.COLS[:4]])
print("итоговая цена:", [k for k, _, _ in td.FCOLS[:4]])
assert td.COLS[0][0] == "customer" and td.COLS[1][0] == "manager", "менеджер не справа от заказчика"
assert td.FCOLS[1][0] == "manager"
assert "manager" in td.EDITABLE and "manager" in td.FEDIT
print("OK: Менеджер стоит сразу справа от Заказчика в обеих таблицах")

def git(*a):
    r = subprocess.run(("git",) + a, cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(a), "->", r.returncode)
    for t in (r.stdout, r.stderr):
        if t and t.strip():
            print("   ", t.strip()[:300])
    return r

git("add", "dialogs/managers_dialog.py", "dialogs/tooling_dialog.py")
git("commit", "-m", "Расчёт оснастки: Менеджер справа от Заказчика, база менеджеров, кнопка + в ячейке")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")