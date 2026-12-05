# -*- coding: utf-8 -*-
"""Рейтинг поставщиков: факт vs обещанный срок, % просрочек, рост цен."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog


class SupplierRatingDialog(tk.Toplevel):
    def __init__(self, parent, db, project=None):
        super().__init__(parent)
        self.db = db
        self.project = project
        self.title("Рейтинг поставщиков" + (f" · {project}" if project else " · все проекты"))
        self.geometry("1150x600")
        self.transient(parent)

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.v_proj = tk.BooleanVar(value=bool(project))
        ttk.Checkbutton(top, text="Только текущий проект", variable=self.v_proj,
                        command=self.reload).pack(side=tk.LEFT)
        ttk.Button(top, text="Обновить", command=self.reload).pack(side=tk.LEFT, padx=8)
        ttk.Button(top, text="Экспорт в Excel", command=self.export).pack(side=tk.LEFT, padx=4)
        self.lbl = ttk.Label(top, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.LEFT, padx=12)

        f = ttk.LabelFrame(self, text="Обещано → получено", padding=6)
        f.pack(fill="both", expand=True, padx=10, pady=6)
        cols = ("sup", "orders", "closed", "late", "pct", "med", "avg", "worst",
                "open", "grow", "items")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", height=18)
        for c, t, w in (("sup", "Поставщик", 210), ("orders", "Заказов", 70),
                        ("closed", "Закрыто", 70), ("late", "Просроч.", 75),
                        ("pct", "% просрочек", 95), ("med", "Медиана, дн", 95),
                        ("avg", "Среднее, дн", 95), ("worst", "Худшая, дн", 90),
                        ("open", "Открытых просроч.", 120), ("grow", "Рост цен, %", 95),
                        ("items", "Артикулов в расчёте", 130)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c == "sup" else "center")
        vs = ttk.Scrollbar(f, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(f, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        hs.pack(side=tk.BOTTOM, fill="x")
        self.tree.tag_configure("bad", background="#f8d7da")
        self.tree.tag_configure("warn", background="#fff3cd")
        self.tree.tag_configure("good", background="#d9ead3")

        ttk.Label(self, padding=(10, 0, 10, 8), foreground="gray", justify="left",
                  text="Обещанный срок — ETA (если задан), иначе Max дата поставки. "
                       "Факт — дата получения.\n"
                       "Рост цен — среднее изменение цены по одинаковым артикулам "
                       "у этого поставщика (в рублях по курсам ЦБ)."
                  ).pack(fill="x")
        ttk.Button(self, text="Закрыть", command=self.destroy).pack(pady=(0, 8))
        self.bind("<Escape>", lambda e: self.destroy())
        self._rows = []
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        proj = self.project if self.v_proj.get() else None
        try:
            self._rows = self.db.supplier_rating(proj)
        except Exception as e:
            messagebox.showerror("Рейтинг", str(e), parent=self)
            return
        for r in self._rows:
            tags = ()
            if (r["open_late"] or 0) > 0 or (r["late_pct"] or 0) >= 50:
                tags = ("bad",)
            elif (r["late_pct"] or 0) >= 20 or (r["price_growth"] or 0) >= 15:
                tags = ("warn",)
            elif r["closed"] and not r["late"]:
                tags = ("good",)
            self.tree.insert("", tk.END, tags=tags, values=(
                r["supplier"], r["orders"], r["closed"], r["late"],
                f'{r["late_pct"]}%',
                r["median"] if r["median"] is not None else "—",
                r["avg"] if r["avg"] is not None else "—",
                r["worst"] if r["worst"] is not None else "—",
                r["open_late"],
                (f'{r["price_growth"]:+}%' if r["price_growth"] is not None else "—"),
                r["price_items"]))
        if not self._rows:
            self.tree.insert("", tk.END, values=("— нет данных —",) + ("",) * 10)
        self.lbl.config(text=f"Поставщиков: {len(self._rows)}")

    def export(self):
        try:
            import openpyxl
            from openpyxl.styles import Font
        except ImportError:
            messagebox.showerror("Нет библиотеки", "pip install openpyxl", parent=self)
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                            initialfile="Рейтинг_поставщиков.xlsx", parent=self)
        if not path:
            return
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Рейтинг"
        ws.append(["Поставщик", "Заказов", "Закрыто", "Просрочено", "% просрочек",
                   "Медиана, дн", "Среднее, дн", "Худшая, дн", "Открытых просрочек",
                   "Рост цен, %", "Артикулов в расчёте"])
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in self._rows:
            ws.append([r["supplier"], r["orders"], r["closed"], r["late"], r["late_pct"],
                       r["median"], r["avg"], r["worst"], r["open_late"],
                       r["price_growth"], r["price_items"]])
        ws.freeze_panes = "B2"
        try:
            wb.save(path)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}", parent=self)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e), parent=self)