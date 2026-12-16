# -*- coding: utf-8 -*-
import ast, pathlib, re, subprocess, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = pathlib.Path(r"F:\Basa_project")
(ROOT / "dialogs").mkdir(exist_ok=True)

DLG = r'''# -*- coding: utf-8 -*-
"""Расчёт оснастки: себестоимость по ставкам, коэффициенты, цена с НДС."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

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

COLS = [("num", "№", 45), ("name", "Наименование", 190), ("make", "Изготовл.", 80),
        ("c_days", "Констр.\nДней", 70), ("c_cost", "Констр.\nСтоимость", 105),
        ("cl_qty", "Прижимы\nкол-во", 70), ("cl_cost", "Прижимы\nСтоимость", 105),
        ("pn_qty", "Пневм.\nкол-во", 70), ("pn_cost", "Пневм.\nСтоимость", 105),
        ("mo_qty", "Мотор\nкол-во", 65), ("mo_cost", "Мотор\nСтоимость", 110),
        ("mt_kg", "Металл\nВес", 70), ("mt_cost", "Металл\nСтоимость", 105),
        ("ma_h", "Обработка\nЧасы", 80), ("ma_cost", "Обработка\nСтоимость", 105),
        ("as_h", "Сборка\nЧасы", 70), ("as_cost", "Сборка\nСтоимость", 105),
        ("sc_days", "3D скан\nдней", 70), ("sc_cost", "3D скан\nСтоимость", 100),
        ("paint", "Покраска", 100), ("total", "Итого с/с", 115),
        ("total_coef", "Итого с/с\nс коэфф", 115), ("sale", "Продажа\nбез НДС", 120)]

EDITABLE = {"name", "make", "paint", "num"} | {k for k, _ in NUM_FIELDS}

FCOLS = [("num", "№", 45), ("name", "Наименование", 200),
         ("sale", "Цена без НДС", 130), ("sale_vat", "Цена с НДС", 130),
         ("term_qty", "Срок\nкол-во", 70), ("term_unit", "Срок\nединицы", 90),
         ("note", "Примечание", 280)]
FEDIT = {"term_qty", "term_unit", "note", "name"}
UNITS = ["недели", "дни", "рабочие дни", "месяцы"]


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
        self.geometry("1500x760")
        self.transient(parent)
        self._ensure()
        self.s = self.load_settings()
        self._editor = None

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        for t, c in (("Настройки", self.settings), ("Добавить", self.add),
                     ("Редактировать", self.edit), ("Дублировать", self.dup),
                     ("Удалить", self.delete), ("Экспорт в Excel", self.export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.v_proj = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT, padx=10)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Расчёт себестоимости (двойной клик по ячейке — правка)", padding=6)
        top.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(top, columns=[c[0] for c in COLS], show="headings", height=12)
        for k, t, w in COLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w" if k in ("name", "make") else "e")
        vs = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(top, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        top.grid_rowconfigure(0, weight=1)
        top.grid_columnconfigure(0, weight=1)
        self.tree.tag_configure("sum", background="#e8f0fe", font=("Arial", 9, "bold"))
        self.tree.bind("<Double-1>", lambda e: self._cell(self.tree, COLS, EDITABLE, e))
        self.tree.bind("<Return>", lambda e: self.edit())

        bot = ttk.LabelFrame(self, text="Итоговая цена", padding=6)
        bot.pack(fill="both", expand=True, padx=10, pady=4)
        self.ftree = ttk.Treeview(bot, columns=[c[0] for c in FCOLS], show="headings", height=7)
        for k, t, w in FCOLS:
            self.ftree.heading(k, text=t)
            self.ftree.column(k, width=w, anchor="w" if k in ("name", "note", "term_unit") else "e")
        vs2 = ttk.Scrollbar(bot, orient=tk.VERTICAL, command=self.ftree.yview)
        self.ftree.configure(yscroll=vs2.set)
        self.ftree.pack(side=tk.LEFT, fill="both", expand=True)
        vs2.pack(side=tk.RIGHT, fill="y")
        self.ftree.bind("<Double-1>", lambda e: self._cell(self.ftree, FCOLS, FEDIT, e))
        self.tree.bind("<<TreeviewSelect>>", self._sync_sel)

        foot = ttk.Frame(self, padding=(10, 0, 10, 10))
        foot.pack(fill="x")
        ttk.Label(foot, foreground="gray",
                  text="Стоимость = количество × ставка из «Настроек». "
                       "Итого с/с × коэфф.себестоимости × коэфф.продажи = цена без НДС; "
                       "цена с НДС = без НДС × (1 + НДС/100).").pack(side=tk.LEFT)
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
            project_name TEXT DEFAULT '', updated_at TEXT DEFAULT '')""")
        have = {r[1] for r in c.execute("PRAGMA table_info(tooling_settings)")}
        for k in DEF:
            if k not in have:
                c.execute("ALTER TABLE tooling_settings ADD COLUMN %s REAL DEFAULT %s" % (k, DEF[k]))
        c.commit()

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
        sets = ",".join(k + "=?" for k in keys)
        self.db.conn.execute("UPDATE tooling_settings SET %s WHERE id=1" % sets,
                             [vals[k] for k in keys])
        self.db.conn.commit()
        self.s = self.load_settings()

    def rows(self):
        sql = "SELECT * FROM tooling_items"
        a = []
        if self.v_proj.get() and self.project:
            sql += " WHERE project_name=?"
            a.append(self.project)
        sql += " ORDER BY number, id"
        return [dict(r) for r in self.db.conn.execute(sql, a)]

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

    # ---------- таблица ----------
    def reload(self):
        self._kill_editor()
        for t in (self.tree, self.ftree):
            for i in t.get_children():
                t.delete(i)
        sums = {}
        for r in self.rows():
            c = self.calc(r)
            vals = []
            for k, _, _ in COLS:
                if k in ("num", "name", "make"):
                    vals.append(r.get(k, ""))
                elif k in ("paint",):
                    vals.append(money(r["paint"]))
                elif k in c:
                    vals.append(money(c[k]))
                    sums[k] = sums.get(k, 0) + c[k]
                else:
                    vals.append(qty(r.get(k)))
                    sums[k] = sums.get(k, 0) + num(r.get(k))
            self.tree.insert("", tk.END, iid=str(r["id"]), values=vals)
            self.ftree.insert("", tk.END, iid=str(r["id"]), values=(
                r["number"], r["name"], money(c["sale"]), money(c["sale_vat"]),
                qty(r["term_qty"]), r["term_unit"], r["note"]))
        tv = ["", "ИТОГО", ""]
        for k, _, _ in COLS[3:]:
            tv.append(money(sums.get(k, 0)) if k.endswith("_cost") or k in
                      ("paint", "total", "total_coef", "sale") else qty(sums.get(k, 0)))
        self.tree.insert("", tk.END, iid="__sum", values=tv, tags=("sum",))
        self.lbl.config(text="позиций: %d · продажа без НДС: %s · с НДС: %s" % (
            len(self.rows()), money(sums.get("sale", 0)),
            money(sums.get("sale", 0) * (1 + self.s["vat"] / 100.0))))

    def _sync_sel(self, e=None):
        s = self.tree.selection()
        if s and s[0] != "__sum":
            self.ftree.selection_set(s[0])
            self.ftree.see(s[0])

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
        cur = rec.get(key, "")
        if key in ("make", "term_unit"):
            wdg = ttk.Combobox(tree, values=["да", "нет"] if key == "make" else UNITS,
                               state="readonly")
            wdg.set(cur or ("да" if key == "make" else UNITS[0]))
            wdg.place(x=x, y=y, width=w, height=h)
            wdg.focus_set()
            wdg.bind("<<ComboboxSelected>>",
                     lambda ev: (self._upd(rid, key, wdg.get()), self._kill_editor()))
            wdg.bind("<Escape>", lambda ev: self._kill_editor())
            wdg.bind("<FocusOut>", lambda ev: self._kill_editor())
        else:
            wdg = ttk.Entry(tree)
            raw = cur if key in ("name", "note") else qty(cur)
            if key == "paint":
                raw = qty(cur)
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
        win.geometry("520x520")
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
        win.geometry("640x700")
        win.transient(self)
        f = ttk.Frame(win, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="№").grid(row=0, column=0, sticky="w")
        e_num = ttk.Entry(f, width=10)
        e_num.insert(0, str(r["number"]))
        e_num.grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Наименование").grid(row=1, column=0, sticky="w")
        e_name = ttk.Entry(f, width=44)
        e_name.insert(0, r["name"] or "")
        e_name.grid(row=1, column=1, columnspan=3, sticky="ew", pady=2)
        ttk.Label(f, text="Изготовление").grid(row=2, column=0, sticky="w")
        c_make = ttk.Combobox(f, values=["да", "нет"], state="readonly", width=10)
        c_make.set(r["make"] or "да")
        c_make.grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Проект").grid(row=2, column=2, sticky="e", padx=(10, 4))
        e_proj = ttk.Entry(f, width=20)
        e_proj.insert(0, r["project_name"] or "")
        e_proj.grid(row=2, column=3, sticky="ew")
        ents = {}
        for i, (k, lab) in enumerate(NUM_FIELDS, start=3):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            e = ttk.Entry(f, width=16)
            e.insert(0, qty(r[k]))
            e.grid(row=i, column=1, sticky="w")
            ents[k] = e
        base = 3 + len(NUM_FIELDS)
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
                    "term_qty": num(e_tq.get()), "term_unit": c_tu.get(),
                    "note": t_note.get("1.0", tk.END).strip(),
                    "updated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}
            for k in ents:
                vals[k] = num(ents[k].get())
            sets = ",".join(k + "=?" for k in vals)
            self.db.conn.execute("UPDATE tooling_items SET %s WHERE id=?" % sets,
                                 list(vals.values()) + [rid])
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
        h1 = ["№", "Наименование", "Изготовление", "Конструктор", "", "Прижимы", "",
              "Пневматика", "", "Мотор", "", "Металл", "", "Обработка", "", "Сборка", "",
              "3D сканирование", "", "Покраска", "Итого с/с", "Итого с/с с коэфф",
              "Итого продажа без НДС"]
        h2 = ["№", "Наименование", "Изготовление", "Дней", "Стоимость", "кол-во", "Стоимость",
              "кол-во", "Стоимость", "кол-во", "Стоимость", "Вес", "Стоимость", "Часы",
              "Стоимость", "Часы", "Стоимость", "дней", "Стоимость", "Покраска",
              "Итого с/с", "Итого с/с с коэфф", "Итого продажа без НДС"]
        ws.append(h1)
        ws.append(h2)
        for row in (1, 2):
            for c in ws[row]:
                c.font = Font(bold=True)
                c.alignment = Alignment(horizontal="center", wrap_text=True)
        fs = wb.create_sheet("Итоговая цена")
        fs.append(["№", "Наименование", "Цена без НДС", "Цена с НДС",
                   "СРОК кол-во", "СРОК единицы", "Примечание"])
        for c in fs[1]:
            c.font = Font(bold=True)
        r = 3
        for it in self.rows():
            ws.cell(r, 1, it["number"])
            ws.cell(r, 2, it["name"])
            ws.cell(r, 3, it["make"])
            pairs = [("c_days", 4, 5, 1), ("cl_qty", 6, 7, 2), ("pn_qty", 8, 9, 3),
                     ("mo_qty", 10, 11, 4), ("mt_kg", 12, 13, 5), ("ma_h", 14, 15, 6),
                     ("as_h", 16, 17, 7), ("sc_days", 18, 19, 8)]
            for key, cq, cc, srow in pairs:
                ws.cell(r, cq, num(it[key]))
                ws.cell(r, cc, "=%s%d*Настройки!$B$%d" % (
                    openpyxl.utils.get_column_letter(cq), r, srow))
            ws.cell(r, 20, num(it["paint"]))
            ws.cell(r, 21, "=SUM(E{0},G{0},I{0},K{0},M{0},O{0},Q{0},S{0},T{0})".format(r))
            ws.cell(r, 22, "=U%d*Настройки!$B$9" % r)
            ws.cell(r, 23, "=V%d*Настройки!$B$10" % r)
            fs.cell(r - 1, 1, it["number"])
            fs.cell(r - 1, 2, it["name"])
            fs.cell(r - 1, 3, "=Расчеты!W%d" % r)
            fs.cell(r - 1, 4, "=C%d*(1+Настройки!$B$11/100)" % (r - 1))
            fs.cell(r - 1, 5, num(it["term_qty"]))
            fs.cell(r - 1, 6, it["term_unit"])
            fs.cell(r - 1, 7, it["note"])
            r += 1
        for sheet, cols in ((ws, range(5, 24)), (fs, (3, 4))):
            for row in sheet.iter_rows(min_row=2 if sheet is fs else 3):
                for c in row:
                    if c.column in cols:
                        c.number_format = '#,##0.00 ₽'
        ws.column_dimensions["B"].width = 30
        fs.column_dimensions["B"].width = 30
        fs.column_dimensions["G"].width = 40
        ws.freeze_panes = "D3"
        try:
            wb.save(path)
            messagebox.showinfo("Экспорт", "Сохранено:\n" + path, parent=self)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self)
'''

(ROOT / "dialogs" / "tooling_dialog.py").write_text(DLG, encoding="utf-8")
print("OK: dialogs/tooling_dialog.py создан")

# ---------- кнопка на главном экране ----------
APP = ROOT / "app.py"
src = APP.read_text(encoding="utf-8")
if "open_tooling_calc" in src:
    print("app.py: кнопка уже есть")
else:
    tree = ast.parse(src)
    btn = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            nm = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if nm == "Button":
                kw = {k.arg: k.value for k in node.keywords}
                t = kw.get("text")
                if isinstance(t, ast.Constant) and "ЗАКАЗЫ" in str(t.value):
                    btn = node
                    break
    if btn is None:
        print("ОШИБКА: не найдена кнопка ЗАКАЗЫ")
        sys.exit(1)
    stmt = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and node.lineno <= btn.lineno and node.end_lineno >= btn.end_lineno:
            seg = ast.get_source_segment(src, node)
            if seg and "ЗАКАЗЫ" in seg:
                stmt = node
                break
    if stmt is None:
        print("ОШИБКА: не найдено объявление кнопки")
        sys.exit(1)
    lines = src.split("\n")
    ind = re.match(r"\s*", lines[stmt.lineno - 1]).group(0)
    seg = "\n".join(lines[stmt.lineno - 1:stmt.end_lineno])
    new = re.sub(r'text="[^"]*ЗАКАЗЫ[^"]*"', 'text="Расчёт оснастки"', seg)
    new = re.sub(r"command\s*=\s*[\w\.]+", "command=self.open_tooling_calc", new)
    if "command=" not in new:
        new = new.replace(")", ", command=self.open_tooling_calc)", 1)
    lines.insert(stmt.end_lineno, ind + new.lstrip())
    s2 = "\n".join(lines)

    METHOD = (
        "    def open_tooling_calc(self):\n"
        '        """Расчёт оснастки: себестоимость, коэффициенты, цена с НДС."""\n'
        "        try:\n"
        "            from dialogs.tooling_dialog import ToolingCalcDialog\n"
        "        except ImportError as e:\n"
        '            messagebox.showerror("Расчёт оснастки", "Модуль недоступен: " + str(e))\n'
        "            return\n"
        '        ToolingCalcDialog(self.root, self.db_manager,\n'
        '                          getattr(self, "current_project", "") or "", self)\n'
        "\n")
    t2 = ast.parse(s2)
    cls = None
    for n in ast.walk(t2):
        if isinstance(n, ast.ClassDef) and n.lineno <= btn.lineno <= n.end_lineno:
            cls = n
            break
    if cls is None:
        cls = next(n for n in t2.body if isinstance(n, ast.ClassDef))
    first = next(f for f in cls.body if isinstance(f, ast.FunctionDef))
    l2 = s2.split("\n")
    at = first.lineno - 1
    l2[at:at] = METHOD.rstrip("\n").split("\n")
    s2 = "\n".join(l2)
    ast.parse(s2)
    (ROOT / "app.py.bak_tooling").write_text(src, encoding="utf-8")
    APP.write_text(s2, encoding="utf-8")
    print("OK: app.py — кнопка «Расчёт оснастки» рядом с ЗАКАЗЫ")

import py_compile
py_compile.compile(str(ROOT / "dialogs" / "tooling_dialog.py"), doraise=True)
py_compile.compile(str(APP), doraise=True)
print("OK: синтаксис проверен")

# ---------- смоук-тест расчёта ----------
sys.path.insert(0, str(ROOT))
import importlib.util
spec = importlib.util.spec_from_file_location("td", ROOT / "dialogs" / "tooling_dialog.py")
td = importlib.util.module_from_spec(spec)
spec.loader.exec_module(td)
row = {"c_days": 0, "cl_qty": 0, "pn_qty": 0, "mo_qty": 1, "mt_kg": 500,
       "ma_h": 25, "as_h": 20, "sc_days": 0, "paint": 70000}
obj = td.ToolingCalcDialog.__new__(td.ToolingCalcDialog)
obj.s = dict(td.DEF)
c = obj.calc(row)
print("ПРОВЕРКА по файлу: с/с=%s (ожидается 695 000.00 ₽)" % td.money(c["total"]))
print("  с коэфф=%s (868 750.00 ₽)" % td.money(c["total_coef"]))
print("  продажа=%s (1 737 500.00 ₽)" % td.money(c["sale"]))
print("  с НДС=%s (2 119 750.00 ₽)" % td.money(c["sale_vat"]))

def git(*a):
    r = subprocess.run(("git",) + a, cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(a), "->", r.returncode)
    for t in (r.stdout, r.stderr):
        if t and t.strip():
            print("   ", t.strip()[:300])
    return r

git("add", "dialogs/tooling_dialog.py", "app.py")
git("commit", "-m", "Расчёт оснастки: калькулятор по ставкам, коэффициенты, НДС, экспорт в Excel")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")