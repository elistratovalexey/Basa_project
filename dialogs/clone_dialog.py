# -*- coding: utf-8 -*-
"""Клонирование проекта / спецификации / заказа — «типовой РТК» за минуту."""
import tkinter as tk
from tkinter import ttk, messagebox


class CloneProjectDialog(tk.Toplevel):
    def __init__(self, parent, db, app=None, src=None, on_done=None):
        super().__init__(parent)
        self.db, self.app, self.on_done = db, app, on_done
        self.title("Клонировать проект")
        self.geometry("620x520")
        self.transient(parent)

        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Источник (проект или шаблон):").grid(row=0, column=0, sticky="w")
        self.c_src = ttk.Combobox(f, width=42, state="readonly",
                                  values=[p["name"] for p in db.get_all_projects()])
        self.c_src.grid(row=0, column=1, sticky="ew", pady=3)
        if src:
            self.c_src.set(src)
        ttk.Label(f, text="Новое имя:").grid(row=1, column=0, sticky="w")
        self.e_new = ttk.Entry(f, width=42)
        self.e_new.grid(row=1, column=1, sticky="ew", pady=3)

        box = ttk.LabelFrame(f, text="Что копировать", padding=8)
        box.grid(row=2, column=0, columnspan=2, sticky="ew", pady=8)
        self.v = {}
        for i, (key, label) in enumerate((("specifications", "Спецификация (продажа)"),
                                        ("purchases", "Закупки"),
                                        ("orders", "Заказы с позициями"),
                                        ("plan_fact", "План-Факт"),
                                        ("payments", "Платежи клиента"),
                                        ("subprojects", "Подпроекты"))):
            var = tk.BooleanVar(value=key not in ("payments",))
            ttk.Checkbutton(box, text=label, variable=var).grid(row=i, column=0, sticky="w")
            self.v[key] = var

        opt = ttk.LabelFrame(f, text="Опции", padding=8)
        opt.grid(row=3, column=0, columnspan=2, sticky="ew", pady=4)
        self.v_reset = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Сбросить даты, оплаты и статусы (новый проект «с нуля»)",
                        variable=self.v_reset).grid(row=0, column=0, columnspan=3, sticky="w")
        self.v_template = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="Сохранить копию как шаблон", variable=self.v_template).grid(
            row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(opt, text="Сдвиг плановых дат, дней:").grid(row=2, column=0, sticky="w", pady=4)
        self.e_shift = ttk.Entry(opt, width=8)
        self.e_shift.grid(row=2, column=1, sticky="w")
        self.e_shift.insert(0, "0")

        ttk.Label(f, foreground="gray", justify="left",
                  text="Цены, количества, артикулы и сроки поставки сохраняются.\n"
                       "Истории платежей поставщиков и файлы не копируются."
                  ).grid(row=4, column=0, columnspan=2, sticky="w", pady=6)

        bf = ttk.Frame(self, padding=(12, 0, 12, 12))
        bf.pack(fill="x")
        ttk.Button(bf, text="Клонировать", command=self.run).pack(side=tk.LEFT, padx=4)
        ttk.Button(bf, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)
        f.grid_columnconfigure(1, weight=1)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def run(self):
        src, new = self.c_src.get(), self.e_new.get().strip()
        if not src or not new:
            messagebox.showwarning("Внимание", "Выберите источник и укажите новое имя!", parent=self)
            return
        try:
            shift = int(self.e_shift.get() or 0)
        except ValueError:
            shift = 0
        parts = [k for k, v in self.v.items() if v.get()]
        ok, info = self.db.clone_project(src, new, parts, self.v_reset.get(), shift,
                                         self.v_template.get())
        if not ok:
            messagebox.showerror("Ошибка", str(info), parent=self)
            return
        report = "\n".join(f"  {k}: {v}" for k, v in info.items()) or "  (пустой проект)"
        if self.app is not None and hasattr(self.app, "log_action"):
            self.app.log_action(f"Клонирован проект «{src}» → «{new}»")
        messagebox.showinfo("Готово", f"Создан проект «{new}»:\n{report}", parent=self)
        if self.on_done:
            try:
                self.on_done(new)
            except Exception:
                pass
        self.destroy()