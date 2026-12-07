# -*- coding: utf-8 -*-
"""Календарь праздников поставщика + привязка страны к поставщику."""
import tkinter as tk
from tkinter import ttk, messagebox


class HolidaysDialog(tk.Toplevel):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.title("Календарь праздников поставщиков")
        self.geometry("900x600")
        self.transient(parent)

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Страна:").pack(side=tk.LEFT)
        self.c_country = ttk.Combobox(top, width=16, state="readonly",
                                      values=("Все",) + tuple(db.COUNTRIES))
        self.c_country.set("Все")
        self.c_country.pack(side=tk.LEFT, padx=6)
        self.c_country.bind("<<ComboboxSelected>>", lambda e: self.reload())

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=6)
        t_h = ttk.Frame(nb, padding=6)
        t_s = ttk.Frame(nb, padding=6)
        nb.add(t_h, text="  Праздники  ")
        nb.add(t_s, text="  Страна поставщика  ")

        self.tree = ttk.Treeview(t_h, columns=("country", "date", "name"),
                                 show="headings", height=16)
        for c, t, w in (("country", "Страна", 120), ("date", "Дата", 120), ("name", "Праздник", 380)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c != "date" else "center")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.pick)

        hf = ttk.Frame(t_h)
        hf.pack(fill="x", pady=6)
        ttk.Label(hf, text="Дата (ДД.ММ или ДД.ММ.ГГГГ):").grid(row=0, column=0, sticky="w")
        self.e_date = ttk.Entry(hf, width=14)
        self.e_date.grid(row=0, column=1, padx=4)
        ttk.Label(hf, text="Название:").grid(row=0, column=2, sticky="w", padx=(10, 2))
        self.e_name = ttk.Entry(hf, width=36)
        self.e_name.grid(row=0, column=3, sticky="ew")
        hf.grid_columnconfigure(3, weight=1)
        hb = ttk.Frame(t_h)
        hb.pack(fill="x")
        for t, c in (("Добавить / обновить", self.add), ("Удалить", self.delete)):
            ttk.Button(hb, text=t, command=c).pack(side=tk.LEFT, padx=4)
        ttk.Label(t_h, foreground="gray", justify="left",
                  text="ДД.ММ — повторяется ежегодно. Полная дата — только в этом году.\n"
                       "Лунный Новый год, Рамазан и Курбан-байрам заданы ориентировочно — "
                       "уточните по календарю поставщика."
                  ).pack(fill="x", pady=4)

        self.sup_tree = ttk.Treeview(t_s, columns=("sup", "country"), show="headings", height=16)
        for c, t, w in (("sup", "Поставщик", 420), ("country", "Страна", 140)):
            self.sup_tree.heading(c, text=t)
            self.sup_tree.column(c, width=w)
        self.sup_tree.pack(fill="both", expand=True)
        self.sup_tree.bind("<<TreeviewSelect>>", self.pick_sup)
        sf = ttk.Frame(t_s)
        sf.pack(fill="x", pady=6)
        ttk.Label(sf, text="Страна:").pack(side=tk.LEFT)
        self.c_sup_country = ttk.Combobox(sf, width=16, state="readonly", values=db.COUNTRIES)
        self.c_sup_country.pack(side=tk.LEFT, padx=6)
        ttk.Button(sf, text="Назначить выбранным", command=self.set_country).pack(side=tk.LEFT, padx=4)

        ttk.Button(self, text="Закрыть", command=self.destroy).pack(pady=(0, 8))
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        self.reload_sup()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        c = self.c_country.get()
        for r in self.db.get_holidays(None if c == "Все" else c):
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=(r["country"], r["date"], r["name"]))

    def pick(self, e=None):
        s = self.tree.selection()
        if s:
            v = self.tree.item(s[0])["values"]
            self.c_country.set(v[0])
            self.e_date.delete(0, tk.END); self.e_date.insert(0, v[1])
            self.e_name.delete(0, tk.END); self.e_name.insert(0, v[2])

    def add(self):
        c = self.c_country.get()
        if c == "Все":
            messagebox.showwarning("Внимание", "Выберите конкретную страну!", parent=self)
            return
        if self.db.add_holiday(c, self.e_date.get(), self.e_name.get()):
            self.reload()
        else:
            messagebox.showwarning("Внимание", "Не удалось добавить", parent=self)

    def delete(self):
        s = self.tree.selection()
        if s and messagebox.askyesno("Подтверждение", "Удалить праздник?", parent=self):
            self.db.delete_holiday(int(s[0]))
            self.reload()

    def reload_sup(self):
        for i in self.sup_tree.get_children():
            self.sup_tree.delete(i)
        try:
            rows = self.db.get_suppliers()
        except Exception:
            rows = []
        for r in rows:
            name = r["name"]
            self.sup_tree.insert("", tk.END, iid=name,
                                 values=(name, self.db.get_supplier_country(name)))

    def pick_sup(self, e=None):
        s = self.sup_tree.selection()
        if s:
            self.c_sup_country.set(self.sup_tree.item(s[0])["values"][1])

    def set_country(self):
        sel = self.sup_tree.selection()
        c = self.c_sup_country.get()
        if not sel or not c:
            messagebox.showwarning("Внимание", "Выберите поставщика и страну!", parent=self)
            return
        for name in sel:
            self.db.set_supplier_country(name, c)
        self.reload_sup()