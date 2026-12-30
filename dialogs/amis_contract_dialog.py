# -*- coding: utf-8 -*-
"""Договор АМИС: таблица договоров + вкладки листов, галочки расчёта, настройки, Excel."""
import os
try:
    import config as cfg
except Exception:
    cfg = None
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

try:
    from dialogs.amis_contract_calc import *
    from dialogs import amis_contract_calc as K
except ImportError:
    import amis_contract_calc as K
    from amis_contract_calc import *


class AmisContractDialog(tk.Toplevel):




    # ================= расшифровка расходов =================
    def _cost_groups(self, res, owner, detail=False):
        """Группы расходов: (заголовок, строки, итог). Строка = (наименование, кол-во, цена, сумма)."""
        groups = []
        pc = res["proj"]
        if owner == "АМИС":
            for name, t in res["cost_sheets"]:
                rows = [(n, q, p, v) for n, q, p, v in t["rows"]]
                if detail and t.get("staff_rows"):
                    for role, cnt, days, rate, val in t["staff_rows"]:
                        rows.append(("Персонал · %s (%g×%g дн.)" % (role, cnt, days), 1, rate, val))
                elif t["staff"]:
                    rows.append(("Расходы на персонал", 1, t["staff"], t["staff"]))
                if detail and t.get("trip_rows"):
                    for lab, dd, pp, rate, val in t["trip_rows"]:
                        rows.append(("Командировка · %s" % lab, 1, rate, val))
                elif t["trip"]:
                    rows.append(("Командировки", 1, t["trip"], t["trip"]))
                rows.append(("Непредвиденные %g%%" % t["pct"], 1, t["unforeseen"], t["unforeseen"]))
                groups.append(("Лист «%s»" % name, rows, t["total"]))
            rows = [(nm, 1, v, v) for own, kind, nm, v in pc["rows"] if own == "АМИС"]
            groups.append(("Закупки РФ · АМИС", rows, pc["amis_specs"]))
        else:
            coef = 1.8
            try:
                coef = self.db.get_orders_cost_coef(res["project"])
            except Exception:
                pass
            orders = [(nm, 1, v, v) for own, kind, nm, v in pc["rows"]
                      if own == "ВЕКТОР" and kind == "Заказ"]
            specs = [(nm, 1, v, v) for own, kind, nm, v in pc["rows"]
                     if own == "ВЕКТОР" and kind != "Заказ"]
            groups.append(("Заказы ВЕКТОР × %g" % coef, orders, pc["vector_orders"]))
            groups.append(("Закупки РФ · ВЕКТОР", specs, pc["vector_specs"]))
            R, D = res["sales_cost"], res["delivery"]
            groups.append(("Расходы на продажу и доставка",
                           [("Расходы на продажу %g%% от маржи" % (res["sales_pct"] * 100), 1, R, R),
                            ("Доставка", 1, D, D)], R + D))
        return groups

    def _costs_window(self, owner):
        if not self._cid:
            messagebox.showwarning("Внимание", "Выберите договор в таблице", parent=self)
            return
        res = K.calc(self.conn, self.db, self._cid)
        k = 1 + res["vat"]
        base = res["amis_cost"] if owner == "АМИС" else res["vector_cost"]
        extra = 0.0 if owner == "АМИС" else res["sales_cost"] + res["delivery"]
        total = base + extra

        w = tk.Toplevel(self)
        w.title("Расходы %s — %s" % (owner, res["project"]))
        w.geometry("1200x740")
        w.transient(self)
        w.total_value = total

        head = ttk.Frame(w, padding=(10, 8)); head.pack(fill="x")
        ttk.Label(head, text="Расходы %s · проект %s" % (owner, res["project"]),
                  font=("Arial", 11, "bold")).pack(side=tk.LEFT)
        ttk.Label(head, foreground="#0a58ca",
                  text="Итого без НДС: %s   ·   с НДС %g%%: %s"
                       % (K.money(total), res["vat"] * 100, K.money(total * k))
                  ).pack(side=tk.LEFT, padx=16)
        v_detail = tk.BooleanVar(value=False)
        ttk.Checkbutton(head, text="Подробно (персонал и командировки)",
                        variable=v_detail, command=lambda: fill()).pack(side=tk.RIGHT)

        info = ttk.Label(w, foreground="#666", justify="left", wraplength=1160,
                         text=("Себестоимость АМИС = включённые листы затрат + закупки РФ по плательщику АМИС."
                               if owner == "АМИС" else
                               "Себестоимость Вектор = заказы × коэффициент + закупки РФ; "
                               "расходы на продажу и доставка показаны отдельно и в себестоимость строк не входят."))
        info.pack(anchor="w", padx=12)

        body = ttk.Frame(w, padding=(10, 6)); body.pack(fill="both", expand=True)
        cols = ("src", "name", "qty", "price", "sum", "sumvat")
        tv = ttk.Treeview(body, columns=cols, show="headings", height=22)
        for c, t, wd in (("src", "Источник", 190), ("name", "Наименование", 400),
                         ("qty", "Кол-во", 70), ("price", "Цена б/НДС", 140),
                         ("sum", "Сумма б/НДС", 150), ("sumvat", "Сумма с НДС", 150)):
            tv.heading(c, text=t)
            tv.column(c, width=wd, anchor="w" if c in ("src", "name") else "e")
        vs = ttk.Scrollbar(body, orient=tk.VERTICAL, command=tv.yview)
        hs = ttk.Scrollbar(body, orient=tk.HORIZONTAL, command=tv.xview)
        tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        body.grid_rowconfigure(0, weight=1); body.grid_columnconfigure(0, weight=1)
        tv.tag_configure("grp", background="#e8f0fe", font=("Arial", 9, "bold"))
        tv.tag_configure("sub", background="#f4f6f8")
        tv.tag_configure("tot", background="#d0e0f0", font=("Arial", 10, "bold"))

        def fill():
            for i in tv.get_children():
                tv.delete(i)
            groups = self._cost_groups(res, owner, v_detail.get())
            w.groups = groups
            for title, rows, sub in groups:
                tv.insert("", tk.END, values=(title, "", "", "", K.money(sub),
                                              K.money(sub * k)), tags=("grp",))
                if not rows:
                    tv.insert("", tk.END, values=("", "— нет строк —", "", "", "", ""))
                for nm, q, p, v in rows:
                    tv.insert("", tk.END, values=("", nm, ("%g" % q), K.money(p),
                                                  K.money(v), K.money(v * k)))
                tv.insert("", tk.END, values=("", "Итого по группе", "", "",
                                              K.money(sub), K.money(sub * k)), tags=("sub",))
            tv.insert("", tk.END, values=("ИТОГО", owner, "", "", K.money(total),
                                          K.money(total * k)), tags=("tot",))

        def export():
            p = filedialog.asksaveasfilename(parent=w, defaultextension=".xlsx",
                                             initialfile="Расходы_%s_%s.xlsx" % (owner, res["project"]))
            if not p:
                return
            try:
                import openpyxl
                from openpyxl.styles import Font
                wb = openpyxl.Workbook(); ws = wb.active
                ws.title = ("Расходы " + owner)[:31]
                ws.append(["Расходы", owner, "Проект", res["project"]])
                ws.append(["НДС, %", res["vat"] * 100])
                ws.append([])
                ws.append(["Источник", "Наименование", "Кол-во", "Цена б/НДС",
                           "Сумма б/НДС", "Сумма с НДС"])
                for c in ws[ws.max_row]:
                    c.font = Font(bold=True)
                for title, rows, sub in w.groups:
                    ws.append([title, "", "", "", round(sub, 2), round(sub * k, 2)])
                    for c in ws[ws.max_row]:
                        c.font = Font(bold=True)
                    for nm, q, pr, v in rows:
                        ws.append(["", nm, q, round(pr, 2), round(v, 2), round(v * k, 2)])
                ws.append(["ИТОГО", "", "", "", round(total, 2), round(total * k, 2)])
                for c in ws[ws.max_row]:
                    c.font = Font(bold=True)
                for col, wd in (("A", 26), ("B", 56), ("C", 10), ("D", 18), ("E", 18), ("F", 18)):
                    ws.column_dimensions[col].width = wd
                wb.save(p)
            except Exception as e:
                messagebox.showerror("Экспорт", str(e), parent=w)
                return
            if messagebox.askyesno("Экспорт", "Сохранено:\n%s\n\nОткрыть?" % p, parent=w):
                try:
                    os.startfile(p)
                except Exception:
                    pass

        bar = ttk.Frame(w, padding=(10, 4, 10, 10)); bar.pack(fill="x")
        ttk.Button(bar, text="Экспорт в Excel", command=export).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Обновить", command=fill).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Закрыть", command=w.destroy).pack(side=tk.RIGHT, padx=3)
        fill()
        w.bind("<Escape>", lambda e: w.destroy())
        try:
            w.grab_set()
        except tk.TclError:
            pass
        return w
    def entity_from_project(self):
        """Объект = юридическое лицо проекта, адрес = адрес доставки проекта."""
        if not self._cid:
            return
        import json as _json
        r = self.conn.execute("SELECT project_name, doc_params FROM amis_contracts WHERE id=?",
                              (self._cid,)).fetchone()
        proj = (r[0] if r else "") or ""
        ent, addr = K.project_entity(self.conn, proj)
        if not ent and not addr:
            messagebox.showinfo("Проект",
                                "В проекте «%s» не заполнены юридическое лицо и адрес доставки.\n"
                                "Заполните их на главном экране." % proj, parent=self)
            return
        try:
            d = _json.loads((r[1] if r else "") or "{}")
        except Exception:
            d = {}
        if ent:
            d["object"] = ent
        if addr:
            d["address"] = addr
        self.conn.execute("UPDATE amis_contracts SET doc_params=? WHERE id=?",
                          (_json.dumps(d, ensure_ascii=False), self._cid))
        self.conn.commit()
        self.reload()
        messagebox.showinfo("Подставлено",
                            "Объект (заказчик работ): %s\nАдрес выполнения работ: %s"
                            % (ent or "—", addr or "—"), parent=self)
    def _role_pick(self, title, initial, on_ok):
        w = tk.Toplevel(self)
        w.title(title)
        w.geometry("440x190")
        w.transient(self)
        ttk.Label(w, text="Категория:").grid(row=0, column=0, sticky="w", padx=12, pady=(14, 4))
        hf = ttk.Frame(w)
        hf.grid(row=0, column=1, sticky="ew", padx=8, pady=(14, 4))
        cb = ttk.Combobox(hf, values=K.roles_list(self.conn), state="readonly", width=26)
        names = K.roles_list(self.conn)
        cb.set(initial if initial in names else (names[0] if names else ""))
        cb.pack(side=tk.LEFT, fill="x", expand=True)
        ttk.Button(hf, text="+", width=2,
                   command=lambda: self._roles_mgr(cb)).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(w, text="ЗП ₽/сутки:").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        e_rate = ttk.Entry(w, width=16)
        e_rate.grid(row=1, column=1, sticky="w", padx=8, pady=4)

        def upd(ev=None):
            e_rate.delete(0, tk.END)
            e_rate.insert(0, "%g" % K.role_rate(self.conn, cb.get()))
        cb.bind("<<ComboboxSelected>>", upd)
        upd()
        ttk.Label(w, text="«+» — добавить, переименовать, удалить категорию или задать ставку",
                  foreground="#666", wraplength=400, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", padx=12, pady=(6, 0))

        def ok(ev=None):
            name = cb.get().strip()
            if not name:
                return
            K.role_update(self.conn, name, rate=K.num(e_rate.get()))
            w.destroy()
            on_ok(name)
        b = ttk.Frame(w, padding=10)
        b.grid(row=3, column=0, columnspan=2)
        ttk.Button(b, text="OK", command=ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=w.destroy).pack(side=tk.LEFT, padx=4)
        w.grid_columnconfigure(1, weight=1)
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda e: w.destroy())
        w.grab_set()

    def _roles_mgr(self, cb=None):
        w = tk.Toplevel(self)
        w.title("Справочник категорий сотрудников")
        w.geometry("560x420")
        w.transient(self)
        ttk.Label(w, text="Категории используются в персонале и командировках всех листов",
                  foreground="#666").pack(anchor="w", padx=10, pady=(8, 4))
        wrap = ttk.Frame(w); wrap.pack(fill="both", expand=True, padx=10)
        tv = ttk.Treeview(wrap, columns=("name", "rate", "month"), show="headings", height=10)
        for k, t, wd in (("name", "Категория", 200), ("rate", "ЗП ₽/сутки", 130),
                         ("month", "ЗП ₽/мес", 130)):
            tv.heading(k, text=t)
            tv.column(k, width=wd, anchor="w" if k == "name" else "e")
        vs = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")

        def fill(keep=None):
            for i in tv.get_children():
                tv.delete(i)
            K.ensure_roles(self.conn)
            for r in self.conn.execute("SELECT name, day_rate, month_salary FROM amis_roles "
                                       "ORDER BY pos, name"):
                tv.insert("", tk.END, iid=r[0],
                          values=(r[0], K.money(r[1]), K.money(r[2])))
            if keep and tv.exists(keep):
                tv.selection_set(keep); tv.see(keep)

        def cur():
            s = tv.selection()
            return s[0] if s else None

        def add():
            n = simpledialog.askstring("Новая категория", "Название:", parent=w)
            if not n:
                return
            rate = simpledialog.askstring("Ставка", "ЗП ₽/сутки (0 — из месяца):",
                                          initialvalue="0", parent=w)
            month = simpledialog.askstring("Оклад", "ЗП ₽/мес (0 — не задан):",
                                           initialvalue="0", parent=w)
            if K.role_add(self.conn, n, K.num(rate), K.num(month)):
                fill(n.strip())

        def ren():
            old = cur()
            if not old:
                return
            n = simpledialog.askstring("Переименовать", "Название:", initialvalue=old, parent=w)
            if n and K.role_rename(self.conn, old, n):
                fill(n.strip())

        def dele():
            old = cur()
            if old and messagebox.askyesno("Удалить", "Удалить «%s»?" % old, parent=w):
                K.role_delete(self.conn, old)
                fill()

        def edit(ev):
            if tv.identify_region(ev.x, ev.y) != "cell":
                return
            row = tv.identify_row(ev.y)
            col = tv.identify_column(ev.x)
            if not row or col == "#1":
                return
            key = "day_rate" if col == "#2" else "month_salary"
            box_ = tv.bbox(row, col)
            if not box_:
                return
            x, y, ww, hh = box_
            r = self.conn.execute("SELECT day_rate, month_salary FROM amis_roles WHERE name=?",
                                  (row,)).fetchone()
            e = ttk.Entry(tv)
            e.insert(0, "%g" % K.num(r[0] if col == "#2" else r[1]))
            e.select_range(0, tk.END)
            e.place(x=x, y=y, width=ww, height=hh)
            e.focus_set()

            def commit(ev=None):
                v = K.num(e.get())
                try:
                    e.destroy()
                except Exception:
                    pass
                if key == "day_rate":
                    K.role_update(self.conn, row, rate=v)
                else:
                    K.role_update(self.conn, row, month=v)
                fill(row)
            e.bind("<Return>", commit)
            e.bind("<FocusOut>", commit)
            e.bind("<Escape>", lambda ev: e.destroy())
        tv.bind("<Double-1>", edit)

        def choose():
            n = cur()
            if n and cb is not None:
                cb["values"] = K.roles_list(self.conn)
                cb.set(n)
                try:
                    cb.event_generate("<<ComboboxSelected>>")
                except Exception:
                    pass
            w.destroy()
        bar = ttk.Frame(w, padding=10); bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=add).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Переименовать", command=ren).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=dele).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Выбрать", command=choose).pack(side=tk.LEFT, padx=10)
        ttk.Button(bar, text="Закрыть", command=w.destroy).pack(side=tk.RIGHT, padx=3)
        ttk.Label(w, text="Двойной клик по ставке — изменить", foreground="#0a58ca").pack(
            anchor="w", padx=12, pady=(0, 6))
        fill()
        w.grab_set()
    def _norm_fields(self, nm, with_salary=True):
        f = [("finance_with_vat", "Суммы из Финансов с НДС (1=да, 0=нет)"),
             ("city", "Город"), ("per_diem", "Командировочные ₽/сутки"),
             ("hotel", "Гостиница ₽/сутки"), ("taxi", "Такси ₽"), ("flight", "Перелёт ₽"),
             ("work_days_year", "Рабочих дней в году"),
             ("unforeseen_pct", "Непредвиденные расходы, %"),
             ("sales_pct", "Расходы на продажу, % от маржи"),
             ("vat", "НДС, %"), ("norm_day_price", "Цена нормо-дня ₽"),
             ("amis_share", "Доля маржи АМИС, %"), ("delivery", "Доставка ₽"),
             ("orders_coef", "Коэффициент заказов")]
        if with_salary:
            for role in (nm.get("salary_month") or {}):
                f.append(("sal_" + role, "ЗП " + role + " ₽/мес"))
        return f

    def _cost_names_mgr(self, cb):
        w = tk.Toplevel(self)
        w.title("Справочник наименований затрат")
        w.geometry("520x430")
        w.transient(self)
        ttk.Label(w, text="Позиции используются во всех листах затрат",
                  foreground="#666").pack(anchor="w", padx=10, pady=(8, 4))
        wrap = ttk.Frame(w); wrap.pack(fill="both", expand=True, padx=10)
        lb = tk.Listbox(wrap, exportselection=False)
        vs = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=lb.yview)
        lb.configure(yscrollcommand=vs.set)
        lb.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")

        def fill(keep=None):
            lb.delete(0, tk.END)
            for n in K.cost_names(self.conn):
                lb.insert(tk.END, n)
            if keep:
                names = list(lb.get(0, tk.END))
                if keep in names:
                    i = names.index(keep)
                    lb.selection_set(i); lb.see(i)

        def cur():
            s = lb.curselection()
            return lb.get(s[0]) if s else None

        def add():
            n = simpledialog.askstring("Новая позиция", "Наименование:", parent=w)
            if n and K.cost_add(self.conn, n):
                fill(n.strip())

        def ren():
            old = cur()
            if not old:
                return
            n = simpledialog.askstring("Переименовать", "Наименование:", initialvalue=old, parent=w)
            if n and K.cost_rename(self.conn, old, n):
                fill(n.strip())

        def dele():
            old = cur()
            if old and messagebox.askyesno("Удалить", "Удалить «%s» из справочника?" % old, parent=w):
                K.cost_delete(self.conn, old)
                fill()

        def choose(ev=None):
            n = cur()
            if n:
                cb["values"] = K.cost_names(self.conn)
                cb.set(n)
                w.destroy()
        bar = ttk.Frame(w, padding=10); bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=add).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Переименовать", command=ren).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=dele).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Выбрать", command=choose).pack(side=tk.LEFT, padx=10)
        ttk.Button(bar, text="Закрыть", command=lambda: (
            cb.configure(values=K.cost_names(self.conn)), w.destroy())).pack(side=tk.RIGHT, padx=3)
        lb.bind("<Double-1>", choose)
        fill(cb.get())
        w.grab_set()
    def __init__(self, parent, db, project="", app=None):
        super().__init__(parent)
        self.db, self.conn, self.app = db, db.conn, app
        self.project = project or ""
        self.title("Договор АМИС")
        self.geometry("1500x900")
        self.transient(parent)
        K.ensure(self.conn)
        self._cid = None
        self._sid = None
        st = ttk.Style(self)
        st.configure("Ac.Treeview", rowheight=25)

        bar = ttk.Frame(self, padding=(10, 8)); bar.pack(fill="x")
        for t, c in (("Добавить договор", self.add), ("Удалить", self.delete),
                     ("Пересчитать", self.reload), ("Курс ЦБ по 1-му платежу", self.fix_rate),
                     ("Настройки", self.settings), ("Создать договор", self.make_doc),
                     ("Импорт из Excel", self.do_import),
                     ("Экспорт в Excel", self.do_export)):
            ttk.Button(bar, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca"); self.lbl.pack(side=tk.RIGHT)

        top = ttk.LabelFrame(self, text="Договоры · двойной клик — открыть листы", padding=6)
        top.pack(fill="x", padx=10, pady=4)
        cols = ("project", "sell", "cost", "margin", "cnet", "cvat", "rate", "date")
        self.tree = ttk.Treeview(top, columns=cols, show="headings", height=6, style="Ac.Treeview")
        for c, t, w in (("project", "Проект", 200), ("sell", "Продажа б/НДС", 150),
                        ("cost", "Себестоимость", 150), ("margin", "Маржа", 150),
                        ("cnet", "Договор АМИС б/НДС", 160),
                        ("cvat", "Договор АМИС с НДС", 160),
                        ("rate", "Курс €", 80), ("date", "Дата курса", 100)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c == "project" else "e")
        self.tree.pack(fill="x")
        self.tree.tag_configure("neg", background="#fdecea")
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Double-1>", lambda e: self.pick())

        nb = ttk.LabelFrame(self, text="Листы договора", padding=6)
        nb.pack(fill="both", expand=True, padx=10, pady=4)
        sb = ttk.Frame(nb); sb.pack(fill="x")
        ttk.Button(sb, text="Добавить вкладку", command=self.add_sheet).pack(side=tk.LEFT, padx=3)
        ttk.Button(sb, text="Удалить вкладку", command=self.del_sheet).pack(side=tk.LEFT, padx=3)
        ttk.Button(sb, text="Расходы АМИС",
                   command=lambda: self._costs_window("АМИС")).pack(side=tk.LEFT, padx=(10, 3))
        ttk.Button(sb, text="Расходы Вектор",
                   command=lambda: self._costs_window("ВЕКТОР")).pack(side=tk.LEFT, padx=3)
        self.v_enabled = tk.BooleanVar(value=True)
        ttk.Checkbutton(sb, text="Включать в расчёт", variable=self.v_enabled,
                        command=self.toggle).pack(side=tk.LEFT, padx=12)
        self.sheet_lbl = ttk.Label(sb, text="", foreground="#666"); self.sheet_lbl.pack(side=tk.LEFT)
        self.notebook = ttk.Notebook(nb); self.notebook.pack(fill="both", expand=True, pady=(6, 0))
        self.notebook.bind("<<NotebookTabChanged>>", self.tab_changed)

        foot = ttk.Frame(self, padding=(10, 4, 10, 8)); foot.pack(fill="x")
        self.detail = ttk.Label(foot, text="", foreground="#333", justify="left")
        self.detail.pack(side=tk.LEFT)
        ttk.Button(foot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ---------- договоры ----------
    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for ct in K.contracts(self.conn):
            r = K.calc(self.conn, self.db, ct["id"])
            self.tree.insert("", tk.END, iid=str(ct["id"]), values=(
                ct["project_name"], K.money(r["sell"]), K.money(r["cost"]), K.money(r["margin"]),
                K.money(r.get("contract_net")), K.money(r.get("contract_sum")),
                "%.4f" % r["rate"], ct.get("rate_date") or ""),
                tags=("neg",) if r["margin"] < 0 else ())
        self.lbl.config(text="договоров: %d" % len(self.tree.get_children()))
        if self._cid and self.tree.exists(str(self._cid)):
            self.tree.selection_set(str(self._cid))
        self.build_sheets()

    def pick(self, e=None):
        s = self.tree.selection()
        self._cid = int(s[0]) if s else None
        self.build_sheets()

    def _project_names(self):
        """Список существующих проектов."""
        try:
            return [r[0] for r in self.conn.execute("SELECT name FROM projects ORDER BY name")]
        except Exception:
            pass
        try:
            return [p["name"] for p in self.db.get_all_projects("name")]
        except Exception:
            return []

    def _pick_project(self, title="Договор АМИС", allow_existing=True):
        """Выбор проекта из списка; показывает, есть ли уже договор."""
        names = self._project_names()
        if not names:
            messagebox.showwarning("Проекты",
                                   "В базе нет проектов.\nСначала создайте проект на главном экране.",
                                   parent=self)
            return None
        try:
            have = {r[0]: r[1] for r in self.conn.execute(
                "SELECT project_name, id FROM amis_contracts")}
        except Exception:
            have = {}
        free = [n for n in names if n not in have]
        w = tk.Toplevel(self)
        w.title(title)
        w.geometry("480x200")
        w.transient(self)
        ttk.Label(w, text="Проект:").pack(anchor="w", padx=12, pady=(12, 2))
        cb = ttk.Combobox(w, values=names, state="readonly", width=50)
        cb.pack(fill="x", padx=12)
        pref = self.project if self.project in names else ""
        if not allow_existing:
            pref = pref if pref in free else (free[0] if free else "")
        cb.set(pref or names[0])
        info = ttk.Label(w, text="", justify="left")
        info.pack(anchor="w", padx=12, pady=(8, 0))

        def upd(e=None):
            n = cb.get()
            if n in have:
                info.config(foreground="#b8860b",
                            text="Договор уже есть — будет открыт" if allow_existing
                                 else "Договор уже есть — выберите другой проект")
            else:
                info.config(foreground="#198754", text="Будет создан новый договор")
        cb.bind("<<ComboboxSelected>>", upd)
        upd()
        ttk.Label(w, foreground="#666",
                  text="проектов: %d · с договором: %d" % (len(names), len(have))
                  ).pack(anchor="w", padx=12, pady=(4, 0))
        res = {"v": None}

        def ok(ev=None):
            v = cb.get().strip()
            if not v:
                return
            if not allow_existing and v in have:
                messagebox.showinfo("Договор", "Для проекта «%s» договор уже есть." % v, parent=w)
                return
            res["v"] = v
            w.destroy()
        b = ttk.Frame(w, padding=10)
        b.pack(fill="x")
        ttk.Button(b, text="OK", command=ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=w.destroy).pack(side=tk.LEFT, padx=4)
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda e: w.destroy())
        cb.focus_set()
        w.grab_set()
        self.wait_window(w)
        return res["v"]

    def add(self):
        p = self._pick_project("Новый договор АМИС", allow_existing=False)
        if not p:
            return
        row = self.conn.execute("SELECT id FROM amis_contracts WHERE project_name=?",
                                (p,)).fetchone()
        self._cid = row[0] if row else K.new_contract(self.conn, p)
        self.reload()

    def delete(self):
        if not self._cid:
            return
        if messagebox.askyesno("Удалить", "Удалить договор и все его листы?", parent=self):
            self.conn.execute("DELETE FROM amis_contract_sheets WHERE contract_id=?", (self._cid,))
            self.conn.execute("DELETE FROM amis_contracts WHERE id=?", (self._cid,))
            self.conn.commit()
            self._cid = None
            self.reload()

    def fix_rate(self):
        if not self._cid:
            messagebox.showwarning("Внимание", "Выберите договор", parent=self); return
        ct = dict(self.conn.execute("SELECT * FROM amis_contracts WHERE id=?", (self._cid,)).fetchone())
        try:
            d, r = K.fix_rate(self.conn, self.db, self._cid, ct["project_name"])
        except Exception as e:
            messagebox.showerror("Курс ЦБ", str(e), parent=self); return
        messagebox.showinfo("Курс зафиксирован",
                            "Первый платёж: %s\nКурс EUR: %.4f" % (d, r), parent=self)
        self.reload()

    # ---------- листы ----------
    def build_sheets(self):
        _keep_sheet = getattr(self, "_sid", None)
        for t in self.notebook.tabs():
            self.notebook.forget(t)
        self._frames = []
        if not self._cid:
            self.detail.config(text="Выберите договор")
            return
        self._sheets = K.sheets(self.conn, self._cid)
        nm = K.norms(self.conn, self._cid)
        res = K.calc(self.conn, self.db, self._cid)
        for sh in self._sheets:
            f = ttk.Frame(self.notebook, padding=8)
            title = sh["name"] + ("" if sh["kind"] != "cost" else (" ✓" if sh["enabled"] else " ✗"))
            self.notebook.add(f, text="  " + title + "  ")
            self._frames.append((f, sh))
            if sh["kind"] == "input":
                self._input_tab(f, sh)
            elif sh["kind"] == "calc":
                self._calc_tab(f, res)
            elif sh["kind"] == "norms":
                self._norms_tab(f, nm)
            elif sh["kind"] == "doc":
                self._doc_tab(f, sh, res)
            else:
                self._cost_tab(f, sh, nm)
        self.detail.config(text=(
            "Продажа %s (%s) · Себестоимость %s · Доставка %s · Расходы на продажу %g%% = %s\n"
            "Маржа %s (с НДС %s) · АМИС %s · Вектор %s · итераций %d · точная маржа %s") % (
            K.money(res["sell"]), res.get("sell_source_label", "—"),
            K.money(res["cost"]), K.money(res["delivery"]),
            res["sales_pct"] * 100, K.money(res["sales_cost"]), K.money(res["margin"]),
            K.money(res["margin_vat"]), K.money(res["amis_margin"]), K.money(res["vector_margin"]),
            res["it"]["iters"], K.money(res["it"]["exact_margin"])))
        if _keep_sheet is not None:
            for _i, (_f, _sh) in enumerate(getattr(self, "_frames", [])):
                if _sh["id"] == _keep_sheet:
                    try:
                        self.notebook.select(_i)
                    except Exception:
                        pass
                    break
        self.tab_changed()

    def tab_changed(self, e=None):
        try:
            i = self.notebook.index(self.notebook.select())
        except Exception:
            return
        if i >= len(self._frames):
            return
        sh = self._frames[i][1]
        self._sid = sh["id"]
        self.v_enabled.set(bool(sh["enabled"]))
        self.sheet_lbl.config(text="Лист: %s · тип %s" % (sh["name"], sh["kind"]))

    def toggle(self):
        if not self._sid:
            return
        K.save_sheet(self.conn, self._sid, enabled=self.v_enabled.get())
        self.reload()

    def add_sheet(self):
        if not self._cid:
            return
        n = simpledialog.askstring("Новая вкладка", "Название листа затрат:", parent=self)
        if n:
            K.add_sheet(self.conn, self._cid, n.strip(), "cost", {"rows": [], "staff": [], "trip": {}})
            self.reload()

    def del_sheet(self):
        if not self._sid:
            return
        if messagebox.askyesno("Удалить", "Удалить вкладку?", parent=self):
            K.del_sheet(self.conn, self._sid)
            self._sid = None
            self.reload()

    def _grid(self, f, cols, rows, total=None):
        tv = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=14)
        for k, t, w in cols:
            tv.heading(k, text=t)
            tv.column(k, width=w, anchor="w" if k in ("name", "role", "item", "own", "owner") else "e")
        for r in rows:
            tv.insert("", tk.END, values=r)
        if total:
            tv.insert("", tk.END, values=total, tags=("sum",))
            tv.tag_configure("sum", background="#e8f0fe", font=("Arial", 9, "bold"))
        vs = ttk.Scrollbar(f, orient=tk.VERTICAL, command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        return tv

    def _input_tab(self, f, sh):
        d = K.sheet_data(sh)
        res = K.calc(self.conn, self.db, self._cid)
        nm = res["norms"]
        src = ttk.Frame(f)
        src.pack(side=tk.TOP, fill="x", pady=(0, 6))
        ttk.Label(src, text="Сумма продажи из:").pack(side=tk.LEFT, padx=(0, 6))
        cb = ttk.Combobox(src, values=[t for _k, t in K.SELL_SOURCES], state="readonly", width=28)
        cb.set(K.SELL_LABEL.get(nm.get("sell_source") or "contract", "Договор (Финансы)"))
        cb.pack(side=tk.LEFT)

        def _pick_src(ev=None):
            key = next((k for k, t in K.SELL_SOURCES if t == cb.get()), "contract")
            d2 = dict(nm)
            d2["sell_source"] = key
            K.save_norms(self.conn, self._cid, d2)
            self.reload()
        cb.bind("<<ComboboxSelected>>", _pick_src)
        ttk.Label(src, foreground="#0a58ca",
                  text="  фактически: %s → %s" % (res.get("sell_source_label", "—"),
                                                  K.money(res["sell"]))).pack(side=tk.LEFT, padx=10)
        rate = K.num((self.conn.execute("SELECT rate FROM amis_contracts WHERE id=?",
                                            (self._cid,)).fetchone())[0]) or 87.6
        rows = []
        tot = 0.0
        for r in d.get("rows") or []:
            q = K.num(r.get("qty"), 1)
            _pr = K.num(r.get("price_rub"))
            _pe = K.num(r.get("price_eur"))
            v = q * (_pr if _pr > 0 else _pe * rate)
            tot += v
            rows.append((r.get("owner") or "", r.get("name") or "", q,
                         K.money(r.get("price_rub")), K.money_eur(r.get("price_eur")), K.money(v)))
        tv = self._grid(f, [("owner", "Чье", 110), ("name", "Необходимое оборудование", 420),
                            ("qty", "Кол-во", 80), ("pr", "Цена ₽ б/НДС", 140),
                            ("pe", "Цена € б/НДС", 140), ("sum", "Итого ₽", 160)],
                        rows, ("", "ИТОГО без НДС", "", "", "", K.money(tot)))
        bar = ttk.Frame(f); bar.pack(side=tk.BOTTOM, fill="x")
        ttk.Button(bar, text="Добавить строку", command=lambda: self._edit_input(sh, None)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Изменить", command=lambda: self._edit_input(sh, tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=lambda: self._del_row(sh, tv, "rows")).pack(side=tk.LEFT, padx=3)

    def _cost_tab(self, f, sh, nm):
        d = K.sheet_data(sh)
        t = K.sheet_total(d, nm)
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side=tk.LEFT, fill="both", expand=True)
        right_wrap = ttk.Frame(body, width=470)
        right_wrap.pack(side=tk.RIGHT, fill="y", padx=(8, 0))
        right_wrap.pack_propagate(False)
        _cv = tk.Canvas(right_wrap, highlightthickness=0, width=452)
        _sb = ttk.Scrollbar(right_wrap, orient=tk.VERTICAL, command=_cv.yview)
        _cv.configure(yscrollcommand=_sb.set)
        _sb.pack(side=tk.RIGHT, fill="y")
        _cv.pack(side=tk.LEFT, fill="both", expand=True)
        right = ttk.Frame(_cv)
        _win = _cv.create_window((0, 0), window=right, anchor="nw")
        right.bind("<Configure>", lambda e: _cv.configure(scrollregion=_cv.bbox("all")))
        _cv.bind("<Configure>", lambda e: _cv.itemconfigure(_win, width=e.width))

        def _wheel(ev):
            _cv.yview_scroll(int(-1 * (ev.delta / 120)), "units")
        _cv.bind("<Enter>", lambda e: _cv.bind_all("<MouseWheel>", _wheel))
        _cv.bind("<Leave>", lambda e: _cv.unbind_all("<MouseWheel>"))
        rows = [(n, q, K.money(p), K.money(v)) for n, q, p, v in t["rows"]]
        if t["staff"]:
            rows.append(("Расходы на персонал", 1, K.money(t["staff"]), K.money(t["staff"])))
        if t["trip"]:
            rows.append(("Командировки", 1, K.money(t["trip"]), K.money(t["trip"])))
        rows.append(("Непредвиденные %g%%" % t["pct"], 1, K.money(t["unforeseen"]), K.money(t["unforeseen"])))
        tv = self._grid(left, [("name", "Наименование", 330), ("qty", "Кол-во", 70),
                               ("price", "Цена б/НДС", 130), ("sum", "Сумма", 140)],
                        rows, ("ИТОГО", "", "", K.money(t["total"])))
        bar = ttk.Frame(left); bar.pack(side=tk.BOTTOM, fill="x")
        ttk.Button(bar, text="Добавить строку", command=lambda: self._edit_cost(sh, None)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Изменить", command=lambda: self._edit_cost(sh, tv)).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=lambda: self._del_row(sh, tv, "rows")).pack(side=tk.LEFT, padx=3)
        self._staff_panel(right, sh, nm)
        self._trip_panel(right, sh, nm, t)

    def _staff_panel(self, parent, sh, nm):
        box = ttk.LabelFrame(parent, text="Персонал", padding=6)
        box.pack(fill="x", pady=(0, 6))
        d = K.sheet_data(sh)
        staff = d.get("staff") or []
        if not staff:
            staff = [{"role": "Слесарь", "count": 0, "days": 0,
                      "rate": K.day_rate("Слесарь", nm)}]
        roles = [s.get("role") or "Слесарь" for s in staff]
        LAB = {"cnt": "Кол-во работников", "days": "Кол-во дней",
               "sal": "ЗП", "rate": "ЗП ₽/сутки с отчислениями"}
        cols = [("lab", "Показатель", 165)] + [("r%d" % i, r, 86) for i, r in enumerate(roles)]
        tv = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", height=4)
        for k, lab, w in cols:
            tv.heading(k, text=lab)
            tv.column(k, width=w, anchor="w" if k == "lab" else "e",
                      stretch=(k == "lab"), minwidth=60 if k == "lab" else 50)
        cnt = [K.num(s.get("count")) for s in staff]
        days = [K.num(s.get("days")) for s in staff]
        rate = [K.num(s.get("rate")) or K.day_rate(r, nm) for r, s in zip(roles, staff)]
        sal = [c * dd * rr for c, dd, rr in zip(cnt, days, rate)]
        fmt = lambda v: ("%g" % v)
        tv.insert("", tk.END, iid="cnt", values=[LAB["cnt"]] + [fmt(v) for v in cnt])
        tv.insert("", tk.END, iid="days", values=[LAB["days"]] + [fmt(v) for v in days])
        tv.insert("", tk.END, iid="sal", values=[LAB["sal"]] + [K.money(v) for v in sal])
        tv.insert("", tk.END, iid="rate", values=[LAB["rate"]] + [K.money(v) for v in rate])
        tv.tag_configure("calc", background="#f4f6f8")
        tv.item("sal", tags=("calc",))
        tv.pack(fill="x")
        ttk.Label(box, text="Двойной клик по значению — изменить. Строка «ЗП» считается автоматически.",
                  foreground="#666", wraplength=430, justify="left").pack(anchor="w", pady=(2, 0))
        tot = ttk.Label(box, text="Итого: %s" % K.money(sum(sal)),
                        font=("Arial", 10, "bold"), foreground="#b8860b")
        tot.pack(anchor="w", pady=(2, 4))
        b = ttk.Frame(box); b.pack(fill="x")

        def save_staff():
            out = []
            for i, r in enumerate(roles):
                out.append({"role": r, "count": cnt[i], "days": days[i], "rate": rate[i]})
            dd = K.sheet_data(sh)
            dd["staff"] = out
            K.save_sheet(self.conn, sh["id"], dd)
            self.reload()

        def add_role():
            def picked(name):
                staff.append({"role": name, "count": 0, "days": 0,
                              "rate": K.role_rate(self.conn, name)})
                dd = K.sheet_data(sh); dd["staff"] = staff
                K.save_sheet(self.conn, sh["id"], dd)
                self.reload()
            self._role_pick("Категория сотрудника", "Слесарь", picked)

        def del_role():
            if len(staff) <= 1:
                return
            staff.pop()
            dd = K.sheet_data(sh); dd["staff"] = staff
            K.save_sheet(self.conn, sh["id"], dd)
            self.reload()
        ttk.Button(b, text="+ роль", width=8, command=add_role).pack(side=tk.LEFT, padx=2)
        ttk.Button(b, text="− роль", width=8, command=del_role).pack(side=tk.LEFT, padx=2)
        state = {"ed": None}

        def kill():
            if state["ed"] is not None:
                try:
                    state["ed"].destroy()
                except Exception:
                    pass
                state["ed"] = None

        def edit(ev):
            if tv.identify_region(ev.x, ev.y) != "cell":
                return
            row = tv.identify_row(ev.y)
            col = tv.identify_column(ev.x)
            if row not in ("cnt", "days", "rate") or not col:
                return
            if col == "#1":
                return
            i = int(col[1:]) - 2
            if i < 0 or i >= len(roles):
                return
            box_ = tv.bbox(row, col)
            if not box_:
                return
            x, y, w, h = box_
            kill()
            arr = {"cnt": cnt, "days": days, "rate": rate}[row]
            e = ttk.Entry(tv)
            e.insert(0, "%g" % arr[i])
            e.select_range(0, tk.END)
            e.place(x=x, y=y, width=w, height=h)
            e.focus_set()

            def commit(ev=None):
                arr[i] = K.num(e.get())
                kill()
                save_staff()
            e.bind("<Return>", commit)
            e.bind("<FocusOut>", commit)
            e.bind("<Escape>", lambda ev: kill())
            state["ed"] = e
        tv.bind("<Double-1>", edit)

    def _trip_panel(self, parent, sh, nm, t):
        box = ttk.LabelFrame(parent, text="Командировка", padding=6)
        box.pack(fill="x")
        d = K.sheet_data(sh)
        tr = d.get("trip") or {}
        rates = K.trip_rates(d, nm)
        groups = K.trip_groups(d, nm)
        if not groups:
            groups = [{"role": "Слесарь", "days": 0, "people": 0,
                       "rate": K.role_rate(self.conn, "Слесарь")}]

        shared = [("per_diem", "Командировочные ₽/сутки", rates["per_diem"]),
                  ("hotel", "Гостиница ₽/сутки", rates["hotel"]),
                  ("flight", "Перелёт/переезд ₽/чел", rates["flight"]),
                  ("taxi", "Такси ₽/чел", rates["taxi"])]
        ents = {}
        r = 0
        for k, lab, v in shared:
            ttk.Label(box, text=lab + ":").grid(row=r, column=0, sticky="w", pady=1)
            e = ttk.Entry(box, width=12)
            e.insert(0, "%g" % v)
            e.grid(row=r, column=1, sticky="e", pady=1)
            ents[k] = e
            r += 1

        ttk.Label(box, text="Двойной клик: «Тип сотрудника» или заголовок — сменить категорию, "
                            "числа — изменить", foreground="#666", wraplength=430,
                  justify="left").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 2))
        r += 1
        LAB = {"role": "Тип сотрудника", "people": "Кол-во человек",
               "days": "Кол-во дней", "sal": "ЗП", "rate": "ЗП ₽/сутки"}
        cols = [("lab", "Показатель", 140)] + [("g%d" % i, g["role"], 84)
                                              for i, g in enumerate(groups)]
        tv = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", height=5)
        for k, lab, w in cols:
            tv.heading(k, text=lab)
            tv.column(k, width=w, anchor="w" if k == "lab" else "e", stretch=(k == "lab"))
        tv.grid(row=r, column=0, columnspan=2, sticky="ew")
        r += 1

        people = [K.num(g["people"]) for g in groups]
        days = [K.num(g["days"]) for g in groups]
        rate = [K.num(g["rate"]) for g in groups]

        def cur_rates():
            out = {}
            for k, _l, _v in shared:
                out[k] = K.num(ents[k].get())
            return out

        def calc():
            rr = cur_rates()
            travel = sal = 0.0
            sals = []
            for i in range(len(groups)):
                dd, pp, rt = days[i], people[i], rate[i]
                if dd > 0 and pp > 0:
                    travel += dd * pp * (rr["per_diem"] + rr["hotel"]) + pp * (rr["taxi"] + rr["flight"])
                    s = dd * pp * rt
                else:
                    s = 0.0
                sal += s
                sals.append(s)
            return travel, sal, sals

        def fill_rows():
            for i in tv.get_children():
                tv.delete(i)
            _t, _s, sals = calc()
            fmt = lambda v: ("%g" % v)
            tv.insert("", tk.END, iid="role",
                      values=[LAB["role"]] + [g["role"] for g in groups])
            tv.tag_configure("role", background="#eef4fb")
            tv.item("role", tags=("role",))
            tv.insert("", tk.END, iid="people", values=[LAB["people"]] + [fmt(v) for v in people])
            tv.insert("", tk.END, iid="days", values=[LAB["days"]] + [fmt(v) for v in days])
            tv.insert("", tk.END, iid="sal", values=[LAB["sal"]] + [K.money(v) for v in sals])
            tv.insert("", tk.END, iid="rate", values=[LAB["rate"]] + [K.money(v) for v in rate])
            tv.tag_configure("calc", background="#f4f6f8")
            tv.item("sal", tags=("calc",))

        ttk.Label(box, text="Расходы на командировку:").grid(row=r, column=0, sticky="w", pady=(6, 1))
        l_tr = ttk.Label(box, foreground="#0a58ca"); l_tr.grid(row=r, column=1, sticky="e"); r += 1
        ttk.Label(box, text="ЗП:").grid(row=r, column=0, sticky="w", pady=1)
        l_sal = ttk.Label(box, foreground="#0a58ca"); l_sal.grid(row=r, column=1, sticky="e"); r += 1
        ttk.Label(box, text="Итого:").grid(row=r, column=0, sticky="w", pady=1)
        l_tot = ttk.Label(box, font=("Arial", 10, "bold"), foreground="#b8860b")
        l_tot.grid(row=r, column=1, sticky="e"); r += 1

        def preview(ev=None):
            tvl, sl, _ = calc()
            l_tr.config(text=K.money(tvl))
            l_sal.config(text=K.money(sl))
            l_tot.config(text=K.money(tvl + sl))
            fill_rows()

        def save(rebuild=True):
            dd = K.sheet_data(sh)
            tt = dict(dd.get("trip") or {})
            tt.update(cur_rates())
            tt["role"] = groups[0]["role"] if groups else "Слесарь"
            tt["days"] = days[0] if days else 0
            tt["people"] = people[0] if people else 0
            tt["rate"] = rate[0] if rate else 0
            dd["trip"] = tt
            dd["trip_groups"] = [{"role": groups[i]["role"], "days": days[i],
                                  "people": people[i], "rate": rate[i]}
                                 for i in range(len(groups))]
            K.save_sheet(self.conn, sh["id"], dd)
            if rebuild:
                self.reload()
            else:
                preview()

        for k, _l, _v in shared:
            ents[k].bind("<KeyRelease>", preview)
            ents[k].bind("<Return>", lambda e: save(True))
            ents[k].bind("<FocusOut>", lambda e: save(True))

        b = ttk.Frame(box)
        b.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        r += 1

        def add_role():
            def picked(name):
                groups.append({"role": name, "days": 0, "people": 0,
                               "rate": K.role_rate(self.conn, name)})
                people.append(0); days.append(0)
                rate.append(K.role_rate(self.conn, name))
                save(True)
            self._role_pick("Роль в командировке", "Слесарь", picked)

        def del_role():
            if len(groups) <= 1:
                return
            groups.pop(); people.pop(); days.pop(); rate.pop()
            save(True)
        ttk.Button(b, text="+ роль", width=8, command=add_role).pack(side=tk.LEFT, padx=2)
        ttk.Button(b, text="− роль", width=8, command=del_role).pack(side=tk.LEFT, padx=2)
        ttk.Button(b, text="Пересчитать", command=lambda: save(True)).pack(side=tk.LEFT, padx=6)

        state = {"ed": None}

        def kill():
            if state["ed"] is not None:
                try:
                    state["ed"].destroy()
                except Exception:
                    pass
                state["ed"] = None

        def change_role(i, x, y, w, h):
            kill()
            cb = ttk.Combobox(tv, values=K.roles_list(self.conn), state="readonly")
            cb.set(groups[i]["role"])
            cb.place(x=x, y=y, width=max(w, 130), height=max(h, 22))
            cb.focus_set()

            def picked(ev=None):
                name = cb.get().strip()
                kill()
                if not name:
                    return
                groups[i]["role"] = name
                rate[i] = K.role_rate(self.conn, name)
                try:
                    tv.heading("g%d" % i, text=name)
                except Exception:
                    pass
                save(True)
            cb.bind("<<ComboboxSelected>>", picked)
            cb.bind("<Return>", picked)
            cb.bind("<Escape>", lambda ev: kill())
            state["ed"] = cb

        def edit(ev):
            reg = tv.identify_region(ev.x, ev.y)
            col = tv.identify_column(ev.x)
            if not col or col == "#1":
                return
            try:
                i = int(col[1:]) - 2
            except (ValueError, TypeError):
                return
            if i < 0 or i >= len(groups):
                return
            if reg == "heading":
                change_role(i, max(0, ev.x - 65), 0, 130, 24)
                return
            if reg != "cell":
                return
            row = tv.identify_row(ev.y)
            if row == "role":
                bx = tv.bbox(row, col)
                if bx:
                    change_role(i, bx[0], bx[1], bx[2], bx[3])
                return
            if row not in ("people", "days", "rate"):
                return
            bx = tv.bbox(row, col)
            if not bx:
                return
            x, y, w, h = bx
            kill()
            arr = {"people": people, "days": days, "rate": rate}[row]
            e = ttk.Entry(tv)
            e.insert(0, "%g" % arr[i])
            e.select_range(0, tk.END)
            e.place(x=x, y=y, width=w, height=h)
            e.focus_set()

            def commit(ev=None):
                arr[i] = K.num(e.get())
                kill()
                save(True)
            e.bind("<Return>", commit)
            e.bind("<FocusOut>", commit)
            e.bind("<Escape>", lambda ev: kill())
            state["ed"] = e
        tv.bind("<Double-1>", edit)
        box.grid_columnconfigure(0, weight=1)
        preview()

    def _calc_tab(self, f, res):
        k = 1 + res["vat"]
        info = ttk.Frame(f)
        info.pack(side=tk.TOP, fill="x", pady=(0, 6))
        ttk.Label(info, foreground="#0a58ca", justify="left",
                  text="Продажа б/НДС %s · с НДС %s   ·   Себест. Вектор %s · АМИС %s   ·   "
                       "Договор АМИС = расходы АМИС + %g%% маржи = %s (с НДС %s)"
                       % (K.money(res.get("sell")), K.money(res.get("sell", 0) * k),
                          K.money(res.get("vector_cost")), K.money(res.get("amis_cost")),
                          res["norms"].get("amis_share", 50),
                          K.money(res.get("contract_net")), K.money(res.get("contract_sum")))
                  ).pack(side=tk.LEFT)
        rows = []
        for i, a in enumerate(res.get("alloc") or [], 1):
            rows.append((i, a["name"], ("%g" % a["qty"]), a["owner"],
                         K.money(a["cost"]), K.money(a["cost"] * k),
                         K.money(a["sale"]), K.money(a["sale"] * k),
                         K.money(a["margin"]), K.money(a["margin"] * k)))
        R, D = res["sales_cost"], res["delivery"]
        rows.append(("", "Расходы на продажу %g%% от маржи" % (res["sales_pct"] * 100), 1, "Вектор",
                     K.money(R), K.money(R * k), "", "", K.money(-R), K.money(-R * k)))
        rows.append(("", "Доставка", 1, "Вектор",
                     K.money(D), K.money(D * k), "", "", K.money(-D), K.money(-D * k)))
        C, S = res["cost"], res["sell"]
        self._grid(f, [("n", "№", 40), ("name", "Наименование", 300), ("qty", "Кол-во", 62),
                       ("own", "Чья с/с", 78),
                       ("cb", "Себестоимость б/НДС", 132), ("cs", "Себестоимость с НДС", 132),
                       ("sb", "Продажа б/НДС", 132), ("ss", "Продажа с НДС", 132),
                       ("mb", "Маржа б/НДС", 132), ("ms", "Маржа с НДС", 132)],
                   rows,
                   ("", "ИТОГО", "", "", K.money(C), K.money(C * k),
                    K.money(S), K.money(S * k), K.money(res["margin"]), K.money(res["margin_vat"])))

    def _norms_tab(self, f, nm):
        keys = [("sell_source", "Источник суммы продажи",
                 K.SELL_LABEL.get(nm.get("sell_source") or "contract", "—"))]
        for k, lab in self._norm_fields(nm):
            if k.startswith("sal_"):
                role = k[4:]
                v = K.num((nm.get("salary_month") or {}).get(role))
                keys.append((k, lab, "%g   (₽/сутки %s)" % (v, K.money(K.day_rate(role, nm)))))
            elif k == "city":
                keys.append((k, lab, str(nm.get(k) or "")))
            else:
                keys.append((k, lab, "%g" % K.num(nm.get(k))))
        tv = self._grid(f, [("name", "Параметр", 340), ("val", "Значение", 420)],
                        [(lab, val) for _k, lab, val in keys])
        ttk.Label(f, text="Двойной клик по значению — изменить", foreground="#0a58ca"
                  ).pack(side=tk.TOP, anchor="w", pady=(4, 0))
        bar = ttk.Frame(f); bar.pack(side=tk.BOTTOM, fill="x")
        ttk.Button(bar, text="Настройки", command=self.settings).pack(side=tk.LEFT, padx=3)
        state = {"ed": None}

        def kill():
            if state["ed"] is not None:
                try:
                    state["ed"].destroy()
                except Exception:
                    pass
                state["ed"] = None

        def save(key, value):
            kill()
            d = dict(nm)
            if key == "sell_source":
                d["sell_source"] = next((k for k, t in K.SELL_SOURCES if t == value), "contract")
            elif key.startswith("sal_"):
                sm = dict(d.get("salary_month") or {})
                sm[key[4:]] = K.num(value)
                d["salary_month"] = sm
            elif key == "city":
                d[key] = value
            else:
                d[key] = K.num(value)
            K.save_norms(self.conn, self._cid, d)
            self.reload()

        def edit(ev):
            if tv.identify_region(ev.x, ev.y) != "cell":
                return
            row = tv.identify_row(ev.y)
            col = tv.identify_column(ev.x)
            if not row or col != "#2":
                return
            i = tv.index(row)
            if i >= len(keys):
                return
            key, lab, val = keys[i]
            box = tv.bbox(row, col)
            if not box:
                return
            x, y, w, h = box
            kill()
            if key == "sell_source":
                wd = ttk.Combobox(tv, values=[t for _k, t in K.SELL_SOURCES], state="readonly")
                wd.set(val)
                wd.place(x=x, y=y, width=w, height=h)
                wd.focus_set()
                wd.bind("<<ComboboxSelected>>", lambda e: save(key, wd.get()))
                wd.bind("<Escape>", lambda e: kill())
            else:
                wd = ttk.Entry(tv)
                wd.insert(0, val.split(" ")[0] if key.startswith("sal_") else val)
                wd.select_range(0, tk.END)
                wd.place(x=x, y=y, width=w, height=h)
                wd.focus_set()
                wd.bind("<Return>", lambda e: save(key, wd.get().strip()))
                wd.bind("<FocusOut>", lambda e: save(key, wd.get().strip()))
                wd.bind("<Escape>", lambda e: kill())
            state["ed"] = wd
        tv.bind("<Double-1>", edit)

    # ---------- редактирование строк ----------
    def _row_form(self, title, fields, values, on_ok, combos=None, links=None, hint="", plus=None,
                  dates=None):
        combos = combos or {}
        links = links or []
        plus = plus or {}
        dates = dates or []
        w = tk.Toplevel(self)
        w.title(title)
        w.geometry("580x%d" % (80 + 34 * len(fields) + (26 if hint else 0)))
        w.transient(self)
        ents = {}
        for i, (k, lab) in enumerate(fields):
            ttk.Label(w, text=lab + ":").grid(row=i, column=0, sticky="w", padx=10, pady=4)
            if k in combos:
                host = ttk.Frame(w)
                host.grid(row=i, column=1, sticky="ew", padx=8)
                vals = list(combos[k])
                e = ttk.Combobox(host, values=vals, width=40)
                cur = str(values.get(k, "") or "")
                e.set(cur if cur else (vals[0] if vals else ""))
                e.pack(side=tk.LEFT, fill="x", expand=True)
                if k in plus:
                    ttk.Button(host, text="+", width=2,
                               command=lambda kk=k, cb=e: plus[kk](cb)).pack(side=tk.RIGHT, padx=(4, 0))
            elif k in dates:
                try:
                    from dialogs.date_entry import DateEntry
                    e = DateEntry(w, width=14)
                except Exception:
                    e = ttk.Entry(w, width=16)
                e.delete(0, tk.END)
                e.insert(0, str(values.get(k, "") or ""))
                e.grid(row=i, column=1, sticky="w", padx=8)
            else:
                e = ttk.Entry(w, width=44)
                e.insert(0, str(values.get(k, "")))
                e.grid(row=i, column=1, sticky="ew", padx=8)
            ents[k] = e
        w.grid_columnconfigure(1, weight=1)
        busy = {"on": False}

        def _fmt(v):
            t = ("%.2f" % v)
            return t.rstrip("0").rstrip(".") if "." in t else t

        for src, dst, factor in links:
            def recalc(ev=None, s=src, d=dst, f=factor):
                if busy["on"]:
                    return
                busy["on"] = True
                try:
                    v = K.num(ents[s].get())
                    ents[d].delete(0, tk.END)
                    if v:
                        ents[d].insert(0, _fmt(v * f))
                finally:
                    busy["on"] = False
            ents[src].bind("<KeyRelease>", recalc, add="+")
            ents[src].bind("<FocusOut>", recalc, add="+")

        def ok(ev=None):
            on_ok({k: e.get().strip() for k, e in ents.items()})
            w.destroy()
            self.reload()
        row = len(fields)
        if hint:
            ttk.Label(w, text=hint, foreground="#0a58ca", wraplength=540,
                      justify="left").grid(row=row, column=0, columnspan=2,
                                           sticky="w", padx=10, pady=(6, 0))
            row += 1
        ttk.Button(w, text="Сохранить", command=ok).grid(row=row, column=0, columnspan=2, pady=10)
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda e: w.destroy())
        w.grab_set()

    def _edit_input(self, sh, tv):
        d = K.sheet_data(sh)
        rows = d.get("rows") or []
        idx = None
        if tv is not None:
            s = tv.selection()
            if not s:
                return
            idx = tv.index(s[0])
            if idx >= len(rows):
                return
        vals = rows[idx] if idx is not None else {}
        def ok(v):
            r = {"owner": v["owner"], "name": v["name"], "qty": K.num(v["qty"], 1),
                 "price_rub": K.num(v["price_rub"]), "price_eur": K.num(v["price_eur"])}
            if idx is None:
                rows.append(r)
            else:
                rows[idx] = r
            d["rows"] = rows
            K.save_sheet(self.conn, sh["id"], d)
        r = self.conn.execute("SELECT rate FROM amis_contracts WHERE id=?",
                              (self._cid,)).fetchone()
        rate = K.num(r[0] if r else 0) or 87.6
        self._row_form("Позиция продажи", [("owner", "Чье"), ("name", "Наименование"),
                                          ("qty", "Кол-во"), ("price_rub", "Цена ₽ б/НДС"),
                                          ("price_eur", "Цена € б/НДС")], vals, ok,
                       combos={"owner": ["Вектор", "АМИС"]},
                       links=[("price_eur", "price_rub", rate)],
                       hint="Курс из договора: 1 € = %.4f ₽. Ввод цены в € пересчитывает цену в ₽. "
                            "В сумму идёт рублёвая цена (евро — только если рублей нет)." % rate)

    def _edit_cost(self, sh, tv):
        d = K.sheet_data(sh)
        rows = d.get("rows") or []
        idx = None
        if tv is not None:
            s = tv.selection()
            if not s:
                return
            idx = tv.index(s[0])
            if idx >= len(rows):
                messagebox.showinfo("Строка", "Служебную строку правьте через «Персонал»/«Командировка»", parent=self)
                return
        vals = rows[idx] if idx is not None else {}
        def ok(v):
            r = {"name": v["name"], "qty": K.num(v["qty"], 1), "price": K.num(v["price"])}
            if idx is None:
                rows.append(r)
            else:
                rows[idx] = r
            d["rows"] = rows
            K.save_sheet(self.conn, sh["id"], d)
        self._row_form("Строка затрат", [("name", "Наименование"), ("qty", "Кол-во"),
                                        ("price", "Цена ₽ б/НДС")], vals, ok,
                       combos={"name": K.cost_names(self.conn)},
                       plus={"name": self._cost_names_mgr},
                       hint="Наименование выбирается из справочника. Кнопка «+» — добавить, "
                            "переименовать или удалить позицию (для всех листов затрат).")

    def _del_row(self, sh, tv, key):
        s = tv.selection()
        if not s:
            return
        d = K.sheet_data(sh)
        rows = d.get(key) or []
        i = tv.index(s[0])
        if i < len(rows):
            rows.pop(i)
            d[key] = rows
            K.save_sheet(self.conn, sh["id"], d)
            self.reload()

    def _staff(self, sh, nm):
        d = K.sheet_data(sh)
        cur = "; ".join("%s:%g:%g" % (s.get("role"), K.num(s.get("count")), K.num(s.get("days")))
                        for s in d.get("staff") or [])
        v = simpledialog.askstring("Персонал", "Роль:кол-во:дней через ;\nРоли: " + ", ".join(K.ROLES),
                                   initialvalue=cur or "Слесарь:1:10", parent=self)
        if v is None:
            return
        staff = []
        for part in v.split(";"):
            p = [x.strip() for x in part.split(":")]
            if len(p) == 3 and p[0]:
                staff.append({"role": p[0], "count": K.num(p[1]), "days": K.num(p[2])})
        d["staff"] = staff
        K.save_sheet(self.conn, sh["id"], d)
        self.reload()

    def _trip(self, sh, nm):
        d = K.sheet_data(sh)
        t = d.get("trip") or {}
        init = "%g;%g;%g;%g;%g;%g" % (K.num(t.get("days")), K.num(t.get("people")),
                                      K.num(t.get("per_diem"), K.num(nm.get("per_diem"))),
                                      K.num(t.get("hotel"), K.num(nm.get("hotel"))),
                                      K.num(t.get("flight")), 
                                      K.num(t.get("taxi"), K.num(nm.get("taxi"))))
        v = simpledialog.askstring("Командировка",
                                   "дней;человек;суточные;гостиница;перелёт;такси",
                                   initialvalue=init, parent=self)
        if v is None:
            return
        p = [K.num(x) for x in v.split(";")]
        while len(p) < 6:
            p.append(0)
        d["trip"] = {"days": p[0], "people": p[1], "per_diem": p[2],
                     "hotel": p[3], "flight": p[4], "taxi": p[5]}
        K.save_sheet(self.conn, sh["id"], d)
        self.reload()

    # ---------- настройки ----------
    def settings(self):
        if not self._cid:
            return
        nm = K.norms(self.conn, self._cid)
        fields = self._norm_fields(nm, with_salary=False)
        vals = {k: nm.get(k) for k, _ in fields}
        for role, v in (nm.get("salary_month") or {}).items():
            fields.append(("sal_" + role, "ЗП " + role + " ₽/мес"))
            vals["sal_" + role] = v
        def ok(v):
            d = dict(nm)
            for k, _ in fields:
                if k.startswith("sal_"):
                    d.setdefault("salary_month", {})[k[4:]] = K.num(v[k])
                elif k == "city":
                    d[k] = v[k]
                else:
                    d[k] = K.num(v[k])
            K.save_norms(self.conn, self._cid, d)
        self._row_form("Настройки договора и нормы", fields, vals, ok)

    # ---------- Excel ----------
    def do_import(self):
        p = filedialog.askopenfilename(parent=self, title="Файл Расходы-Доходы.xlsx",
                                       filetypes=[("Excel", "*.xlsx *.xlsm")])
        if not p:
            return
        proj = self._pick_project("Проект для импорта", allow_existing=True)
        if not proj:
            return
        try:
            self._cid = K.import_xlsx(self.conn, self.db, p, proj.strip())
        except Exception as e:
            messagebox.showerror("Импорт", str(e), parent=self); return
        self.reload()
        messagebox.showinfo("Импорт", "Листы загружены. Проверьте галочки «Включать в расчёт» "
                                      "и нажмите «Курс ЦБ по 1-му платежу».", parent=self)

    def do_export(self):
        if not self._cid:
            return
        ct = dict(self.conn.execute("SELECT * FROM amis_contracts WHERE id=?", (self._cid,)).fetchone())
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                         initialfile="Расходы-Доходы_%s.xlsx" % ct["project_name"])
        if not p:
            return
        try:
            K.export_xlsx(self.conn, self.db, self._cid, p)
        except Exception as e:
            messagebox.showerror("Экспорт", str(e), parent=self); return
        if messagebox.askyesno("Экспорт", "Сохранено:\n%s\n\nОткрыть?" % p, parent=self):
            try:
                os.startfile(p)
            except Exception:
                pass

    # ================= договор Word =================
    def _save_doc_head(self, num, date, params=None):
        """Номер и дата пишутся и в колонки, и в JSON параметров."""
        import json as _json
        r = self.conn.execute("SELECT doc_params FROM amis_contracts WHERE id=?",
                              (self._cid,)).fetchone()
        try:
            d = _json.loads((r[0] if r else "") or "{}")
        except Exception:
            d = {}
        d["num"] = num
        d["date"] = date
        if params:
            d.update(params)
        self.conn.execute("UPDATE amis_contracts SET doc_num=?, doc_date=?, doc_params=? "
                          "WHERE id=?", (num, date, _json.dumps(d, ensure_ascii=False), self._cid))
        self.conn.commit()

    def _doc_tab(self, f, sh, res):
        ct = res["contract"]
        pr = K.doc_params(self.conn, self._cid)
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Номер договора:").pack(side=tk.LEFT, padx=(2, 4))
        e_num = ttk.Entry(top, width=18)
        e_num.insert(0, ct.get("doc_num") or pr.get("num") or "")
        e_num.pack(side=tk.LEFT)
        ttk.Label(top, text="Дата договора:").pack(side=tk.LEFT, padx=(12, 4))
        try:
            from dialogs.date_entry import DateEntry
            e_date = DateEntry(top, width=12)
        except Exception:
            e_date = ttk.Entry(top, width=14)
        e_date.delete(0, tk.END)
        e_date.insert(0, K.pdate(ct.get("doc_date") or pr.get("date")) or "")
        e_date.pack(side=tk.LEFT)
        ttk.Button(top, text="Сохранить реквизиты",
                   command=lambda: save(True)).pack(side=tk.LEFT, padx=10)
        ttk.Label(top, foreground="#0a58ca",
                  text="Сумма договора с АМИС: %s (НДС %g%%)" % (
                      K.money(res.get("contract_sum")), res["vat"] * 100)).pack(side=tk.LEFT, padx=12)

        warn = ttk.Label(f, text="", font=("Arial", 11, "bold"), justify="left")
        warn.pack(anchor="w", pady=(8, 2))
        hint = ttk.Label(f, text="", foreground="#666", justify="left", wraplength=1200)
        hint.pack(anchor="w")

        def upd_warn():
            n = e_num.get().strip()
            d = K.pdate(e_date.get())
            if not n or not d:
                warn.config(foreground="#b02a37",
                            text="⚠ ЗАПОЛНИ ПАРАМЕТРЫ ДОГОВОРА — укажите номер и дату договора")
                hint.config(text="Без номера и даты файл договора не создаётся. "
                                 "Проверьте также «Параметры договора»: объект, адрес работ, модель РСК, "
                                 "инструктаж, гарантию, график платежей.")
            else:
                warn.config(foreground="#198754", text="✓ Реквизиты заполнены: № %s от %s" % (n, d))
                hint.config(text="Проверьте «Параметры договора»: объект, адрес работ, модель РСК, "
                                 "инструктаж, гарантию, график платежей — затем «Создать договор».")

        path = ct.get("doc_path") or ""
        lbl_path = ttk.Label(f, foreground="#666",
                             text=("Файл: " + path) if path
                                  else "Файл ещё не создан — заполните реквизиты и нажмите «Создать договор»")
        lbl_path.pack(anchor="w", pady=(4, 4))

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True)
        txt = tk.Text(wrap, wrap=tk.WORD, height=20)
        vs = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=vs.set)
        txt.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")

        def fill_text():
            txt.config(state="normal")
            txt.delete("1.0", tk.END)
            try:
                from dialogs import amis_contract_doc as D
                p = K.doc_params(self.conn, self._cid)
                p["num"] = e_num.get().strip()
                p["date"] = K.pdate(e_date.get())
                p["sum"] = res.get("contract_sum")
                txt.insert("1.0", D.to_text(D.blocks(res, p)))
            except Exception as e:
                txt.insert("1.0", "Не удалось построить текст договора: %s" % e)
            txt.config(state="disabled")

        def save(rebuild=False):
            n = e_num.get().strip()
            d = K.pdate(e_date.get())
            self._save_doc_head(n, d)
            if rebuild:
                self.reload()
            else:
                upd_warn()
                fill_text()
        e_num.bind("<Return>", lambda e: save(True))
        e_num.bind("<FocusOut>", lambda e: save(False))
        if not hasattr(e_date, "entry"):
            e_date.bind("<Return>", lambda e: save(True))
            e_date.bind("<FocusOut>", lambda e: save(False))

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(6, 0))
        ttk.Button(bar, text="Создать / пересоздать договор", command=self.make_doc).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Открыть в Word", command=self.open_doc).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Параметры договора", command=self.doc_params).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Объект и адрес из проекта",
                   command=self.entity_from_project).pack(side=tk.LEFT, padx=3)
        upd_warn()
        fill_text()

    def make_doc(self):
        if not self._cid:
            messagebox.showwarning("Внимание", "Выберите договор в таблице", parent=self)
            return
        from dialogs import amis_contract_doc as D
        K.ensure_doc_sheet(self.conn, self._cid)
        res = K.calc(self.conn, self.db, self._cid)
        pr = K.doc_params(self.conn, self._cid)
        w = tk.Toplevel(self)
        w.title("Реквизиты договора")
        w.geometry("460x230")
        w.transient(self)
        ttk.Label(w, text="Номер договора:").grid(row=0, column=0, sticky="w", padx=12, pady=(14, 4))
        e_num = ttk.Entry(w, width=24)
        e_num.grid(row=0, column=1, sticky="w", pady=(14, 4))
        e_num.insert(0, pr.get("num") or "")
        ttk.Label(w, text="Дата договора:").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        try:
            from dialogs.date_entry import DateEntry
            e_date = DateEntry(w, width=14)
        except Exception:
            e_date = ttk.Entry(w, width=16)
        e_date.delete(0, tk.END)
        e_date.insert(0, K.pdate(pr.get("date")) or datetime.now().strftime("%d.%m.%Y"))
        e_date.grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(w, text="Платежей в графике:").grid(row=2, column=0, sticky="w", padx=12, pady=4)
        e_cnt = ttk.Entry(w, width=8)
        e_cnt.grid(row=2, column=1, sticky="w", pady=4)
        e_cnt.insert(0, str(pr.get("pay_count") or 4))
        ttk.Label(w, foreground="#666", justify="left",
                  text="Сумма берётся из расчёта: продажа с НДС × доля АМИС.\n"
                       "Сроки платежей — конец месяца, начиная со смещения в параметрах."
                  ).grid(row=3, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 0))

        def ok(ev=None):
            num = e_num.get().strip()
            date = K.pdate(e_date.get())
            if not num:
                messagebox.showwarning("Номер", "Укажите номер договора", parent=w)
                return
            pr["num"], pr["date"] = num, date
            pr["pay_count"] = int(K.num(e_cnt.get(), 4)) or 4
            pr["sum"] = res.get("contract_sum")
            try:
                base = str(cfg.DATA_DIR)
            except Exception:
                base = os.path.dirname(str(getattr(self.db, "db_path", ".")))
            safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in res["project"])
            path = os.path.join(base, "contracts", safe,
                                "Договор_%s.docx" % num.replace("/", "-"))
            try:
                D.to_docx(path, D.blocks(res, pr))
            except Exception as e:
                messagebox.showerror("Договор", str(e), parent=w)
                return
            K.save_doc(self.conn, self._cid, num, date, path, pr)
            w.destroy()
            self.reload()
            if messagebox.askyesno("Договор создан",
                                   "Сохранено:\n%s\n\nОткрыть в Word?" % path, parent=self):
                try:
                    os.startfile(path)
                except Exception:
                    pass
        b = ttk.Frame(w, padding=10)
        b.grid(row=4, column=0, columnspan=2)
        ttk.Button(b, text="Создать", command=ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(b, text="Отмена", command=w.destroy).pack(side=tk.LEFT, padx=4)
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda e: w.destroy())
        w.grid_columnconfigure(1, weight=1)
        e_num.focus_set()
        w.grab_set()

    def open_doc(self):
        if not self._cid:
            return
        r = self.conn.execute("SELECT doc_path FROM amis_contracts WHERE id=?", (self._cid,)).fetchone()
        p = (r[0] if r else "") or ""
        if not p or not os.path.exists(p):
            messagebox.showinfo("Договор", "Файл ещё не создан. Нажмите «Создать договор».", parent=self)
            return
        try:
            os.startfile(p)
        except Exception as e:
            messagebox.showerror("Открыть", str(e), parent=self)

    def doc_params(self):
        if not self._cid:
            return
        pr = K.doc_params(self.conn, self._cid)
        text_keys = ("city", "rsk", "object", "address", "deadline",
                     "signer_name", "signer_post", "poa_num",
                     "signer_name_gen", "signer_post_gen")
        fields = [("city", "Город"), ("rsk", "Модель РСК"),
                  ("object", "Объект (заказчик работ)"),
                  ("address", "Адрес выполнения работ"),
                  ("signer_name", "Подписант ВЕКТОР: ФИО"),
                  ("signer_post", "Должность подписанта"),
                  ("poa_num", "Доверенность №"),
                  ("poa_date", "Доверенность от (дата)"),
                  ("signer_name_gen", "ФИО в род. падеже (пусто — авто)"),
                  ("signer_post_gen", "Должность в род. падеже (пусто — авто)"),
                  ("trainees", "Инструктаж, человек"),
                  ("train_days", "Инструктаж, рабочих дней"),
                  ("test_items", "Изделий на тестировании"),
                  ("warranty", "Гарантия, месяцев"), ("air", "Давление воздуха, атм"),
                  ("power", "Мощность электросети, кВт"),
                  ("pay_count", "Платежей в графике"),
                  ("pay_offset", "Смещение первого платежа, мес."),
                  ("spec_amis_only", "В приложении только АМИС (1=да, 0=все)"),
                  ("deadline", "Срок по спецификации")]
        vals = {k: pr.get(k) for k, _ in fields}
        vals["poa_date"] = K.pdate(pr.get("poa_date"))

        def ok(v):
            import json as _json
            d = dict(pr)
            for k, _ in fields:
                if k in text_keys:
                    d[k] = v[k]
                elif k == "poa_date":
                    d[k] = K.pdate(v[k])
                else:
                    d[k] = K.num(v[k])
            self.conn.execute("UPDATE amis_contracts SET doc_params=? WHERE id=?",
                              (_json.dumps(d, ensure_ascii=False), self._cid))
            self.conn.commit()
        self._row_form("Параметры договора", fields, vals, ok, dates=["poa_date"],
                       hint="Подписант и доверенность подставляются в преамбулу договора и в подписи. "
                            "Родительный падеж и инициалы считаются автоматически — поля «в род. падеже» "
                            "заполняйте только если автоподстановка неверна.")
