# -*- coding: utf-8 -*-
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

DFMT = "%d-%m-%y"


def TODAY():
    from datetime import date as _d
    return _d.today().strftime(DFMT)


def pdate(v):
    from datetime import datetime as _dt, date as _d
    if v is None or v == "":
        return ""
    if isinstance(v, (_dt, _d)):
        return v.strftime(DFMT)
    t = str(v).strip()
    for f in (DFMT, "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return _dt.strptime(t, f).strftime(DFMT)
        except ValueError:
            pass
    return t


def dkey(v):
    from datetime import datetime as _dt, date as _d
    try:
        return _dt.strptime(pdate(v), DFMT).date()
    except Exception:
        return _d.min


DECISIONS = ["Делаем", "Не делаем", "На рассмотрении", "Согласовано", "Отложено"]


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

COLS = [("item_date", "Дата", 86), ("decision", "Решение", 150),
        ("customer", "Заказчик", 210), ("manager", "Менеджер", 190),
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

EDITABLE = {"customer", "manager", "name", "make", "paint", "num", "decision", "item_date"} | {k for k, _ in NUM_FIELDS}

FCOLS = [("item_date", "Дата", 86), ("decision", "Решение", 150),
         ("customer", "Заказчик", 205), ("manager", "Менеджер", 180),
         ("num", "№", 45), ("name", "Наименование", 205),
         ("sale", "Цена без НДС", 132), ("sale_vat", "Цена с НДС", 132),
         ("term_qty", "Срок\nкол-во", 72), ("term_unit", "Срок\nединицы", 92),
         ("note", "Примечание", 265)]
FEDIT = {"customer", "manager", "term_qty", "term_unit", "note", "name", "decision", "item_date"}
UNITS = ["недели", "дни", "рабочие дни", "месяцы"]
MONEY_KEYS = {"paint", "total", "total_coef", "sale"}
TEXT_KEYS = {"customer", "manager", "num", "make", "decision", "item_date"}
LEFT_KEYS = {"customer", "manager", "name", "make", "note", "term_unit", "decision", "item_date"}

# персональная ставка записи: (поле в tooling_items, ключ в настройках, единица)
RATE_OF = {
    "c_days": ("r_day", "rate_day", "₽/день"),
    "cl_qty": ("r_clamp", "rate_clamp", "₽/шт"),
    "pn_qty": ("r_pneum", "rate_pneum", "₽/шт"),
    "mo_qty": ("r_motor", "rate_motor", "₽/шт"),
    "mt_kg": ("r_kg", "rate_kg", "₽/кг"),
    "ma_h": ("r_mach", "rate_hour_mach", "₽/час"),
    "as_h": ("r_ass", "rate_hour_ass", "₽/час"),
    "sc_days": ("r_scan", "rate_scan", "₽/день"),
}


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
    def _ui_get(self):
        c = self.db.conn
        try:
            r = c.execute("SELECT sort_key, sort_desc FROM tooling_ui WHERE id=1").fetchone()
            key = (r[0] if r else "num") or "num"
            if key not in [k for k, _, _ in COLS]:
                key = "num"
            return key, int((r[1] if r else 0) or 0)
        except Exception:
            return "num", 0

    def _ui_set(self, key, desc):
        try:
            self.db.conn.execute("UPDATE tooling_ui SET sort_key=?, sort_desc=? WHERE id=1",
                                 (key, 1 if desc else 0))
            self.db.conn.commit()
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

    def _sorted(self, data):
        k = getattr(self, "_sort_key", "num")
        desc = getattr(self, "_sort_desc", False)
        cache = {r["id"]: self.calc(r) for r in data}

        def keyf(r):
            c = cache.get(r["id"], {})
            if k == "customer":
                return (0, 0, self.cust_name(r.get("customer_id")).lower())
            if k == "manager":
                return (0, 0, self.mgr_name(r.get("manager_id")).lower())
            if k == "num":
                return (0, num(r.get("number")), "")
            if k == "item_date":
                return (0, dkey(r.get("item_date")).toordinal(), "")
            if k in c:
                return (0, num(c[k]), "")
            if k in ("name", "make", "decision"):
                return (0, 0, str(r.get(k) or "").lower())
            return (0, num(r.get(k)), "")
        try:
            return sorted(data, key=keyf, reverse=desc)
        except Exception:
            return data

    def decisions_db(self):
        DirDialog(self, self.db.conn, "tooling_decisions", "База решений",
                  [("name", "Решение", 420), ("note", "Примечание", 320)], on_changed=self.reload)

    def _decision_names(self):
        try:
            return [r[0] for r in self.db.conn.execute(
                "SELECT name FROM tooling_decisions ORDER BY name")]
        except Exception:
            return list(DECISIONS)

    def _add_decision(self, win, cb):
        w = tk.Toplevel(win)
        w.title("Новое решение")
        w.geometry("460x170")
        w.transient(win)
        ttk.Label(w, text="Решение:").pack(padx=10, anchor="w", pady=(10, 2))
        e = ttk.Entry(w, width=54)
        e.pack(padx=10)
        e.insert(0, cb.get())

        def ok():
            v = e.get().strip()
            if not v:
                return
            self.db.conn.execute("INSERT OR IGNORE INTO tooling_decisions (name) VALUES (?)", (v,))
            self.db.conn.commit()
            cb["values"] = self._decision_names()
            cb.set(v)
            w.destroy()
        ttk.Button(w, text="Сохранить", command=ok).pack(pady=10)
        w.bind("<Return>", lambda ev: ok())
        w.bind("<Escape>", lambda ev: w.destroy())
        e.focus_set()
        w.grab_set()
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.project, self.app = db, project or "", app
        self.title("Расчёт оснастки")
        self.geometry("1620x840")
        self.transient(parent)
        self._ensure()
        self.s = self.load_settings()
        self._sort_key, self._sort_desc = self._ui_get()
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
                     ("База Решений", self.decisions_db),
                     ("Добавить", self.add), ("Редактировать", self.edit),
                     ("Дублировать", self.dup), ("Удалить", self.delete),
                     ("Экспорт в Excel", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=10)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Расчёт себестоимости · двойной клик — правка · Ctrl/Shift — несколько строк для экспорта · в «Заказчике» и «Менеджере» есть кнопка +",
                             padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in COLS], show="headings",
                                 height=12, style="Tool.Treeview", selectmode="extended")
        for k, t, w in COLS:
            self.tree.heading(k, text=t, command=lambda kk=k: self.sort_by(kk))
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
                  text="Стоимость = количество × ставка (своя для позиции либо из «Настроек»). Итого с/с × коэфф.себестоимости × коэфф.продажи = цена без НДС; "
                       "цена с НДС = без НДС × (1 + НДС/100).\nЖёлтая строка — не заполнен заказчик или менеджер. Ctrl/Shift — выделить несколько строк: «Экспорт в Excel» выгрузит только их, внизу листа будет строка ИТОГО."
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
        c.execute("""CREATE TABLE IF NOT EXISTS tooling_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, note TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS tooling_ui (
            id INTEGER PRIMARY KEY, sort_key TEXT DEFAULT 'num', sort_desc INTEGER DEFAULT 0)""")
        c.execute("INSERT OR IGNORE INTO tooling_ui (id) VALUES (1)")
        for _d in DECISIONS:
            c.execute("INSERT OR IGNORE INTO tooling_decisions (name) VALUES (?)", (_d,))
        _ih = {r[1] for r in c.execute("PRAGMA table_info(tooling_items)")}
        for _c in ("item_date", "decision"):
            if _c not in _ih:
                c.execute("ALTER TABLE tooling_items ADD COLUMN %s TEXT DEFAULT ''" % _c)
        c.commit()
        for _r in c.execute("SELECT id, updated_at FROM tooling_items "
                            "WHERE IFNULL(item_date,'')=''").fetchall():
            _d = pdate(_r[1]) or TODAY()
            c.execute("UPDATE tooling_items SET item_date=? WHERE id=?", (_d, _r[0]))
        c.commit()
        have = {r[1] for r in c.execute("PRAGMA table_info(tooling_items)")}
        for col in ("customer_id", "manager_id"):
            if col not in have:
                c.execute("ALTER TABLE tooling_items ADD COLUMN %s INTEGER DEFAULT 0" % col)
        for _rk, _sk, _u in RATE_OF.values():
            if _rk not in have:
                c.execute("ALTER TABLE tooling_items ADD COLUMN %s REAL DEFAULT NULL" % _rk)
        for _kk in ("k_cost", "k_sale"):
            if _kk not in have:
                c.execute("ALTER TABLE tooling_items ADD COLUMN %s REAL DEFAULT NULL" % _kk)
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

    def rate(self, r, key):
        """Ставка позиции: своя, если задана, иначе из «Настроек»."""
        rk, sk, _u = RATE_OF[key]
        v = r.get(rk)
        if v is None or str(v).strip() == "":
            return self.s[sk]
        return num(v, self.s[sk])

    def own_rates(self, r):
        n = 0
        keys = [rk for rk, _sk, _u in RATE_OF.values()] + ["k_cost", "k_sale"]
        for rk in keys:
            v = r.get(rk)
            if v is not None and str(v).strip() != "":
                n += 1
        return n

    def coef(self, r, key):
        """Коэффициент позиции: свой, если задан, иначе из «Настроек»."""
        kk = "k_cost" if key == "coef_cost" else "k_sale"
        v = r.get(kk)
        if v is None or str(v).strip() == "":
            return self.s[key]
        return num(v, self.s[key])

    def calc(self, r):
        s = self.s
        d = {"c_cost": num(r["c_days"]) * self.rate(r, "c_days"),
             "cl_cost": num(r["cl_qty"]) * self.rate(r, "cl_qty"),
             "pn_cost": num(r["pn_qty"]) * self.rate(r, "pn_qty"),
             "mo_cost": num(r["mo_qty"]) * self.rate(r, "mo_qty"),
             "mt_cost": num(r["mt_kg"]) * self.rate(r, "mt_kg"),
             "ma_cost": num(r["ma_h"]) * self.rate(r, "ma_h"),
             "as_cost": num(r["as_h"]) * self.rate(r, "as_h"),
             "sc_cost": num(r["sc_days"]) * self.rate(r, "sc_days")}
        d["total"] = sum(d.values()) + num(r["paint"])
        d["total_coef"] = d["total"] * self.coef(r, "coef_cost")
        d["sale"] = d["total_coef"] * self.coef(r, "coef_sale")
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
        keep = [i for i in self.tree.selection() if str(i) != "__sum"]
        for t in (self.tree, self.ftree):
            for i in t.get_children():
                t.delete(i)
        sums = {}
        data = self._sorted(self.rows())
        self._heads()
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
                elif k == "num":
                    vals.append(r.get("number", ""))
                elif k == "item_date":
                    vals.append(pdate(r.get("item_date")) or pdate(r.get("updated_at")))
                elif k in ("name", "make", "decision"):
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
                pdate(r.get("item_date")) or pdate(r.get("updated_at")), r.get("decision") or "",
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
        if keep:
            ok = [i for i in keep if self.tree.exists(i)]
            if ok:
                self.tree.selection_set(ok)
                self.tree.see(ok[0])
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
        _own = self.own_rates(r)
        self.detail.config(text="№%s · %s   |   Заказчик: %s   |   Менеджер: %s%s" % (
            r["number"], r["name"], cn, mn,
            ("   |   своих цен: %d" % _own) if _own else ""))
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
        if field == "num":
            field = "number"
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

        if key in ("decision", "item_date"):
            fr = ttk.Frame(tree)
            fr.place(x=x, y=y, width=max(w, 150), height=h)
            if key == "decision":
                cb = ttk.Combobox(fr, values=self._decision_names())
                cb.set(rec.get("decision") or "")
                cb.pack(side=tk.LEFT, fill="both", expand=True)

                def dsave(ev=None):
                    v = cb.get().strip()
                    self._kill_editor()
                    self._upd(rid, "decision", v)
                ttk.Button(fr, text="+", width=2, command=lambda: self._add_decision(self, cb)).pack(side=tk.RIGHT)
                cb.focus_set()
                cb.bind("<Return>", dsave)
                cb.bind("<<ComboboxSelected>>", dsave)
                cb.bind("<Escape>", lambda ev: self._kill_editor())
            else:
                try:
                    from dialogs.date_entry import DateEntry
                    de = DateEntry(fr, width=10)
                except Exception:
                    de = ttk.Entry(fr)
                de.delete(0, tk.END)
                de.insert(0, pdate(rec.get("item_date")))
                de.pack(side=tk.LEFT, fill="both", expand=True)

                def dtsave(ev=None):
                    v = pdate(de.get())
                    self._kill_editor()
                    self._upd(rid, "item_date", v)
                de.focus_set()
                de.bind("<Return>", dtsave)
                de.bind("<Escape>", lambda ev: self._kill_editor())
            self._editor = fr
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
                if key in ("name", "note", "make", "decision"):
                    val = v
                elif key == "item_date":
                    val = pdate(v)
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
            "INSERT INTO tooling_items (number,name,project_name,item_date,updated_at) VALUES (?,?,?,?,?)",
            (n, "Новая оснастка", self.project, TODAY(),
             datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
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
        win.geometry("1010x910")
        win.transient(self)
        f = ttk.Frame(win, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Дата").grid(row=0, column=0, sticky="w")
        try:
            from dialogs.date_entry import DateEntry
            e_date = DateEntry(f, width=14)
        except Exception:
            e_date = ttk.Entry(f, width=16)
        e_date.delete(0, tk.END)
        e_date.insert(0, pdate(r.get("item_date")) or TODAY())
        e_date.grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Решение").grid(row=1, column=0, sticky="w")
        df = ttk.Frame(f)
        df.grid(row=1, column=1, columnspan=3, sticky="ew")
        c_dec = ttk.Combobox(df, values=self._decision_names(), width=40)
        c_dec.set(r.get("decision") or "")
        c_dec.pack(side=tk.LEFT, fill="x", expand=True)
        ttk.Button(df, text="+", width=2, command=lambda: self._add_decision(win, c_dec)).pack(side=tk.RIGHT)

        ttk.Label(f, text="№").grid(row=2, column=0, sticky="w")
        e_num = ttk.Entry(f, width=10)
        e_num.insert(0, str(r["number"]))
        e_num.grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Заказчик").grid(row=2, column=2, sticky="e", padx=(10, 4))
        cf = ttk.Frame(f)
        cf.grid(row=2, column=3, sticky="ew")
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

        ttk.Label(f, text="Менеджер").grid(row=3, column=2, sticky="e", padx=(10, 4))
        mf = ttk.Frame(f)
        mf.grid(row=3, column=3, sticky="ew")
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

        ttk.Label(f, text="Наименование").grid(row=4, column=0, sticky="w")
        e_name = ttk.Entry(f, width=44)
        e_name.insert(0, r["name"] or "")
        e_name.grid(row=4, column=1, columnspan=3, sticky="ew", pady=2)
        ttk.Label(f, text="Изготовление").grid(row=5, column=0, sticky="w")
        c_make = ttk.Combobox(f, values=["да", "нет"], state="readonly", width=10)
        c_make.set(r["make"] or "да")
        c_make.grid(row=5, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Проект").grid(row=5, column=2, sticky="e", padx=(10, 4))
        e_proj = ttk.Entry(f, width=20)
        e_proj.insert(0, r["project_name"] or "")
        e_proj.grid(row=5, column=3, sticky="ew")

        ents, rents, rmarks = {}, {}, {}
        for i, (k, lab) in enumerate(NUM_FIELDS, start=6):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            e = ttk.Entry(f, width=16)
            e.insert(0, qty(r[k]))
            e.grid(row=i, column=1, sticky="w")
            ents[k] = e
            if k not in RATE_OF:
                ttk.Label(f, text="сумма, ₽ — без множителя", foreground="#666666").grid(
                    row=i, column=2, columnspan=2, sticky="w", padx=(14, 0))
                continue
            rk, sk, unit = RATE_OF[k]
            own = r.get(rk)
            shown = num(own) if own is not None and str(own).strip() != "" else self.s[sk]
            ttk.Label(f, text="цена за ед.:").grid(row=i, column=2, sticky="e", padx=(14, 4))
            rf = ttk.Frame(f)
            rf.grid(row=i, column=3, sticky="w")
            re_ = ttk.Entry(rf, width=14)
            re_.insert(0, qty(shown))
            re_.pack(side=tk.LEFT)
            ttk.Label(rf, text=unit, foreground="#666666").pack(side=tk.LEFT, padx=(4, 6))
            mk = ttk.Label(rf, text="", width=12)
            mk.pack(side=tk.LEFT)

            def mark(w=re_, m=mk, skey=sk):
                v = w.get().strip()
                if v == "" or num(v) == self.s[skey]:
                    m.config(text="из настроек", foreground="#666666")
                else:
                    m.config(text="своя цена", foreground="#198754")

            def reset(w=re_, skey=sk, m=mark):
                w.delete(0, tk.END)
                w.insert(0, qty(self.s[skey]))
                m()
                preview()

            ttk.Button(rf, text="↺", width=2, command=reset).pack(side=tk.LEFT, padx=(6, 0))
            re_.bind("<KeyRelease>", lambda ev, m=mark: (m(), preview()))
            re_.bind("<FocusOut>", lambda ev, m=mark: (m(), preview()))
            rents[k] = re_
            rmarks[k] = mark
            mark()

        base = 6 + len(NUM_FIELDS)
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
        kents, kmarks = {}, {}
        for j, (kk, klab, kdef) in enumerate((("k_cost", "Коэфф. себестоимости", "coef_cost"),
                                              ("k_sale", "Коэфф. продажи", "coef_sale"))):
            rr = base + 2 + j
            own = r.get(kk)
            shown = num(own) if own is not None and str(own).strip() != "" else self.s[kdef]
            ttk.Label(f, text=klab + ":").grid(row=rr, column=0, sticky="w", pady=2)
            kf = ttk.Frame(f)
            kf.grid(row=rr, column=1, columnspan=3, sticky="w")
            ke = ttk.Entry(kf, width=10)
            ke.insert(0, qty(shown))
            ke.pack(side=tk.LEFT)
            km = ttk.Label(kf, text="", width=14)
            km.pack(side=tk.LEFT, padx=(8, 0))

            def kmark(w=ke, m=km, sk=kdef):
                v = w.get().strip()
                if v == "" or num(v) == self.s[sk]:
                    m.config(text="из настроек", foreground="#666666")
                else:
                    m.config(text="свой коэфф.", foreground="#198754")

            def kreset(w=ke, sk=kdef, m=kmark):
                w.delete(0, tk.END)
                w.insert(0, qty(self.s[sk]))
                m()
                preview()

            ttk.Button(kf, text="↺", width=2, command=kreset).pack(side=tk.LEFT, padx=(6, 0))
            ke.bind("<KeyRelease>", lambda ev, m=kmark: (m(), preview()))
            ke.bind("<FocusOut>", lambda ev, m=kmark: (m(), preview()))
            kents[kk] = ke
            kmarks[kk] = kmark
            kmark()

        prev = ttk.Label(f, text="", foreground="#0a58ca", justify="left")
        prev.grid(row=base + 4, column=0, columnspan=4, sticky="w", pady=8)
        ttk.Label(f, foreground="#666666", justify="left",
                  text="Свои цены и коэффициенты сохраняются только для этой позиции и в «Настройки» не попадают. "
                       "↺ — вернуть значение из «Настроек».").grid(
            row=base + 5, column=0, columnspan=4, sticky="w")
        f.grid_columnconfigure(3, weight=1)

        def collect_rates():
            out = {}
            for k, w in rents.items():
                rk, sk, _u = RATE_OF[k]
                v = w.get().strip()
                out[rk] = None if (v == "" or num(v) == self.s[sk]) else num(v)
            for kk, w in kents.items():
                sk = "coef_cost" if kk == "k_cost" else "coef_sale"
                v = w.get().strip()
                out[kk] = None if (v == "" or num(v) == self.s[sk]) else num(v)
            return out

        def preview(ev=None):
            tmp = dict(r)
            for k in ents:
                tmp[k] = num(ents[k].get())
            tmp.update(collect_rates())
            c = self.calc(tmp)
            prev.config(text="Итого с/с: %s\nС коэфф: %s\nПродажа без НДС: %s\nС НДС: %s" % (
                money(c["total"]), money(c["total_coef"]), money(c["sale"]), money(c["sale_vat"])))

        for e in ents.values():
            e.bind("<KeyRelease>", preview)
        preview()

        def reset_all():
            for k, w in rents.items():
                _rk, sk, _u = RATE_OF[k]
                w.delete(0, tk.END)
                w.insert(0, qty(self.s[sk]))
                if k in rmarks:
                    rmarks[k]()
            for kk, w in kents.items():
                sk = "coef_cost" if kk == "k_cost" else "coef_sale"
                w.delete(0, tk.END)
                w.insert(0, qty(self.s[sk]))
                if kk in kmarks:
                    kmarks[kk]()
            preview()

        def save():
            vals = {"number": int(num(e_num.get())), "name": e_name.get().strip(),
                    "make": c_make.get(), "project_name": e_proj.get().strip(),
                    "customer_id": self.cust_id_by_name(c_cust.get()),
                    "manager_id": self.mgr_id_by_name(c_mgr.get()),
                    "term_qty": num(e_tq.get()), "term_unit": c_tu.get(),
                    "note": t_note.get("1.0", tk.END).strip(),
                    "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            vals["item_date"] = pdate(e_date.get()) or TODAY()
            vals["decision"] = c_dec.get().strip()
            for k in ents:
                vals[k] = num(ents[k].get())
            vals.update(collect_rates())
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
        ttk.Button(b, text="Всё из настроек", command=reset_all).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    # ---------- экспорт ----------
    def export(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Экспорт", "Нужен openpyxl: pip install openpyxl", parent=self)
            return
        ids = set()
        for i in self.tree.selection():
            if str(i) == "__sum":
                continue
            try:
                ids.add(int(i))
            except Exception:
                pass
        allrows = self.rows()
        data = [r for r in allrows if r["id"] in ids] if ids else allrows
        if not data:
            messagebox.showwarning("Экспорт", "Нет строк для выгрузки", parent=self)
            return
        part = bool(ids) and len(data) < len(allrows)
        default = ("Расчет_оснастки_выборка_%d.xlsx" % len(data)) if part else "Расчет_оснастки.xlsx"
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                            initialfile=default)
        if not path:
            return
        bold = Font(bold=True)
        fill = PatternFill("solid", fgColor="E8F0FE")
        wb = openpyxl.Workbook()
        sh = wb.active
        sh.title = "Настройки"
        for i, (k, lab) in enumerate(SET_LABELS, start=1):
            sh.cell(i, 1, lab)
            sh.cell(i, 2, self.s[k])
        sh.cell(len(SET_LABELS) + 2, 1, "Выгружено позиций")
        sh.cell(len(SET_LABELS) + 2, 2, len(data))
        sh.cell(len(SET_LABELS) + 3, 1, "Режим выгрузки")
        sh.cell(len(SET_LABELS) + 3, 2, "выбранные строки" if part else "все строки")
        sh.column_dimensions["A"].width = 42

        ws = wb.create_sheet("Расчеты")
        h1 = ["Дата", "Решение", "Заказчик", "Менеджер", "№", "Наименование", "Изготовление",
              "Конструктор", "", "Прижимы", "", "Пневматика", "", "Мотор", "",
              "Металл", "", "Обработка", "", "Сборка", "", "3D сканирование", "",
              "Покраска", "Итого с/с", "Итого с/с с коэфф", "Итого продажа без НДС"]
        h2 = ["Дата", "Решение", "Заказчик", "Менеджер", "№", "Наименование", "Изготовление",
              "Дней", "Стоимость", "кол-во", "Стоимость", "кол-во", "Стоимость",
              "кол-во", "Стоимость", "Вес", "Стоимость", "Часы", "Стоимость",
              "Часы", "Стоимость", "дней", "Стоимость", "Покраска",
              "Итого с/с", "Итого с/с с коэфф", "Итого продажа без НДС"]
        ws.append(h1)
        ws.append(h2)
        for row in (1, 2):
            for c in ws[row]:
                c.font = bold
                c.alignment = Alignment(horizontal="center", wrap_text=True)
            ws.row_dimensions[row].height = 34

        fs = wb.create_sheet("Итоговая цена")
        fs.append(["Дата", "Решение", "Заказчик", "Менеджер", "№", "Наименование", "Цена без НДС",
                   "Цена с НДС", "СРОК кол-во", "СРОК единицы", "Примечание"])
        for c in fs[1]:
            c.font = bold

        r = 3
        for it in data:
            cn = self.cust_name(it.get("customer_id"))
            mn = self.mgr_name(it.get("manager_id"))
            ws.cell(r, 1, pdate(it.get("item_date")))
            ws.cell(r, 2, it.get("decision") or "")
            ws.cell(r, 3, cn)
            ws.cell(r, 4, mn)
            ws.cell(r, 5, it["number"])
            ws.cell(r, 6, it["name"])
            ws.cell(r, 7, it["make"])
            pairs = [("c_days", 8, 9, 1), ("cl_qty", 10, 11, 2), ("pn_qty", 12, 13, 3),
                     ("mo_qty", 14, 15, 4), ("mt_kg", 16, 17, 5), ("ma_h", 18, 19, 6),
                     ("as_h", 20, 21, 7), ("sc_days", 22, 23, 8)]
            for key, cq, cc, srow in pairs:
                ws.cell(r, cq, num(it[key]))
                _rk, _sk, _u = RATE_OF[key]
                _own = it.get(_rk)
                _ref = ("Настройки!$B$%d" % srow) if (_own is None or str(_own).strip() == "") else repr(num(_own))
                ws.cell(r, cc, "=%s%d*%s" % (get_column_letter(cq), r, _ref))
            ws.cell(r, 24, num(it["paint"]))
            ws.cell(r, 25, "=SUM(I{0},K{0},M{0},O{0},Q{0},S{0},U{0},W{0},X{0})".format(r))
            _kc, _ks = it.get("k_cost"), it.get("k_sale")
            _rc = "Настройки!$B$9" if (_kc is None or str(_kc).strip() == "") else repr(num(_kc))
            _rs = "Настройки!$B$10" if (_ks is None or str(_ks).strip() == "") else repr(num(_ks))
            ws.cell(r, 26, "=Y%d*%s" % (r, _rc))
            ws.cell(r, 27, "=Z%d*%s" % (r, _rs))
            fr = r - 1
            fs.cell(fr, 1, pdate(it.get("item_date")))
            fs.cell(fr, 2, it.get("decision") or "")
            fs.cell(fr, 3, cn)
            fs.cell(fr, 4, mn)
            fs.cell(fr, 5, it["number"])
            fs.cell(fr, 6, it["name"])
            fs.cell(fr, 7, "=Расчеты!AA%d" % r)
            fs.cell(fr, 8, "=G%d*(1+Настройки!$B$11/100)" % fr)
            fs.cell(fr, 9, num(it["term_qty"]))
            fs.cell(fr, 10, it["term_unit"])
            fs.cell(fr, 11, it["note"])
            r += 1
        last = r - 1

        ws.cell(r, 6, "ИТОГО")
        for col in (8, 10, 12, 14, 16, 18, 20, 22, 24,
                    9, 11, 13, 15, 17, 19, 21, 23, 25, 26, 27):
            L = get_column_letter(col)
            ws.cell(r, col, "=SUM(%s3:%s%d)" % (L, L, last))
        for c in ws[r]:
            c.font = bold
            c.fill = fill
        fs.cell(last, 6, "ИТОГО")
        fs.cell(last, 7, "=SUM(G2:G%d)" % (last - 1))
        fs.cell(last, 8, "=SUM(H2:H%d)" % (last - 1))
        for c in fs[last]:
            c.font = bold
            c.fill = fill

        for row in ws.iter_rows(min_row=3):
            for c in row:
                if c.column in (9, 11, 13, 15, 17, 19, 21, 23, 24, 25, 26, 27):
                    c.number_format = '#,##0.00 ₽'
        for row in fs.iter_rows(min_row=2):
            for c in row:
                if c.column in (7, 8):
                    c.number_format = '#,##0.00 ₽'
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 24
        ws.column_dimensions["D"].width = 30
        fs.column_dimensions["A"].width = 30
        fs.column_dimensions["B"].width = 24
        fs.column_dimensions["D"].width = 30
        fs.column_dimensions["I"].width = 40
        ws.freeze_panes = "H3"
        try:
            wb.save(path)
            messagebox.showinfo("Экспорт",
                                "Сохранено:\n" + path + "\n\nПозиций: %d (%s)" % (
                                    len(data), "выбранные строки" if part else "все строки") +
                                "\nВнизу обоих листов — строка ИТОГО.", parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
