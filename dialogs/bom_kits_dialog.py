# -*- coding: utf-8 -*-
"""Комплекты (BOM): базовый артикул → обязательные и опциональные элементы."""
import tkinter as tk
from tkinter import ttk, messagebox


def _num(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


class BomKitsDialog(tk.Toplevel):
    def __init__(self, parent, db, on_changed=None):
        super().__init__(parent)
        self.db = db
        self.on_changed = on_changed
        self.title("Комплекты (BOM): что должно идти вместе")
        self.geometry("1080x620")
        self.transient(parent)
        self._kit_id = None
        self._item_id = None

        pan = ttk.Frame(self, padding=8)
        pan.pack(fill="both", expand=True)

        left = ttk.LabelFrame(pan, text="Комплекты", padding=6)
        left.pack(side=tk.LEFT, fill="both", expand=False)
        self.kits = ttk.Treeview(left, columns=("name", "base"), show="headings", height=16)
        for c, t, w in (("name", "Комплект", 190), ("base", "Базовый артикул", 160)):
            self.kits.heading(c, text=t)
            self.kits.column(c, width=w)
        self.kits.pack(fill="both", expand=True)
        self.kits.bind("<<TreeviewSelect>>", self.pick_kit)

        kf = ttk.Frame(left)
        kf.pack(fill="x", pady=(6, 0))
        ttk.Label(kf, text="Название:").grid(row=0, column=0, sticky="w")
        self.e_kname = ttk.Entry(kf, width=26)
        self.e_kname.grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(kf, text="Базовый артикул:").grid(row=1, column=0, sticky="w")
        self.e_kbase = ttk.Entry(kf, width=26)
        self.e_kbase.grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Label(kf, text="Примечание:").grid(row=2, column=0, sticky="w")
        self.e_knote = ttk.Entry(kf, width=26)
        self.e_knote.grid(row=2, column=1, sticky="ew", pady=2)
        kf.grid_columnconfigure(1, weight=1)
        kb = ttk.Frame(left)
        kb.pack(fill="x", pady=4)
        for t, c in (("Добавить", self.add_kit), ("Сохранить", self.save_kit),
                     ("Удалить", self.del_kit)):
            ttk.Button(kb, text=t, command=c).pack(side=tk.LEFT, padx=2)

        right = ttk.LabelFrame(pan, text="Состав комплекта (на единицу базового артикула)", padding=6)
        right.pack(side=tk.LEFT, fill="both", expand=True, padx=(8, 0))
        self.items = ttk.Treeview(right, columns=("art", "name", "qty", "unit", "opt"),
                                  show="headings", height=16)
        for c, t, w in (("art", "Артикул", 150), ("name", "Наименование", 240),
                        ("qty", "Кол-во на 1", 90), ("unit", "Ед.", 60), ("opt", "Необяз.", 70)):
            self.items.heading(c, text=t)
            self.items.column(c, width=w, anchor="w" if c in ("art", "name") else "center")
        self.items.pack(fill="both", expand=True)
        self.items.bind("<<TreeviewSelect>>", self.pick_item)

        itf = ttk.Frame(right)
        itf.pack(fill="x", pady=(6, 0))
        ttk.Label(itf, text="Артикул:").grid(row=0, column=0, sticky="w")
        self.e_art = ttk.Entry(itf, width=22)
        self.e_art.grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(itf, text="Наименование:").grid(row=0, column=2, sticky="w", padx=(8, 2))
        self.e_name = ttk.Entry(itf, width=30)
        self.e_name.grid(row=0, column=3, columnspan=3, sticky="ew")
        ttk.Label(itf, text="Кол-во на 1:").grid(row=1, column=0, sticky="w")
        self.e_qty = ttk.Entry(itf, width=10)
        self.e_qty.grid(row=1, column=1, sticky="w", pady=2)
        self.e_qty.insert(0, "1")
        ttk.Label(itf, text="Ед.:").grid(row=1, column=2, sticky="e", padx=(8, 2))
        self.e_unit = ttk.Entry(itf, width=8)
        self.e_unit.grid(row=1, column=3, sticky="w")
        self.e_unit.insert(0, "шт")
        self.v_opt = tk.BooleanVar(value=False)
        ttk.Checkbutton(itf, text="необязательный", variable=self.v_opt).grid(
            row=1, column=4, sticky="w", padx=8)
        itf.grid_columnconfigure(1, weight=1)
        itf.grid_columnconfigure(3, weight=1)
        ib = ttk.Frame(right)
        ib.pack(fill="x", pady=4)
        for t, c in (("Добавить элемент", self.add_item), ("Сохранить", self.save_item),
                     ("Удалить", self.del_item)):
            ttk.Button(ib, text=t, command=c).pack(side=tk.LEFT, padx=2)

        bot = ttk.Frame(self, padding=(8, 0, 8, 8))
        bot.pack(fill="x")
        ttk.Label(bot, foreground="gray",
                  text="Пример: цилиндр ISO 15552 Ø63 → 2 штуцера G1/4 + 2 датчика. "
                       "В окне ЗАКАЗЫ кнопка «Комплектность» покажет, чего не хватает."
                  ).pack(side=tk.LEFT)
        ttk.Button(bot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload_kits()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ---------- комплекты ----------
    def reload_kits(self):
        for i in self.kits.get_children():
            self.kits.delete(i)
        for r in self.db.get_bom_kits():
            self.kits.insert("", tk.END, iid=str(r["id"]), values=(r["name"], r["base_article"]))
        self.reload_items()
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass

    def pick_kit(self, e=None):
        s = self.kits.selection()
        if not s:
            return
        self._kit_id = int(s[0])
        row = next((dict(r) for r in self.db.get_bom_kits() if r["id"] == self._kit_id), {})
        self.e_kname.delete(0, tk.END); self.e_kname.insert(0, row.get("name") or "")
        self.e_kbase.delete(0, tk.END); self.e_kbase.insert(0, row.get("base_article") or "")
        self.e_knote.delete(0, tk.END); self.e_knote.insert(0, row.get("note") or "")
        self.reload_items()

    def add_kit(self):
        ok, err = self.db.add_bom_kit(self.e_kname.get(), self.e_kbase.get(), self.e_knote.get())
        if ok:
            self.reload_kits()
        else:
            messagebox.showwarning("Внимание", err, parent=self)

    def save_kit(self):
        if self._kit_id is None:
            messagebox.showwarning("Внимание", "Выберите комплект!", parent=self); return
        ok, err = self.db.update_bom_kit(self._kit_id, self.e_kname.get(),
                                        self.e_kbase.get(), self.e_knote.get())
        if ok:
            self.reload_kits()
        else:
            messagebox.showwarning("Внимание", err, parent=self)

    def del_kit(self):
        if self._kit_id is None:
            return
        if messagebox.askyesno("Подтверждение", "Удалить комплект и его состав?", parent=self):
            self.db.delete_bom_kit(self._kit_id)
            self._kit_id = None
            self.reload_kits()

    # ---------- элементы ----------
    def reload_items(self):
        for i in self.items.get_children():
            self.items.delete(i)
        if self._kit_id is None:
            return
        for r in self.db.get_bom_items(self._kit_id):
            self.items.insert("", tk.END, iid=str(r["id"]), values=(
                r["article"], r["name"], f'{_num(r["qty_per"]):g}', r["unit"],
                "✓" if r["is_optional"] else ""))

    def pick_item(self, e=None):
        s = self.items.selection()
        if not s:
            return
        self._item_id = int(s[0])
        v = self.items.item(s[0])["values"]
        self.e_art.delete(0, tk.END); self.e_art.insert(0, v[0])
        self.e_name.delete(0, tk.END); self.e_name.insert(0, v[1])
        self.e_qty.delete(0, tk.END); self.e_qty.insert(0, str(v[2]))
        self.e_unit.delete(0, tk.END); self.e_unit.insert(0, v[3])
        self.v_opt.set(v[4] == "✓")

    def add_item(self):
        if self._kit_id is None:
            messagebox.showwarning("Внимание", "Сначала выберите комплект!", parent=self); return
        if self.db.add_bom_item(self._kit_id, self.e_art.get(), self.e_name.get(),
                                _num(self.e_qty.get(), 1), self.e_unit.get(),
                                1 if self.v_opt.get() else 0):
            self.reload_items()
        else:
            messagebox.showwarning("Внимание", "Укажите артикул или наименование", parent=self)

    def save_item(self):
        if self._item_id is None:
            return
        self.db.update_bom_item(self._item_id, self.e_art.get(), self.e_name.get(),
                                _num(self.e_qty.get(), 1), self.e_unit.get(),
                                1 if self.v_opt.get() else 0)
        self.reload_items()

    def del_item(self):
        if self._item_id is None:
            return
        self.db.delete_bom_item(self._item_id)
        self._item_id = None
        self.reload_items()